import asyncio
import json
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from test_capture import arm


def test_reference_tracking_camera_shift_and_blocked_lens():
    from autoeye.parking.inspection import measure

    rng = np.random.default_rng(4)
    baseline = rng.integers(30, 200, (180, 320), dtype=np.uint8)
    roi = [0.25, 0.25, 0.25, 0.3]
    observation, _ = measure(baseline, baseline, roi, None)
    assert (
        observation["tracked"]
        and observation["shift"] < 0.01
        and not observation["blocked"]
    )
    observation, _ = measure(np.zeros_like(baseline), baseline, roi, None)
    assert observation["blocked"]
    shifted = cv2.warpAffine(baseline, np.float32([[1, 0, 18], [0, 1, 0]]), (320, 180))
    observation, _ = measure(shifted, baseline, roi, None)
    assert observation["camera_shift"] and observation["blocked"]


def test_video_rules_persist_original_clock_and_one_departure(platform):
    from autoeye.parking import capture, inspection

    job, path = arm(platform)
    assert capture.record(job, paced=False)["through_ms"] == 40000
    for part in platform.jobs("guard.inspect"):
        inspection.inspect(part)
    events = platform.client.get(path + "/timeline").json()["incidents"]
    departures = [e for e in events if e["kind"] == "departure"]
    assert len(departures) == 1, [(e["kind"], e["start_ms"]) for e in events]
    assert 25000 <= departures[0]["start_ms"] <= 32000
    assert any(
        e["kind"] == "interaction" and 13000 <= e["start_ms"] <= 18000 for e in events
    )
    assert not any(e["kind"] == "movement" for e in events)
    assert not [
        e
        for e in events
        if e["kind"] == "interaction" and 7000 <= e["start_ms"] <= 11000
    ]
    before = len(platform.jobs("alert.deliver"))
    assert inspection.inspect(platform.jobs("guard.inspect")[-1])["duplicate"]
    assert len(platform.jobs("alert.deliver")) == before
    intents = [
        j.payload
        for j in platform.jobs("alert.deliver")
        if j.payload.get("kind") == "departure"
    ]
    assert (
        len(intents) == 1
        and intents[0]["ref_id"] == departures[0]["id"]
        and intents[0]["revision"] >= 2
    )
    assert (
        platform.client.get(
            path + "/timeline", headers={"x-test-user": "other"}
        ).status_code
        == 404
    )


@pytest.mark.parametrize("speed", [1, 2, 4, 8, 16, 32])
def test_real_rendition_trim_and_clock(platform, speed):
    from autoeye.parking import capture, render

    job, path = arm(platform)
    capture.record(job, paced=False)
    render_job = SimpleNamespace(
        owner_id="me",
        trace_id=job.trace_id,
        role="camera",
        id=job.id,
        payload={
            "watch_id": job.payload["watch_id"],
            "from_ms": 2000,
            "to_ms": 18000,
            "speed": speed,
        },
    )
    result = render.build(render_job)
    assert len(result["runs"]) == 1 and not result["gaps"]
    run = result["runs"][0]
    assert (run["start_ms"], run["end_ms"], run["speed"]) == (2000, 18000, speed)
    assert (
        abs(capture.probe(platform.path("me", run["media_id"])) - 16000 / speed) <= 80
    )
    assert render.build(render_job) == result


def test_rendition_preserves_gap_and_low_disk_alert(platform, monkeypatch):
    from autoeye.parking import capture, render

    job, path = arm(platform)
    capture.record(job, paced=False, outage=(12000, 6000))
    render_job = SimpleNamespace(
        owner_id="me",
        trace_id=job.trace_id,
        role="camera",
        id=job.id,
        payload={"watch_id": job.payload["watch_id"], "speed": 32},
    )
    result = render.build(render_job)
    assert [(r["start_ms"], r["end_ms"]) for r in result["runs"]] == [
        (0, 12000),
        (18000, 40000),
    ]
    assert result["gaps"][0]["start_ms"] == 12000
    # A second space lets disk failure be checked without modifying the closed archive.
    from test_api import START

    response = platform.client.post(
        "watches", json={**START, "space_id": "W4", "roi": [0.235, 0.67, 0.34, 0.32]}
    )
    assert response.status_code == 201
    job = platform.jobs("watch.start")[-1]
    monkeypatch.setattr(capture, "storage_left", lambda: 0)
    assert capture.record(job, paced=False)["reason"] == "Disk reserve reached"
    assert any(
        j.payload.get("kind") == "recording_failure"
        for j in platform.jobs("alert.deliver")
    )


def test_review_service_retries_and_owner_scope(platform):
    from autoeye.parking import capture, service
    from autoeye.parking.common import stamp, uid

    job, path = arm(platform)
    wid = job.payload["watch_id"]
    incident = uid()
    now = stamp()
    with platform.tx() as tx:
        tx.execute(
            "INSERT INTO incidents(id,watch_id,kind,start_ms,reason,observed_at,created_at,updated_at) VALUES (?,?,'movement',1000,'review',?,?,?)",
            (incident, wid, now, now, now),
        )
    result = service.dismiss_incident("me", wid, incident, 1, "command-1")
    assert result["state"] == "dismissed" and result["version"] == 2
    assert service.dismiss_incident("me", wid, incident, 1, "command-1") == result
    with pytest.raises(Exception) as error:
        service.dismiss_incident("other", wid, incident, 1, "command-1")
    assert error.value.status_code == 404
    with pytest.raises(Exception) as error:
        service.dismiss_incident("me", wid, incident, 1, "command-2")
    assert error.value.status_code == 409


def test_finch_utility_unknown_clock_marker_and_invalid(tmp_path, monkeypatch):
    import sys
    from pathlib import Path

    monkeypatch.syspath_prepend(str(Path("packages/clip-to-timeline").resolve()))
    from clip_timeline.cli import make_index

    result = make_index(
        "fixtures/parking/west-session.mp4",
        tmp_path / "unknown",
        every=20,
        markers=[{"offset_ms": 8000, "label": "Review"}],
    )
    assert result["duration_ms"] == 40000 and result["time_basis"] == "unknown"
    assert all(f["observed_at"] is None for f in result["frames"])
    assert result["frames"][1]["markers"] == ["Review"]
    clocked = make_index(
        "fixtures/parking/west-session.mp4",
        tmp_path / "clocked",
        every=40,
        start="2026-12-18T22:00:00Z",
    )
    assert (
        clocked["time_basis"] == "reported"
        and clocked["frames"][0]["observed_at"] == "2026-12-18T22:00:00Z"
    )
    with pytest.raises(ValueError):
        make_index(tmp_path / "missing.mp4", tmp_path / "missing")
    with pytest.raises(ValueError):
        make_index(
            "fixtures/parking/west-session.mp4",
            tmp_path / "invalid",
            start="2026-12-18T22:00:00",
        )

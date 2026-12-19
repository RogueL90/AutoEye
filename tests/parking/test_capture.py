import hashlib
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from test_api import START


def arm(platform):
    response = platform.client.post("watches", json=START)
    response.raise_for_status()
    return platform.jobs("watch.start")[0], "watches/" + response.json()["id"]


@pytest.mark.parametrize("outage", [None, (12000, 6000)])
def test_every_completed_second_including_idle_tail(platform, outage):
    from autoeye.parking import capture

    job, path = arm(platform)
    result = capture.record(job, paced=False, outage=outage)
    assert result["state"] == "ended" and result["through_ms"] == 40000, result
    watch = platform.client.get(path).json()
    assert watch["reference_media_id"] and watch["recorded_ms"] == (
        34000 if outage else 40000
    )
    track = platform.client.get(path + "/timeline").json()
    assert len(platform.jobs("guard.inspect")) == len(track["segments"])
    assert track["segments"][-1]["end_ms"] == 40000
    if outage:
        assert track["gaps"] == [
            {"start_ms": 12000, "end_ms": 18000, "reason": "Simulated camera outage"}
        ]
        assert [f["kind"] for f in track["incidents"]] == ["outage"]
    else:
        assert [s["start_ms"] for s in track["segments"]] == list(range(0, 40000, 4000))
        assert not track["gaps"]
    for part in track["segments"]:
        file = platform.path("me", part["media_id"])
        assert capture.probe(file) == part["end_ms"] - part["start_ms"]
        meta = platform.rows("SELECT * FROM media WHERE id=?", part["media_id"])[0]
        assert hashlib.sha256(file.read_bytes()).hexdigest() == meta["sha256"]
        assert meta["expires_at"] >= watch["expires_at"]
    assert capture.record(job, paced=False)["already_claimed"]
    assert platform.client.get(path).json()["ended_at"] == watch["ended_at"]


def test_stop_during_second_segment_and_refresh(platform):
    from autoeye.parking import capture

    job, path = arm(platform)
    with ThreadPoolExecutor(max_workers=1) as worker:
        task = worker.submit(capture.record, job)
        start = time.monotonic()
        while time.monotonic() - start < 6 and not task.done():
            time.sleep(0.1)
        assert platform.client.get(path).json()["state"] == "active"
        assert capture.acquire(job) is None
        assert platform.client.get(path + "/timeline").json()["through_ms"] == 4000
        assert platform.client.post(path + "/stop", json={}).status_code == 202
        assert task.result(timeout=10)["state"] == "ended"
    result = platform.client.get(path + "/timeline").json()
    assert 5200 <= result["through_ms"] <= 6800
    assert len(result["segments"]) == 2 and not result["gaps"]

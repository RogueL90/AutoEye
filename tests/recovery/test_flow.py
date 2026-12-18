import asyncio
import json
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from autoeye.recovery import HANDLERS
from autoeye.recovery.common import digest, now, uid
from autoeye.recovery.service import create_case


@pytest.fixture
def api(core, monkeypatch, body):
    from tests.recovery.conftest import owner

    from autoeye.core import auth, errors
    from autoeye.recovery import routes

    router = routes.router
    app = FastAPI()
    errors.install(app)
    app.dependency_overrides[auth.owner] = owner
    app.include_router(router)
    monkeypatch.setenv("AE_DROP_ORIGIN", "http://localhost:4173")
    case = create_case("me", body, uid())
    with TestClient(app, headers={"x-test-owner": "me", "Idempotency-Key": uid()}) as c:
        yield c, case["id"]


def run(core, kind):
    job = core.jobs(kind)[-1]
    return asyncio.run(HANDLERS[job.role, kind](job, None))


def upload(c, url, name, headers=None, metadata=None):
    data = Path("fixtures/recovery", name).read_bytes()
    return c.post(
        url,
        files={"file": ("ignored.bin", data)},
        data={"meta": json.dumps(metadata or {"consent": True})},
        headers=headers or {},
    )


def test_invite(api, core):
    c, cid = api
    url = f"/cases/{cid}/invites"
    invite = c.post(url, json={}).json()
    assert invite == c.post(url, json={}).json()
    assert invite["qr"].startswith("data:image/png;base64,")
    token = invite["url"].split("#token=")[1]
    h = {"Authorization": "Bearer " + token}
    with TestClient(c.app, headers={"Idempotency-Key": uid()}) as guest:
        assert guest.get(f"/cases/{cid}").status_code == 401
        assert guest.get("/drop").status_code == 200
        receipt = upload(guest, "/drop/uploads", "exit-01.jpg", h)
        assert receipt.status_code == 202, receipt.text
        assert list(receipt.json()) == ["receipt_id"]
        assert receipt.json() == upload(guest, "/drop/uploads", "exit-01.jpg", h).json()
        assert upload(guest, "/drop/uploads", "exit-02.jpg", h).status_code == 409
        h["Idempotency-Key"] = uid()
        assert upload(guest, "/drop/uploads", "exit-01.jpg", h).status_code == 202
        assert len(core.jobs("vision.scan")) == 1
        assert c.delete("/invites/" + invite["id"]).status_code == 204
        assert upload(guest, "/drop/uploads", "exit-01.jpg", h).status_code == 410
    assert not run(core, "vision.scan")["strong"]
    lead = c.get(f"/cases/{cid}/sightings").json()["items"][0]
    assert lead["point"] is None and lead["observed_at"] is None
    assert lead["conflicts"] == ["rack"] and lead["score"] == 71
    assert not core.jobs("alert.deliver")
    assert c.patch("/sightings/" + lead["id"], json={"state": "accepted", "version": 1}).is_success
    assert len(core.jobs("area.compute")) == 1


def add_lead(core, c, cid):
    r = upload(
        c,
        f"/cases/{cid}/uploads",
        "exit-02.jpg",
        metadata={"consent": True, "point": {"lat": 37.792, "lon": -122.396}, "observed_at": now(-100)},
    )
    assert r.status_code == 202, r.text
    result = run(core, "vision.scan")
    assert result["strong"] and len(core.jobs("alert.deliver")) == 1
    assert run(core, "vision.scan")["skipped"]
    assert core.jobs("alert.deliver")[0].via == "band"
    return result["sighting_id"]


def test_export_loop(api, core):
    c, cid = api
    sid = add_lead(core, c, cid)
    url = "/sightings/" + sid
    assert c.get(url, headers={"x-test-owner": "other"}).status_code == 404
    req = {"sighting_ids": [sid], "summary": "A possible sighting, submitted for review."}
    assert c.post(f"/cases/{cid}/exports", json=req).status_code == 409
    decision = {"state": "accepted", "version": 1}
    item = c.patch(url, json=decision).json()
    assert item["state"] == "accepted" and item["version"] == 2
    assert c.patch(url, json=decision).json() == item
    assert c.patch(url, json=decision, headers={"Idempotency-Key": uid()}).status_code == 409
    assert len(core.jobs("area.compute")) == 2
    assert c.post(f"/cases/{cid}/exports", json=req).status_code == 202
    eid = run(core, "export.prepare")["export_id"]
    assert core.jobs("privacy.redact")[0].via == "band"
    assert run(core, "privacy.redact")["state"] == "review"
    status = "/exports/" + eid
    assert c.get(status, headers={"x-test-owner": "other"}).status_code == 404
    info = c.get(status).json()
    assert not info["archive_id"]
    assert c.post(status + "/approve", json={"reviewed": True, "version": 1}).status_code == 409
    assert (
        c.post(status + "/approve", json={"reviewed": True, "version": info["version"]}).status_code
        == 202
    )
    aid = run(core, "export.build")["archive_id"]
    assert c.get(status).json()["archive_id"] == aid
    with zipfile.ZipFile(core.path("me", aid)) as z:
        assert sorted(z.namelist()) == [
            "manifest.json",
            "media/lead-001.jpg",
            "summary.pdf",
            "timeline.csv",
        ]
        assert z.read("summary.pdf").startswith(b"%PDF")
        record = json.loads(z.read("manifest.json"))["items"][0]
        assert record["sha256"] == digest(z.read(record["file"])) != record["source_sha256"]
        assert not z.testzip()
    assert c.patch(
        url, json={"state": "dismissed", "version": 2}, headers={"Idempotency-Key": uid()}
    ).is_success
    assert len(core.jobs("area.compute")) == 3
    assert c.get(status).json()["state"] == "blocked"
    assert c.delete(f"/cases/{cid}").status_code == 202
    assert run(core, "case.purge")["deleted"]
    assert c.get(f"/cases/{cid}").status_code == 404


def test_previews(api, core):
    c, cid = api
    sid = add_lead(core, c, cid)
    item = c.get("/sightings/" + sid).json()
    with core.tx() as tx:
        tx.execute(
            "INSERT INTO alerts(id,owner_id,kind,context_type,context_id,ref_id,created_at,updated_at) VALUES ('alert','me','possible_sighting','case',?,?,?,?)",
            (cid, sid, now(), now()),
        )
    job = SimpleNamespace(
        id=uid(),
        role="privacy",
        owner_id="me",
        trace_id=uid(),
        payload={"alert_id": "alert", "media_id": item["frame_id"]},
    )
    result = asyncio.run(HANDLERS["privacy", "privacy.preview"](job, None))
    assert asyncio.run(HANDLERS["privacy", "privacy.preview"](job, None)) == result
    with core.read() as tx:
        assert tx.execute("SELECT count(*) FROM media WHERE kind='preview'").fetchone()[0] == 1
    with Image.open(core.path("me", result["preview_id"])) as photo:
        assert max(photo.getpixel((285, 355))) < 10 and not photo.getexif()
    job.payload["media_id"] = item["crop_id"]
    from autoeye.core.errors import ApiError

    with pytest.raises(ApiError):
        asyncio.run(HANDLERS["privacy", "privacy.preview"](job, None))
    with core.tx() as tx:
        tx.execute("UPDATE sightings SET frame_id=crop_id WHERE id=?", (sid,))
    job.payload["alert_id"] = "alert"
    assert asyncio.run(HANDLERS["privacy", "privacy.preview"](job, None))["preview_id"] is None
    assert c.patch("/sightings/" + sid, json={"version": 1, "state": "accepted"}).is_success
    assert c.post(f"/cases/{cid}/exports", json={"sighting_ids": [sid]}).is_success
    run(core, "export.prepare")
    assert run(core, "privacy.redact")["state"] == "blocked"


def test_invalid_upload_and_pause(api, core, monkeypatch):
    c, cid = api
    url = f"/cases/{cid}"
    assert (
        c.post(
            url + "/uploads",
            files={"file": ("test.jpg", b"not a jpeg")},
            data={"meta": '{"consent":true}'},
        ).status_code
        == 415
    )
    monkeypatch.setenv("AE_MAX_UPLOAD_MB", "0")
    assert upload(c, url + "/uploads", "rear.jpg").status_code == 413
    assert c.patch(url, json={"state": "paused", "version": 1}).json()["revision"] == 2
    assert upload(c, url + "/uploads", "rear.jpg").status_code == 409
    assert (
        c.patch(
            url, headers={"Idempotency-Key": uid()}, json={"state": "searching", "version": 2}
        ).json()["revision"]
        == 3
    )
    assert (
        c.patch(
            url, headers={"Idempotency-Key": uid()}, json={"state": "closed", "version": 3}
        ).status_code
        == 200
    )
    assert c.patch(url, json={"state": "searching", "version": 4}).status_code == 409


def test_missing_reviewed_artifact_blocks_download(api, core):
    c, cid = api
    sid = add_lead(core, c, cid)
    assert c.patch("/sightings/" + sid, json={"version": 1, "state": "accepted"}).is_success
    assert c.post(f"/cases/{cid}/exports", json={"sighting_ids": [sid]}).is_success
    eid = run(core, "export.prepare")["export_id"]
    assert run(core, "privacy.redact")["state"] == "review"
    path = "/exports/" + eid
    selection = c.get(path).json()
    assert c.post(path + "/approve", json={"version": selection["version"], "reviewed": True}).is_success
    core.path("me", selection["preview_ids"][0]).unlink()
    assert run(core, "export.build")["state"] == "blocked"
    assert c.get(path).json()["archive_id"] is None


def test_parallel_retry_and_expiry(api, core):
    from concurrent.futures import ThreadPoolExecutor

    c, cid = api
    invite = c.post(f"/cases/{cid}/invites", json={}).json()
    headers = {"Authorization": "Bearer " + invite["url"].split("#token=")[1], "Idempotency-Key": uid()}

    def submit():
        return upload(c, "/drop/uploads", "exit-01.jpg", headers)

    with ThreadPoolExecutor(max_workers=2) as workers:
        first, second = [f.result() for f in [workers.submit(submit), workers.submit(submit)]]
    assert first.status_code == second.status_code == 202
    assert first.json() == second.json()
    assert len(core.jobs("vision.scan")) == 1
    with core.tx() as tx:
        assert tx.execute("SELECT used_count FROM invites").fetchone()[0] == 1
        assert tx.execute("SELECT count(*) FROM media").fetchone()[0] == 2
        tx.execute("UPDATE invites SET expires_at=?", (now(-1),))
    assert submit().status_code == 410


def test_clip_uses_presentation_times_and_withholds_uncalibrated_frames(tmp_path, core):
    import subprocess

    from autoeye.recovery.media_tools import frames, validate
    from autoeye.recovery.previews import redacted
    from autoeye.recovery.scanner import describe

    clip = tmp_path / "sample.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-loop",
            "1",
            "-i",
            "fixtures/recovery/rear.jpg",
            "-t",
            "2",
            "-r",
            "25",
            "-pix_fmt",
            "yuv420p",
            "-c:v",
            "libx264",
            str(clip),
        ],
        check=True,
    )
    assert validate(clip) == ".mp4"
    assert [ms for ms, _ in frames(clip)] == [0, 520, 1040, 1560]
    assert redacted(clip) is None
    assert describe(Image.new("RGB", (640, 360), "grey")) is None

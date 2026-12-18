"""No external calls. Use real owner sessions, migrations, queue, workers and media routes."""

import io
import json
import zipfile
from pathlib import Path
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient

from autoeye.api import create_app
from autoeye.contracts import Role
from autoeye.core import auth, db, seed, worker
from autoeye.platform import chat
from autoeye.recovery.common import now, uid


async def run(role):
    runner = worker.Worker(role)
    await runner.tick()
    assert runner.active
    await runner.active


@pytest.mark.parametrize("local", [False, True])
async def test_signed_in_export(core, monkeypatch, local):
    monkeypatch.setenv("AE_LOCAL_WORKSPACE", "false")
    origin = "http://localhost:4173"
    monkeypatch.setenv("AE_ORIGIN", origin)
    monkeypatch.setenv("AE_LOGIN_CODE", "recovery-test-login")
    monkeypatch.setenv("AE_DROP_ORIGIN", "https://drop.example.test")
    monkeypatch.setenv("AE_BAND_ENABLED", "false")
    monkeypatch.setenv("AE_ADDRESS_PRIVACY", "local-privacy")
    monkeypatch.setenv("AE_ADDRESS_NOTIFICATION", "local-notification")
    monkeypatch.delenv("ORS_API_KEY", raising=False)
    seed.load()
    seed.load()
    app = create_app()
    # Drive the same workers deterministically, without the automatic loop.
    monkeypatch.setenv("AE_LOCAL_WORKSPACE", str(local))
    with TestClient(app, base_url="http://localhost/ae/v1/", headers={"Origin": origin}) as c:

        def post(path, **kw):
            result = c.post(path, headers={"Idempotency-Key": uid()}, **kw)
            assert result.is_success, result.text
            return result.json()

        def photo(file):
            return {"file": (file, Path("fixtures/recovery", file).read_bytes(), "image/jpeg")}

        def review(sid, state, version):
            assert c.patch(
                "sightings/" + sid,
                headers={"Idempotency-Key": uid()},
                json={"state": state, "version": version},
            ).is_success

        session = post("session", json={"code": "recovery-test-login"})
        c.headers["X-CSRF-Token"] = session["csrf"]
        ref = post("media", files=photo("rear.jpg"))
        car = post("vehicles", json={"photo_ids": [ref["id"]], "features": ["rack", "sticker"]})
        case = post(
            "cases",
            json={
                "vehicle_id": car["id"],
                "owner_ack": True,
                "origin": {"lat": 37.79, "lon": -122.4},
                "last_seen_at": now(-120),
            },
        )
        path = "cases/" + case["id"]
        await run(Role.GEO)
        assert bool(core.jobs("search.plan")) is not local
        assert c.get(path).json()["area"]["geometry"]["type"] == "Polygon"
        invite = post(path + "/invites", json={})
        token = invite["url"].split("#token=")[1]
        with db.read() as tx:
            assert all(token not in (r[0] or "") for r in tx.execute("SELECT response FROM idem"))
        with TestClient(app, base_url="https://drop.example.test/ae/v1/") as guest:
            assert guest.get("session").status_code == 404
            assert guest.get("drop").status_code == 200
            headers = {"Authorization": "Bearer " + token, "Idempotency-Key": uid()}

            def upload():
                return guest.post(
                    "drop/uploads",
                    files=photo("exit-02.jpg"),
                    data={"meta": json.dumps({"consent": True})},
                    headers=headers,
                )

            receipt = upload()
            assert receipt.status_code == 202 and receipt.json() == upload().json()
            assert (
                c.delete("invites/" + invite["id"], headers={"Idempotency-Key": uid()}).status_code
                == 204
            )
            assert upload().status_code == 410
        await run(Role.VISION)
        lead = c.get(path + "/sightings").json()["items"][0]
        assert lead["score"] == 100 and lead["known_weight"] == 70

        async def handoff(sender, receiver):
            if not local:
                transport = AsyncMock()
                await worker.dispatch_tick(sender, transport)
                address, notice = transport.send.await_args.args
                assert address == "local-" + receiver.value and worker.accept_notice(notice)
            await run(receiver)

        await handoff(Role.VISION, Role.NOTIFICATION)
        lead = c.get("sightings/" + lead["id"]).json()
        assert "Possible sighting" in lead["alert"] and "roof rack" in lead["alert"]
        assert not lead["preview_id"]
        await handoff(Role.NOTIFICATION, Role.PRIVACY)
        await handoff(Role.PRIVACY, Role.NOTIFICATION)
        lead = c.get("sightings/" + lead["id"]).json()
        assert lead["preview_id"] and lead["preview_id"] != lead["frame_id"]
        assert c.get("media/" + lead["preview_id"] + "/content").headers["content-type"] == "image/jpeg"
        if local:
            review(lead["id"], "accepted", 1)
        else:
            binding = {"owner_id": auth.DEMO_OWNER, "id": None}
            summary = chat.private(binding, "what happened")
            assert "Possible sighting" in summary and lead["id"] not in summary
            assert "relevant" in chat.private(binding, "relevant")
            assert "already reviewed" in chat.private(binding, "dismiss")
            assert "paused" in chat.private(binding, "pause")
            assert "searching" in chat.private(binding, "resume")
        job = post(path + "/exports", json={"sighting_ids": [lead["id"]]})
        await run(Role.EVIDENCE)
        eid = c.get("jobs/" + job["id"]).json()["result"]["export_id"]
        if not local:
            agent = AsyncMock()
            await worker.dispatch_tick(Role.EVIDENCE, agent)
            address, notice = agent.send.await_args.args
            with db.read() as tx:
                assert (
                    tx.execute("SELECT via FROM dispatch WHERE job_id=?", (notice.job_id,)).fetchone()[0]
                    == "fetch_fallback"
                )
            assert address == "local-privacy" and worker.accept_notice(notice)
        await run(Role.PRIVACY)
        record = c.get("exports/" + eid).json()
        assert record["state"] == "review"
        post("exports/" + eid + "/approve", json={"version": record["version"], "reviewed": True})
        await run(Role.EVIDENCE)
        archive = c.get("exports/" + eid).json()["archive_id"]
        history = c.get(path + "/exports").json()["items"]
        assert len(history) == 1 and history[0]["id"] == eid and history[0]["state"] == "ready"
        assert "archive_id" not in history[0]
        url = "media/" + archive + "/content?download=1"
        download = c.get(url)
        assert download.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(download.content)) as packet:
            assert packet.testzip() is None and len(packet.namelist()) == 4
        with TestClient(app, base_url="http://localhost/ae/v1/") as outsider:
            outsider.cookies.set(auth.COOKIE, auth.create_session("owner-test-a")["token"])
            assert outsider.get(url).status_code == 404
            assert outsider.get(path + "/exports").status_code == 404
        review(lead["id"], "dismissed", 2)
        assert c.get(url).status_code == 404

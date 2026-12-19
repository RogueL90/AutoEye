"""Real A authentication/storage plus B recording and C ingest. No external sends."""

import json
from types import SimpleNamespace
from uuid import uuid4

from fastapi.testclient import TestClient


def job_rows(tx, kind):
    return [
        SimpleNamespace(**dict(r), payload=json.loads(r["payload_json"]))
        for r in tx.execute(
            "SELECT * FROM jobs WHERE kind=? ORDER BY created_at,rowid", (kind,)
        )
    ]


def test_real_owner_api_recording_promotion_and_forward_dedupe(tmp_path, monkeypatch):
    monkeypatch.setenv("AE_ROOT", str(tmp_path))
    monkeypatch.setenv("AE_MODE", "replay")
    monkeypatch.setenv("AE_HISTORY_SOURCE", "fixture")
    monkeypatch.setenv("AE_MIN_FREE_MB", "1")
    monkeypatch.setenv("AE_ORIGIN", "http://localhost:4173")
    monkeypatch.setenv("AE_SESSION_SECRET", "parking-integration-test-only")
    from autoeye.api import create_app
    from autoeye.core import auth, db, seed
    from autoeye.parking import capture, inspection, render, search
    from autoeye.parking.common import dumps, offset, stamp, uid
    from autoeye.recovery.service import create_case

    db.migrate()
    seed.load()
    app = create_app()
    session = auth.create_session("owner-test-a")
    foreign = auth.create_session("owner-test-b")
    origin = "http://localhost:4173"
    with TestClient(
        app,
        base_url="http://localhost/ae/v1/",
        headers={"Origin": origin, "X-CSRF-Token": session["csrf"]},
    ) as client:
        assert client.get("parking/compare?lat=37.789&lon=-122.398").status_code == 401
        client.cookies.set("ae_session", session["token"])
        response = client.get("parking/compare?lat=37.789&lon=-122.398")
        assert response.status_code == 200, response.text
        assert [i["history"]["combined"] for i in response.json()["items"]] == [3, 11]
        body = {
            "lot_id": "lot-west",
            "space_id": "W3",
            "camera_id": "park-01",
            "roi": [0.24, 0.31, 0.34, 0.39],
            "recording_ack": True,
        }
        command = str(uuid4())
        response = client.post(
            "watches", json=body, headers={"Idempotency-Key": command}
        )
        assert response.status_code == 201, response.text
        wid = response.json()["id"]
        assert (
            client.post(
                "watches", json=body, headers={"Idempotency-Key": command}
            ).json()["id"]
            == wid
        )
        assert (
            client.post(
                "watches",
                json={**body, "recording_ack": False},
                headers={"Idempotency-Key": command},
            ).status_code
            == 409
        )
        with db.read() as tx:
            job = job_rows(tx, "watch.start")[0]
        assert capture.record(job, paced=False)["through_ms"] == 40000
        with db.read() as tx:
            parts = job_rows(tx, "guard.inspect")
        for part in parts:
            inspection.inspect(part)
        flags = client.get(f"watches/{wid}/incidents").json()["items"]
        departure = next(i for i in flags if i["kind"] == "departure")
        decision = {"watch_id": wid, "incident_id": departure["id"], "owner_ack": True}
        case = create_case("owner-test-a", decision, "confirm-guard-case")
        assert (
            create_case("owner-test-a", decision, "confirm-again")["id"] == case["id"]
        )
        with db.read() as tx:
            render_job = next(
                j
                for j in job_rows(tx, "replay.render")
                if j.payload.get("case_id") == case["id"]
            )
        result = render.build(render_job)
        assert render.build(render_job) == result
        with db.read() as tx:
            assert (
                tx.execute(
                    "SELECT count(*) FROM sources WHERE case_id=? AND kind='guard'",
                    (case["id"],),
                ).fetchone()[0]
                == 1
            )
            assert (
                len(
                    [
                        j
                        for j in job_rows(tx, "vision.scan")
                        if j.payload["case_id"] == case["id"]
                    ]
                )
                == 1
            )
        area_id = uid()
        geometry = {
            "type": "Polygon",
            "coordinates": [
                [
                    [-122.41, 37.78],
                    [-122.38, 37.78],
                    [-122.38, 37.80],
                    [-122.41, 37.80],
                    [-122.41, 37.78],
                ]
            ],
        }
        with db.tx() as tx:
            tx.execute(
                "INSERT INTO areas(id,owner_id,case_id,revision,origin_json,observed_at,requested_s,effective_s,geometry_json,method,limited,created_at) VALUES (?,?,?,?,?,?,900,900,?,'radius',0,?)",
                (
                    area_id,
                    "owner-test-a",
                    case["id"],
                    case["revision"],
                    dumps(case["origin"]),
                    case["last_seen_at"],
                    dumps(geometry),
                    stamp(),
                ),
            )
        search_job = SimpleNamespace(
            id=render_job.id,
            owner_id="owner-test-a",
            role="camera",
            trace_id=render_job.trace_id,
            payload={
                "case_id": case["id"],
                "revision": case["revision"],
                "area_id": area_id,
            },
        )
        first = search.plan(search_job)
        assert len(first["source_ids"]) == 2
        search.plan(search_job)
        with db.read() as tx:
            assert (
                tx.execute(
                    "SELECT count(*) FROM sources WHERE case_id=? AND kind='camera'",
                    (case["id"],),
                ).fetchone()[0]
                == 2
            )
            assert (
                len(
                    [
                        j
                        for j in job_rows(tx, "vision.scan")
                        if j.payload["case_id"] == case["id"]
                    ]
                )
                == 3
            )
        mid = result["runs"][0]["media_id"]
        assert (
            client.get(
                f"media/{mid}/content", headers={"Range": "bytes=0-15"}
            ).status_code
            == 206
        )
        client.cookies.clear()
        client.cookies.set("ae_session", foreign["token"])
        client.headers["X-CSRF-Token"] = foreign["csrf"]
        assert client.get(f"watches/{wid}").status_code == 404
        assert (
            client.get(
                f"media/{mid}/content", headers={"Range": "bytes=0-15"}
            ).status_code
            == 404
        )
        assert (
            client.patch(
                f"incidents/{departure['id']}",
                json={"state": "dismissed", "version": departure["version"]},
                headers={"Idempotency-Key": str(uuid4())},
            ).status_code
            == 404
        )

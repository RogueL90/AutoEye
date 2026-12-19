"""Tests for owner-reviewed police escalation packets across all clip sources."""

import io
import json
import zipfile

import cv2
import numpy as np

from autoeye.core import db, media
from autoeye.platform import carsim, carwatch, chat, escalation
from .conftest import demo_incident, session_for
from .test_carwatch import ROI, jpeg, scene


def _fake_frames(monkeypatch, frames):
    seq = iter(frames)

    async def fake(camera_id):
        img = next(seq)
        return None if img is None else (jpeg(img), img)

    monkeypatch.setattr(carwatch, "fetch_frame", fake)


def test_jurisdiction_detection():
    assert escalation.jurisdiction_for(-33.886, 151.223)["code"] == "nsw_police"
    assert escalation.jurisdiction_for(37.789, -122.398)["code"] == "sfpd"
    assert escalation.jurisdiction_for(51.507, -0.127)["code"] == "general"
    assert escalation.jurisdiction_for(None, None)["code"] == "general"


def test_simulated_break_in_full_escalation_lifecycle_and_zip_integrity(signed_in, monkeypatch, tmp_path):
    folder = tmp_path / "sim-breakin"
    folder.mkdir()
    (folder / "a.jpg").write_bytes(jpeg(scene()))
    thief = scene()
    cv2.rectangle(thief, (178, 92), (192, 132), (20, 20, 20), -1)
    (folder / "b.jpg").write_bytes(jpeg(thief))
    fake_mp4 = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isomFAKECLIPDATA"
    (folder / "clip.mp4").write_bytes(fake_mp4)
    (folder / "manifest.json").write_text(json.dumps({
        "title": "Oxford break-in", "camera_id": "nsw-1", "camera_name": "Oxford St & Young St",
        "label": "Red SUV", "lat": -33.886, "lon": 151.223, "roi": ROI, "duration_s": 1, "clip": "clip.mp4",
        "frames": [{"file": "a.jpg", "at_s": 0}, {"file": "b.jpg", "at_s": 0.001}],
    }))
    monkeypatch.setattr(carsim, "ROOT", tmp_path)
    monkeypatch.setattr(carsim, "TICK_S", 3600)
    carsim.scenario.cache_clear()

    # Start simulated break-in and trigger alarm
    w = signed_in.post(
        "/ae/v1/car-watches/simulations/sim-breakin/start", headers={"Idempotency-Key": "esc-sim-1"}
    ).json()["watch"]
    signed_in.post(f"/ae/v1/car-watches/{w['id']}/check", headers={"Idempotency-Key": "esc-sim-chk-1"})
    moved = signed_in.post(f"/ae/v1/car-watches/{w['id']}/check", headers={"Idempotency-Key": "esc-sim-chk-2"}).json()
    assert moved["state"] == "moved" and moved["alarm"] == "break_in"

    # Pair ASI:One so building the packet stages a link alert
    with db.tx() as tx:
        tx.execute(
            "INSERT INTO asi_bindings(id, owner_id, challenge_hash, state, expires_at, allow_alerts, created_at, "
            "updated_at) VALUES ('bind-esc','owner-demo','h-esc','verified','2099-01-01T00:00:00.000Z',1,'t','t')"
        )

    # 1. Create escalation draft from car_watch
    created = signed_in.post(
        "/ae/v1/escalations",
        json={"source_type": "car_watch", "source_id": w["id"]},
        headers={"Idempotency-Key": "esc-create-1"},
    )
    assert created.status_code == 201, created.text
    esc = created.json()
    assert esc["state"] == "draft"
    assert esc["incident_kind"] == "break_in"
    assert esc["simulated"] is True
    assert esc["jurisdiction"]["code"] == "nsw_police"
    assert esc["media"]["clip"] is True
    assert esc["media"]["before"] is True and esc["media"]["before_masked"] is True
    assert esc["media"]["incident"] is True and esc["media"]["incident_masked"] is True
    assert "SIMULATION" in esc["brief_text"]

    # Media slots serve cleanly (including byte ranges on clip)
    assert signed_in.get(f"/ae/v1/escalations/{esc['id']}/media/incident_masked").headers["content-type"] == "image/jpeg"
    clip_r = signed_in.get(f"/ae/v1/escalations/{esc['id']}/media/clip", headers={"Range": "bytes=0-15"})
    assert clip_r.status_code == 206 and clip_r.content == fake_mp4[:16]

    # Packet cannot be downloaded before build
    assert signed_in.get(f"/ae/v1/escalations/{esc['id']}/packet").status_code == 409

    # 2. Update owner details (and test version conflict)
    conflict = signed_in.patch(
        f"/ae/v1/escalations/{esc['id']}",
        json={"version": 99, "owner_statement": "stale"},
        headers={"Idempotency-Key": "esc-upd-bad"},
    )
    assert conflict.status_code == 409

    updated = signed_in.patch(
        f"/ae/v1/escalations/{esc['id']}",
        json={
            "version": esc["version"],
            "vehicle_details": "Red SUV with black roof rack",
            "plate": "NSW-999",
            "owner_statement": "Person broke rear passenger window at 2:15 PM.",
            "privacy_blur_background": True,
        },
        headers={"Idempotency-Key": "esc-upd-1"},
    )
    assert updated.status_code == 200, updated.text
    esc = updated.json()
    assert esc["plate"] == "NSW-999" and "NSW-999" in esc["brief_text"]

    # 3. Build requires reviewed=True AND simulation_ack=True for simulated clips
    no_rev = signed_in.post(
        f"/ae/v1/escalations/{esc['id']}/build",
        json={"version": esc["version"], "reviewed": False, "simulation_ack": True},
        headers={"Idempotency-Key": "esc-build-norev"},
    )
    assert no_rev.status_code == 422

    no_sim = signed_in.post(
        f"/ae/v1/escalations/{esc['id']}/build",
        json={"version": esc["version"], "reviewed": True, "simulation_ack": False},
        headers={"Idempotency-Key": "esc-build-nosim"},
    )
    assert no_sim.status_code == 422 and no_sim.json()["error"]["code"] == "simulation_ack_required"

    built = signed_in.post(
        f"/ae/v1/escalations/{esc['id']}/build",
        json={"version": esc["version"], "reviewed": True, "simulation_ack": True},
        headers={"Idempotency-Key": "esc-build-ok"},
    )
    assert built.status_code == 200, built.text
    esc = built.json()
    assert esc["state"] == "ready"
    assert esc["packet_sha256"] and esc["packet_bytes"] > 500
    assert {m["archive_path"] for m in esc["media_manifest"]} == {
        "media/clip.mp4", "media/before.jpg", "media/incident.jpg"
    }

    # 4. Download ZIP and verify contents & SHA-256 hashes
    pkt = signed_in.get(f"/ae/v1/escalations/{esc['id']}/packet")
    assert pkt.status_code == 200 and pkt.headers["content-type"] == "application/zip"
    with zipfile.ZipFile(io.BytesIO(pkt.content)) as zf:
        assert zf.testzip() is None
        names = set(zf.namelist())
        assert {"police-report.pdf", "incident.json", "timeline.csv", "media/clip.mp4",
                "media/before.jpg", "media/incident.jpg"} <= names
        assert zf.read("police-report.pdf").startswith(b"%PDF")
        assert zf.read("media/clip.mp4") == fake_mp4
        report = json.loads(zf.read("incident.json"))
        assert report["simulated"] is True
        assert report["vehicle"]["plate"] == "NSW-999"
        assert report["privacy"]["background_blurred"] is True
        assert report["jurisdiction"]["code"] == "nsw_police"
        import hashlib
        for item in report["files"]:
            assert hashlib.sha256(zf.read(item["archive_path"])).hexdigest() == item["sha256"]

    # ASI:One alert was staged with a single-use link to open the escalation (and no license plate in chat!)
    with db.read() as rd:
        outbox = rd.execute(
            "SELECT body FROM asi_outbox WHERE binding_id='bind-esc' ORDER BY created_at DESC LIMIT 1"
        ).fetchone()["body"]
    assert "NSW-999" not in outbox
    token = outbox.split("#t=")[1].split()[0]
    opened = signed_in.post("/ae/v1/open/resolve", json={"token": token}, headers={"Idempotency-Key": "open-esc-1"})
    assert opened.status_code == 200
    assert opened.json()["view"] == "escalation" and opened.json()["escalation_id"] == esc["id"]

    # 5. Editing after build invalidates packet until rebuilt
    edited = signed_in.patch(
        f"/ae/v1/escalations/{esc['id']}",
        json={"version": esc["version"], "owner_statement": "Updated statement with stolen laptop."},
        headers={"Idempotency-Key": "esc-edit-invalidate"},
    )
    assert edited.status_code == 200
    esc = edited.json()
    assert esc["state"] == "draft" and esc["packet_sha256"] is None
    assert signed_in.get(f"/ae/v1/escalations/{esc['id']}/packet").status_code == 409

    # Rebuild and log official police report number
    esc = signed_in.post(
        f"/ae/v1/escalations/{esc['id']}/build",
        json={"version": esc["version"], "reviewed": True, "simulation_ack": True},
        headers={"Idempotency-Key": "esc-rebuild-1"},
    ).json()
    submitted = signed_in.post(
        f"/ae/v1/escalations/{esc['id']}/submit",
        json={"version": esc["version"], "police_report_number": "E87654321"},
        headers={"Idempotency-Key": "esc-submit-1"},
    )
    assert submitted.status_code == 200
    esc = submitted.json()
    assert esc["state"] == "submitted" and esc["police_report_number"] == "E87654321"

    # 6. Strict cross-owner isolation
    other = {"ae_session": session_for("owner-test-b")["token"]}
    mine = dict(signed_in.cookies)
    signed_in.cookies.clear()
    assert signed_in.get(f"/ae/v1/escalations/{esc['id']}", cookies=other).status_code == 404
    assert signed_in.get(f"/ae/v1/escalations/{esc['id']}/packet", cookies=other).status_code == 404
    assert signed_in.get(f"/ae/v1/escalations/{esc['id']}/media/clip", cookies=other).status_code == 404
    assert signed_in.get("/ae/v1/escalations", cookies=other).json()["items"] == []
    signed_in.cookies.update(mine)

    # 7. Withdraw revokes packet download
    withdrawn = signed_in.post(
        f"/ae/v1/escalations/{esc['id']}/withdraw", headers={"Idempotency-Key": "esc-withdraw-1"}
    )
    assert withdrawn.status_code == 200 and withdrawn.json()["state"] == "withdrawn"
    assert signed_in.get(f"/ae/v1/escalations/{esc['id']}/packet").status_code == 409
    assert signed_in.get("/ae/v1/escalations").json()["items"] == []
    carsim.scenario.cache_clear()


def test_escalate_live_watch_and_recorded_incident_and_chat_intent(signed_in, monkeypatch, tmp_path):
    # Live watch (SF coordinates -> SFPD jurisdiction, no simulation_ack needed)
    road = scene(car=False)
    _fake_frames(monkeypatch, [scene(), road, road])
    w = signed_in.post(
        "/ae/v1/car-watches",
        json={"camera_id": "sf-cam-1", "camera_name": "Market St", "lat": 37.789, "lon": -122.398,
              "roi": ROI, "label": "Silver Civic"},
        headers={"Idempotency-Key": "live-w-1"},
    ).json()
    signed_in.post(f"/ae/v1/car-watches/{w['id']}/check", headers={"Idempotency-Key": "live-chk-1"})
    signed_in.post(f"/ae/v1/car-watches/{w['id']}/check", headers={"Idempotency-Key": "live-chk-2"})

    # Test ASI:One chat "escalate to police" command creates a draft and links to it
    with db.tx() as tx:
        tx.execute(
            "INSERT INTO asi_bindings(id, owner_id, challenge_hash, state, expires_at, allow_alerts, created_at, "
            "updated_at) VALUES ('bind-chat','owner-demo','h-chat','verified','2099-01-01T00:00:00.000Z',1,'t','t')"
        )
    reply = chat.private({"id": "bind-chat", "owner_id": "owner-demo"}, "escalate this break-in to police")
    assert "Police escalation draft ready" in reply
    assert "San Francisco Police Department" in reply
    assert "never contacts police automatically" in reply

    items = signed_in.get("/ae/v1/escalations").json()["items"]
    assert len(items) == 1
    esc = items[0]
    assert esc["simulated"] is False and esc["jurisdiction"]["code"] == "sfpd"

    # Non-simulated packet builds with simulation_ack=False
    built = signed_in.post(
        f"/ae/v1/escalations/{esc['id']}/build",
        json={"version": esc["version"], "reviewed": True},
        headers={"Idempotency-Key": "live-build-1"},
    )
    assert built.status_code == 200 and built.json()["state"] == "ready"

    # Also test escalating a recorded Parking Guard incident (with stored image + clip media)
    demo_incident()
    img_tmp = tmp_path / "inc.jpg"
    img_tmp.write_bytes(jpeg(scene()))
    clip_tmp = tmp_path / "inc.mp4"
    clip_tmp.write_bytes(b"\x00\x00\x00\x18ftypmp42INCIDENTCLIP")
    img_m = media.put(img_tmp, owner_id="owner-demo", kind="photo", observed_at="2026-12-18T22:34:00.000Z",
                      time_basis="replay", redaction="original")
    clip_m = media.put(clip_tmp, owner_id="owner-demo", kind="clip", observed_at="2026-12-18T22:34:00.000Z",
                       time_basis="replay", redaction="original")
    with db.tx() as tx:
        tx.execute("UPDATE incidents SET image_id=?, clip_id=? WHERE id='event-demo'", (img_m["id"], clip_m["id"]))

    inc_esc = signed_in.post(
        "/ae/v1/escalations",
        json={"source_type": "incident", "source_id": "event-demo"},
        headers={"Idempotency-Key": "inc-esc-1"},
    )
    assert inc_esc.status_code == 201, inc_esc.text
    data = inc_esc.json()
    assert data["source_type"] == "incident"
    assert data["incident_kind"] == "vehicle_theft"
    assert data["media"]["clip"] is True and data["media"]["incident"] is True
    assert data["jurisdiction"]["code"] == "sfpd"


def test_escalate_recovery_sighting(signed_in, tmp_path):
    ref_tmp = tmp_path / "ref.jpg"
    ref_tmp.write_bytes(jpeg(scene()))
    frame_tmp = tmp_path / "frame.jpg"
    frame_tmp.write_bytes(jpeg(scene()))
    clip_tmp = tmp_path / "sighting.mp4"
    clip_tmp.write_bytes(b"\x00\x00\x00\x18ftypmp42SIGHTINGCLIP")
    ref_m = media.put(ref_tmp, owner_id="owner-demo", kind="photo", observed_at=None,
                      time_basis="unknown", redaction="original")
    frame_m = media.put(frame_tmp, owner_id="owner-demo", kind="photo", observed_at="2026-12-18T22:35:00.000Z",
                        time_basis="camera", redaction="original")
    clip_m = media.put(clip_tmp, owner_id="owner-demo", kind="clip", observed_at="2026-12-18T22:35:00.000Z",
                       time_basis="camera", redaction="original")
    t = "2026-12-18T22:35:00.000Z"
    with db.tx() as tx:
        tx.execute(
            "INSERT INTO vehicles(id,owner_id,photo_ids_json,make,model,year,color,body,plate,features_json,"
            "created_at,updated_at) VALUES ('veh-1','owner-demo',?,'Toyota','RAV4',2022,'Silver','SUV','8ABC123',"
            "'[\"black roof rack\"]',?,?)",
            (json.dumps([ref_m["id"]]), t, t),
        )
        tx.execute(
            "INSERT INTO cases(id,owner_id,vehicle_id,origin_json,last_seen_at,state,search_until,created_at,updated_at) "
            "VALUES ('case-1','owner-demo','veh-1','{\"lat\":37.789,\"lon\":-122.398}',?,'searching','2099-01-01T00:00:00.000Z',?,?)",
            (t, t, t),
        )
        tx.execute(
            "INSERT INTO sources(id,owner_id,case_id,camera_id,kind,media_id,point_json,observed_at,time_basis,"
            "received_at,state,dedupe_key,created_at,updated_at) "
            "VALUES ('src-1','owner-demo','case-1','exit-02','camera',?,'{\"lat\":37.792,\"lon\":-122.396}',?,'camera',?,'done','d1',?,?)",
            (clip_m["id"], t, t, t, t),
        )
        tx.execute(
            "INSERT INTO sightings(id,owner_id,case_id,source_id,offset_ms,frame_id,clip_id,bbox_json,score,"
            "known_weight,matched_json,conflicts_json,unknown_json,state,track_key,created_at,updated_at) "
            "VALUES ('sight-1','owner-demo','case-1','src-1',1200,?,?,?,82,70,'[\"black roof rack\"]','[]','[\"plate\"]',"
            "'accepted','trk-1',?,?)",
            (frame_m["id"], clip_m["id"], json.dumps(ROI), t, t),
        )

    res = signed_in.post(
        "/ae/v1/escalations",
        json={"source_type": "sighting", "source_id": "sight-1"},
        headers={"Idempotency-Key": "sight-esc-1"},
    )
    assert res.status_code == 201, res.text
    esc = res.json()
    assert esc["source_type"] == "sighting"
    assert esc["case_id"] == "case-1"
    assert esc["vehicle_label"] == "2022 Silver Toyota RAV4 SUV"
    assert esc["plate"] == "8ABC123"
    assert "Similarity 82%" in esc["ai_summary"]
    assert esc["media"]["before"] is True and esc["media"]["incident"] is True and esc["media"]["clip"] is True
    assert esc["jurisdiction"]["code"] == "sfpd"


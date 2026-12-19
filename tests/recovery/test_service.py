import sys
from types import SimpleNamespace

import pytest

from autoeye.core.errors import ApiError
from autoeye.recovery import ingest, service
from autoeye.recovery.common import dumps, now


def test_manual(core, body):
    data = service.create_case("me", body, "one")
    assert service.create_case("me", body, "one") == data
    assert len(core.jobs("area.compute")) == 1
    with pytest.raises(ApiError) as err:
        service.create_case("me", dict(body, last_seen_at=now()), "one")
    assert err.value.status == 409
    with pytest.raises(ApiError):
        service.create_case("other", body, "one")
    cid = data["id"]
    with core.tx() as tx:
        tx.execute(
            "INSERT INTO areas VALUES ('a','me',?,1,'{}','2026-12-18T12:00:00Z',60,60,'{}','radius',0,'[]','2026-12-18T12:00:00Z')",
            (cid,),
        )
        assert not ingest.attach_area(tx, "me", cid, 2, "a")
        assert ingest.attach_area(tx, "me", cid, 1, "a")
        with pytest.raises(ApiError):
            ingest.case_snapshot(tx, "other", cid)
        assert ingest.case_snapshot(tx, "me", cid)["area"]["id"] == "a"
    first, second = core.photo("exit-01.jpg"), core.photo("exit-01.jpg")
    with core.tx() as tx:
        opts = dict(
            owner_id="me",
            case_id=cid,
            kind="community",
            point=None,
            observed_at=None,
            time_basis="unknown",
        )
        sid, created = ingest.register_source(tx, media_id=first, **opts)
        assert created
        assert ingest.register_source(tx, media_id=second, **opts) == (sid, False)
        assert ingest.case_snapshot(tx, "me", cid)["source_count"] == 1


def test_drafts(core, body):
    fields = {"photo_ids": [core.photo()], "note": "Owner report", "origin": body["origin"]}
    with core.tx() as tx:
        tx.execute(
            "INSERT INTO asi_drafts(id,owner_id,fields_json,version,expires_at,intent,created_at,updated_at) VALUES('d','me',?,1,?,'recovery','2026-12-18','2026-12-18')",
            (dumps(fields), now(300)),
        )
    assert service.validate_draft("me", "d")["missing"] == ["last_seen_at"]
    fields["last_seen_at"] = body["last_seen_at"]
    with core.tx() as tx:
        tx.execute("UPDATE asi_drafts SET fields_json=?,version=2", (dumps(fields),))
    with pytest.raises(ApiError):
        service.create_case("me", {"draft_version": 1, "owner_ack": True}, "a", "d")
    case = service.create_case("me", {"draft_version": 2, "owner_ack": True}, "b", "d")
    assert len(service.case_summary("me", case["id"])["facts"]) == 2


def test_guard(core, monkeypatch):
    photo = core.photo()

    def context(tx, owner, wid, iid):
        assert (owner, wid, iid) == ("me", "w", "i")
        return dict(
            vehicle_id=None,
            reference_media_id=photo,
            point={"lat": 37.78, "lon": -122.4},
            observed_at=now(-100),
            start_ms=5000,
            end_ms=6500,
            through_ms=9000,
            camera_id="cam",
            clip_id=None,
        )

    monkeypatch.setitem(sys.modules, "autoeye.parking.read", SimpleNamespace(guard_context=context))
    data = {"watch_id": "w", "incident_id": "i", "owner_ack": True}
    case = service.create_case("me", data, "a")
    assert service.create_case("me", data, "b") == case
    assert len(core.jobs("area.compute")) == len(core.jobs("replay.render")) == 1
    assert core.jobs("replay.render")[0].payload["to_ms"] == 9000

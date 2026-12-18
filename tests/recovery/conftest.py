"""Exercise the team's migrations, media, dispatch and worker interfaces in a temporary root."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import Request

from autoeye.core import auth, db, jobs, media
from autoeye.core.errors import ApiError
from autoeye.recovery.common import now


def owner(request: Request):
    name = request.headers.get("x-test-owner")
    if name not in ("me", "other"):
        raise ApiError(401, "unauthenticated", "Test session missing")
    return auth.Owner(name, "test")


class Core:
    tx = staticmethod(db.tx)
    read = staticmethod(db.read)
    path = staticmethod(media.path)
    enqueue = staticmethod(jobs.enqueue)

    def photo(self, name="rear.jpg", owner_id="me"):
        return media.put(
            Path("fixtures/recovery", name),
            owner_id=owner_id,
            kind="photo",
            observed_at=None,
            time_basis="unknown",
            redaction="original",
            copy=True,
        )["id"]

    def jobs(self, kind):
        with db.read() as tx:
            return [
                SimpleNamespace(**dict(r), payload=json.loads(r["payload_json"]))
                for r in tx.execute(
                    "SELECT j.*,d.via FROM jobs j LEFT JOIN dispatch d ON d.job_id=j.id WHERE j.kind=? ORDER BY j.rowid",
                    (kind,),
                )
            ]


@pytest.fixture
def core(tmp_path, monkeypatch):
    monkeypatch.setenv("AE_ROOT", str(tmp_path))
    monkeypatch.setenv("AE_MODE", "replay")
    monkeypatch.setenv("AE_SESSION_SECRET", "temporary-test-only-secret-32-characters")
    db.migrate()
    with db.tx() as tx:
        tx.executemany("INSERT INTO owners VALUES (?,?,?)", [(k, k, now()) for k in ("me", "other")])
    return Core()


@pytest.fixture
def body(core):
    from autoeye.recovery.service import add_vehicle

    mid = core.photo()
    with core.tx() as tx:
        v = add_vehicle(
            tx,
            "me",
            {"photo_ids": [mid], "features": ["rack", "sticker"], "body": "SUV", "color": "silver"},
        )
    return {
        "vehicle_id": v["id"],
        "origin": {"lat": 37.789, "lon": -122.398},
        "last_seen_at": now(-500),
        "owner_ack": True,
    }

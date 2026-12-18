"""The shared import must work even when the app/worker has not been initialized."""

import sqlite3
from pathlib import Path

import pytest
from fastapi import HTTPException

from autoeye.parking import read, sources
from autoeye.parking.common import stamp


def test_recovery_cannot_mix_owners_or_watches(monkeypatch):
    monkeypatch.setenv("AE_MODE", "replay")
    monkeypatch.delenv("AE_SOURCE_MANIFEST", raising=False)
    with sqlite3.connect(":memory:") as tx:
        tx.row_factory = sqlite3.Row
        tx.executescript(Path("autoeye/migrations/010_parking.sql").read_text())
        sources.seed(tx)
        now = stamp()
        for suffix, owner in [("a", "x"), ("b", "x"), ("c", "y")]:
            tx.execute(
                """INSERT INTO watches (id,owner_id,lot_id,space_id,camera_id,point_json,roi_json,
                state,started_at,created_at,updated_at,reference_media_id)
                VALUES (?,?,'lot-west','W3','park-01','{"lat":37.789,"lon":-122.398}',
                '[0.24,0.31,0.34,0.39]','ended',?,?,?,?)""",
                (suffix, owner, now, now, now, "ref-" + suffix),
            )
            tx.execute(
                """INSERT INTO incidents (id,watch_id,kind,start_ms,end_ms,reason,observed_at,created_at,updated_at)
                VALUES (?,?,'departure',1000,2000,'Changed',?,?,?)""",
                ("flag-" + suffix, suffix, now, now, now),
            )
        good = read.guard_context(tx, "x", "a", "flag-a")
        assert good["reference_media_id"] == "ref-a" and good["observed_at"] == now
        for watch, incident in [
            ("a", "flag-b"),
            ("a", "flag-c"),
            ("c", "flag-c"),
            ("a", "absent"),
        ]:
            with pytest.raises(HTTPException) as exc:
                read.guard_context(tx, "x", watch, incident)
            assert exc.value.status_code == 404

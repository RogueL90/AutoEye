from datetime import datetime, timedelta, timezone

from autoeye.contracts import Role, WorkNotice
from autoeye.core import db, jobs, worker
from autoeye.core.util import iso
from autoeye.platform import geo


def _ago(**delta):
    return iso(datetime.now(timezone.utc) - timedelta(**delta))


async def _run_one(role):
    w = worker.Worker(role)
    await w.tick()
    assert w.active is not None, "no job claimed"
    await w.active


async def test_area_compute_preview_end_to_end(env):
    with db.tx() as tx:
        job = jobs.enqueue(tx, owner_id="owner-demo", role="geo", kind="area.compute",
                           payload={"origin": {"lat": 37.789, "lon": -122.398}, "observed_at": _ago(minutes=15)},
                           dedupe="t1")
    await _run_one(Role.GEO)
    with db.read() as rd:
        done = jobs.get(rd, "owner-demo", job["id"])
        area = rd.execute("SELECT * FROM areas").fetchone()
        names = [r["name"] for r in rd.execute("SELECT name FROM events ORDER BY seq")]
    assert done["state"] == "done"
    res = done["result"]
    assert res["method"] == "radius" and not res["limited"]
    assert res["effective_s"] in (900, 960)  # 15 min, rounded up to the 60 s bucket
    assert res["geometry"]["type"] == "Polygon" and len(res["geometry"]["coordinates"][0]) == 49
    assert area["case_id"] is None
    assert names == ["area.ready", "job.done"]


def test_horizon_caps_at_one_hour():
    now = datetime(2026, 12, 18, 22, 0, tzinfo=timezone.utc)
    requested, effective, limited = geo.horizon("2026-12-18T20:00:00.000Z", now)
    assert (requested, effective, limited) == (7200, 3600, True)
    assert geo.limited_note(requested, effective) == "Showing first 60 minutes of a 2-hour window."
    assert geo.horizon("2026-12-18T21:59:50.000Z", now)[0] == 60  # minimum bucket


def test_ors_polygon_validation():
    assert geo._valid_polygon({"type": "Point", "coordinates": [0, 0]}) is None
    bowtie = {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [1, 0], [0, 1], [0, 0]]]}
    fixed = geo._valid_polygon(bowtie)
    assert fixed is None or fixed["type"] in ("Polygon", "MultiPolygon")
    swapped = {"type": "Polygon", "coordinates": [[[37.7, -122.4], [37.8, -122.4], [37.8, -122.3], [37.7, -122.4]]]}
    assert geo._valid_polygon(swapped) is None  # latitude out of range


async def test_handler_failure_retries_then_fails(env):
    calls = []

    async def boom(job, ctx):
        calls.append(job.attempt)
        raise worker.JobError("provider_down", "nope", retryable=True)

    w = worker.Worker(Role.GEO)
    w.handlers = {("geo", "area.compute"): boom}
    with db.tx() as tx:
        job = jobs.enqueue(tx, owner_id="owner-demo", role="geo", kind="area.compute", payload={}, dedupe="t2")
    for _ in range(3):
        with db.tx() as tx:
            tx.execute("UPDATE jobs SET available_at=? WHERE id=?", (_ago(seconds=1), job["id"]))
        await w.tick()
        await w.active
    with db.read() as rd:
        final = jobs.get(rd, "owner-demo", job["id"])
    assert calls == [1, 2, 3] and final["state"] == "failed" and final["error"]["code"] == "provider_down"


def test_handoff_waits_for_delivery_and_dedupes(env):
    parent = jobs.JobRow(id="p1", owner_id="owner-demo", trace_id="trace-x", role="guard", kind="guard.inspect",
                         payload={}, attempt=1)
    with db.tx() as tx:
        j1 = jobs.handoff(tx, parent=parent, role="notification", kind="alert.deliver", payload={"a": 1},
                          dedupe="alert:event-demo:1")
        j2 = jobs.handoff(tx, parent=parent, role="notification", kind="alert.deliver", payload={"a": 1},
                          dedupe="alert:event-demo:1")
    assert j1["id"] == j2["id"]
    with db.tx() as tx:
        assert jobs.claim(tx, "notification") is None  # not delivered yet
        due = jobs.due_dispatch(tx, "guard")
    assert len(due) == 1 and due[0]["to_role"] == "notification"
    wrong = WorkNotice(v=1, job_id=j1["id"], trace_id="other", from_role="guard", to_role="notification",
                       kind="alert.deliver")
    assert worker.accept_notice(wrong) is False
    good = WorkNotice(v=1, job_id=j1["id"], trace_id="trace-x", from_role="guard", to_role="notification",
                      kind="alert.deliver")
    assert worker.accept_notice(good) is True
    assert worker.accept_notice(good) is True  # repeated signal is harmless
    with db.tx() as tx:
        claimed = jobs.claim(tx, "notification")
    assert claimed is not None and claimed.id == j1["id"]


def test_expired_lease_is_reclaimed(env):
    with db.tx() as tx:
        jobs.enqueue(tx, owner_id="owner-demo", role="geo", kind="area.compute", payload={}, dedupe="t3")
        first = jobs.claim(tx, "geo")
        tx.execute("UPDATE jobs SET lease_until=? WHERE id=?", (_ago(seconds=5), first.id))
    with db.tx() as tx:
        again = jobs.claim(tx, "geo")
        assert again.id == first.id and again.lease_token != first.lease_token
        assert jobs.finish(tx, first, {}) is False  # stale lease cannot finish
        assert jobs.finish(tx, again, {}) is True


def test_migrations_reject_changed_file(env, tmp_path):
    import shutil

    import pytest

    mig = tmp_path / "migs"
    shutil.copytree(db.MIGRATIONS, mig)
    path = tmp_path / "x.db"
    applied = db.migrate(path, mig)
    assert applied == [p.name for p in db.migration_files(mig)]
    assert applied[:2] == ["001_core.sql", "002_asi.sql"]
    assert db.migrate(path, mig) == []
    (mig / "001_core.sql").write_text((mig / "001_core.sql").read_text() + "\n-- edit\n")
    with pytest.raises(db.MigrationError):
        db.migrate(path, mig)


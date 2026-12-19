"""Bounded uAgent jobs. Recording runs independently of Camera's queue."""

import asyncio
import json
import logging
import os
import threading
import time
from types import SimpleNamespace

TASKS = {}
LOCK = threading.Lock()
LAST_MAINTENANCE = {}
log = logging.getLogger(__name__)


def start_recording(job):
    from . import capture

    wid = job.payload["watch_id"]
    with LOCK:
        active = TASKS.get(wid)
        if active and active.is_alive():
            return {"watch_id": wid, "already_running": True}
        token = capture.acquire(job)
        if token is None:
            return {"watch_id": wid, "already_claimed": True}

        def run():
            try:
                capture.record(job, token=token)
            except Exception:
                log.exception("Recording interrupted for watch %s", wid)

        thread = threading.Thread(target=run, name=f"parking-{wid[:8]}", daemon=True)
        TASKS[wid] = thread
        thread.start()
    return {"watch_id": wid, "recording": True}


async def watch_start(job, ctx):
    return await asyncio.to_thread(start_recording, job)


async def watch_stop(job, ctx):
    from autoeye.core import db
    from . import read

    with db.read() as tx:
        row = read.watch_row(tx, job.owner_id, job.payload["watch_id"])
        if row["state"] in ("ended", "failed"):
            return {"watch_id": row["id"], "state": row["state"]}
    return await asyncio.to_thread(start_recording, job)


async def guard_inspect(job, ctx):
    from .inspection import inspect
    from .activity_review import review

    result = await asyncio.to_thread(inspect, job)
    if not result.get("duplicate"):
        result["review_status"] = await review(job)
    return result


async def replay_render(job, ctx):
    from .render import build

    return await asyncio.to_thread(build, job)


async def coverage_refresh(job, ctx):
    from autoeye.core import db
    from . import coverage, work

    with db.tx() as tx:
        result = coverage.refresh(tx, job.payload["lot_id"])
        work.notify(
            tx,
            job,
            "coverage.updated",
            job.payload["lot_id"],
            lot_id=job.payload["lot_id"],
        )
        return result


async def history_refresh(job, ctx):
    from autoeye.core import db
    from . import history, work

    if os.getenv("AE_HISTORY_SOURCE", "fixture") == "fixture":
        if os.getenv("AE_MODE", "replay") != "replay":
            raise ValueError("Fixture history cannot be imported in live mode")
        with db.tx() as tx:
            result = history.seed_fixture(tx)
            work.notify(
                tx, job, "history.updated", "history", dataset_id=result["dataset_id"]
            )
    else:
        import httpx
        from pathlib import Path

        boundary_path = os.getenv("AE_HISTORY_BOUNDARY")
        if not boundary_path:
            raise ValueError(
                "AE_HISTORY_BOUNDARY must name a verified city boundary before live import"
            )
        boundary = json.loads(Path(boundary_path).read_text(encoding="utf-8"))

        def fetch():
            headers = (
                {"X-App-Token": os.environ["SF_APP_TOKEN"]}
                if os.getenv("SF_APP_TOKEN")
                else {}
            )
            with httpx.Client(timeout=30, headers=headers) as client:
                return history.fetch_datasf(client, days=90)

        rows, meta = await asyncio.to_thread(fetch)
        with db.tx() as tx:
            result = history.replace_snapshot(
                tx, rows, **meta, boundary=boundary, fixture=False
            )
            work.notify(
                tx, job, "history.updated", "history", dataset_id=result["dataset_id"]
            )
    return result


async def parking_compare(job, ctx):
    from autoeye.core import db
    from .common import require
    from .service import compare_parking

    with db.read() as tx:
        row = require(
            tx.execute(
                "SELECT query_json FROM parking_queries WHERE id=? AND owner_id=?",
                (job.payload["query_id"], job.owner_id),
            ).fetchone()
        )
        query = json.loads(row[0])
    return compare_parking(job.owner_id, query)


async def search_plan(job, ctx):
    from .search import plan

    return await asyncio.to_thread(plan, job)


async def search_poll(job, ctx):
    from .search import poll

    return await asyncio.to_thread(poll, job)


async def watch_purge(job, ctx):
    from pathlib import Path
    from autoeye.core import db, media
    from . import work
    from .common import problem, require, stamp

    wid, owner = job.payload["watch_id"], job.owner_id
    with db.read() as tx:
        row = tx.execute(
            "SELECT * FROM watches WHERE id=? AND owner_id=?", (wid, owner)
        ).fetchone()
        if row is None:
            return {"watch_id": wid, "deleted": True}
        if row["state"] not in ("ended", "failed"):
            raise problem(409, "watch_active", "Stop recording before deletion")
        ids = [
            r[0]
            for r in tx.execute(
                "SELECT media_id FROM media_refs WHERE parent_type='watch' AND parent_id=?",
                (wid,),
            )
        ]
        root = Path(
            media.media_root() if hasattr(media, "media_root") else media.root
        ).resolve()
        files = {}
        for mid in ids:
            item = require(
                tx.execute(
                    "SELECT relative_path FROM media WHERE id=? AND owner_id=?",
                    (mid, owner),
                ).fetchone()
            )
            file = (root / item["relative_path"]).resolve()
            if not file.is_relative_to(root):
                raise problem(404, "not_found", "Media unavailable")
            files[mid] = file
    with db.tx() as tx:
        if tx.execute(
            "SELECT 1 FROM cases WHERE owner_id=? AND watch_id=?", (owner, wid)
        ).fetchone():
            raise problem(409, "media_pinned", "A case still uses this recording")
        for mid in ids:
            if tx.execute(
                "SELECT 1 FROM media_refs WHERE media_id=? AND (parent_type<>'watch' OR parent_id<>?)",
                (mid, wid),
            ).fetchone():
                raise problem(
                    409, "media_pinned", "Another record still uses this recording"
                )
        tx.execute(
            "UPDATE watches SET purge_requested=1,updated_at=? WHERE id=?",
            (stamp(), wid),
        )
        for mid in ids:
            tx.execute(
                "UPDATE media SET state='purging' WHERE id=? AND owner_id=?",
                (mid, owner),
            )
        # Retain references until every unlink succeeds, so an interrupted purge is retryable.
    for file in files.values():
        file.unlink(missing_ok=True)
    with db.tx() as tx:
        tx.execute(
            "DELETE FROM media_refs WHERE parent_type='watch' AND parent_id=?", (wid,)
        )
        tx.execute("DELETE FROM watches WHERE id=? AND owner_id=?", (wid, owner))
        for mid in ids:
            tx.execute(
                "DELETE FROM media WHERE id=? AND owner_id=? AND NOT EXISTS (SELECT 1 FROM media_refs WHERE media_id=?)",
                (mid, owner, mid),
            )
        work.notify(tx, job, "watch.deleted", wid, watch_id=wid)
    return {"watch_id": wid, "deleted": True}


async def maintain(role):
    """Called by the role interval; restart abandoned watches and rotate forward feeds."""
    if role == "coverage":
        from autoeye.core import db
        from . import coverage, history, work
        from .common import elapsed, stamp

        if time.monotonic() - LAST_MAINTENANCE.get(role, 0) < 15:
            return
        LAST_MAINTENANCE[role] = time.monotonic()
        fixture = (
            os.getenv("AE_HISTORY_SOURCE", "fixture") == "fixture"
            and os.getenv("AE_MODE", "replay") == "replay"
        )
        with db.tx() as tx:
            owner = tx.execute("SELECT id FROM owners WHERE id='owner-demo'").fetchone()
            if not owner:
                return
            for lot in tx.execute("SELECT id,updated_at FROM lots").fetchall():
                if elapsed(lot["updated_at"]) >= 15000:
                    work.enqueue(
                        tx,
                        owner[0],
                        "coverage",
                        "coverage.refresh",
                        {"lot_id": lot["id"]},
                        f"coverage:{lot['id']}:{stamp()[:16]}:{int(stamp()[17:19]) // 15}",
                    )
            imported = history.latest(tx, fixture=fixture)
            if (
                not imported
                or imported["end_exclusive"] != str(history.window(90)[1])
                or (not fixture and elapsed(imported["as_of"]) > 6 * 3600000)
            ):
                work.enqueue(
                    tx,
                    owner[0],
                    "coverage",
                    "history.refresh",
                    {"days": 90},
                    f"history:{stamp()[:13]}",
                )
        return
    if role != "camera":
        return
    from autoeye.core import db
    from . import work
    from .common import stamp, uid

    with db.tx() as tx:
        for row in tx.execute(
            "SELECT id,owner_id FROM watches WHERE purge_requested=0 AND state IN ('starting','active','degraded','stopping') AND (capture_until IS NULL OR capture_until<?)",
            (stamp(),),
        ).fetchall():
            if tx.execute(
                "SELECT 1 FROM jobs WHERE owner_id=? AND role='camera' AND kind='watch.start' AND state IN ('queued','running') AND json_extract(payload_json,'$.watch_id')=?",
                (row["owner_id"], row["id"]),
            ).fetchone():
                continue
            work.enqueue(
                tx,
                row["owner_id"],
                "camera",
                "watch.start",
                {"watch_id": row["id"]},
                f"resume:{row['id']}:{stamp()[:19]}",
            )
        for row in tx.execute(
            "SELECT DISTINCT c.id,c.owner_id,c.revision FROM feed_runs f JOIN cases c ON c.id=f.case_id WHERE c.state='searching' AND c.search_until>? AND f.revision=c.revision AND f.next_poll_at<=?",
            (stamp(), stamp()),
        ).fetchall():
            if tx.execute(
                "SELECT 1 FROM jobs WHERE owner_id=? AND role='camera' AND kind='search.poll' AND state IN ('queued','running') AND json_extract(payload_json,'$.case_id')=? AND json_extract(payload_json,'$.revision')=?",
                (row["owner_id"], row["id"], row["revision"]),
            ).fetchone():
                continue
            work.enqueue(
                tx,
                row["owner_id"],
                "camera",
                "search.poll",
                {"case_id": row["id"], "revision": row["revision"]},
                f"poll:{row['id']}:{row['revision']}:{stamp()[:19]}",
            )


HANDLERS = {
    ("camera", "watch.start"): watch_start,
    ("camera", "watch.stop"): watch_stop,
    ("camera", "watch.purge"): watch_purge,
    ("camera", "replay.render"): replay_render,
    ("camera", "search.plan"): search_plan,
    ("camera", "search.poll"): search_poll,
    ("guard", "guard.inspect"): guard_inspect,
    ("coverage", "coverage.refresh"): coverage_refresh,
    ("coverage", "history.refresh"): history_refresh,
    ("coverage", "parking.compare"): parking_compare,
}

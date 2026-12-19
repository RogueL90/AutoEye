"""Owner-scoped forward capture. Only the server's permission manifest supplies assets."""

import hashlib
import json
import os

from shapely.geometry import Point, shape
from fastapi import HTTPException
from autoeye.core import db
from autoeye.recovery.ingest import case_snapshot, register_source

from . import sources, work
from .common import dumps, offset, problem, require, stamp, uid
from .metrics import distance as distance_m


def current(tx, owner, case_id, revision):
    case = case_snapshot(tx, owner, case_id)
    if (
        case["state"] != "searching"
        or case["revision"] != revision
        or not case.get("search_until")
        or case["search_until"] <= stamp()
    ):
        raise problem(409, "search_changed", "Search paused, expired or superseded")
    return case


def plan(job):
    p = job.payload
    with db.tx() as tx:
        case = current(tx, job.owner_id, p["case_id"], p["revision"])
        area = require(
            tx.execute(
                "SELECT * FROM areas WHERE id=? AND owner_id=? AND case_id=? AND revision=?",
                (p["area_id"], job.owner_id, p["case_id"], p["revision"]),
            ).fetchone()
        )
        geometry = shape(json.loads(area["geometry_json"]))
        if (
            not geometry.is_valid
            or geometry.is_empty
            or geometry.geom_type not in ("Polygon", "MultiPolygon")
        ):
            raise problem(422, "invalid_area", "Search area is not a valid polygon")
        candidates = []
        for row in tx.execute("SELECT * FROM cameras"):
            c = sources.describe(row)
            if c["can_search"] and geometry.covers(
                Point(c["point"]["lon"], c["point"]["lat"])
            ):
                candidates.append(c)
        candidates.sort(key=lambda c: (distance_m(case["origin"], c["point"]), c["id"]))
        tx.execute(
            "UPDATE feed_runs SET status='superseded',updated_at=? WHERE case_id=? AND revision<>?",
            (stamp(), p["case_id"], p["revision"]),
        )
        for c in candidates:
            now = stamp()
            tx.execute(
                "INSERT OR IGNORE INTO feed_runs(id,case_id,camera_id,revision,status,next_poll_at,created_at,updated_at) VALUES (?,?,?,?,'pending',?,?,?)",
                (uid(), p["case_id"], c["id"], p["revision"], now, now, now),
            )
        work.notify(
            tx,
            job,
            "search.updated",
            p["case_id"],
            case_id=p["case_id"],
            eligible=len(candidates),
        )
    # A job is bounded; periodic polling requeues remaining feeds without blocking Camera.
    return poll(job)


def poll(job):
    p, owner = job.payload, job.owner_id
    maximum = max(1, min(8, int(os.getenv("AE_ACTIVE_FEEDS", "3"))))
    with db.read() as tx:
        case = current(tx, owner, p["case_id"], p["revision"])
        feeds = [
            dict(r)
            for r in tx.execute(
                "SELECT * FROM feed_runs WHERE case_id=? AND revision=? AND status IN ('pending','active','unavailable') AND (next_poll_at IS NULL OR next_poll_at<=?) ORDER BY coalesce(last_seen_at,''),created_at,id LIMIT ?",
                (p["case_id"], p["revision"], stamp(), maximum),
            )
        ]
    captured = []
    for feed in feeds:
        config = sources.source(feed["camera_id"])
        try:
            with db.read() as tx:
                camera = tx.execute(
                    "SELECT * FROM cameras WHERE id=?", (feed["camera_id"],)
                ).fetchone()
                if (
                    not camera
                    or not sources.describe(camera)["can_search"]
                    or config["capabilities"].get("search") is not True
                ):
                    raise problem(
                        503, "source_unavailable", "Search camera is no longer eligible"
                    )
            image = sources.frame(config)
            content = sources.jpeg(image)
            digest = hashlib.sha256(content).hexdigest()
            if digest == feed["last_hash"]:
                with db.tx() as tx:
                    current(tx, owner, p["case_id"], p["revision"])
                    tx.execute(
                        "UPDATE feed_runs SET next_poll_at=?,updated_at=? WHERE id=?",
                        (
                            offset(stamp(), config["freshness_s"] * 1000),
                            stamp(),
                            feed["id"],
                        ),
                    )
                continue
            basis = "replay" if config.get("synthetic") else "received"
            observed = (
                offset(case["last_seen_at"], config.get("offset_s", 0) * 1000)
                if basis == "replay"
                else stamp()
            )
            with work.scratch(owner) as directory:
                target = directory / "capture.jpg"
                target.write_bytes(content)
                mid = work.store(owner, target, "snapshot", observed, basis)
            with db.tx() as tx:
                current(tx, owner, p["case_id"], p["revision"])
                # Recheck after capture; a concurrent revision must never receive this item.
                latest = tx.execute(
                    "SELECT last_hash FROM feed_runs WHERE id=?", (feed["id"],)
                ).fetchone()
                if latest and latest[0] == digest:
                    continue
                sid, created = register_source(
                    tx,
                    owner_id=owner,
                    case_id=p["case_id"],
                    kind="camera",
                    media_id=mid,
                    point=config["point"],
                    observed_at=observed,
                    time_basis=basis,
                    camera_id=feed["camera_id"],
                )
                if created:
                    work.dispatch(
                        tx,
                        job,
                        "vision",
                        "vision.scan",
                        {"case_id": p["case_id"], "source_id": sid},
                        f"vision.scan:{p['case_id']}:{sid}",
                    )
                tx.execute(
                    "UPDATE feed_runs SET last_hash=?,last_seen_at=?,available_from=coalesce(available_from,?),status='active',next_poll_at=?,updated_at=?,version=version+1 WHERE id=?",
                    (
                        digest,
                        observed,
                        observed,
                        offset(stamp(), config["freshness_s"] * 1000),
                        stamp(),
                        feed["id"],
                    ),
                )
                captured.append(sid)
        except (HTTPException, OSError, ValueError) as exc:
            with db.tx() as tx:
                current(tx, owner, p["case_id"], p["revision"])
                tx.execute(
                    "UPDATE feed_runs SET status='unavailable',next_poll_at=?,updated_at=? WHERE id=?",
                    (offset(stamp(), 30000), stamp(), feed["id"]),
                )
    return {
        "case_id": p["case_id"],
        "source_ids": captured,
        "eligible_processed": len(feeds),
    }

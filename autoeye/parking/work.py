"""Transactional boundaries with the shared queue, event log and private media store."""

import hashlib
import os
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from autoeye.core import events, jobs, media

from .common import private_root, stamp, ttl, uid


def field(item, name):
    return item[name] if isinstance(item, dict) else getattr(item, name)


def notify(tx, job, name, entity_id, **data):
    return events.emit(
        tx,
        owner_id=job.owner_id,
        name=name,
        entity_id=entity_id,
        data=data,
        trace_id=job.trace_id,
    )


def enqueue(tx, owner, role, kind, payload, dedupe, trace_id=None):
    return jobs.enqueue(
        tx,
        owner_id=owner,
        role=role,
        kind=kind,
        payload=payload,
        dedupe=dedupe,
        trace_id=trace_id or uid(),
    )


def dispatch(tx, job, role, kind, payload, dedupe):
    return jobs.handoff(
        tx,
        parent=job,
        role=role,
        kind=kind,
        payload=payload,
        dedupe=dedupe,
        via="fetch",
    )


def alert(
    tx, job, *, kind, ref_id, watch_id, incident_id=None, observed_at=None, revision=1
):
    """Persist typed effects; only Notification resolves the private delivery route."""
    intent = {
        "kind": kind,
        "ref_id": ref_id,
        "watch_id": watch_id,
        "observed_at": observed_at or stamp(),
        "time_basis": "replay"
        if os.getenv("AE_MODE", "replay") == "replay"
        else "received",
        "revision": revision,
    }
    if incident_id:
        intent["incident_id"] = incident_id
    return dispatch(
        tx,
        job,
        "notification",
        "alert.deliver",
        intent,
        f"alert:{watch_id}:{kind}:{ref_id}:{revision}",
    )


def pin(tx, watch_id, media_id):
    if hasattr(media, "ref"):
        media.ref(tx, media_id, "watch", watch_id)
        tx.execute(
            "UPDATE media SET expires_at=NULL WHERE id=? AND EXISTS (SELECT 1 FROM watches WHERE id=? AND state IN ('starting','active','degraded','stopping'))",
            (media_id, watch_id),
        )
        return
    tx.execute(
        """INSERT OR IGNORE INTO media_refs(media_id,parent_type,parent_id)
                  VALUES (?,'watch',?)""",
        (media_id, watch_id),
    )


def staging(owner):
    key = hashlib.sha256(owner.encode()).hexdigest()[:32]
    directory = private_root() / "parking" / key
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    return directory


@contextmanager
def scratch(owner):
    with TemporaryDirectory(dir=staging(owner)) as directory:
        yield Path(directory)


def store(owner, path, kind, observed_at, basis):
    item = media.put(
        path,
        owner_id=owner,
        kind=kind,
        observed_at=observed_at,
        time_basis=basis,
        redaction="original",
        ttl_hours=ttl(),
    )
    return field(item, "id")


def update_watch(tx, job, watch_id, state, reason=None, **fields):
    previous = tx.execute(
        "SELECT state,reason,version,camera_id FROM watches WHERE id=? AND owner_id=?",
        (watch_id, job.owner_id),
    ).fetchone()
    values = {"state": state, "reason": reason, "updated_at": stamp(), **fields}
    assignments = ", ".join(f"{key}=?" for key in values)
    row = tx.execute(
        f"""UPDATE watches SET {assignments}, version=version+1
        WHERE id=? AND owner_id=? AND purge_requested=0 RETURNING id""",
        (*values.values(), watch_id, job.owner_id),
    ).fetchone()
    if row:
        notify(tx, job, "watch.changed", watch_id, watch_id=watch_id, state=state)
        if previous and state in ("active", "degraded"):
            status = (
                "online"
                if state == "active"
                else ("obstructed" if reason == "View obstructed" else "stale")
            )
            changed = tx.execute(
                "UPDATE cameras SET status=?,observed_at=CASE WHEN ?='online' THEN ? ELSE observed_at END,updated_at=?,version=version+1 WHERE id=? AND status<>?",
                (status, status, stamp(), stamp(), previous["camera_id"], status),
            ).rowcount
            if changed:
                notify(
                    tx,
                    job,
                    "source.updated",
                    previous["camera_id"],
                    camera_id=previous["camera_id"],
                    status=status,
                )
        if previous and (previous["state"], previous["reason"]) != (state, reason):
            kind = None
            if state == "active":
                kind = (
                    "watch_started"
                    if previous["state"] == "starting"
                    else "restoration"
                )
            elif state == "degraded":
                kind = "degradation"
            elif state in ("ended", "failed"):
                kind = (
                    "watch_stopped"
                    if reason in ("Stopped by owner", "End of replay")
                    else "recording_failure"
                )
            if kind:
                alert(
                    tx,
                    job,
                    kind=kind,
                    ref_id=f"state:{watch_id}:{previous['version'] + 1}",
                    watch_id=watch_id,
                )

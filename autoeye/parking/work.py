"""Transactional boundaries with the shared queue, event log and private media store."""

import hashlib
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


def pin(tx, watch_id, media_id):
    tx.execute(
        """INSERT OR IGNORE INTO media_refs(media_id,parent_type,parent_id)
                  VALUES (?,'watch',?)""",
        (media_id, watch_id),
    )


def staging(owner):
    key = hashlib.sha256(owner.encode()).hexdigest()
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
    values = {"state": state, "reason": reason, "updated_at": stamp(), **fields}
    assignments = ", ".join(f"{key}=?" for key in values)
    row = tx.execute(
        f"""UPDATE watches SET {assignments}, version=version+1
        WHERE id=? AND owner_id=? AND purge_requested=0 RETURNING id""",
        (*values.values(), watch_id, job.owner_id),
    ).fetchone()
    if row:
        notify(tx, job, "watch.changed", watch_id, watch_id=watch_id, state=state)

import hashlib
import json
import os
from datetime import UTC, datetime, timedelta
from uuid import uuid4

from fastapi import HTTPException


def uid():
    return str(uuid4())


def now(seconds=0):
    return (
        (datetime.now(UTC) + timedelta(seconds=seconds))
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def timestamp(value, ms=0):
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            raise ValueError
    except (TypeError, ValueError) as exc:
        raise error(422, "invalid_time", "Include a date, time and timezone") from exc
    return (
        (dt.astimezone(UTC) + timedelta(milliseconds=ms))
        .isoformat(timespec="milliseconds")
        .replace("+00:00", "Z")
    )


def dumps(data):
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":"))


def digest(value):
    return hashlib.sha256(value.encode() if isinstance(value, str) else value).hexdigest()


def error(status, code, message):
    return HTTPException(
        status, detail={"code": code, "message": message, "retryable": status in (429, 503)}
    )


def required(row):
    if row is None:
        raise error(404, "not_found", "Record unavailable")
    return row


def wire(row):
    result = {}
    for k, v in dict(required(row)).items():
        if k not in ("owner_id", "dedupe_key", "track_key", "token_hash"):
            if k.endswith("_json"):
                result[k[:-5]] = json.loads(v) if v else None
            else:
                result[k] = v
    return result


def media_row(tx, owner, mid):
    return required(
        tx.execute(
            "SELECT * FROM media WHERE owner_id=? AND id=? AND state='ready'", (owner, mid)
        ).fetchone()
    )


def pin(tx, mid, kind, parent):
    tx.execute(
        "INSERT OR IGNORE INTO media_refs(media_id,parent_type,parent_id) VALUES (?,?,?)",
        (mid, kind, parent),
    )


def queue(tx, owner, role, kind, payload, key, *, parent=None, via="fetch"):
    from autoeye.core import jobs

    args = dict(role=role, kind=kind, payload=payload, dedupe=key)
    if parent:
        return jobs.handoff(tx, parent=parent, via=via, **args)
    return jobs.enqueue(tx, owner_id=owner, trace_id=uid(), **args)


def emit(tx, owner, name, entity, case_id, **data):
    from autoeye.core import events

    events.emit(
        tx,
        owner_id=owner,
        name=name,
        entity_id=entity,
        data={"case_id": case_id, **data},
        trace_id=uid(),
    )


def lease():
    return now(int(os.getenv("AE_SEARCH_MINUTES", "30")) * 60)

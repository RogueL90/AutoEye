import json
import os
from datetime import timedelta

from autoeye.config import get_bool
from autoeye.core import media
from autoeye.core.errors import ApiError as error
from autoeye.core.util import dumps, iso, later, parse_iso, uid
from autoeye.core.util import sha256_hex as digest

__all__ = ["uid", "digest", "dumps", "error"]


def now(seconds=0):
    return later(seconds=seconds)


def timestamp(value, ms=0):
    if not value:
        return None
    try:
        return iso(parse_iso(value) + timedelta(milliseconds=ms))
    except (TypeError, ValueError, AttributeError, OverflowError) as exc:
        raise error(422, "invalid_time", "Include a date, time and timezone") from exc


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
    media.ref(tx, mid, kind, parent)


def queue(tx, owner, role, kind, payload, key, *, parent=None, via="fetch"):
    from autoeye.core import jobs

    args = dict(role=role, kind=kind, payload=payload, dedupe=key)
    if parent and get_bool("AE_LOCAL_WORKSPACE"):
        return jobs.enqueue(tx, owner_id=owner, trace_id=parent.trace_id, parent_id=parent.id, **args)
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

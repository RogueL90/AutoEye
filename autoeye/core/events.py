"""Owner-scoped event log and SSE stream.

Emit inside the same transaction as the state change; the stream only serves
committed rows. Data carries ids and status, never raw photos or owner details.
"""

import asyncio
import json

from . import auth, db
from .util import dumps, iso, loads

HEARTBEAT_S = 15
POLL_S = 0.5


def emit(tx, *, owner_id: str, name: str, entity_id: str | None, data: dict | None = None,
         trace_id: str | None = None) -> int:
    cur = tx.execute(
        "INSERT INTO events(owner_id, name, entity_id, trace_id, at, data_json) VALUES (?,?,?,?,?,?)",
        (owner_id, name, entity_id, trace_id, iso(), dumps(data or {})),
    )
    return cur.lastrowid


def wire(row) -> dict:
    return {
        "seq": row["seq"],
        "name": row["name"],
        "entity_id": row["entity_id"],
        "trace_id": row["trace_id"],
        "at": row["at"],
        "data": loads(row["data_json"], {}),
    }


def since(owner_id: str, after: int, limit: int = 200) -> list[dict]:
    with db.read() as rd:
        rows = rd.execute(
            "SELECT * FROM events WHERE owner_id=? AND seq>? ORDER BY seq LIMIT ?", (owner_id, after, limit)
        ).fetchall()
    return [wire(r) for r in rows]


def _oldest(owner_id: str) -> int | None:
    with db.read() as rd:
        row = rd.execute("SELECT MIN(seq) FROM events WHERE owner_id=?", (owner_id,)).fetchone()
    return row[0]


def frame(event: dict) -> str:
    return f"id: {event['seq']}\ndata: {json.dumps(event, separators=(',', ':'))}\n\n"


async def stream(owner_id: str, session_token: str | None, after: int, is_disconnected):
    """Yield SSE frames for one owner until disconnect or session expiry."""
    oldest = _oldest(owner_id)
    if after and oldest is not None and after < oldest - 1:
        yield frame({"seq": after, "name": "resync", "entity_id": None, "trace_id": None, "at": iso(), "data": {}})
    yield ": connected\n\n"
    idle = 0.0
    while True:
        if await is_disconnected():
            return
        batch = since(owner_id, after)
        for event in batch:
            after = event["seq"]
            yield frame(event)
        if batch:
            idle = 0.0
            continue
        await asyncio.sleep(POLL_S)
        idle += POLL_S
        if idle >= HEARTBEAT_S:
            idle = 0.0
            if auth.lookup(session_token) is None:
                yield frame({"seq": after, "name": "session.expired", "entity_id": None, "trace_id": None,
                             "at": iso(), "data": {}})
                return
            yield ": heartbeat\n\n"

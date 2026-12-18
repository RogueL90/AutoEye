"""Durable jobs, leases and cross-agent dispatch.

Web code enqueues; the role's uAgent claims and decides. A handoff stores the
job and a dispatch row in the producer's transaction; the producer's agent sends
a WorkNotice (Fetch) or BAND envelope; the recipient marks it delivered and only
then claims the committed job. Repeated signals are harmless.
"""

from dataclasses import dataclass, field

from .. import config
from . import events
from .errors import not_found
from .util import dumps, iso, later, loads, now, parse_iso, token, uid

LEASE_S = 60
MAX_ATTEMPTS = 3
DISPATCH_BACKOFF_S = (2, 5, 15, 30, 60)


@dataclass
class JobRow:
    id: str
    owner_id: str
    trace_id: str
    role: str
    kind: str
    payload: dict
    attempt: int
    lease_token: str | None = None
    parent_id: str | None = None
    extra: dict = field(default_factory=dict)


def _row_to_job(row) -> JobRow:
    return JobRow(
        id=row["id"], owner_id=row["owner_id"], trace_id=row["trace_id"], role=row["role"], kind=row["kind"],
        payload=loads(row["payload_json"], {}), attempt=row["attempt"], lease_token=row["lease_token"],
        parent_id=row["parent_id"],
    )


def wire(row) -> dict:
    return {
        "id": row["id"],
        "created_at": row["created_at"],
        "version": row["version"],
        "role": row["role"],
        "kind": row["kind"],
        "state": row["state"],
        "progress": row["progress"],
        "result": loads(row["result_json"]),
        "error": loads(row["error_json"]),
    }


def enqueue(tx, *, owner_id: str, role: str, kind: str, payload: dict, dedupe: str, trace_id: str | None = None,
            parent_id: str | None = None, available_at: str | None = None) -> dict:
    """Insert once per (owner, role, dedupe); a repeat returns the existing job."""
    existing = tx.execute(
        "SELECT * FROM jobs WHERE owner_id=? AND role=? AND dedupe=?", (owner_id, role, dedupe)
    ).fetchone()
    if existing is not None:
        return wire(existing)
    job_id, ts = uid(), iso()
    tx.execute(
        "INSERT INTO jobs(id, owner_id, role, kind, payload_json, dedupe, trace_id, parent_id, available_at, "
        "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
        (job_id, owner_id, role, kind, dumps(payload), dedupe, trace_id or "trace-" + uid()[:12], parent_id,
         available_at or ts, ts, ts),
    )
    return wire(tx.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone())


def handoff(tx, *, parent: JobRow, role: str, kind: str, payload: dict, dedupe: str, via: str = "fetch") -> dict:
    """Queue work for another role and a dispatch row its producer's agent will send."""
    if via not in ("fetch", "band"):
        raise ValueError("via must be fetch or band")
    job = enqueue(tx, owner_id=parent.owner_id, role=role, kind=kind, payload=payload, dedupe=dedupe,
                  trace_id=parent.trace_id, parent_id=parent.id)
    ts = iso()
    tx.execute(
        "INSERT OR IGNORE INTO dispatch(id, job_id, from_role, to_role, via, next_at, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (uid(), job["id"], parent.role, role, via, ts, ts, ts),
    )
    events.emit(tx, owner_id=parent.owner_id, name="agent.handoff", entity_id=job["id"],
                data={"from_role": parent.role, "to_role": role, "kind": kind, "via": via}, trace_id=parent.trace_id)
    return job


def get(rd, owner_id: str, job_id: str) -> dict:
    row = rd.execute("SELECT * FROM jobs WHERE id=? AND owner_id=?", (job_id, owner_id)).fetchone()
    if row is None:
        raise not_found("Job not found")
    return wire(row)


def claim(tx, role: str) -> JobRow | None:
    """Claim one ready job for this role (call inside db.tx(), BEGIN IMMEDIATE)."""
    ts = iso()
    degraded = config.get_bool("AE_DEGRADED_PICKUP")
    row = tx.execute(
        """
        UPDATE jobs SET state='running', attempt=attempt+1, lease_token=:lease, lease_until=:until,
               updated_at=:now, version=version+1
        WHERE id = (
          SELECT j.id FROM jobs j LEFT JOIN dispatch d ON d.job_id=j.id
          WHERE j.role=:role AND j.available_at<=:now
            AND ((j.state='queued') OR (j.state='running' AND j.lease_until<:now))
            AND (d.id IS NULL OR d.state='delivered' OR (:degraded AND d.next_at<:stale))
          ORDER BY j.available_at, j.created_at LIMIT 1)
        RETURNING *
        """,
        {"lease": token(16), "until": later(seconds=LEASE_S), "now": ts, "role": role,
         "degraded": 1 if degraded else 0, "stale": later(seconds=-30)},
    ).fetchone()
    return _row_to_job(row) if row else None


def refresh(tx, job: JobRow, progress: int | None = None) -> bool:
    cur = tx.execute(
        "UPDATE jobs SET lease_until=?, progress=COALESCE(?, progress), updated_at=? WHERE id=? AND lease_token=?",
        (later(seconds=LEASE_S), progress, iso(), job.id, job.lease_token),
    )
    return cur.rowcount == 1


def finish(tx, job: JobRow, result: dict | None) -> bool:
    cur = tx.execute(
        "UPDATE jobs SET state='done', progress=100, result_json=?, lease_token=NULL, lease_until=NULL, "
        "updated_at=?, version=version+1 WHERE id=? AND lease_token=? AND state='running'",
        (dumps(result) if result is not None else None, iso(), job.id, job.lease_token),
    )
    if cur.rowcount != 1:
        return False
    events.emit(tx, owner_id=job.owner_id, name="job.done", entity_id=job.id,
                data={"job_id": job.id, "role": job.role, "kind": job.kind}, trace_id=job.trace_id)
    return True


def fail(tx, job: JobRow, code: str, message: str, *, retryable: bool = True) -> str:
    """Requeue with backoff while attempts remain; otherwise mark failed."""
    error = {"code": code, "message": message, "retryable": retryable, "request_id": job.trace_id}
    if retryable and job.attempt < MAX_ATTEMPTS:
        tx.execute(
            "UPDATE jobs SET state='queued', lease_token=NULL, lease_until=NULL, available_at=?, error_json=?, "
            "updated_at=?, version=version+1 WHERE id=? AND lease_token=?",
            (later(seconds=2 ** job.attempt), dumps(error), iso(), job.id, job.lease_token),
        )
        return "queued"
    tx.execute(
        "UPDATE jobs SET state='failed', lease_token=NULL, lease_until=NULL, error_json=?, updated_at=?, "
        "version=version+1 WHERE id=? AND lease_token=?",
        (dumps(error), iso(), job.id, job.lease_token),
    )
    events.emit(tx, owner_id=job.owner_id, name="job.failed", entity_id=job.id,
                data={"job_id": job.id, "role": job.role, "kind": job.kind, "code": code}, trace_id=job.trace_id)
    return "failed"


# ── dispatch (producer side) ────────────────────────────────────────────────


def due_dispatch(tx, from_role: str, limit: int = 10) -> list[dict]:
    rows = tx.execute(
        "SELECT d.*, j.kind, j.trace_id, j.owner_id FROM dispatch d JOIN jobs j ON j.id=d.job_id "
        "WHERE d.from_role=? AND d.state IN ('pending','sent') AND d.next_at<=? ORDER BY d.next_at LIMIT ?",
        (from_role, iso(), limit),
    ).fetchall()
    return [dict(r) for r in rows]


def mark_sent(tx, dispatch_id: str, attempt: int, message_id: str | None = None, via: str | None = None):
    backoff = DISPATCH_BACKOFF_S[min(attempt, len(DISPATCH_BACKOFF_S) - 1)]
    tx.execute(
        "UPDATE dispatch SET state='sent', attempt=attempt+1, next_at=?, message_id=COALESCE(?, message_id), "
        "via=COALESCE(?, via), updated_at=? WHERE id=? AND state IN ('pending','sent')",
        (later(seconds=backoff), message_id, via, iso(), dispatch_id),
    )


def mark_delivered(tx, *, job_id: str, from_role: str, to_role: str, kind: str, trace_id: str) -> bool:
    """Recipient side: accept a notice only if it matches a committed pending job."""
    row = tx.execute(
        "SELECT d.id FROM dispatch d JOIN jobs j ON j.id=d.job_id WHERE d.job_id=? AND d.from_role=? "
        "AND d.to_role=? AND j.role=? AND j.kind=? AND j.trace_id=?",
        (job_id, from_role, to_role, to_role, kind, trace_id),
    ).fetchone()
    if row is None:
        return False
    tx.execute(
        "UPDATE dispatch SET state='delivered', updated_at=? WHERE id=? AND state!='delivered'", (iso(), row["id"])
    )
    return True


def lease_expired(row) -> bool:
    return row["lease_until"] is not None and parse_iso(row["lease_until"]) < now()

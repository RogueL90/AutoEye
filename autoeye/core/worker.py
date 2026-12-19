"""Job worker and dispatcher that run inside each role's uAgent.

- claim: one active job per role; handler = HANDLERS[(role, kind)] from the domain
- lease: refreshed every 15 s while the handler runs; conditional finish
- dispatch: send WorkNotice (Fetch) or BAND envelope for this role's handoffs
- delivery: a verified incoming notice marks the dispatch delivered
"""

import asyncio
import importlib
import logging

from .. import config
from ..contracts import Role, WorkNotice
from . import db, jobs
from .util import iso, uid, now, parse_iso

log = logging.getLogger("autoeye.worker")
REFRESH_S = 15


class JobError(Exception):
    def __init__(self, code: str, message: str, retryable: bool = True):
        super().__init__(message)
        self.code, self.message, self.retryable = code, message, retryable


class JobContext:
    """Passed to handlers: logger, progress and the uAgent context for sends."""

    def __init__(self, role: Role, job: jobs.JobRow, agent_ctx=None):
        self.role, self.job, self.agent_ctx = role, job, agent_ctx
        self.logger = logging.getLogger(f"autoeye.{role.value}")

    def progress(self, value: int) -> None:
        with db.tx() as tx:
            jobs.refresh(tx, self.job, progress=max(0, min(100, value)))

    def finish(self, tx, result: dict | None) -> bool:
        """Complete inside the handler's own transaction (atomic fan-out + completion)."""
        return jobs.finish(tx, self.job, result)


def load_handlers(role: Role) -> dict:
    try:
        module = importlib.import_module(f"autoeye.{role.domain}")
    except ImportError:
        return {}
    handlers = getattr(module, "HANDLERS", {}) or {}
    return {k: v for k, v in handlers.items() if k[0] == role.value}


def db_ready() -> bool:
    if not db.db_path().exists():
        return False
    with db.read() as rd:
        return db.table_exists(rd, "jobs")


class Worker:
    def __init__(self, role: Role):
        self.role = role
        self.handlers = load_handlers(role)
        self.active: asyncio.Task | None = None

    async def tick(self, agent_ctx=None) -> None:
        if self.active is not None and not self.active.done():
            return
        if not self.handlers or not db_ready():
            return
        with db.tx() as tx:
            job = jobs.claim(tx, self.role.value)
            if job is not None and (self.role.value, job.kind) not in self.handlers:
                jobs.fail(tx, job, "no_handler", f"{self.role.value} cannot handle {job.kind}", retryable=False)
                return
        if job is not None:
            self.active = asyncio.create_task(self._run(job, agent_ctx))

    async def _run(self, job: jobs.JobRow, agent_ctx) -> None:
        handler = self.handlers[(self.role.value, job.kind)]
        ctx = JobContext(self.role, job, agent_ctx)
        keepalive = asyncio.create_task(self._keepalive(job))
        try:
            result = await handler(job, ctx)
        except JobError as err:
            with db.tx() as tx:
                jobs.fail(tx, job, err.code, err.message, retryable=err.retryable)
            return
        except Exception:
            log.exception("job %s (%s) failed", job.id, job.kind)
            with db.tx() as tx:
                jobs.fail(tx, job, "internal", "Worker error.", retryable=True)
            return
        finally:
            keepalive.cancel()
        with db.tx() as tx:
            jobs.finish(tx, job, result if isinstance(result, dict) or result is None else {"value": result})

    async def _keepalive(self, job):
        while True:
            await asyncio.sleep(REFRESH_S)
            with db.tx() as tx:
                if not jobs.refresh(tx, job):
                    return

    async def drain(self, timeout: float = 20) -> None:
        if self.active is not None and not self.active.done():
            try:
                await asyncio.wait_for(asyncio.shield(self.active), timeout)
            except asyncio.TimeoutError:
                log.warning("%s: job still running at shutdown; its lease will expire and requeue", self.role.value)


def peer_address(role: str) -> str:
    return config.get(f"AE_ADDRESS_{role.upper()}")


async def dispatch_tick(role: Role, agent_ctx) -> None:
    """Send WorkNotices for this role's pending handoffs (bounded retries)."""
    if not db_ready():
        return
    with db.tx() as tx:
        due = jobs.due_dispatch(tx, role.value)
    for row in due:
        notice = WorkNotice(v=1, job_id=row["job_id"], trace_id=row["trace_id"], from_role=row["from_role"],
                            to_role=row["to_role"], kind=row["kind"])
        via = row["via"]
        if via == "band":
            elapsed = (now() - parse_iso(row["created_at"])).total_seconds()
            sent = elapsed < config.get_int("AE_BAND_TIMEOUT_SECONDS", 8) and await _try_band(notice)
            if sent:
                with db.tx() as tx:
                    jobs.mark_sent(tx, row["id"], row["attempt"])
                continue
            via = "fetch_fallback"  # Disabled, failed or timed out before acceptance.
        address = peer_address(row["to_role"])
        if not address:
            log.warning("no AE_ADDRESS_%s configured; handoff %s waits", row["to_role"].upper(), row["job_id"])
            with db.tx() as tx:
                jobs.mark_sent(tx, row["id"], row["attempt"])
            continue
        await agent_ctx.send(address, notice)
        with db.tx() as tx:
            jobs.mark_sent(tx, row["id"], row["attempt"], message_id=uid(),
                           via=via if via != "band" else None)


async def _try_band(notice: WorkNotice) -> bool:
    if not config.get_bool("AE_BAND_ENABLED"):
        return False
    try:
        bridge = importlib.import_module("autoeye.recovery.band_bridge")
    except ImportError:
        return False
    try:
        await bridge.send(notice.model_dump() if hasattr(notice, "model_dump") else notice.dict())
        return True
    except Exception:
        log.warning("BAND send failed for job %s", notice.job_id)
        return False


def accept_notice(notice: WorkNotice) -> bool:
    """Recipient side, after sender/edge checks: mark the matching dispatch delivered."""
    if not db_ready():
        return False
    with db.tx() as tx:
        return jobs.mark_delivered(tx, job_id=notice.job_id, from_role=notice.from_role, to_role=notice.to_role,
                                   kind=notice.kind, trace_id=notice.trace_id)


def record_heartbeat(role: Role, address: str, mode: str, last_error: str | None = None) -> None:
    if not db_ready():
        return
    with db.tx() as tx:
        tx.execute(
            "INSERT INTO workers(id, role, address, heartbeat, mode, last_error, created_at) VALUES (?,?,?,?,?,?,?) "
            "ON CONFLICT(role) DO UPDATE SET address=excluded.address, heartbeat=excluded.heartbeat, "
            "mode=excluded.mode, last_error=COALESCE(excluded.last_error, workers.last_error)",
            (uid(), role.value, address, iso(), mode, last_error, iso()),
        )

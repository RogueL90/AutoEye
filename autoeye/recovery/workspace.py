"""Run the owner UI, actual SQLite API and local upload workers on one loopback origin."""

import asyncio
import os
import secrets
from contextlib import asynccontextmanager, suppress

import uvicorn
from fastapi.staticfiles import StaticFiles

from autoeye import config
from autoeye.contracts import Role
from autoeye.core import auth, db, worker
from autoeye.core.util import iso


def private_value(name, filename):
    if config.get(name):
        return
    path = config.root() / filename
    if not path.exists():
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as stream:
            stream.write(secrets.token_urlsafe(24) + "\n")
    value = path.read_text().strip()
    if len(value) < 24:
        raise RuntimeError(f"Invalid private file {path}")
    os.environ[name] = value


def configure():
    config.load_env()
    port = config.get_int("AE_PORT", 8100)
    origin = f"http://127.0.0.1:{port}"
    os.environ.update(
        AE_ORIGIN=origin,
        AE_MODE="live",
        AE_BAND_ENABLED="false",
        AE_ALLOW_REMOTE_MEDIA="false",
        AE_OWNER_HTTPS_ORIGIN="",
        ORS_API_KEY="",
    )
    if not config.get("AE_DROP_ORIGIN"):
        os.environ["AE_DROP_ORIGIN"] = origin
    config.root().mkdir(mode=0o700, parents=True, exist_ok=True)
    private_value("AE_LOGIN_CODE", "recovery-login.txt")
    private_value("AE_SESSION_SECRET", "recovery-session.key")
    db.migrate()
    with db.tx() as tx:
        tx.execute(
            "INSERT OR IGNORE INTO owners(id,name,created_at) VALUES(?,?,?)",
            (auth.DEMO_OWNER, "Local owner", iso()),
        )
    return port


async def process_uploads():
    roles = [worker.Worker(r) for r in (Role.GEO, Role.VISION, Role.PRIVACY, Role.EVIDENCE)]
    try:
        while True:
            # Only the export handoff is local. Never acknowledge external alerts or camera jobs.
            with db.tx() as tx:
                tx.execute(
                    """UPDATE dispatch SET state='delivered',via='local',updated_at=?
                  WHERE from_role='evidence' AND to_role='privacy' AND state='pending' AND job_id IN
                  (SELECT id FROM jobs WHERE role='privacy' AND kind='privacy.redact' AND state='queued')""",
                    (iso(),),
                )
            for runner in roles:
                await runner.tick()
            await asyncio.sleep(0.4)
    finally:
        await asyncio.gather(*(r.drain() for r in roles))


@asynccontextmanager
async def lifespan(app):
    task = asyncio.create_task(process_uploads())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def create_workspace():
    from autoeye.api import create_app

    app = create_app()
    app.router.lifespan_context = lifespan
    folder = config.REPO_ROOT / "src" / "autoeye" / "recovery" / "local" / "dist"
    if not (folder / "index.html").exists():
        raise RuntimeError("Build the recovery UI with npm run build:recovery first")
    app.mount("/", StaticFiles(directory=folder, html=True), name="recovery")
    return app


if __name__ == "__main__":
    port = configure()
    uvicorn.run(create_workspace(), host="127.0.0.1", port=port, access_log=False)

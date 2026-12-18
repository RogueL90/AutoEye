"""Role entry points for the shared worker. Keep blocking media I/O off the chat loop."""

import asyncio
from pathlib import Path

from . import exports, previews, scanner
from .common import error
from .ingest import owned_case
from .samples import public_demo

__all__ = ["HANDLERS", "public_demo"]


def purge(job):
    from autoeye.core import db, media

    owner, cid = job.owner_id, job.payload["case_id"]
    files = []
    with db.tx() as tx:
        if not tx.execute("SELECT 1 FROM cases WHERE id=? AND owner_id=?", (cid, owner)).fetchone():
            return {"deleted": True}
        if owned_case(tx, owner, cid)["state"] != "closed":
            raise error(409, "active", "Close the case before deletion")
        mids = set()
        for kind, table in (("source", "sources"), ("sighting", "sightings"), ("export", "exports")):
            mids.update(
                r[0]
                for r in tx.execute(
                    f"""DELETE FROM media_refs WHERE parent_type=? AND parent_id IN
                   (SELECT id FROM {table} WHERE case_id=? AND owner_id=?) RETURNING media_id""",
                    (kind, cid, owner),
                )
            )
        tx.execute(
            "DELETE FROM alerts WHERE owner_id=? AND context_type='case' AND context_id=?", (owner, cid)
        )
        tx.execute("DELETE FROM areas WHERE owner_id=? AND case_id=?", (owner, cid))
        tx.execute("DELETE FROM cases WHERE id=? AND owner_id=?", (cid, owner))
        for mid in mids:
            for check in tx.execute(
                "SELECT id,derivative_id FROM preview_checks WHERE owner_id=? AND source_media_id=?",
                (owner, mid),
            ).fetchall():
                tx.execute(
                    "DELETE FROM media_refs WHERE parent_type='preview' AND parent_id=?", (check["id"],)
                )
                if check["derivative_id"]:
                    files.append(check["derivative_id"])
            tx.execute("DELETE FROM preview_checks WHERE owner_id=? AND source_media_id=?", (owner, mid))
        files.extend(mids)
    for mid in set(files):
        path = Path(media.path(owner, mid))
        with db.tx() as tx:
            removed = tx.execute(
                "DELETE FROM media WHERE owner_id=? AND id=? AND NOT EXISTS (SELECT 1 FROM media_refs WHERE media_id=?)",
                (owner, mid, mid),
            ).rowcount
        if removed:
            path.unlink(missing_ok=True)
    return {"deleted": True}


def worker(fn):
    async def run(job, ctx):
        return await asyncio.to_thread(fn, job)

    return run


HANDLERS = {
    ("vision", "vision.scan"): worker(scanner.scan),
    ("privacy", "privacy.preview"): worker(previews.preview),
    ("privacy", "privacy.redact"): worker(exports.redact),
    ("evidence", "export.prepare"): worker(exports.prepare),
    ("evidence", "export.build"): worker(exports.build),
    ("evidence", "case.purge"): worker(purge),
}

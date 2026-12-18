"""Recovery router. Shared owner middleware enforces origin, CSRF and request idempotency."""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Form, Header, Request, Response, UploadFile
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from autoeye.core import auth, db

from . import catalog, exports, service, uploads
from .common import error, now, queue, required, wire
from .ingest import case_snapshot, owned_case, sighting

router = APIRouter(tags=["recovery"])
router.include_router(catalog.router)


def owner_id(who: auth.Owner = Depends(auth.owner)):
    return who.owner_id


Owner = Annotated[str, Depends(owner_id)]
Key = Annotated[str, Header(alias="Idempotency-Key", min_length=1, max_length=180)]


class Page(BaseModel):
    cursor: str | None = None
    limit: int = Field(30, ge=1, le=100)

    def select(self, rows):
        start = 0
        if self.cursor:
            start = next((i + 1 for i, r in enumerate(rows) if r["id"] == self.cursor), None)
            if start is None:
                raise error(422, "cursor", "Refresh the list")
        chunk = rows[start : start + self.limit]
        return {
            "items": chunk,
            "next_cursor": chunk[-1]["id"] if start + len(chunk) < len(rows) else None,
        }


Paging = Annotated[Page, Depends()]


@router.post("/vehicles", status_code=201)
def add_vehicle(owner: Owner, body: service.Vehicle):
    with db.tx() as tx:
        return service.add_vehicle(tx, owner, body)


@router.get("/vehicles/{vid}")
def vehicle(owner: Owner, vid: str):
    with db.read() as tx:
        return service.vehicle(tx, owner, vid)


@router.post("/cases", status_code=201)
def add_case(owner: Owner, body: service.Case, key: Key):
    return service.create_case(owner, body.model_dump(), key)


@router.get("/cases")
def cases(owner: Owner, page: Paging, state: Literal["searching", "paused", "closed"] | None = None):
    with db.read() as tx:
        rows = tx.execute(
            """SELECT id FROM cases WHERE owner_id=? AND (? IS NULL OR state=?) ORDER BY created_at DESC,id""",
            (owner, state, state),
        ).fetchall()
        result = page.select(rows)
        result["items"] = [case_snapshot(tx, owner, r["id"]) for r in result["items"]]
        return result


@router.get("/cases/{cid}")
def detail(owner: Owner, cid: str):
    with db.read() as tx:
        return case_snapshot(tx, owner, cid)


@router.patch("/cases/{cid}")
def update(owner: Owner, cid: str, body: service.Change, key: Key):
    return service.update_case(owner, cid, body.model_dump(exclude_unset=True), key)


@router.delete("/cases/{cid}", status_code=202)
def remove(owner: Owner, cid: str):
    with db.tx() as tx:
        row = owned_case(tx, owner, cid)
        if row["state"] != "closed":
            service.change(tx, owner, cid, service.Change(state="closed", version=row["version"]))
        tx.execute(
            "UPDATE exports SET state='blocked',reason='Deletion requested' WHERE case_id=?", (cid,)
        )
        return queue(tx, owner, "evidence", "case.purge", {"case_id": cid}, f"purge:{cid}")


@router.post("/cases/{cid}/invites", status_code=201)
def invite(owner: Owner, cid: str, body: uploads.Invite, key: Key):
    return uploads.invite(owner, cid, body.ttl_minutes, key)


@router.delete("/invites/{iid}", status_code=204)
def revoke(owner: Owner, iid: str):
    with db.tx() as tx:
        required(
            tx.execute(
                """UPDATE invites SET revoked_at=coalesce(revoked_at,?) WHERE id=?
               AND case_id IN (SELECT id FROM cases WHERE owner_id=?) RETURNING id""",
                (now(), iid, owner),
            ).fetchone()
        )
    return Response(status_code=204)


@router.get("/drop", response_class=HTMLResponse)
def drop():
    return HTMLResponse(
        Path(__file__).with_name("drop.html").read_text(),
        headers={
            "Cache-Control": "no-store",
            "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'",
        },
    )


@router.post("/drop/uploads", status_code=202)
def guest(
    request: Request,
    key: Key,
    file: UploadFile,
    meta: Annotated[str, Form(max_length=2048)],
    authorization: str = Header(default=""),
):
    if not authorization.startswith("Bearer ") or request.cookies:
        raise error(401, "upload_only", "Use an upload invitation")
    return uploads.upload(
        file.file,
        meta,
        key,
        token=authorization[7:],
        client=request.client.host if request.client else "",
    )


@router.post("/cases/{cid}/uploads", status_code=202)
def upload(
    owner: Owner, cid: str, key: Key, file: UploadFile, meta: Annotated[str, Form(max_length=2048)]
):
    return uploads.upload(file.file, meta, key, owner=owner, cid=cid)


@router.get("/cases/{cid}/sources")
def sources(owner: Owner, cid: str, page: Paging):
    with db.read() as tx:
        owned_case(tx, owner, cid)
        return page.select(
            [
                wire(r)
                for r in tx.execute(
                    "SELECT * FROM sources WHERE owner_id=? AND case_id=? ORDER BY created_at,id",
                    (owner, cid),
                )
            ]
        )


@router.get("/cases/{cid}/sightings")
def leads(
    owner: Owner,
    cid: str,
    page: Paging,
    state: Literal["pending", "accepted", "dismissed"] | None = None,
    sort: Literal["time", "score"] = "time",
):
    with db.read() as tx:
        owned_case(tx, owner, cid)
        items = [
            sighting(tx, owner, r[0])
            for r in tx.execute(
                "SELECT id FROM sightings WHERE owner_id=? AND case_id=? AND (? IS NULL OR state=?)",
                (owner, cid, state, state),
            )
        ]
        if sort == "time":
            items.sort(key=lambda r: (r["observed_at"] or "Z", r["id"]))
        else:
            items.sort(key=lambda r: (-(r["score"] or 0), -r["known_weight"], r["id"]))
        return page.select(items)


@router.get("/sightings/{sid}")
def lead(owner: Owner, sid: str):
    with db.read() as tx:
        return sighting(tx, owner, sid)


@router.patch("/sightings/{sid}")
def review(owner: Owner, sid: str, body: service.Review, key: Key):
    return service.review_sighting(owner, sid, body.model_dump(), key)


@router.get("/cases/{cid}/exports")
def packets(owner: Owner, cid: str, page: Paging):
    with db.read() as tx:
        owned_case(tx, owner, cid)
        rows = tx.execute(
            """SELECT id,state,created_at FROM exports WHERE owner_id=? AND case_id=?
               ORDER BY created_at DESC,id""",
            (owner, cid),
        )
        return page.select([dict(r) for r in rows])


@router.post("/cases/{cid}/exports", status_code=202)
def export(owner: Owner, cid: str, body: exports.Selection):
    with db.tx() as tx:
        return exports.begin(tx, owner, cid, body)


@router.get("/exports/{eid}")
def status(owner: Owner, eid: str):
    with db.read() as tx:
        item = exports.fetch(tx, owner, eid)
        if item["state"] == "ready":
            exports.verify(tx, owner, item)
        else:
            item["archive_id"] = None
        return item


@router.post("/exports/{eid}/approve", status_code=202)
def approve(owner: Owner, eid: str, body: exports.Approval):
    with db.tx() as tx:
        return exports.approve(tx, owner, eid, body)


@router.get("/cases/{cid}/businesses")
def businesses(owner: Owner, cid: str):
    with db.read() as tx:
        owned_case(tx, owner, cid)
    raise error(503, "disabled", "Business lookup is disabled")

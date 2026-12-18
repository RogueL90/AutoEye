"""A · ASI:One pairing, device test, link resolution and draft input routes."""

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from ..contracts import AsiTestBody, DraftPointInput, OpenResolve, PairingConfirm
from ..core import auth, db, events, jobs
from ..core.auth import Owner
from ..core.errors import ApiError, not_found
from ..core.util import dumps, iso, later, loads
from . import links, pairing

router = APIRouter()


@router.post("/asi/pairings", status_code=201)
def create_pairing(who: Owner = Depends(auth.owner)):
    return pairing.create(who.owner_id)


@router.get("/asi/pairings/current")
def current_pairing(who: Owner = Depends(auth.owner)):
    return pairing.current(who.owner_id) or {"state": "none"}


@router.get("/asi/pairings/{pairing_id}")
def get_pairing(pairing_id: str, who: Owner = Depends(auth.owner)):
    return pairing.get(who.owner_id, pairing_id)


@router.post("/asi/pairings/{pairing_id}/confirm")
def confirm_pairing(pairing_id: str, body: PairingConfirm, who: Owner = Depends(auth.owner)):
    return pairing.confirm(who.owner_id, pairing_id, body.fingerprint, body.allow_photos, body.allow_alerts,
                           body.version)


@router.delete("/asi/pairings/{pairing_id}", status_code=204)
def revoke_pairing(pairing_id: str, who: Owner = Depends(auth.owner)):
    pairing.revoke(who.owner_id, pairing_id)
    return JSONResponse(None, status_code=204)


@router.post("/asi/test", status_code=202)
def device_test(body: AsiTestBody, request: Request, who: Owner = Depends(auth.owner)):
    with db.tx() as tx:
        b = tx.execute("SELECT state FROM asi_bindings WHERE id=? AND owner_id=?",
                       (body.pairing_id, who.owner_id)).fetchone()
        if b is None:
            raise not_found("Pairing not found")
        if b["state"] != "verified":
            raise ApiError(409, "pairing_not_verified", "Confirm the pairing first.")
        job = jobs.enqueue(tx, owner_id=who.owner_id, role="notification", kind="alert.test",
                           payload={"pairing_id": body.pairing_id, "delay_s": body.delay_s},
                           dedupe=f"alert.test:{request.headers.get('idempotency-key', '')}",
                           available_at=later(seconds=body.delay_s))
        events.emit(tx, owner_id=who.owner_id, name="job.queued", entity_id=job["id"],
                    data={"job_id": job["id"], "kind": "alert.test"})
    return JSONResponse(job, status_code=202)


@router.post("/open/resolve")
def open_resolve(body: OpenResolve, request: Request, who: Owner = Depends(auth.owner)):
    target = links.resolve(who.owner_id, body.token, request.headers.get("idempotency-key"))
    return JSONResponse(target, headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})


@router.post("/drafts/{draft_id}/input")
def draft_input(draft_id: str, body: DraftPointInput, who: Owner = Depends(auth.owner)):
    """Save an owner-checked pin or private photo on an open chat draft."""
    with db.tx() as tx:
        row = tx.execute("SELECT * FROM asi_drafts WHERE id=? AND owner_id=?", (draft_id, who.owner_id)).fetchone()
        if row is None:
            raise not_found("Draft not found")
        if row["state"] != "open" or row["expires_at"] <= iso():
            raise ApiError(410, "draft_expired", "That draft is no longer open. Start again in ASI:One.")
        if row["version"] != body.version:
            raise ApiError(409, "version_conflict", "Draft changed. Reload it.")
        fields = loads(row["fields_json"], {})
        if not body.point and not body.photo_id:
            raise ApiError(422, "input_required", "Select a point or a reference photo.")
        if body.point:
            fields["point"] = body.point.model_dump()
        if body.photo_id:
            from ..recovery.common import media_row

            if media_row(tx, who.owner_id, body.photo_id)["kind"] != "photo":
                raise ApiError(422, "reference_required", "Select a vehicle photo.")
            fields["photo_ids"] = [body.photo_id]
        tx.execute("UPDATE asi_drafts SET fields_json=?, updated_at=?, version=version+1 WHERE id=?",
                   (dumps(fields), iso(), draft_id))
        missing = [k for k in ("point", "observed_at") if k not in fields and not fields.get("watch_id")]
        return {"id": draft_id, "version": row["version"] + 1, "missing": missing}

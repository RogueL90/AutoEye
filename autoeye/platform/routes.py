"""A · shared routes: health, session, status, events, jobs, media and areas."""

import os
import shutil

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from .. import __version__, config
from ..contracts import AreaRequest, LoginBody, Role
from ..core import auth, db, events, jobs, media
from ..core.auth import Owner
from ..core.errors import ApiError
from ..core.util import now, parse_iso, sha256_hex
from . import marketplace

router = APIRouter()


@router.get("/health")
def health():
    return {"ok": True, "version": __version__}


# ── session ─────────────────────────────────────────────────────────────────


@router.post("/session")
def sign_in(body: LoginBody, request: Request, response: Response):
    result = auth.login(request, response, body.code)
    result.pop("token", None)
    return result


@router.get("/session")
def restore_session(request: Request):
    return auth.restore(request)


@router.delete("/session", status_code=204)
def sign_out(request: Request, response: Response, who: Owner = Depends(auth.owner)):
    auth.logout(request, response, who)
    response.status_code = 204
    return None


# ── status ──────────────────────────────────────────────────────────────────


def _free_bytes() -> int:
    root = config.root()
    target = root if root.exists() else root.parent
    free = shutil.disk_usage(target).free
    return max(0, free - config.get_int("AE_MIN_FREE_MB", 1024) * 1024 * 1024)


@router.get("/status")
def status(who: Owner = Depends(auth.owner)):
    agents = {r.value: {"state": "unknown", "heartbeat_age_s": None, "address": None, "mode": None} for r in Role}
    with db.read() as rd:
        for row in rd.execute("SELECT * FROM workers"):
            age = (now() - parse_iso(row["heartbeat"])).total_seconds() if row["heartbeat"] else None
            agents[row["role"]] = {
                "state": "online" if age is not None and age < 45 else "stale",
                "heartbeat_age_s": round(age, 1) if age is not None else None,
                "address": f"…{row['address'][-6:]}" if row["address"] else None,
                "mode": row["mode"],
                "last_error": row["last_error"],
            }
    providers = {
        "openrouteservice": "configured" if config.get("ORS_API_KEY") else "radius_fallback",
        "band": "enabled" if config.get_bool("AE_BAND_ENABLED") else "disabled",
        "openai": "configured" if (config.get("OPENAI_KEY") or config.get("OPENAI_API_KEY")) else "off",
        "runware": "configured" if config.get("RUNWARE_API_KEY") else "off",
        "datasf": config.get("AE_HISTORY_SOURCE", "fixture"),
    }
    features = {
        "asi_delayed_send": config.get_bool("AE_ASI_DELAYED_SEND"),
        "asi_inline_images": config.get_bool("AE_ASI_INLINE_IMAGES"),
        "owner_https": bool(config.get("AE_OWNER_HTTPS_ORIGIN")),
    }
    return {"mode": config.get("AE_MODE", "replay"), "agents": agents, "providers": providers,
            "free_bytes": _free_bytes(), "features": features,
            "marketplace_agents": marketplace.status_summary()}


# ── events (SSE) ────────────────────────────────────────────────────────────


@router.get("/events")
async def event_stream(request: Request, after: int = Query(0, ge=0), who: Owner = Depends(auth.owner)):
    last = request.headers.get("last-event-id")
    start = int(last) if last and last.isdigit() else after
    session_token = request.cookies.get(auth.COOKIE)
    gen = events.stream(who.owner_id, session_token, start, request.is_disconnected)
    return StreamingResponse(gen, media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


# ── jobs ────────────────────────────────────────────────────────────────────


@router.get("/jobs/{job_id}")
def get_job(job_id: str, who: Owner = Depends(auth.owner)):
    with db.read() as rd:
        return jobs.get(rd, who.owner_id, job_id)


# ── media ───────────────────────────────────────────────────────────────────


@router.post("/media", status_code=201)
async def upload_media(file: UploadFile = File(...), purpose: str = Form("reference"),
                       who: Owner = Depends(auth.owner)):
    if purpose != "reference":
        raise ApiError(422, "validation_failed", "purpose must be reference.", fields={"purpose": "invalid"})
    limit = config.get_int("AE_MAX_UPLOAD_MB", 100) * 1024 * 1024
    data = await file.read(limit + 1)
    if len(data) > limit:
        raise ApiError(413, "too_large", "Photo is too large.")
    if _free_bytes() < len(data) * 2:
        raise ApiError(507, "insufficient_storage", "Not enough free disk on the demo host.")
    clean, mime, width, height = media.normalize_photo(data)
    staged = media.staging_dir() / f"{sha256_hex(clean)[:16]}-{os.getpid()}-{now().timestamp():.0f}"
    staged.write_bytes(clean)
    return media.put(staged, owner_id=who.owner_id, kind="photo", observed_at=None, time_basis="unknown",
                     redaction="original", mime=mime, width=width, height=height)


@router.get("/media/{media_id}")
def media_meta(media_id: str, who: Owner = Depends(auth.owner)):
    with db.read() as rd:
        return media.get(rd, who.owner_id, media_id)


@router.get("/media/{media_id}/content")
def media_content(media_id: str, request: Request, download: int = Query(0, ge=0, le=1),
                  who: Owner = Depends(auth.owner)):
    with db.read() as rd:
        meta = media.get(rd, who.owner_id, media_id)
        path = media.path(who.owner_id, media_id, rd)
    size = path.stat().st_size
    headers = {"Accept-Ranges": "bytes", "Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}
    if download:
        headers["Content-Disposition"] = f'attachment; filename="{media_id}{media.EXT.get(meta["mime"], "")}"'
    rng = media.parse_range(request.headers.get("range"), size)
    if rng is None:
        return FileResponse(path, media_type=meta["mime"], headers=headers)
    start, end = rng

    def chunks():
        with open(path, "rb") as f:
            f.seek(start)
            left = end - start + 1
            while left > 0:
                block = f.read(min(1 << 16, left))
                if not block:
                    return
                left -= len(block)
                yield block

    headers.update({"Content-Range": f"bytes {start}-{end}/{size}", "Content-Length": str(end - start + 1)})
    return StreamingResponse(chunks(), status_code=206, media_type=meta["mime"], headers=headers)


# ── areas ───────────────────────────────────────────────────────────────────


@router.post("/areas", status_code=202)
def request_area(body: AreaRequest, request: Request, who: Owner = Depends(auth.owner)):
    if body.case_id:
        raise ApiError(422, "validation_failed", "Case areas are requested by the recovery service.",
                       fields={"case_id": "not accepted here"})
    key = request.headers.get("idempotency-key", "")
    with db.tx() as tx:
        job = jobs.enqueue(
            tx, owner_id=who.owner_id, role="geo", kind="area.compute",
            payload={"origin": body.origin.model_dump(), "observed_at": body.observed_at},
            dedupe=f"area.preview:{key}",
        )
        events.emit(tx, owner_id=who.owner_id, name="job.queued", entity_id=job["id"],
                    data={"job_id": job["id"], "role": "geo", "kind": "area.compute"})
    return JSONResponse(job, status_code=202)


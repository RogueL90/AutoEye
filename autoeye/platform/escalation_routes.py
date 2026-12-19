"""A · Police escalation routes: owner-reviewed evidence packets for clips and incidents."""

from typing import Literal

from fastapi import APIRouter, Depends, Path, Query, Request
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import Field

from ..contracts import Strict
from ..core import auth, media
from ..core.auth import Owner
from . import escalation

router = APIRouter(tags=["police escalations"])

IncidentKind = Literal["break_in", "vehicle_theft", "attempted_break_in", "vandalism", "suspicious_activity"]
SourceType = Literal["car_watch", "incident", "sighting"]


class EscalationCreate(Strict):
    source_type: SourceType
    source_id: str = Field(min_length=1, max_length=128)
    incident_kind: IncidentKind | None = None
    vehicle_label: str | None = Field(default=None, max_length=100)
    vehicle_details: str | None = Field(default=None, max_length=300)
    plate: str | None = Field(default=None, max_length=32)
    owner_statement: str = Field(default="", max_length=2000)
    privacy_blur_background: bool = True


class EscalationUpdate(Strict):
    version: int = Field(ge=1)
    incident_kind: IncidentKind | None = None
    vehicle_label: str | None = Field(default=None, max_length=100)
    vehicle_details: str | None = Field(default=None, max_length=300)
    plate: str | None = Field(default=None, max_length=32)
    owner_statement: str | None = Field(default=None, max_length=2000)
    privacy_blur_background: bool | None = None


class EscalationBuild(Strict):
    version: int = Field(ge=1)
    reviewed: bool
    simulation_ack: bool = False


class EscalationSubmit(Strict):
    version: int = Field(ge=1)
    police_report_number: str = Field(min_length=1, max_length=80)


@router.get("/escalations")
def list_escalations(include_withdrawn: bool = Query(False), who: Owner = Depends(auth.owner)):
    return {
        "items": escalation.list_for(who.owner_id, include_withdrawn=include_withdrawn),
        "incident_kinds": escalation.INCIDENT_LABELS,
    }


@router.post("/escalations", status_code=201)
def create_escalation(body: EscalationCreate, who: Owner = Depends(auth.owner)):
    return escalation.create_escalation(who.owner_id, body)


@router.get("/escalations/{esc_id}")
def get_escalation(esc_id: str, who: Owner = Depends(auth.owner)):
    return escalation.get(who.owner_id, esc_id)


@router.patch("/escalations/{esc_id}")
def update_escalation(esc_id: str, body: EscalationUpdate, who: Owner = Depends(auth.owner)):
    return escalation.update_escalation(who.owner_id, esc_id, body)


@router.post("/escalations/{esc_id}/build")
def build_packet(esc_id: str, body: EscalationBuild, who: Owner = Depends(auth.owner)):
    return escalation.build_packet(who.owner_id, esc_id, body)


@router.post("/escalations/{esc_id}/submit")
def mark_submitted(esc_id: str, body: EscalationSubmit, who: Owner = Depends(auth.owner)):
    return escalation.mark_submitted(who.owner_id, esc_id, body)


@router.post("/escalations/{esc_id}/withdraw")
def withdraw(esc_id: str, who: Owner = Depends(auth.owner)):
    return escalation.withdraw(who.owner_id, esc_id)


@router.get("/escalations/{esc_id}/media/{slot}")
def get_media(
    esc_id: str,
    request: Request,
    slot: str = Path(pattern=r"^(before|incident|before_masked|incident_masked|clip)$"),
    who: Owner = Depends(auth.owner),
):
    path, mime = escalation.media_path(who.owner_id, esc_id, slot)
    size = path.stat().st_size
    headers = {
        "Accept-Ranges": "bytes",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }
    rng = media.parse_range(request.headers.get("range"), size)
    if rng is None:
        return FileResponse(path, media_type=mime, headers=headers)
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
    return StreamingResponse(chunks(), status_code=206, media_type=mime, headers=headers)


@router.get("/escalations/{esc_id}/packet")
def download_packet(esc_id: str, who: Owner = Depends(auth.owner)):
    path = escalation.packet_path(who.owner_id, esc_id)
    short = "".join(c for c in esc_id if c.isalnum())[:8] or "packet"
    return FileResponse(
        path,
        media_type="application/zip",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "Content-Disposition": f'attachment; filename="autoeye-police-packet-{short}.zip"',
        },
    )

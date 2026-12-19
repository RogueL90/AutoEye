"""A · Owner-reviewed police escalation packets for clips and incidents.

Supports escalating break-ins, theft, vandalism, or sightings discovered in:
  - Parking Guard live/simulated car watches (`car_watch`)
  - Recorded Parking Guard incidents (`incident`)
  - Vehicle Recovery sightings (`sighting`)

Product & safety boundary (Masterplan):
  - AutoEye NEVER contacts police automatically.
  - Every escalation requires explicit owner review and confirmation before
    building the downloadable tamper-evident evidence packet (ZIP with PDF
    report, JSON chain-of-custody manifest, CSV timeline, and clip/stills).
  - Simulated clips remain prominently labeled as SIMULATION throughout the UI,
    brief, PDF, and JSON manifest, and require explicit simulation acknowledgement.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import os
import shutil
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

from PIL import Image, ImageFilter, ImageOps
from reportlab.lib import colors
from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen.canvas import Canvas

from .. import config
from ..core import db, events, media
from ..core.errors import ApiError, not_found
from ..core.util import dumps, iso, loads, parse_iso, uid

log = logging.getLogger("autoeye.escalation")

INCIDENT_LABELS = {
    "break_in": "Break-in / Forced entry",
    "vehicle_theft": "Vehicle theft / Unauthorized movement",
    "attempted_break_in": "Attempted break-in / Tampering",
    "vandalism": "Vandalism / Vehicle damage",
    "suspicious_activity": "Suspicious activity / Sighting",
}

FLAG_LABELS = {
    "person_at_car": "Person at vehicle",
    "door_open": "Door open",
    "window_broken": "Window broken",
    "car_gone": "Vehicle gone from space",
}

JURISDICTIONS = {
    "nsw_police": {
        "code": "nsw_police",
        "name": "NSW Police Force",
        "region": "New South Wales, Australia",
        "emergency": "000",
        "emergency_note": "Call 000 (Triple Zero) immediately if a break-in or theft is happening right now.",
        "non_emergency": "131 444",
        "non_emergency_label": "Police Assistance Line (131 444)",
        "portal_url": "https://portal.police.nsw.gov.au/",
        "portal_label": "NSW Police Community Portal",
        "timezone": "Australia/Sydney",
    },
    "sfpd": {
        "code": "sfpd",
        "name": "San Francisco Police Department (SFPD)",
        "region": "San Francisco, California",
        "emergency": "911",
        "emergency_note": "Call 911 immediately if a break-in or theft is in progress.",
        "non_emergency": "(415) 553-0123",
        "non_emergency_label": "SFPD Non-Emergency ((415) 553-0123)",
        "portal_url": "https://www.sanfranciscopolice.org/get-service/police-reports",
        "portal_label": "SFPD Online Police Reporting",
        "timezone": "America/Los_Angeles",
    },
    "general": {
        "code": "general",
        "name": "Local Police Department",
        "region": "Local jurisdiction",
        "emergency": "911 / 000 / 112",
        "emergency_note": "Call your local emergency number immediately if a crime is in progress.",
        "non_emergency": "Local police non-emergency line",
        "non_emergency_label": "Local police non-emergency line",
        "portal_url": None,
        "portal_label": None,
        "timezone": "UTC",
    },
}

MEDIA_SLOTS = {
    "before": ("before.jpg", "image/jpeg"),
    "incident": ("incident.jpg", "image/jpeg"),
    "before_masked": ("before_masked.jpg", "image/jpeg"),
    "incident_masked": ("incident_masked.jpg", "image/jpeg"),
    "clip": ("clip.mp4", "video/mp4"),
}


def jurisdiction_for(lat: float | None, lon: float | None) -> dict:
    if lat is not None and lon is not None:
        if -38.0 <= lat <= -28.0 and 140.0 <= lon <= 154.0:
            return JURISDICTIONS["nsw_police"]
        if 37.65 <= lat <= 37.85 and -122.55 <= lon <= -122.30:
            return JURISDICTIONS["sfpd"]
    return JURISDICTIONS["general"]


def escalation_root() -> Path:
    return (config.root() / "escalations").resolve()


def folder(owner_id: str, esc_id: str) -> Path:
    path = escalation_root() / owner_id / esc_id
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def _sha256_file(path: Path) -> tuple[str, int]:
    h, size = hashlib.sha256(), 0
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
            size += len(chunk)
    return h.hexdigest(), size


def _safe_csv(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "-", "+", "@")):
        return "'" + value
    return value


def _format_local(ts: str | None, tz_name: str) -> str:
    if not ts:
        return "Time unknown"
    try:
        dt = parse_iso(ts).astimezone(ZoneInfo(tz_name))
        return dt.strftime("%Y-%m-%d %I:%M:%S %p %Z")
    except Exception:
        return ts


def _clean_jpeg(src: Path, dest: Path, max_side: int = 1920) -> bool:
    """Copy a still as an upright EXIF-stripped JPEG."""
    if not src.is_file():
        return False
    try:
        with Image.open(src) as img:
            clean = ImageOps.exif_transpose(img).convert("RGB")
            clean.info.clear()
            clean.thumbnail((max_side, max_side))
            tmp = dest.with_suffix(".tmp.jpg")
            clean.save(tmp, format="JPEG", quality=92)
            os.replace(tmp, dest)
        return True
    except Exception:
        log.warning("Could not normalize escalation still %s", src, exc_info=True)
        return False


def _blur_background(src: Path, dest: Path, roi: list[float] | None) -> bool:
    """Blur outside a padded box around the vehicle ROI to protect bystander privacy."""
    if not src.is_file() or not roi or len(roi) != 4:
        return False
    try:
        with Image.open(src) as img:
            base = img.convert("RGB")
            w, h = base.size
            x, y, bw, bh = roi
            # Keep generous context around the vehicle (e.g., person at door) sharp, blur surroundings.
            x0 = max(0, int((x - bw * 0.65) * w))
            y0 = max(0, int((y - bh * 0.85) * h))
            x1 = min(w, int((x + bw * 1.65) * w))
            y1 = min(h, int((y + bh * 1.45) * h))
            if x1 - x0 < 16 or y1 - y0 < 16:
                return False
            blurred = base.filter(ImageFilter.GaussianBlur(radius=max(10, min(w, h) // 36)))
            blurred.paste(base.crop((x0, y0, x1, y1)), (x0, y0))
            tmp = dest.with_suffix(".tmp.jpg")
            blurred.save(tmp, format="JPEG", quality=92)
            os.replace(tmp, dest)
        return True
    except Exception:
        log.warning("Could not generate background-blurred still for %s", src, exc_info=True)
        return False


def _copy_video(src: Path, dest: Path) -> bool:
    if not src.is_file():
        return False
    try:
        tmp = dest.with_suffix(".tmp.mp4")
        shutil.copyfile(src, tmp)
        os.replace(tmp, dest)
        return True
    except Exception:
        log.warning("Could not copy escalation clip %s", src, exc_info=True)
        return False


def _available_slots(owner_id: str, esc_id: str) -> dict[str, bool]:
    base = escalation_root() / owner_id / esc_id
    return {slot: (base / filename).is_file() for slot, (filename, _) in MEDIA_SLOTS.items()}


def format_brief(row) -> str:
    """Plain-text report brief ready to paste into an online police portal or read by phone."""
    jur = JURISDICTIONS.get(row["jurisdiction_code"], JURISDICTIONS["general"])
    kind_label = INCIDENT_LABELS.get(row["incident_kind"], row["incident_kind"])
    when = _format_local(row["observed_at"], jur["timezone"])
    coords = f"{row['lat']:.5f}, {row['lon']:.5f}" if row["lat"] is not None and row["lon"] is not None else "Unknown"
    flags = loads(row["ai_flags_json"], [])
    lines = []
    if row["simulated"]:
        lines.append("[SIMULATION — DEMO FOOTAGE ONLY — DO NOT SUBMIT TO REAL POLICE]")
    lines.extend([
        f"POLICE INCIDENT BRIEF (AutoEye Ref: {row['id'][:8].upper()})",
        f"Jurisdiction: {jur['name']}",
        f"Incident Type: {kind_label}",
        f"Observed Time: {when} (time basis: {row['time_basis']})",
        f"Location / Camera: {row['camera_name'] or row['camera_id'] or 'Unknown camera'} (GPS approx: {coords})",
    ])
    vehicle_bits = [b for b in (row["vehicle_label"], row["vehicle_details"]) if b]
    if vehicle_bits:
        lines.append(f"Vehicle: {' — '.join(vehicle_bits)}")
    if row["plate"]:
        lines.append(f"License Plate (owner reported): {row['plate']}")
    if row["owner_statement"]:
        lines.append(f"Owner Statement: {row['owner_statement'].strip()}")
    if row["ai_summary"]:
        flag_text = ", ".join(FLAG_LABELS.get(f, f) for f in flags)
        extra = f" [{flag_text}]" if flag_text else ""
        lines.append(f"Automated Camera Analysis (non-authoritative): {row['ai_summary'].strip()}{extra}")
    manifest = loads(row["media_manifest_json"], [])
    if manifest:
        files = ", ".join(f"{m['archive_path']} (sha256:{m['sha256'][:12]}…)" for m in manifest)
        lines.append(f"Attached Evidence Files: {files}")
    if row["police_report_number"]:
        lines.append(f"Police Report / Event Number: {row['police_report_number']}")
    lines.append("Note: Prepared by the vehicle owner via AutoEye. Verify all facts before filing.")
    return "\n".join(lines)


def wire(row) -> dict:
    slots = _available_slots(row["owner_id"], row["id"])
    jur = JURISDICTIONS.get(row["jurisdiction_code"], JURISDICTIONS["general"])
    return {
        "id": row["id"],
        "source_type": row["source_type"],
        "source_id": row["source_id"],
        "watch_id": row["watch_id"],
        "case_id": row["case_id"],
        "incident_kind": row["incident_kind"],
        "incident_label": INCIDENT_LABELS.get(row["incident_kind"], row["incident_kind"]),
        "camera_id": row["camera_id"],
        "camera_name": row["camera_name"],
        "point": {"lat": row["lat"], "lon": row["lon"]} if row["lat"] is not None and row["lon"] is not None else None,
        "observed_at": row["observed_at"],
        "time_basis": row["time_basis"],
        "vehicle_label": row["vehicle_label"],
        "vehicle_details": row["vehicle_details"],
        "plate": row["plate"],
        "owner_statement": row["owner_statement"],
        "ai_summary": row["ai_summary"],
        "ai_flags": loads(row["ai_flags_json"], []),
        "simulated": bool(row["simulated"]),
        "privacy_blur_background": bool(row["privacy_blur_background"]),
        "roi": loads(row["roi_json"]) if row["roi_json"] else None,
        "jurisdiction": jur,
        "state": row["state"],
        "owner_confirmed_at": row["owner_confirmed_at"],
        "police_report_number": row["police_report_number"],
        "submitted_at": row["submitted_at"],
        "packet_sha256": row["packet_sha256"],
        "packet_bytes": row["packet_bytes"],
        "media_manifest": loads(row["media_manifest_json"], []),
        "media": slots,
        "brief_text": format_brief(row),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "version": row["version"],
    }


def _row(conn, owner_id: str, esc_id: str):
    row = conn.execute(
        "SELECT * FROM police_escalations WHERE id=? AND owner_id=?", (esc_id, owner_id)
    ).fetchone()
    if row is None:
        raise not_found("Police escalation not found")
    return row


def list_for(owner_id: str, *, include_withdrawn: bool = False) -> list[dict]:
    with db.read() as rd:
        if include_withdrawn:
            rows = rd.execute(
                "SELECT * FROM police_escalations WHERE owner_id=? ORDER BY created_at DESC, id DESC",
                (owner_id,),
            ).fetchall()
        else:
            rows = rd.execute(
                "SELECT * FROM police_escalations WHERE owner_id=? AND state!='withdrawn' "
                "ORDER BY created_at DESC, id DESC",
                (owner_id,),
            ).fetchall()
    return [wire(r) for r in rows]


def get(owner_id: str, esc_id: str) -> dict:
    with db.read() as rd:
        return wire(_row(rd, owner_id, esc_id))


# ── source extraction ───────────────────────────────────────────────────────


def _resolve_car_watch(rd, owner_id: str, source_id: str) -> dict:
    from . import carsim, carwatch

    row = rd.execute(
        "SELECT * FROM car_watches WHERE id=? AND owner_id=?", (source_id, owner_id)
    ).fetchone()
    if row is None:
        raise not_found("Watched car not found")
    base = carwatch.folder(owner_id, source_id)
    sim = row["sim"] if "sim" in row.keys() else None
    alarm = row["alarm"] if "alarm" in row.keys() else None
    ai_review = loads(row["ai_review"]) if "ai_review" in row.keys() and row["ai_review"] else None
    ai_flags = [k for k in FLAG_LABELS if ai_review and ai_review.get(k) is True]
    clip_src = None
    if sim:
        try:
            clip_src = carsim.clip_path(sim)
        except Exception:
            clip_src = None
    if alarm == "break_in" or (ai_review and (ai_review.get("window_broken") or ai_review.get("door_open"))):
        default_kind = "break_in"
    elif row["state"] == "moved" or (ai_review and ai_review.get("car_gone")):
        default_kind = "vehicle_theft"
    elif sim:
        default_kind = "break_in"
    else:
        default_kind = "suspicious_activity"
    return {
        "watch_id": row["id"],
        "case_id": None,
        "incident_kind": default_kind,
        "camera_id": row["camera_id"],
        "camera_name": row["camera_name"],
        "lat": row["lat"],
        "lon": row["lon"],
        "observed_at": row["moved_at"] or row["last_frame_at"] or row["created_at"],
        "time_basis": "replay" if sim else "received",
        "vehicle_label": row["label"],
        "vehicle_details": None,
        "plate": None,
        "ai_summary": ai_review.get("summary") if ai_review else None,
        "ai_flags": ai_flags,
        "simulated": bool(sim),
        "roi": loads(row["roi_json"]),
        "before_path": base / "reference.jpg",
        "incident_path": base / "latest.jpg",
        "clip_path": clip_src,
    }


def _resolve_incident(rd, owner_id: str, source_id: str) -> dict:
    if not db.table_exists(rd, "incidents") or not db.table_exists(rd, "watches"):
        raise not_found("Recorded parking incident not found")
    row = rd.execute(
        """SELECT i.*, w.lot_id, w.space_id, w.camera_id, w.point_json, w.roi_json,
                  w.reference_media_id, w.vehicle_id, c.name AS camera_name
           FROM incidents i
           JOIN watches w ON w.id = i.watch_id
           LEFT JOIN cameras c ON c.id = w.camera_id
           WHERE i.id=? AND w.owner_id=? AND w.purge_requested=0""",
        (source_id, owner_id),
    ).fetchone()
    if row is None:
        raise not_found("Recorded parking incident not found")
    point = loads(row["point_json"], {})
    kind_map = {
        "departure": "vehicle_theft",
        "glass_change": "break_in",
        "impact": "break_in",
        "interaction": "attempted_break_in",
        "movement": "vehicle_theft",
    }
    clip_path = None
    if row["clip_id"]:
        try:
            clip_path = media.path(owner_id, row["clip_id"], rd)
        except ApiError:
            clip_path = None
    if clip_path is None:
        seg = rd.execute(
            """SELECT media_id FROM segments
               WHERE watch_id=? AND media_id IS NOT NULL AND start_ms<=? AND end_ms>?
               ORDER BY start_ms LIMIT 1""",
            (row["watch_id"], row["start_ms"], row["start_ms"]),
        ).fetchone()
        if seg:
            try:
                clip_path = media.path(owner_id, seg["media_id"], rd)
            except ApiError:
                clip_path = None
    before_path = None
    if row["reference_media_id"]:
        try:
            before_path = media.path(owner_id, row["reference_media_id"], rd)
        except ApiError:
            before_path = None
    incident_path = None
    if row["image_id"]:
        try:
            incident_path = media.path(owner_id, row["image_id"], rd)
        except ApiError:
            incident_path = None
    return {
        "watch_id": row["watch_id"],
        "case_id": None,
        "incident_kind": kind_map.get(row["kind"], "suspicious_activity"),
        "camera_id": row["camera_id"],
        "camera_name": row["camera_name"] or f"{row['lot_id']} · {row['space_id']}",
        "lat": point.get("lat"),
        "lon": point.get("lon"),
        "observed_at": row["observed_at"],
        "time_basis": "replay" if config.get("AE_MODE", "replay") == "replay" else "camera",
        "vehicle_label": f"Parked vehicle ({row['space_id']})",
        "vehicle_details": None,
        "plate": None,
        "ai_summary": row["reason"],
        "ai_flags": [row["kind"]],
        "simulated": config.get("AE_MODE", "replay") == "replay",
        "roi": loads(row["roi_json"]),
        "before_path": before_path,
        "incident_path": incident_path,
        "clip_path": clip_path,
    }


def _resolve_sighting(rd, owner_id: str, source_id: str) -> dict:
    if not db.table_exists(rd, "sightings") or not db.table_exists(rd, "cases"):
        raise not_found("Recovery sighting not found")
    row = rd.execute(
        """SELECT s.*, src.camera_id, src.kind AS source_kind, src.point_json, src.observed_at AS src_observed_at,
                  src.time_basis, src.media_id AS src_media_id,
                  c.origin_json, c.vehicle_id, c.report_number
           FROM sightings s
           JOIN sources src ON src.id = s.source_id
           JOIN cases c ON c.id = s.case_id
           WHERE s.id=? AND s.owner_id=?""",
        (source_id, owner_id),
    ).fetchone()
    if row is None:
        raise not_found("Recovery sighting not found")
    point = loads(row["point_json"], None) or loads(row["origin_json"], {})
    veh = rd.execute(
        "SELECT * FROM vehicles WHERE id=? AND owner_id=?", (row["vehicle_id"], owner_id)
    ).fetchone()
    before_path = None
    vehicle_label = None
    vehicle_details = None
    plate = None
    if veh:
        parts = [str(veh[k]) for k in ("year", "color", "make", "model", "body") if veh[k]]
        vehicle_label = " ".join(parts) or None
        feats = loads(veh["features_json"], [])
        vehicle_details = ", ".join(feats) if feats else None
        plate = veh["plate"]
        photo_ids = loads(veh["photo_ids_json"], [])
        if photo_ids:
            try:
                before_path = media.path(owner_id, photo_ids[0], rd)
            except ApiError:
                before_path = None
    incident_path = None
    try:
        incident_path = media.path(owner_id, row["frame_id"], rd)
    except ApiError:
        incident_path = None
    clip_path = None
    if row["clip_id"]:
        try:
            clip_path = media.path(owner_id, row["clip_id"], rd)
        except ApiError:
            clip_path = None
    if clip_path is None and row["src_media_id"]:
        try:
            m = rd.execute("SELECT mime FROM media WHERE id=? AND owner_id=?", (row["src_media_id"], owner_id)).fetchone()
            if m and m["mime"].startswith("video/"):
                clip_path = media.path(owner_id, row["src_media_id"], rd)
        except ApiError:
            clip_path = None
    matched = loads(row["matched_json"], [])
    conflicts = loads(row["conflicts_json"], [])
    summary_bits = []
    if row["score"] is not None:
        summary_bits.append(f"Similarity {row['score']}% ({row['known_weight']:g}/100 known).")
    if matched:
        summary_bits.append("Matched: " + ", ".join(matched) + ".")
    if conflicts:
        summary_bits.append("Conflicts: " + ", ".join(conflicts) + ".")
    return {
        "watch_id": None,
        "case_id": row["case_id"],
        "incident_kind": "vehicle_theft",
        "camera_id": row["camera_id"],
        "camera_name": row["camera_id"] or f"{row['source_kind']} footage",
        "lat": point.get("lat") if isinstance(point, dict) else None,
        "lon": point.get("lon") if isinstance(point, dict) else None,
        "observed_at": row["src_observed_at"] or row["created_at"],
        "time_basis": row["time_basis"] or "unknown",
        "vehicle_label": vehicle_label,
        "vehicle_details": vehicle_details,
        "plate": plate,
        "ai_summary": " ".join(summary_bits) or None,
        "ai_flags": matched[:6],
        "simulated": config.get("AE_MODE", "replay") == "replay",
        "roi": loads(row["bbox_json"]) if row["bbox_json"] else None,
        "before_path": before_path,
        "incident_path": incident_path,
        "clip_path": clip_path,
    }


# ── lifecycle mutations ─────────────────────────────────────────────────────


def create_escalation(owner_id: str, body) -> dict:
    with db.read() as rd:
        if body.source_type == "car_watch":
            src = _resolve_car_watch(rd, owner_id, body.source_id)
        elif body.source_type == "incident":
            src = _resolve_incident(rd, owner_id, body.source_id)
        elif body.source_type == "sighting":
            src = _resolve_sighting(rd, owner_id, body.source_id)
        else:
            raise ApiError(422, "invalid_source", "Unsupported escalation source.")

    esc_id, now = uid(), iso()
    dest = folder(owner_id, esc_id)
    roi = src.get("roi")

    if src.get("before_path") and _clean_jpeg(src["before_path"], dest / "before.jpg"):
        _blur_background(dest / "before.jpg", dest / "before_masked.jpg", roi)
    if src.get("incident_path") and _clean_jpeg(src["incident_path"], dest / "incident.jpg"):
        _blur_background(dest / "incident.jpg", dest / "incident_masked.jpg", roi)
    if src.get("clip_path"):
        _copy_video(src["clip_path"], dest / "clip.mp4")

    jur = jurisdiction_for(src.get("lat"), src.get("lon"))
    incident_kind = body.incident_kind or src["incident_kind"]
    vehicle_label = body.vehicle_label if body.vehicle_label is not None else src.get("vehicle_label")
    vehicle_details = body.vehicle_details if body.vehicle_details is not None else src.get("vehicle_details")
    plate = body.plate if body.plate is not None else src.get("plate")
    owner_statement = (body.owner_statement or "").strip()

    with db.tx() as tx:
        tx.execute(
            """INSERT INTO police_escalations(
                 id, owner_id, source_type, source_id, watch_id, case_id, incident_kind,
                 camera_id, camera_name, lat, lon, observed_at, time_basis,
                 vehicle_label, vehicle_details, plate, owner_statement,
                 ai_summary, ai_flags_json, simulated, privacy_blur_background, roi_json,
                 jurisdiction_code, state, created_at, updated_at
               ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'draft',?,?)""",
            (
                esc_id, owner_id, body.source_type, body.source_id, src.get("watch_id"), src.get("case_id"),
                incident_kind, src.get("camera_id"), src.get("camera_name"), src.get("lat"), src.get("lon"),
                src.get("observed_at"), src.get("time_basis", "unknown"),
                vehicle_label, vehicle_details, plate, owner_statement,
                src.get("ai_summary"), dumps(src.get("ai_flags") or []), int(bool(src.get("simulated"))),
                int(bool(body.privacy_blur_background)), dumps(roi) if roi else None,
                jur["code"], now, now,
            ),
        )
        events.emit(
            tx, owner_id=owner_id, name="escalation.updated", entity_id=esc_id,
            data={"id": esc_id, "state": "draft", "source_type": body.source_type, "source_id": body.source_id},
        )
        row = tx.execute("SELECT * FROM police_escalations WHERE id=?", (esc_id,)).fetchone()
    return wire(row)


def update_escalation(owner_id: str, esc_id: str, body) -> dict:
    with db.tx() as tx:
        row = _row(tx, owner_id, esc_id)
        if row["state"] == "withdrawn":
            raise ApiError(409, "withdrawn", "Withdrawn escalations cannot be edited.")
        if row["version"] != body.version:
            raise ApiError(409, "version_conflict", "Escalation was updated elsewhere. Refresh and try again.")
        updates = {}
        for field in ("incident_kind", "vehicle_label", "vehicle_details", "plate", "owner_statement"):
            val = getattr(body, field)
            if val is not None:
                updates[field] = val.strip() if isinstance(val, str) else val
        if body.privacy_blur_background is not None:
            updates["privacy_blur_background"] = int(bool(body.privacy_blur_background))
        if not updates:
            return wire(row)
        # Any change after packet build invalidates the prior packet approval.
        invalidate = row["state"] in ("ready", "submitted")
        if invalidate:
            updates["state"] = "draft"
            updates["owner_confirmed_at"] = None
            updates["packet_sha256"] = None
            updates["packet_bytes"] = None
            updates["media_manifest_json"] = "[]"
        updates["updated_at"] = iso()
        cols = ", ".join(f"{k}=?" for k in updates)
        tx.execute(
            f"UPDATE police_escalations SET {cols}, version=version+1 WHERE id=? AND owner_id=? AND version=?",
            (*updates.values(), esc_id, owner_id, body.version),
        )
        fresh = tx.execute("SELECT * FROM police_escalations WHERE id=?", (esc_id,)).fetchone()
        events.emit(
            tx, owner_id=owner_id, name="escalation.updated", entity_id=esc_id,
            data={"id": esc_id, "state": fresh["state"]},
        )
    if invalidate:
        (escalation_root() / owner_id / esc_id / "packet.zip").unlink(missing_ok=True)
    return wire(fresh)


# ── PDF & ZIP evidence packet builder ───────────────────────────────────────


def _build_pdf(row, manifest_items: list[dict]) -> bytes:
    jur = JURISDICTIONS.get(row["jurisdiction_code"], JURISDICTIONS["general"])
    kind_label = INCIDENT_LABELS.get(row["incident_kind"], row["incident_kind"])
    when = _format_local(row["observed_at"], jur["timezone"])
    coords = f"{row['lat']:.5f}, {row['lon']:.5f}" if row["lat"] is not None and row["lon"] is not None else "Unknown"

    buf = io.BytesIO()
    doc = Canvas(buf, pagesize=(612, 792))
    width, height = 612, 792
    y = height - 48

    def ensure_space(needed: int = 36):
        nonlocal y
        if y < needed + 48:
            doc.showPage()
            y = height - 48

    def heading(title: str):
        nonlocal y
        ensure_space(40)
        y -= 8
        doc.setFillColor(colors.HexColor("#1e293b"))
        doc.setFont("Helvetica-Bold", 11)
        doc.drawString(48, y, title.upper())
        y -= 4
        doc.setStrokeColor(colors.HexColor("#cbd5e1"))
        doc.line(48, y, width - 48, y)
        y -= 14

    def body_line(text: str, bold_prefix: str | None = None):
        nonlocal y
        full = f"{bold_prefix}: {text}" if bold_prefix else str(text)
        doc.setFillColor(colors.HexColor("#0f172a"))
        for part in simpleSplit(full, "Helvetica", 10, width - 96):
            ensure_space(20)
            doc.setFont("Helvetica", 10)
            doc.drawString(48, y, part)
            y -= 14

    # Header banner
    doc.setFillColor(colors.HexColor("#0f172a"))
    doc.rect(0, height - 78, width, 78, stroke=0, fill=1)
    doc.setFillColor(colors.white)
    doc.setFont("Helvetica-Bold", 16)
    doc.drawString(48, height - 40, "AutoEye — Police Evidence Packet")
    doc.setFont("Helvetica", 9.5)
    doc.drawString(48, height - 58, f"Escalation ID: {row['id']}  |  Generated: {iso()}")
    y = height - 96

    if row["simulated"]:
        doc.setFillColor(colors.HexColor("#fef3c7"))
        doc.setStrokeColor(colors.HexColor("#d97706"))
        doc.rect(48, y - 24, width - 96, 28, stroke=1, fill=1)
        doc.setFillColor(colors.HexColor("#92400e"))
        doc.setFont("Helvetica-Bold", 10)
        doc.drawString(58, y - 14, "SIMULATION — DEMO FOOTAGE ONLY. DO NOT SUBMIT TO REAL LAW ENFORCEMENT.")
        y -= 38

    heading("Incident Summary")
    body_line(kind_label, "Incident Type")
    body_line(f"{when} (UTC: {row['observed_at'] or 'unknown'}, time basis: {row['time_basis']})", "Observed Time")
    body_line(row["camera_name"] or row["camera_id"] or "Unknown camera", "Camera / Source")
    body_line(f"{coords} (approximate camera location)", "Coordinates")
    body_line(f"{row['source_type']} / {row['source_id']}", "Source Reference")
    if row["police_report_number"]:
        body_line(row["police_report_number"], "Police Report / Event Number")

    heading("Vehicle Details")
    body_line(row["vehicle_label"] or "Not specified", "Vehicle Label")
    body_line(row["vehicle_details"] or "Not specified", "Description / Marks")
    body_line(row["plate"] or "Not provided", "License Plate (Owner Reported)")

    heading("Owner Statement")
    body_line(row["owner_statement"] or "(No additional owner statement provided.)")

    if row["ai_summary"]:
        heading("Automated Camera Analysis (Non-Authoritative)")
        flags = loads(row["ai_flags_json"], [])
        body_line(row["ai_summary"])
        if flags:
            body_line(", ".join(FLAG_LABELS.get(f, f) for f in flags), "Automated Flags")
        body_line("Disclaimer: Automated analysis of camera imagery is assistive only and not a legal determination.")

    heading("Jurisdiction & Filing Guidance")
    body_line(jur["name"], "Jurisdiction")
    body_line(jur["emergency_note"], "Emergency")
    body_line(jur["non_emergency_label"], "Non-Emergency")
    if jur["portal_url"]:
        body_line(f"{jur['portal_label']} — {jur['portal_url']}", "Online Reporting")

    heading("Attached Evidence & Chain of Custody (SHA-256)")
    privacy_note = (
        "Background outside vehicle ROI blurred on stills for bystander privacy; original EXIF metadata stripped."
        if row["privacy_blur_background"]
        else "EXIF metadata stripped; unblurred stills included at owner request."
    )
    body_line(privacy_note, "Privacy Handling")
    for item in manifest_items:
        body_line(
            f"{item['archive_path']}  ({item['bytes']} bytes, {item['mime']})  SHA-256: {item['sha256']}"
        )

    heading("Owner Verification & Disclaimer")
    body_line(
        "This packet was reviewed and generated by the vehicle owner using AutoEye. "
        "AutoEye does not automatically contact police or file reports. Locations are approximate."
    )
    body_line(row["owner_confirmed_at"] or iso(), "Owner Review Confirmed (UTC)")

    doc.save()
    return buf.getvalue()


def build_packet(owner_id: str, esc_id: str, body) -> dict:
    if not body.reviewed:
        raise ApiError(422, "review_required", "Confirm you reviewed the clip and details before building the packet.")
    with db.read() as rd:
        row = _row(rd, owner_id, esc_id)
    if row["state"] == "withdrawn":
        raise ApiError(409, "withdrawn", "This escalation has been withdrawn.")
    if row["version"] != body.version:
        raise ApiError(409, "version_conflict", "Escalation changed. Refresh and review again before building.")
    if row["simulated"] and not body.simulation_ack:
        raise ApiError(
            422,
            "simulation_ack_required",
            "Acknowledge that this is a demo simulation clip before building a sample packet.",
        )

    base = folder(owner_id, esc_id)
    blur = bool(row["privacy_blur_background"])
    attachments: list[tuple[str, Path, str, str]] = []
    if (base / "clip.mp4").is_file():
        attachments.append(("media/clip.mp4", base / "clip.mp4", "video/mp4", "incident_clip"))
    before_file = (base / "before_masked.jpg") if (blur and (base / "before_masked.jpg").is_file()) else (base / "before.jpg")
    if before_file.is_file():
        attachments.append(("media/before.jpg", before_file, "image/jpeg", "reference_frame"))
    incident_file = (base / "incident_masked.jpg") if (blur and (base / "incident_masked.jpg").is_file()) else (base / "incident.jpg")
    if incident_file.is_file():
        attachments.append(("media/incident.jpg", incident_file, "image/jpeg", "incident_frame"))

    if not attachments:
        raise ApiError(409, "no_media", "No evidence clip or frames are available to package.")

    manifest_items = []
    for arc_name, path, mime, role in attachments:
        sha, size = _sha256_file(path)
        manifest_items.append({
            "role": role,
            "archive_path": arc_name,
            "mime": mime,
            "bytes": size,
            "sha256": sha,
            "background_blurred": bool(blur and path.name.endswith("_masked.jpg")),
        })

    confirmed_at = iso()
    row_dict = dict(row)
    row_dict["owner_confirmed_at"] = confirmed_at
    row_dict["media_manifest_json"] = dumps(manifest_items)

    pdf_bytes = _build_pdf(row_dict, manifest_items)
    jur = JURISDICTIONS.get(row["jurisdiction_code"], JURISDICTIONS["general"])

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(["role", "archive_path", "observed_at_utc", "time_basis", "camera", "lat", "lon", "sha256"])
    for item in manifest_items:
        writer.writerow([
            _safe_csv(item["role"]),
            _safe_csv(item["archive_path"]),
            _safe_csv(row["observed_at"]),
            _safe_csv(row["time_basis"]),
            _safe_csv(row["camera_name"] or row["camera_id"]),
            row["lat"],
            row["lon"],
            item["sha256"],
        ])

    report_json = {
        "schema": "autoeye.police_escalation.v1",
        "escalation_id": row["id"],
        "generated_at": confirmed_at,
        "simulated": bool(row["simulated"]),
        "incident": {
            "kind": row["incident_kind"],
            "label": INCIDENT_LABELS.get(row["incident_kind"], row["incident_kind"]),
            "source_type": row["source_type"],
            "source_id": row["source_id"],
            "observed_at": row["observed_at"],
            "time_basis": row["time_basis"],
            "camera_id": row["camera_id"],
            "camera_name": row["camera_name"],
            "point": {"lat": row["lat"], "lon": row["lon"]} if row["lat"] is not None and row["lon"] is not None else None,
            "roi": loads(row["roi_json"]) if row["roi_json"] else None,
        },
        "vehicle": {
            "label": row["vehicle_label"],
            "details": row["vehicle_details"],
            "plate": row["plate"],
        },
        "owner_statement": row["owner_statement"],
        "automated_analysis": {
            "summary": row["ai_summary"],
            "flags": loads(row["ai_flags_json"], []),
            "non_authoritative": True,
        },
        "jurisdiction": jur,
        "privacy": {
            "exif_stripped": True,
            "background_blurred": blur,
        },
        "owner_confirmed_at": confirmed_at,
        "police_report_number": row["police_report_number"],
        "files": manifest_items,
        "disclaimer": "Prepared by the vehicle owner with AutoEye. Downloading does not file a police report.",
    }

    tmp_zip = base / "packet.tmp.zip"
    final_zip = base / "packet.zip"
    with zipfile.ZipFile(tmp_zip, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("police-report.pdf", pdf_bytes)
        zf.writestr("incident.json", json.dumps(report_json, indent=2))
        zf.writestr("timeline.csv", csv_buf.getvalue())
        for arc_name, path, _, _ in attachments:
            # Store MP4 without re-compression so playback/extraction is fast and clean.
            comp = zipfile.ZIP_STORED if arc_name.endswith(".mp4") else zipfile.ZIP_DEFLATED
            zf.write(path, arcname=arc_name, compress_type=comp)
    with zipfile.ZipFile(tmp_zip) as zf:
        if zf.testzip() is not None:
            tmp_zip.unlink(missing_ok=True)
            raise ApiError(500, "packet_corrupt", "Failed to verify evidence packet integrity.")
    os.replace(tmp_zip, final_zip)
    packet_sha, packet_bytes = _sha256_file(final_zip)

    with db.tx() as tx:
        cur = _row(tx, owner_id, esc_id)
        if cur["version"] != body.version:
            final_zip.unlink(missing_ok=True)
            raise ApiError(409, "version_conflict", "Escalation changed while building packet. Refresh and retry.")
        tx.execute(
            """UPDATE police_escalations
               SET state='ready', owner_confirmed_at=?, packet_sha256=?, packet_bytes=?,
                   media_manifest_json=?, updated_at=?, version=version+1
               WHERE id=? AND owner_id=? AND version=?""",
            (confirmed_at, packet_sha, packet_bytes, dumps(manifest_items), confirmed_at, esc_id, owner_id, body.version),
        )
        fresh = tx.execute("SELECT * FROM police_escalations WHERE id=?", (esc_id,)).fetchone()
        from . import delivery

        delivery.stage_alert(
            tx,
            owner_id,
            {
                "kind": "police_escalation",
                "ref_id": esc_id,
                "watch_id": fresh["watch_id"],
                "case_id": fresh["case_id"],
                "escalation_id": esc_id,
                "observed_at": fresh["observed_at"] or confirmed_at,
                "time_basis": fresh["time_basis"],
                "camera": fresh["camera_name"] or fresh["camera_id"],
                "label": fresh["vehicle_label"],
                "incident_kind": fresh["incident_kind"],
                "jurisdiction_name": jur["name"],
                "simulated": bool(fresh["simulated"]),
                "revision": fresh["version"],
            },
        )
        events.emit(
            tx, owner_id=owner_id, name="escalation.updated", entity_id=esc_id,
            data={"id": esc_id, "state": "ready", "packet_bytes": packet_bytes},
        )
    return wire(fresh)


def mark_submitted(owner_id: str, esc_id: str, body) -> dict:
    with db.tx() as tx:
        row = _row(tx, owner_id, esc_id)
        if row["state"] not in ("ready", "submitted"):
            raise ApiError(409, "packet_not_ready", "Build and review the police packet before logging a report number.")
        if row["version"] != body.version:
            raise ApiError(409, "version_conflict", "Escalation changed. Refresh and try again.")
        ts = iso()
        tx.execute(
            """UPDATE police_escalations
               SET state='submitted', police_report_number=?, submitted_at=?, updated_at=?, version=version+1
               WHERE id=? AND owner_id=? AND version=?""",
            (body.police_report_number.strip(), ts, ts, esc_id, owner_id, body.version),
        )
        fresh = tx.execute("SELECT * FROM police_escalations WHERE id=?", (esc_id,)).fetchone()
        events.emit(
            tx, owner_id=owner_id, name="escalation.updated", entity_id=esc_id,
            data={"id": esc_id, "state": "submitted", "police_report_number": fresh["police_report_number"]},
        )
    return wire(fresh)


def withdraw(owner_id: str, esc_id: str) -> dict:
    with db.tx() as tx:
        row = _row(tx, owner_id, esc_id)
        ts = iso()
        tx.execute(
            """UPDATE police_escalations
               SET state='withdrawn', packet_sha256=NULL, packet_bytes=NULL, updated_at=?, version=version+1
               WHERE id=? AND owner_id=?""",
            (ts, esc_id, owner_id),
        )
        fresh = tx.execute("SELECT * FROM police_escalations WHERE id=?", (esc_id,)).fetchone()
        events.emit(
            tx, owner_id=owner_id, name="escalation.updated", entity_id=esc_id,
            data={"id": esc_id, "state": "withdrawn"},
        )
    (escalation_root() / owner_id / esc_id / "packet.zip").unlink(missing_ok=True)
    return wire(fresh)


# ── media & packet reads ────────────────────────────────────────────────────


def media_path(owner_id: str, esc_id: str, slot: str) -> tuple[Path, str]:
    if slot not in MEDIA_SLOTS:
        raise not_found("Media slot not found")
    with db.read() as rd:
        _row(rd, owner_id, esc_id)
    filename, mime = MEDIA_SLOTS[slot]
    root = escalation_root()
    resolved = (root / owner_id / esc_id / filename).resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise not_found("Media not available for this escalation")
    return resolved, mime


def packet_path(owner_id: str, esc_id: str) -> Path:
    with db.read() as rd:
        row = _row(rd, owner_id, esc_id)
    if row["state"] not in ("ready", "submitted") or not row["packet_sha256"]:
        raise ApiError(409, "packet_unavailable", "Packet is not ready for download.")
    root = escalation_root()
    resolved = (root / owner_id / esc_id / "packet.zip").resolve()
    if not resolved.is_relative_to(root) or not resolved.is_file():
        raise not_found("Packet file missing; rebuild the packet.")
    actual_sha, _ = _sha256_file(resolved)
    if actual_sha != row["packet_sha256"]:
        raise ApiError(409, "packet_modified", "Packet integrity check failed; rebuild the packet.")
    return resolved

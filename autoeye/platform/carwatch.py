"""A · Watch one car that the owner marked in a public camera picture.

The owner draws a box around a parked car. The current camera picture becomes the
reference. A background checker fetches each new picture and looks for the boxed
patch near where it was (OpenCV normalised template matching). Two new pictures
in a row without a match flip the watch to `moved` and queue an ASI:One alert.

Public cameras publish stills every few minutes, so this answers "is my car still
there?", not frame-by-frame tracking. Pictures come from the local camera service
that ships with God's Eye View (`/api/cctv/frame/<id>`), set by AE_CCTV_URL.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from pathlib import Path
from urllib.parse import quote

import cv2
import httpx
import numpy as np

from .. import config
from ..core import db, events
from ..core.errors import ApiError, not_found
from ..core.util import dumps, iso, loads, uid

log = logging.getLogger("autoeye.carwatch")

PRESENT = 0.55  # match at or above: the car is there
GONE = 0.40  # match below: the car is not where it was
GONE_CHECKS = 2  # new pictures in a row below GONE (or disturbed) before alerting
DISTURBED = 0.012  # share of the car box that changed sharply: someone or something is at the car
LOCAL_OVER_GLOBAL = 8  # ...and the change must be concentrated at the car, not the whole picture (rain, light)
ACTIVE = ("watching", "moved", "offline")


def poll_seconds() -> int:
    return max(5, config.get_int("AE_CARWATCH_POLL_SECONDS", 20))


def cctv_base() -> str:
    return config.get("AE_CCTV_URL", "http://localhost:4173").rstrip("/")


def folder(owner_id: str, watch_id: str) -> Path:
    path = config.root() / "carwatch" / owner_id / watch_id
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


# ── pictures ────────────────────────────────────────────────────────────────


async def fetch_frame(camera_id: str) -> tuple[bytes, np.ndarray] | None:
    """Latest camera picture as (bytes, BGR image); None when the camera is offline."""
    url = f"{cctv_base()}/api/cctv/frame/{quote(camera_id, safe='')}"
    try:
        async with httpx.AsyncClient(timeout=20) as client:
            r = await client.get(url, headers={"Accept": "image/*"})
    except httpx.HTTPError:
        return None
    kind = r.headers.get("content-type", "")
    if r.status_code != 200 or not (kind.startswith("image/jpeg") or kind.startswith("image/png")):
        return None  # includes the service's SVG "unavailable" placeholder
    image = cv2.imdecode(np.frombuffer(r.content, np.uint8), cv2.IMREAD_COLOR)
    if image is None or min(image.shape[:2]) < 60:
        return None
    return r.content, image


def _box(roi, w, h):
    x, y, bw, bh = roi
    x0, y0 = int(x * w), int(y * h)
    x1, y1 = max(x0 + 8, int((x + bw) * w)), max(y0 + 8, int((y + bh) * h))
    return max(0, x0), max(0, y0), min(w, x1), min(h, y1)


def match(reference: np.ndarray, current: np.ndarray, roi) -> float:
    """Best normalised correlation of the reference patch inside a padded window of the new picture."""
    h, w = reference.shape[:2]
    if current.shape[:2] != (h, w):
        current = cv2.resize(current, (w, h), interpolation=cv2.INTER_AREA)
    a = cv2.GaussianBlur(cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    b = cv2.GaussianBlur(cv2.cvtColor(current, cv2.COLOR_BGR2GRAY), (3, 3), 0)
    x0, y0, x1, y1 = _box(roi, w, h)
    template = a[y0:y1, x0:x1]
    px, py = max(4, (x1 - x0) // 4), max(4, (y1 - y0) // 4)
    window = b[max(0, y0 - py):min(h, y1 + py), max(0, x0 - px):min(w, x1 + px)]
    if template.size == 0 or window.shape[0] < template.shape[0] or window.shape[1] < template.shape[1]:
        return 0.0
    result = cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED)
    return float(np.nan_to_num(result.max(), nan=0.0))


def disturbance(reference: np.ndarray, current: np.ndarray, roi) -> tuple[float, float]:
    """Share of the car box that changed sharply, and the same share for the whole picture.

    The new picture is first aligned on the car (best template offset), so a camera
    that shifts by a few pixels does not count as a change.
    """
    h, w = reference.shape[:2]
    if current.shape[:2] != (h, w):
        current = cv2.resize(current, (w, h), interpolation=cv2.INTER_AREA)
    a = cv2.GaussianBlur(cv2.cvtColor(reference, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    b = cv2.GaussianBlur(cv2.cvtColor(current, cv2.COLOR_BGR2GRAY), (5, 5), 0)
    x0, y0, x1, y1 = _box(roi, w, h)
    px, py = max(4, (x1 - x0) // 4), max(4, (y1 - y0) // 4)
    wx0, wy0 = max(0, x0 - px), max(0, y0 - py)
    window = b[wy0:min(h, y1 + py), wx0:min(w, x1 + px)]
    template = a[y0:y1, x0:x1]
    dx = dy = 0
    if template.size and window.shape[0] >= template.shape[0] and window.shape[1] >= template.shape[1]:
        _, _, _, (bx, by) = cv2.minMaxLoc(cv2.matchTemplate(window, template, cv2.TM_CCOEFF_NORMED))
        dx, dy = wx0 + bx - x0, wy0 + by - y0
    here = b[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
    if here.shape != template.shape:
        here = b[y0:y1, x0:x1]
    local = float((np.abs(here.astype(np.int16) - template.astype(np.int16)) > 30).mean())
    overall = float((np.abs(b.astype(np.int16) - a.astype(np.int16)) > 30).mean())
    return local, overall


def is_disturbed(reference: np.ndarray, current: np.ndarray, roi) -> bool:
    local, overall = disturbance(reference, current, roi)
    return local >= DISTURBED and local >= LOCAL_OVER_GLOBAL * max(overall, 1e-4)


# ── records ─────────────────────────────────────────────────────────────────


def wire(row) -> dict:
    return {
        "id": row["id"], "camera_id": row["camera_id"], "camera_name": row["camera_name"],
        "point": {"lat": row["lat"], "lon": row["lon"]} if row["lat"] is not None else None,
        "roi": loads(row["roi_json"]), "frame": {"w": row["frame_w"], "h": row["frame_h"]},
        "label": row["label"], "state": row["state"],
        "score": None if row["score"] is None else round(row["score"], 3), "misses": row["misses"],
        "last_frame_at": row["last_frame_at"], "last_checked_at": row["last_checked_at"],
        "moved_at": row["moved_at"], "created_at": row["created_at"], "version": row["version"],
        "sim": row["sim"] if "sim" in row.keys() else None,
        "alarm": row["alarm"] if "alarm" in row.keys() else None,
    }


def _row(rd, owner_id, watch_id):
    row = rd.execute("SELECT * FROM car_watches WHERE id=? AND owner_id=?", (watch_id, owner_id)).fetchone()
    if row is None:
        raise not_found("Car watch not found")
    return row


def list_for(owner_id: str) -> list[dict]:
    with db.read() as rd:
        rows = rd.execute("SELECT * FROM car_watches WHERE owner_id=? AND state!='stopped' "
                          "ORDER BY created_at DESC", (owner_id,)).fetchall()
    return [wire(r) for r in rows]


def get(owner_id: str, watch_id: str) -> dict:
    with db.read() as rd:
        return wire(_row(rd, owner_id, watch_id))


def image_path(owner_id: str, watch_id: str, kind: str) -> Path:
    with db.read() as rd:
        _row(rd, owner_id, watch_id)
    path = folder(owner_id, watch_id) / f"{kind}.jpg"
    if not path.is_file():
        raise not_found("No picture yet")
    return path


async def create(owner_id: str, body) -> dict:
    frame = await fetch_frame(body.camera_id)
    if frame is None:
        raise ApiError(503, "camera_offline", "This camera is not sending a picture right now. Try another one.",
                       retryable=True)
    raw, image = frame
    x, y, w, h = body.roi
    if w * image.shape[1] < 12 or h * image.shape[0] < 12:
        raise ApiError(422, "box_too_small", "Draw a slightly bigger box around the car.")
    watch_id, now = uid(), iso()
    base = folder(owner_id, watch_id)
    (base / "reference.jpg").write_bytes(raw)
    (base / "latest.jpg").write_bytes(raw)
    with db.tx() as tx:
        active = tx.execute("SELECT count(*) FROM car_watches WHERE owner_id=? AND state!='stopped'",
                            (owner_id,)).fetchone()[0]
        if active >= 12:
            raise ApiError(409, "too_many_watches", "Stop a watched car before adding another (12 at most).")
        tx.execute(
            "INSERT INTO car_watches(id, owner_id, camera_id, camera_name, lat, lon, roi_json, frame_w, frame_h, label, "
            "state, score, last_hash, last_frame_at, last_checked_at, created_at, updated_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?, 'watching', 1.0, ?,?,?,?,?)",
            (watch_id, owner_id, body.camera_id, body.camera_name, body.lat, body.lon, dumps(list(body.roi)),
             image.shape[1], image.shape[0], body.label, hashlib.sha256(raw).hexdigest(), now, now, now, now),
        )
        events.emit(tx, owner_id=owner_id, name="car_watch.updated", entity_id=watch_id,
                    data={"id": watch_id, "state": "watching"})
        return wire(tx.execute("SELECT * FROM car_watches WHERE id=?", (watch_id,)).fetchone())


def stop(owner_id: str, watch_id: str) -> dict:
    with db.tx() as tx:
        _row(tx, owner_id, watch_id)
        tx.execute("UPDATE car_watches SET state='stopped', updated_at=?, version=version+1 WHERE id=?",
                   (iso(), watch_id))
        events.emit(tx, owner_id=owner_id, name="car_watch.updated", entity_id=watch_id,
                    data={"id": watch_id, "state": "stopped"})
        return wire(tx.execute("SELECT * FROM car_watches WHERE id=?", (watch_id,)).fetchone())


# ── checking ────────────────────────────────────────────────────────────────


def _alert(tx, row, score: float, cause: str) -> None:
    from . import delivery

    sim = row["sim"] if "sim" in row.keys() else None
    delivery.stage_alert(tx, row["owner_id"], {
        "kind": "car_break_in" if cause == "break_in" else "car_moved", "simulated": bool(sim), "ref_id": row["id"], "watch_id": row["id"], "observed_at": iso(),
        "time_basis": "received", "camera": row["camera_name"], "label": row["label"], "score": score,
    })


async def check(owner_id: str, watch_id: str, force: bool = False) -> dict:
    with db.read() as rd:
        row = _row(rd, owner_id, watch_id)
    if row["state"] not in ACTIVE:
        return wire(row)
    sim = row["sim"] if "sim" in row.keys() else None
    if sim:
        from . import carsim

        try:
            frame = carsim.frame_for(watch_id, sim)
        except Exception:
            frame = None
    else:
        frame = await fetch_frame(row["camera_id"])
    now = iso()
    with db.tx() as tx:
        row = _row(tx, owner_id, watch_id)
        if row["state"] not in ACTIVE:
            return wire(row)
        if frame is None:
            state = "moved" if row["state"] == "moved" else "offline"
            tx.execute("UPDATE car_watches SET state=?, last_checked_at=?, updated_at=? WHERE id=?",
                       (state, now, now, watch_id))
        else:
            raw, image = frame
            digest = hashlib.sha256(raw).hexdigest()
            if digest == row["last_hash"] and not force and row["state"] != "offline":
                tx.execute("UPDATE car_watches SET last_checked_at=? WHERE id=?", (now, watch_id))
                return wire(tx.execute("SELECT * FROM car_watches WHERE id=?", (watch_id,)).fetchone())
            base = folder(owner_id, watch_id)
            reference = cv2.imread(str(base / "reference.jpg"), cv2.IMREAD_COLOR)
            (base / "latest.jpg").write_bytes(raw)
            roi = loads(row["roi_json"])
            score = match(reference, image, roi) if reference is not None else 0.0
            disturbed = reference is not None and score >= GONE and is_disturbed(reference, image, roi)
            misses, state, moved_at = row["misses"], row["state"], row["moved_at"]
            alarm = row["alarm"] if "alarm" in row.keys() else None
            if score < GONE or disturbed:
                misses += 1
                if misses >= GONE_CHECKS and state != "moved":
                    alarm = "break_in" if disturbed else "moved"
                    state, moved_at = "moved", now
                    _alert(tx, row, score, alarm)
                elif state == "offline":
                    state = "watching"
            elif score >= PRESENT:
                misses, state, alarm = 0, "watching", None
            elif state == "offline":
                state = "watching"
            tx.execute(
                "UPDATE car_watches SET state=?, score=?, misses=?, last_hash=?, last_frame_at=?, last_checked_at=?, "
                "moved_at=?, alarm=?, updated_at=?, version=version+1 WHERE id=?",
                (state, score, misses, digest, now, now, moved_at, alarm, now, watch_id),
            )
        fresh = tx.execute("SELECT * FROM car_watches WHERE id=?", (watch_id,)).fetchone()
        if fresh["state"] != row["state"] or frame is not None:
            events.emit(tx, owner_id=owner_id, name="car_watch.updated", entity_id=watch_id,
                        data={"id": watch_id, "state": fresh["state"], "score": fresh["score"]})
        return wire(fresh)


async def check_due() -> int:
    if not db.db_path().exists():
        return 0
    cutoff_s = poll_seconds() - 1
    with db.read() as rd:
        if not db.table_exists(rd, "car_watches"):
            return 0
        rows = rd.execute("SELECT id, owner_id, last_checked_at FROM car_watches WHERE state IN "
                          "('watching','moved','offline') AND sim IS NULL ORDER BY last_checked_at").fetchall()
    from ..core.util import now, parse_iso

    done = 0
    for r in rows:
        if r["last_checked_at"] and (now() - parse_iso(r["last_checked_at"])).total_seconds() < cutoff_s:
            continue
        try:
            await check(r["owner_id"], r["id"])
            done += 1
        except Exception:  # one bad camera must not stop the others
            log.exception("car watch %s check failed", r["id"])
    return done


async def run(stop_event: asyncio.Event) -> None:
    log.info("car watch checker running every %ss against %s", poll_seconds(), cctv_base())
    while not stop_event.is_set():
        try:
            await check_due()
        except Exception:
            log.exception("car watch sweep failed")
        try:
            await asyncio.wait_for(stop_event.wait(), timeout=poll_seconds())
        except asyncio.TimeoutError:
            pass

"""Owner-only parking API. The shell supplies session, CSRF and idempotency middleware."""

import base64
import hashlib
from typing import Annotated, Literal
import os

from autoeye.core import auth, db, events
from fastapi import APIRouter, Depends, Query, Request, Response
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import catalog, coverage, history, layers, read, service, sources, work
from .common import (
    FINISHED,
    SPEEDS,
    dumps,
    elapsed,
    problem,
    require,
    stamp,
    storage_left,
    uid,
    valid_roi,
)

router = APIRouter(tags=["parking"])


def owner_context(who=Depends(auth.owner)):
    return who if isinstance(who, str) else who.owner_id


Owner = Annotated[str, Depends(owner_context)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Start(Strict):
    lot_id: str = Field(min_length=1, max_length=128)
    space_id: str = Field(min_length=1, max_length=128)
    camera_id: str = Field(min_length=1, max_length=128)
    vehicle_id: str | None = Field(default=None, min_length=1, max_length=128)
    roi: list[float] = Field(min_length=4, max_length=4)
    recording_ack: bool

    @field_validator("roi")
    @classmethod
    def in_frame(cls, roi):
        if not valid_roi(roi) or min(roi[2:]) < 0.02:
            raise ValueError("Select a valid rectangle inside the camera frame")
        return roi


class Rendition(Strict):
    speed: int
    from_ms: int = Field(default=0, ge=0)
    to_ms: int | None = Field(default=None, gt=0)

    @field_validator("speed")
    @classmethod
    def allowed(cls, speed):
        if speed not in SPEEDS:
            raise ValueError("Choose 1, 2, 4, 8, 16 or 32")
        return speed


class Review(Strict):
    state: Literal["reviewed", "dismissed"]
    version: int = Field(ge=1)


class Page(BaseModel):
    cursor: str | None = Field(default=None, max_length=256)
    limit: int = Field(default=30, ge=1, le=100)

    def slice(self, items):
        start = 0
        if self.cursor:
            try:
                after = base64.urlsafe_b64decode(self.cursor).decode()
                start = next(i + 1 for i, row in enumerate(items) if row["id"] == after)
            except (ValueError, StopIteration) as exc:
                raise problem(
                    422,
                    "invalid_cursor",
                    "The result list changed. Reload the first page.",
                ) from exc
        data = items[start : start + self.limit]
        more = start + len(data) < len(items)
        cursor = (
            base64.urlsafe_b64encode(data[-1]["id"].encode()).decode() if more else None
        )
        return {"items": data, "next_cursor": cursor}


Pagination = Annotated[Page, Depends()]


def trace(request):
    return getattr(request.state, "request_id", None) or uid()


def setup_catalog():
    # Also permits upgraded checkouts to use the parking fixture before the next init.
    with db.read() as tx:
        if tx.execute("SELECT 1 FROM lots LIMIT 1").fetchone():
            return
    with db.tx() as tx:
        sources.seed(tx)


def bounds(bbox):
    if not bbox:
        return -180, -90, 180, 90
    try:
        w, s, e, n = map(float, bbox.split(","))
        if not (-180 <= w <= e <= 180 and -90 <= s <= n <= 90):
            raise ValueError
        return w, s, e, n
    except ValueError as exc:
        raise problem(
            422, "invalid_bbox", "Use west,south,east,north in degrees"
        ) from exc


@router.get("/cameras")
def cameras(
    owner: Owner,
    page: Pagination,
    bbox: str | None = None,
    mode: Literal["guard", "search"] | None = None,
):
    west, south, east, north = bounds(bbox)
    setup_catalog()
    with db.read() as tx:
        rows = [sources.describe(r) for r in tx.execute("SELECT * FROM cameras")]
    if not mode:
        rows.extend(catalog.configured_cameras())
    return page.slice(
        sorted(
            [
                r
                for r in rows
                if west <= r["point"]["lon"] <= east
                and south <= r["point"]["lat"] <= north
                and (mode != "guard" or r["can_record"])
                and (mode != "search" or r["can_search"])
            ],
            key=lambda r: (r["created_at"], r["id"]),
        )
    )


@router.get("/cameras/{camera_id}/preview")
def preview(camera_id: str, owner: Owner):
    setup_catalog()
    with db.read() as tx:
        camera = sources.describe(
            require(
                tx.execute("SELECT * FROM cameras WHERE id=?", (camera_id,)).fetchone()
            )
        )
        active = tx.execute(
            """SELECT m.id,m.observed_at FROM watches w JOIN segments s ON s.watch_id=w.id
            JOIN media m ON m.id=s.media_id AND m.owner_id=w.owner_id
            WHERE w.owner_id=? AND w.camera_id=? AND w.state IN ('active','degraded','stopping')
            AND w.purge_requested=0 ORDER BY w.started_at DESC,s.ordinal DESC LIMIT 1""",
            (owner, camera_id),
        ).fetchone()
    if not camera["can_preview"]:
        raise problem(
            503, "preview_unavailable", "No approved current preview for this camera"
        )
    config = sources.source(camera_id)
    if config["capabilities"].get("preview") is not True:
        raise problem(503, "preview_unavailable", "Preview permission unavailable")
    if active:
        from autoeye.core import media

        image = sources.frame_at(media.path(owner, active["id"]))
        observed = active["observed_at"]
    else:
        image = sources.frame(config)
        observed = stamp() if config.get("synthetic") else camera["observed_at"]
    return Response(
        sources.jpeg(image),
        media_type="image/jpeg",
        headers={
            "X-Observed-At": observed or "",
            "X-Time-Basis": camera["time_basis"],
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@router.get("/cameras/{camera_id}/stream")
def stream(camera_id: str, owner: Owner):
    """The camera's approved video feed (byte ranges supported). Replay feeds only for now."""
    setup_catalog()
    with db.read() as tx:
        camera = sources.describe(
            require(tx.execute("SELECT * FROM cameras WHERE id=?", (camera_id,)).fetchone())
        )
    config = sources.source(camera_id)
    if not camera["can_preview"] or config["capabilities"].get("preview") is not True:
        raise problem(503, "preview_unavailable", "Preview permission unavailable")
    if config.get("kind") != "replay":
        raise problem(503, "stream_unavailable", "This camera sends still frames, not video")
    file = sources.asset(config)
    if file.suffix.lower() != ".mp4":
        raise problem(503, "stream_unavailable", "This camera has no browser-playable video")
    return FileResponse(
        file,
        media_type="video/mp4",
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Time-Basis": camera["time_basis"],
        },
    )


@router.get("/parking")
def parking(
    owner: Owner,
    page: Pagination,
    lat: float = Query(ge=-90, le=90),
    lon: float = Query(ge=-180, le=180),
    radius_m: float = Query(default=1000, ge=50, le=5000),
):
    setup_catalog()
    with db.read() as tx:
        lots = coverage.nearby(tx, {"lat": lat, "lon": lon}, radius_m)
    stale = [l["id"] for l in lots if elapsed(l["updated_at"]) >= 15_000]
    if stale:
        with db.tx() as tx:
            for lot_id in stale:
                work.enqueue(
                    tx,
                    owner,
                    "coverage",
                    "coverage.refresh",
                    {"lot_id": lot_id},
                    f"coverage:{lot_id}:{stamp()[:16]}:{int(stamp()[17:19]) // 15}",
                )
    return page.slice(lots)


def history_fixture_enabled():
    return (
        os.environ.get("AE_MODE", "replay") == "replay"
        and os.environ.get("AE_HISTORY_SOURCE", "fixture") == "fixture"
    )


def setup_history():
    if history_fixture_enabled():
        with db.tx() as tx:
            record = history.latest(tx, fixture=True)
            if not record or record["end_exclusive"] != str(history.window(90)[1]):
                history.seed_fixture(tx)


# Literal paths must be registered before /parking/{lot_id}.
@router.get("/parking/compare")
def compare(
    owner: Owner,
    lat: float | None = Query(default=None, ge=-90, le=90),
    lon: float | None = Query(default=None, ge=-180, le=180),
    radius_m: int = Query(default=1000, ge=50, le=5000),
    days: int = Query(default=90, ge=30, le=90),
    category: Literal["theft", "from_vehicle", "both"] = "both",
    sort: Literal["recommended", "coverage", "reports", "distance"] = "recommended",
):
    if days not in (30, 90):
        raise problem(422, "invalid_days", "Choose 30 or 90 days")
    if service.near_venue({"lat": lat, "lon": lon}):
        # A · demo venue (Sydney): kerbside spots with live public cameras.
        return service.sydney_compare({"lat": lat, "lon": lon, "days": days, "category": category, "sort": sort})
    setup_catalog()
    setup_history()
    try:
        with db.tx() as tx:
            return service.compare_in_tx(
                tx,
                owner,
                {
                    "lat": lat,
                    "lon": lon,
                    "radius_m": radius_m,
                    "days": days,
                    "category": category,
                    "sort": sort,
                },
                fixture=history_fixture_enabled(),
            )
    except ValueError as exc:
        raise problem(422, "invalid_comparison", str(exc)) from exc
    except PermissionError as exc:
        raise problem(404, "not_found", "Owner unavailable") from exc


@router.get("/parking/layers")
def map_layers(
    owner: Owner,
    bbox: str,
    days: int = Query(default=90, ge=30, le=90),
    category: Literal["theft", "from_vehicle", "both"] = "both",
):
    setup_catalog()
    setup_history()
    try:
        with db.read() as tx:
            return layers.collection(
                tx,
                owner,
                bbox,
                days=days,
                category=category,
                fixture=history_fixture_enabled(),
            )
    except ValueError as exc:
        raise problem(422, "invalid_layers", str(exc)) from exc
    except PermissionError as exc:
        raise problem(404, "not_found", "Owner unavailable") from exc


@router.get("/parking/history/status")
def history_status(owner: Owner):
    setup_history()
    with db.read() as tx:
        row = history.latest(tx, fixture=history_fixture_enabled())
    if not row:
        return {
            "source": history.SOURCE,
            "as_of": None,
            "window_end": None,
            "status": "unknown",
            "skipped_rows": 0,
            "dataset_id": None,
        }
    return {
        "source": row["source"],
        "as_of": row["as_of"],
        "window_end": row["end_exclusive"],
        "status": row["status"],
        "skipped_rows": row["skipped_rows"],
        "dataset_id": row["dataset_id"],
    }


@router.get("/parking/{lot_id}")
def lot(lot_id: str, owner: Owner):
    setup_catalog()
    with db.read() as tx:
        return coverage.lot_snapshot(tx, lot_id)


@router.get("/parking/snapshots/{snapshot_id}")
def saved_comparison(snapshot_id: str, owner: Owner):
    setup_catalog()
    setup_history()
    with db.tx() as tx:
        return service.open_snapshot(
            tx, owner, snapshot_id, fixture=history_fixture_enabled()
        )


def check_start(tx, owner, body):
    if not body.recording_ack:
        raise problem(
            422,
            "consent_required",
            "Confirm vehicle ownership and recording permission",
        )
    if body.vehicle_id:
        require(
            tx.execute(
                "SELECT id FROM vehicles WHERE id=? AND owner_id=?",
                (body.vehicle_id, owner),
            ).fetchone()
        )
    lot = coverage.lot_snapshot(tx, body.lot_id)
    space = require(next((s for s in lot["spaces"] if s["id"] == body.space_id), None))
    camera = require(
        next((c for c in lot["cameras"] if c["id"] == body.camera_id), None)
    )
    if camera["status"] != "online":
        raise problem(503, "source_stale", "Camera has no fresh frame")
    if body.camera_id not in space["recordable_ids"]:
        raise problem(
            422,
            "not_recordable",
            "Choose a recordable camera with a verified view of this space",
        )
    config = sources.source(body.camera_id)
    if config["capabilities"].get("record") is not True:
        raise problem(403, "record_disabled", "Recording permission unavailable")
    x, y, w, h = body.roi
    a, b, c, d = space["roi_by_camera"][body.camera_id]
    if not (
        a <= x + w / 2 <= a + c
        and b <= y + h / 2 <= b + d
        and w <= 1.8 * c
        and h <= 1.8 * d
    ):
        raise problem(
            422, "invalid_roi", "Center the vehicle box in the selected space"
        )
    existing = tx.execute(
        """SELECT id FROM watches WHERE owner_id=? AND space_id=?
        AND state IN ('starting','active','degraded','stopping')""",
        (owner, body.space_id),
    ).fetchone()
    if existing:
        raise problem(409, "watch_active", "This space already has a watch")
    if not storage_left():
        raise problem(507, "low_disk", "Free disk space before starting Guard")
    return space["point"]


@router.post("/watches", status_code=201)
def start(body: Start, owner: Owner, request: Request):
    setup_catalog()
    with db.tx() as tx:
        point = check_start(tx, owner, body)
        watch_id, now, tid = uid(), stamp(), trace(request)
        tx.execute(
            """INSERT INTO watches(id,owner_id,lot_id,space_id,camera_id,vehicle_id,point_json,
            roi_json,state,started_at,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,'starting',?,?,?)""",
            (
                watch_id,
                owner,
                body.lot_id,
                body.space_id,
                body.camera_id,
                body.vehicle_id,
                dumps(point),
                dumps(body.roi),
                now,
                now,
                now,
            ),
        )
        work.enqueue(
            tx,
            owner,
            "camera",
            "watch.start",
            {"watch_id": watch_id},
            f"start:{watch_id}",
            tid,
        )
        events.emit(
            tx,
            owner_id=owner,
            name="watch.changed",
            entity_id=watch_id,
            data={"watch_id": watch_id, "state": "starting"},
            trace_id=tid,
        )
        return read.watch_info(tx, read.watch_row(tx, owner, watch_id))


@router.get("/watches")
def watches(
    owner: Owner,
    page: Pagination,
    state: Literal["starting", "active", "degraded", "stopping", "ended", "failed"]
    | None = None,
):
    with db.read() as tx:
        rows = tx.execute(
            """SELECT * FROM watches WHERE owner_id=? AND purge_requested=0
            AND (? IS NULL OR state=?) ORDER BY created_at DESC,id DESC""",
            (owner, state, state),
        ).fetchall()
        result = page.slice(rows)
        result["items"] = [read.watch_info(tx, row) for row in result["items"]]
        return result


@router.get("/watches/{watch_id}")
def watch(watch_id: str, owner: Owner):
    with db.read() as tx:
        return read.watch_info(tx, read.watch_row(tx, owner, watch_id))


@router.post("/watches/{watch_id}/stop", status_code=202)
def stop(watch_id: str, owner: Owner, request: Request, body: Strict | None = None):
    with db.tx() as tx:
        row = read.watch_row(tx, owner, watch_id)
        tid = trace(request)
        if row["state"] not in (*FINISHED, "stopping"):
            tx.execute(
                "UPDATE watches SET state='stopping',version=version+1,updated_at=? WHERE id=?",
                (stamp(), watch_id),
            )
            events.emit(
                tx,
                owner_id=owner,
                name="watch.changed",
                entity_id=watch_id,
                data={"watch_id": watch_id, "state": "stopping"},
                trace_id=tid,
            )
        return work.enqueue(
            tx,
            owner,
            "camera",
            "watch.stop",
            {"watch_id": watch_id},
            f"stop:{watch_id}",
            tid,
        )


@router.get("/watches/{watch_id}/timeline")
def timeline(
    watch_id: str,
    owner: Owner,
    from_ms: int = Query(default=0, ge=0),
    to_ms: int | None = Query(default=None, gt=0),
):
    if to_ms is not None and from_ms >= to_ms:
        raise problem(422, "invalid_range", "Use a nonempty time window")
    with db.read() as tx:
        return read.timeline(tx, owner, watch_id, from_ms, to_ms)


@router.post("/watches/{watch_id}/renditions", status_code=202)
def render(watch_id: str, body: Rendition, owner: Owner, request: Request):
    with db.tx() as tx:
        read.watch_row(tx, owner, watch_id)
        until = read.through(tx, watch_id)
        end = body.to_ms if body.to_ms is not None else until
        if not body.from_ms < end <= until:
            raise problem(
                422, "invalid_range", "Choose an interval inside the available timeline"
            )
        if not tx.execute(
            """SELECT 1 FROM segments WHERE watch_id=? AND media_id IS NOT NULL
                AND start_ms<? AND end_ms>?""",
            (watch_id, end, body.from_ms),
        ).fetchone():
            raise problem(422, "no_frames", "No frames received in this interval")
        payload = {"watch_id": watch_id, **body.model_dump(), "to_ms": end}
        key = hashlib.sha256(dumps(payload).encode()).hexdigest()
        return work.enqueue(
            tx,
            owner,
            "camera",
            "replay.render",
            payload,
            f"render:{key}",
            trace(request),
        )


@router.get("/watches/{watch_id}/incidents")
def flags(watch_id: str, owner: Owner, page: Pagination):
    with db.read() as tx:
        read.watch_row(tx, owner, watch_id)
        return page.slice(read.incidents(tx, watch_id))


@router.patch("/incidents/{incident_id}")
def review(incident_id: str, body: Review, owner: Owner, request: Request):
    with db.tx() as tx:
        flag = read.read_incident(tx, owner, incident_id)
        return service.review_in_tx(
            tx,
            owner,
            flag["watch_id"],
            incident_id,
            body.version,
            request.headers.get("Idempotency-Key") or trace(request),
            body.state,
            trace(request),
        )


@router.delete("/watches/{watch_id}", status_code=202)
def purge(watch_id: str, owner: Owner, request: Request):
    with db.tx() as tx:
        row = read.watch_row(tx, owner, watch_id)
        if row["state"] not in FINISHED:
            raise problem(
                409, "watch_active", "Stop Guard before deleting this recording"
            )
        if (
            tx.execute(
                "SELECT 1 FROM cases WHERE owner_id=? AND watch_id=?", (owner, watch_id)
            ).fetchone()
            or tx.execute(
                """SELECT 1 FROM media_refs w JOIN media_refs r ON w.media_id=r.media_id
                WHERE w.parent_type='watch' AND w.parent_id=? AND (r.parent_type!='watch' OR r.parent_id!=?)""",
                (watch_id, watch_id),
            ).fetchone()
        ):
            raise problem(
                409,
                "media_pinned",
                "A case or another record still uses this recording",
            )
        tx.execute(
            "UPDATE watches SET purge_requested=1,updated_at=? WHERE id=?",
            (stamp(), watch_id),
        )
        return work.enqueue(
            tx,
            owner,
            "camera",
            "watch.purge",
            {"watch_id": watch_id},
            f"purge:{watch_id}",
            trace(request),
        )

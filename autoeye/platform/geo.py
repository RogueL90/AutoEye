"""Geo role: reachable-area estimates.

`radius_area` is the labeled illustrative fallback used both by the public sample
and by `area.compute` when road routing is unavailable.
"""

import re

from pyproj import Geod

from .demo_data import FIXTURE_LABEL, PLACES

GEOD = Geod(ellps="WGS84")
DEFAULT_SPEED_KMH = 25.0
DEFAULT_MINUTES = 15.0
VERTICES = 48
MIN_MINUTES, MAX_MINUTES = 1, 120
MIN_SPEED, MAX_SPEED = 5, 130


class GeoInputError(ValueError):
    """Input the public sample refuses, with a user-facing explanation."""


def validate_point(lat: float, lon: float) -> None:
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        raise GeoInputError("Coordinates are outside WGS84 range (lat −90..90, lon −180..180).")


def radius_polygon(lat: float, lon: float, radius_m: float, vertices: int = VERTICES) -> dict:
    """Geodesic circle as a GeoJSON Polygon, [lon, lat] order, first point repeated."""
    validate_point(lat, lon)
    if radius_m <= 0:
        raise GeoInputError("Radius must be positive.")
    ring = []
    for i in range(vertices):
        az = 360.0 * i / vertices
        dlon, dlat, _ = GEOD.fwd(lon, lat, az, radius_m)
        ring.append([round(dlon, 7), round(dlat, 7)])
    ring.append(list(ring[0]))
    return {"type": "Polygon", "coordinates": [ring]}


def polygon_area_km2(polygon: dict) -> float:
    ring = polygon["coordinates"][0]
    lons, lats = zip(*ring)
    area, _ = GEOD.polygon_area_perimeter(lons, lats)
    return abs(area) / 1e6


def radius_area(lat: float, lon: float, seconds: float, speed_kmh: float = DEFAULT_SPEED_KMH) -> dict:
    """Illustrative circular estimate: speed × time. Never a probability or a route."""
    radius_m = speed_kmh * 1000.0 * seconds / 3600.0
    geometry = radius_polygon(lat, lon, radius_m)
    return {
        "method": "radius",
        "radius_m": radius_m,
        "speed_kmh": speed_kmh,
        "effective_s": seconds,
        "geometry": geometry,
        "area_km2": polygon_area_km2(geometry),
        "assumptions": [
            f"constant {speed_kmh:g} km/h average in any direction",
            "straight-line distance, ignores roads, traffic and stops",
            f"{VERTICES}-vertex geodesic circle on WGS84",
        ],
    }


# ── public sample ───────────────────────────────────────────────────────────

_DURATION = re.compile(
    r"(\d+(?:\.\d+)?)\s*-?\s*(minutes?|mins?|m\b|hours?|hrs?|h\b)", re.IGNORECASE
)
_SPEED = re.compile(r"(\d+(?:\.\d+)?)\s*(km/?h|kph|kmh|mph)", re.IGNORECASE)
_COORDS = re.compile(r"-?\d{1,3}\.\d{2,}\s*,\s*-?\d{1,3}\.\d{2,}")
_PLACE_WORDS = [
    (re.compile(r"\bexit[\s-]*0?2\b", re.I), "exit-02"),
    (re.compile(r"\bexit[\s-]*0?1\b", re.I), "exit-01"),
    (re.compile(r"\beast\b", re.I), "lot-east"),
    (re.compile(r"\bwest\b|\bdemo (lot|venue)\b", re.I), "lot-west"),
]


def _parse_minutes(text: str) -> tuple[float, bool]:
    m = _DURATION.search(text)
    if not m:
        return DEFAULT_MINUTES, True
    value = float(m.group(1))
    if m.group(2).lower().startswith("h"):
        value *= 60
    return value, False


def _parse_speed(text: str) -> float:
    m = _SPEED.search(text)
    if not m:
        return DEFAULT_SPEED_KMH
    value = float(m.group(1))
    return value * 1.609344 if m.group(2).lower() == "mph" else value


def _parse_place(text: str) -> tuple[str, bool]:
    for pattern, place in _PLACE_WORDS:
        if pattern.search(text):
            return place, False
    return "lot-west", True


def geo_public_demo(text: str) -> str:
    if _COORDS.search(text):
        return (
            "**Not computed.** The public sample only uses bundled demo locations "
            "(West lot, East lot, Exit 01, Exit 02), so it does not accept coordinates or addresses. "
            "Private cases compute areas from the owner's confirmed last-known place."
        )
    minutes, minutes_defaulted = _parse_minutes(text)
    speed = _parse_speed(text)
    if not (MIN_MINUTES <= minutes <= MAX_MINUTES):
        return (
            f"**Not computed.** The time window must be between {MIN_MINUTES} and {MAX_MINUTES} minutes "
            f"(got {minutes:g}). Try: “Show a 15-minute search area at the demo lot.”"
        )
    if not (MIN_SPEED <= speed <= MAX_SPEED):
        return (
            f"**Not computed.** Assumed speed must be between {MIN_SPEED} and {MAX_SPEED} km/h "
            f"(got {speed:g})."
        )
    place, place_defaulted = _parse_place(text)
    lat, lon, label = PLACES[place]
    result = radius_area(lat, lon, minutes * 60, speed)
    notes = []
    if minutes_defaulted:
        notes.append(f"No time window given, so I used {DEFAULT_MINUTES:g} minutes.")
    if place_defaulted:
        notes.append("No demo location named, so I used the West demo lot.")
    lines = [
        f"**Illustrative search area · {FIXTURE_LABEL}**",
        "",
        f"- **Origin:** {label} (fixture point {lat:.4f}, {lon:.4f})",
        f"- **Window:** {minutes:g} minutes since last seen",
        f"- **Radius:** {result['radius_m'] / 1000:.2f} km = {speed:g} km/h × {minutes:g} min",
        f"- **Area:** about {result['area_km2']:.1f} km² (geodesic, WGS84)",
        "- **Method:** radius estimate, not road-based",
        "- **Assumptions:** " + "; ".join(result["assumptions"]),
        "",
        "This is **not a sighting** and not where the car is. It only bounds which cameras are worth "
        "checking for that window. It is not a probability map and implies no route.",
    ]
    if notes:
        lines += ["", "_" + " ".join(notes) + "_"]
    return "\n".join(lines)


# ── area.compute job (Geo uAgent) ───────────────────────────────────────────

ORS_URL = "https://api.openrouteservice.org/v2/isochrones/driving-car"
ORS_MAX_S = 3600
BUCKET_S = 60
CACHE_TTL_S = 300
_cache: dict[tuple, tuple[float, dict]] = {}


def horizon(observed_at: str, now_dt=None) -> tuple[int, int, bool]:
    """(requested_s, effective_s, limited) from elapsed time, 60 s minimum bucket."""
    from datetime import datetime, timezone

    from ..contracts import parse_utc

    now_dt = now_dt or datetime.now(timezone.utc)
    elapsed = max(0.0, (now_dt - parse_utc(observed_at)).total_seconds())
    requested = max(BUCKET_S, int(-(-elapsed // BUCKET_S) * BUCKET_S))
    effective = min(requested, ORS_MAX_S)
    return requested, effective, requested > ORS_MAX_S


def limited_note(requested_s: int, effective_s: int) -> str:
    return f"Showing first {effective_s // 60} minutes of a {requested_s / 3600:g}-hour window."


def _valid_polygon(geometry: dict) -> dict | None:
    from shapely.geometry import mapping, shape
    from shapely.validation import make_valid

    if not isinstance(geometry, dict) or geometry.get("type") not in ("Polygon", "MultiPolygon"):
        return None
    try:
        geom = shape(geometry)
    except Exception:
        return None
    if not geom.is_valid:
        geom = make_valid(geom)
        if geom.geom_type not in ("Polygon", "MultiPolygon"):
            return None  # repair only when unambiguous
    if geom.is_empty:
        return None
    minx, miny, maxx, maxy = geom.bounds
    if not (-180 <= minx <= maxx <= 180 and -90 <= miny <= maxy <= 90):
        return None
    return mapping(geom)


async def road_area(lat: float, lon: float, seconds: int) -> dict | None:
    """openrouteservice isochrone, or None when unconfigured, slow or invalid."""
    import httpx

    from .. import config

    key = config.get("ORS_API_KEY")
    if not key:
        return None
    body = {"locations": [[lon, lat]], "range_type": "time", "range": [seconds]}
    try:
        async with httpx.AsyncClient(timeout=config.get_int("AE_PROVIDER_TIMEOUT_SECONDS", 12)) as client:
            resp = await client.post(ORS_URL, json=body, headers={"Authorization": key})
        if resp.status_code != 200:
            return None
        features = resp.json().get("features") or []
        geometry = _valid_polygon(features[0]["geometry"]) if features else None
    except (httpx.HTTPError, ValueError, KeyError, IndexError):
        return None
    if geometry is None:
        return None
    return {"method": "road", "geometry": geometry, "area_km2": _area_km2(geometry),
            "assumptions": ["openrouteservice driving-car isochrone", "typical road speeds, no live traffic"]}


def _area_km2(geometry: dict) -> float:
    polys = [geometry["coordinates"]] if geometry["type"] == "Polygon" else geometry["coordinates"]
    total = 0.0
    for rings in polys:
        lons, lats = zip(*rings[0])
        outer, _ = GEOD.polygon_area_perimeter(lons, lats)
        holes = sum(abs(GEOD.polygon_area_perimeter(*zip(*r))[0]) for r in rings[1:])
        total += abs(outer) - holes
    return total / 1e6


async def compute_area(owner_id: str, origin: dict, observed_at: str) -> dict:
    import time

    lat, lon = float(origin["lat"]), float(origin["lon"])
    validate_point(lat, lon)
    requested, effective, limited = horizon(observed_at)
    key = (owner_id, round(lat, 4), round(lon, 4), effective)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL_S:
        shape_ = hit[1]
    else:
        shape_ = await road_area(lat, lon, effective)
        if shape_ is None:
            shape_ = radius_area(lat, lon, effective)
            shape_["assumptions"] = shape_["assumptions"] + ["road routing unavailable; labeled radius estimate"]
        _cache[key] = (time.time(), shape_)
    assumptions = list(shape_["assumptions"])
    if limited:
        assumptions.append(limited_note(requested, effective))
    return {
        "origin": {"lat": lat, "lon": lon}, "observed_at": observed_at, "requested_s": requested,
        "effective_s": effective, "method": shape_["method"], "limited": limited, "geometry": shape_["geometry"],
        "area_km2": round(shape_["area_km2"], 3), "assumptions": assumptions,
    }


async def handle_area_compute(job, ctx) -> dict:
    """area.compute {origin, observed_at, case_id?, revision?}: persist, attach (CAS), plan search."""
    from .. import config
    from ..core import events, jobs
    from ..core.db import tx as transaction
    from ..core.util import dumps, iso, uid

    p = job.payload
    area = await compute_area(job.owner_id, p["origin"], p["observed_at"])
    case_id, revision = p.get("case_id"), int(p.get("revision") or 1)
    with transaction() as tx:
        if case_id:
            from ..recovery import ingest

            snap = ingest.case_snapshot(tx, job.owner_id, case_id)
            if snap is None or snap.get("state") != "searching" or int(snap.get("revision", 0)) != revision:
                result = {"stale": True, "case_id": case_id, "revision": revision}
                ctx.finish(tx, result)
                return result
        area_id = uid()
        tx.execute(
            "INSERT INTO areas(id, owner_id, case_id, revision, origin_json, observed_at, requested_s, effective_s, "
            "geometry_json, method, limited, assumptions_json, created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(case_id, revision) WHERE case_id IS NOT NULL DO NOTHING",
            (area_id, job.owner_id, case_id, revision, dumps(area["origin"]), area["observed_at"],
             area["requested_s"], area["effective_s"], dumps(area["geometry"]), area["method"],
             1 if area["limited"] else 0, dumps(area["assumptions"]), iso()),
        )
        if case_id:
            row = tx.execute("SELECT id FROM areas WHERE case_id=? AND revision=?", (case_id, revision)).fetchone()
            area_id = row["id"]
            attached = ingest.attach_area(tx, job.owner_id, case_id, revision, area_id)
            if attached and not config.get_bool("AE_LOCAL_WORKSPACE"):
                jobs.handoff(tx, parent=job, role="camera", kind="search.plan",
                             payload={"case_id": case_id, "area_id": area_id, "revision": revision},
                             dedupe=f"search.plan:{case_id}:{revision}", via="fetch")
        events.emit(tx, owner_id=job.owner_id, name="area.ready", entity_id=area_id,
                    data={"area_id": area_id, "case_id": case_id, "revision": revision, "method": area["method"]},
                    trace_id=job.trace_id)
        result = {"id": area_id, "revision": revision, **area}
        ctx.finish(tx, result)
    return result

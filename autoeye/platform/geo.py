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

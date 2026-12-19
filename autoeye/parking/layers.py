"""Fixed projected 500 m grids. Never return individual incident locations."""

import json
import math
from collections import defaultdict
from datetime import datetime, timezone, timedelta

from . import coverage, history
from .metrics import percentage


def bounds(value):
    parts = value.split(",") if isinstance(value, str) else value
    if (
        not isinstance(parts, (list, tuple))
        or len(parts) != 4
        or any(isinstance(v, bool) for v in parts)
    ):
        raise ValueError("Expected west,south,east,north")
    west, south, east, north = map(float, parts)
    if (
        not all(math.isfinite(v) for v in (west, south, east, north))
        or not -180 <= west < east <= 180
        or not -90 < south < north < 90
    ):
        raise ValueError("Invalid geographic bounds")
    forward = history.projection()[0]
    corners = [
        forward.transform(x, y)
        for x, y in [(west, south), (east, south), (east, north), (west, north)]
    ]
    xs, ys = zip(*corners)
    if (
        not all(math.isfinite(v) for v in (*xs, *ys))
        or max(xs) - min(xs) > 25000
        or max(ys) - min(ys) > 25000
    ):
        raise ValueError("Viewport must be at most 25 km per side")
    return (west, south, east, north), (min(xs), min(ys), max(xs), max(ys))


def collection(
    tx, owner_id, bbox, *, days=90, category="both", fixture=False, now=None
):
    if not tx.execute("SELECT 1 FROM owners WHERE id=?", (owner_id,)).fetchone():
        raise PermissionError("Unknown owner")
    if category not in ("theft", "from_vehicle", "both"):
        raise ValueError("Invalid history category")
    geo, projected = bounds(bbox)
    start, end = history.window(days, now)
    record = history.latest(tx, fixture=fixture)
    status = "unknown"
    jurisdiction = None
    groups = defaultdict(set)
    if (
        record
        and record["boundary_json"]
        and record["start_date"] <= str(start)
        and record["end_exclusive"] >= str(end)
    ):
        from shapely import transform
        from shapely.geometry import shape

        jurisdiction = transform(
            shape(json.loads(record["boundary_json"])),
            history.projection()[0].transform,
            interleaved=False,
        )
        age = (
            (now or datetime.now(timezone.utc))
            - datetime.fromisoformat(record["as_of"].replace("Z", "+00:00"))
        ).total_seconds()
        status = (
            "fixture"
            if fixture
            else ("current" if -120 <= age <= 48 * 3600 else "stale")
        )
        for row in tx.execute(
            "SELECT incident_key,category,cell_id FROM history_points WHERE dataset_id=? AND day>=? AND day<?",
            (record["dataset_id"], str(start), str(end)),
        ):
            if category == "both" or row["category"] == category:
                groups[row["cell_id"]].add(row["incident_key"])
    spaces_by_cell = defaultdict(dict)
    features = []
    west, south, east, north = geo

    def inside(point):
        return west <= point["lon"] < east and south <= point["lat"] < north

    def feature(geometry, layer, **props):
        features.append(
            {
                "type": "Feature",
                "geometry": geometry,
                "properties": {"layer": layer, **props},
            }
        )

    for (lot_id,) in tx.execute("SELECT id FROM lots ORDER BY id"):
        lot = coverage.lot_snapshot(tx, lot_id)
        if inside(lot["point"]):
            feature(
                {
                    "type": "Point",
                    "coordinates": [lot["point"]["lon"], lot["point"]["lat"]],
                },
                "lots",
                id=lot_id,
                name=lot["name"],
                visible=lot["visible"],
                total=lot["total"],
                coverage_pct=lot["coverage_pct"],
                recordable=lot["recordable"],
                estimated=lot["estimated"],
            )
        for space in lot["spaces"]:
            cell = history.cell_for(space["point"])
            spaces_by_cell[cell][space["id"]] = {
                "visible": space["visible"] is True,
                "surveyed": lot["coverage_pct"] is not None,
            }
            if inside(space["point"]):
                feature(
                    space["polygon"],
                    "spaces",
                    id=space["id"],
                    lot_id=lot_id,
                    visible=space["visible"],
                    camera_ids=space["camera_ids"],
                    recordable=bool(space["recordable_ids"]),
                )
    from .sources import describe

    for row in tx.execute("SELECT * FROM cameras ORDER BY id"):
        camera = describe(row)
        if inside(camera["point"]):
            feature(
                {
                    "type": "Point",
                    "coordinates": [camera["point"]["lon"], camera["point"]["lat"]],
                },
                "cameras",
                id=camera["id"],
                name=camera["name"],
                status=camera["status"],
                can_record=camera["can_record"],
                estimated=camera["estimated"],
            )
    from shapely.geometry import box

    minx, miny, maxx, maxy = projected
    for ix in range(math.floor(minx / 500), math.ceil(maxx / 500)):
        for iy in range(math.floor(miny / 500), math.ceil(maxy / 500)):
            cell_id = f"{ix}:{iy}"
            geometry = history.cell_geometry(cell_id)
            complete = jurisdiction is not None and jurisdiction.covers(
                box(ix * 500, iy * 500, (ix + 1) * 500, (iy + 1) * 500)
            )
            local_status = status if complete else "unknown"
            mapped = spaces_by_cell[cell_id]
            visible = sum(s["visible"] for s in mapped.values())
            surveyed = bool(mapped) and all(s["surveyed"] for s in mapped.values())
            common = {
                "cell_id": cell_id,
                "days": days,
                "as_of": record["as_of"] if record else None,
            }
            feature(
                geometry,
                "report_grid",
                **common,
                report_count=len(groups[cell_id]) if complete else None,
                history_status=local_status,
            )
            feature(
                geometry,
                "coverage_grid",
                **common,
                visible=visible if surveyed else None,
                total=len(mapped) or None,
                coverage_pct=percentage(visible, len(mapped)) if surveyed else None,
            )
    return {
        "type": "FeatureCollection",
        "features": features,
        "metadata": {
            "dataset_id": record["dataset_id"] if record else None,
            "source": record["source"] if record else history.SOURCE,
            "days": days,
            "category": category,
            "as_of": record["as_of"] if record else None,
            "history_status": status,
            "grid_size_m": 500,
            "grid_crs": "EPSG:26910",
            "start_date": str(start),
            "end_exclusive": str(end),
            "precision": "Aggregate cells; reported locations are approximate. No individual report points.",
        },
    }

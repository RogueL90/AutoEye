"""Sight lines, recordability and ranking are separate from parking availability."""

import json
import math

from .common import dumps, require, stamp, valid_roi
from .sources import describe


def distance(a, b):
    lat1, lat2 = map(math.radians, (a["lat"], b["lat"]))
    dlon = math.radians(b["lon"] - a["lon"])
    term = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 12_742_000 * math.asin(math.sqrt(min(1, term)))


def percentage(visible, total):
    return round(100 * len(set(visible)) / total) if total else None


def lot_snapshot(tx, lot_id):
    lot = require(tx.execute("SELECT * FROM lots WHERE id=?", (lot_id,)).fetchone())
    spaces = {
        row["id"]: {
            "id": row["id"],
            "point": json.loads(row["point_json"]),
            "polygon": json.loads(row["polygon_json"]),
            "created_at": row["created_at"],
            "visible": None,
            "camera_ids": [],
            "recordable_ids": [],
            "roi_by_camera": {},
        }
        for row in tx.execute(
            "SELECT * FROM spaces WHERE lot_id=? ORDER BY id", (lot_id,)
        )
    }
    cameras = {}
    for view in tx.execute(
        """
        SELECT c.*, v.space_id,v.visible,v.verified_at,v.roi_json FROM views v
        JOIN spaces s ON s.id=v.space_id JOIN cameras c ON c.id=v.camera_id
        WHERE s.lot_id=? ORDER BY c.id""",
        (lot_id,),
    ):
        space, camera_id = spaces[view["space_id"]], view["id"]
        if camera_id not in cameras:
            cameras[camera_id] = describe(view)
        camera = cameras[camera_id]
        roi = json.loads(view["roi_json"])
        if not view["verified_at"] or view["visible"] is None or not valid_roi(roi):
            continue
        if not view["visible"] or not camera["can_preview"]:
            if space["visible"] is None:
                space["visible"] = False
            continue
        space["visible"] = True
        space["camera_ids"].append(camera_id)
        space["roi_by_camera"][camera_id] = roi
        if camera["can_record"] and space["id"] not in json.loads(
            view["permissions_json"]
        ).get("preview_only", []):
            space["recordable_ids"].append(camera_id)
    seen = [s["id"] for s in spaces.values() if s["visible"]]
    recordable = sum(bool(s["recordable_ids"]) for s in spaces.values())
    pct = percentage(seen, lot["total"])
    return {
        **{
            k: lot[k]
            for k in ("id", "name", "total", "created_at", "updated_at", "version")
        },
        "point": json.loads(lot["point_json"]),
        "visible": len(seen),
        "coverage_pct": pct,
        "recordable": recordable,
        "estimated": any(c["estimated"] for c in cameras.values()),
        "spaces": list(spaces.values()),
        "cameras": list(cameras.values()),
        "distance_m": None,
        "rank_score": None,
    }


def refresh(tx, lot_id):
    snapshot = lot_snapshot(tx, lot_id)
    summary = {
        k: snapshot[k]
        for k in ("visible", "total", "recordable", "coverage_pct", "estimated")
    }
    version = tx.execute(
        """UPDATE lots SET coverage_json=?,updated_at=?,version=version+1
        WHERE id=? RETURNING version,updated_at""",
        (dumps(summary), stamp(), lot_id),
    ).fetchone()
    return {"lot_id": lot_id, **summary, **dict(version)}


def rank(lots, destination, radius_m):
    ranked = []
    for lot in lots:
        meters = distance(destination, lot["point"])
        if meters > radius_m:
            continue
        total = lot["total"]
        score = (
            (
                (0.65 * lot["visible"] + 0.10 * lot["recordable"]) / total
                + 0.25 * max(0.0, 1 - meters / radius_m)
            )
            if total
            else None
        )
        ranked.append({**lot, "distance_m": meters, "rank_score": score})
    if all(lot["rank_score"] is None for lot in ranked):
        return sorted(ranked, key=lambda l: (l["distance_m"], l["id"]))
    return sorted(
        ranked,
        key=lambda l: (
            not l["recordable"],
            l["rank_score"] is None,
            -(l["rank_score"] or 0),
            l["distance_m"],
            l["id"],
        ),
    )


def nearby(tx, destination, radius_m):
    return rank(
        (lot_snapshot(tx, r[0]) for r in tx.execute("SELECT id FROM lots")),
        destination,
        radius_m,
    )

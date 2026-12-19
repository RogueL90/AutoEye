"""Shared comparison service for Notification and HTTP. A authenticates the owner."""

import hashlib
import json
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from . import coverage, history
from .metrics import rank_comparisons


def validate_query(query):
    allowed = {"lat", "lon", "radius_m", "days", "category", "sort"}
    if not isinstance(query, dict) or set(query) - allowed:
        raise ValueError("Unknown comparison fields")
    result = {
        "radius_m": 1000,
        "days": 90,
        "category": "both",
        "sort": "recommended",
        **query,
    }
    from math import isfinite

    for name, low, high in [("lat", -90, 90), ("lon", -180, 180)]:
        value = result.get(name)
        if isinstance(value, bool) or value is None:
            raise ValueError("Coordinates are required")
        value = float(value)
        if not isfinite(value) or not low <= value <= high:
            raise ValueError("Invalid coordinates")
        result[name] = value
    for name in ("radius_m", "days"):
        value = result[name]
        if isinstance(value, bool) or str(value).strip() != str(int(value)):
            raise ValueError(f"{name} must be an integer")
        result[name] = int(value)
    if not 50 <= result["radius_m"] <= 5000 or result["days"] not in (30, 90):
        raise ValueError("Invalid comparison bounds")
    if result["category"] not in ("both", "theft", "from_vehicle") or result[
        "sort"
    ] not in ("recommended", "coverage", "reports", "distance"):
        raise ValueError("Invalid comparison filters")
    return result


def compare_in_tx(tx, owner_id, query, *, fixture=False, now=None):
    if not tx.execute("SELECT 1 FROM owners WHERE id=?", (owner_id,)).fetchone():
        raise PermissionError("Unknown owner")
    query = validate_query(query)
    clock = now or datetime.now(timezone.utc)
    if clock.tzinfo is None:
        raise ValueError("Comparison clock requires timezone")
    point = {"lat": query["lat"], "lon": query["lon"]}
    lots = coverage.nearby(tx, point, query["radius_m"])
    items = []
    for lot in lots:
        counts = history.count_near(
            tx, lot["point"], query["days"], fixture=fixture, now=clock
        )
        reasons = [
            f"{lot['visible']} of {lot['total']} mapped spaces visible ({lot['coverage_pct']}%)."
            if lot["coverage_pct"] is not None
            else "Camera coverage unknown.",
            f"{lot['recordable']} spaces recordable now.",
            f"{round(lot['distance_m'])} m straight-line distance.",
        ]
        if counts["combined"] is None:
            reasons.append(
                "Incident history unavailable; missing data is not zero reports."
            )
        else:
            reasons.append(
                f"{counts['combined']} distinct reports within 250 m; {counts['start_date']} to {counts['end_exclusive']} exclusive ({counts['status']})."
            )
        from pyproj import Geod

        geod = Geod(ellps="WGS84")
        ring = [
            list(geod.fwd(lot["point"]["lon"], lot["point"]["lat"], angle, 250)[:2])
            for angle in range(0, 361, 5)
        ]
        items.append(
            {
                "lot": lot,
                "recordable": lot["recordable"],
                "history": counts,
                "reasons": reasons,
                "history_circle": {"type": "Polygon", "coordinates": [ring]},
            }
        )
    items = rank_comparisons(items, query["radius_m"], query["category"], query["sort"])
    record = history.latest(tx, fixture=fixture)
    dataset_id = record["dataset_id"] if record else None
    revision = hashlib.sha256(
        json.dumps(
            [
                (
                    i["lot"]["id"],
                    i["lot"]["coverage_pct"],
                    i["recordable"],
                    [(c["id"], c["status"], c["version"]) for c in i["lot"]["cameras"]],
                )
                for i in items
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()
    query_json = json.dumps({**query, "fixture": fixture}, sort_keys=True)
    existing = tx.execute(
        "SELECT id,result_json FROM parking_snapshots WHERE owner_id=? AND query_json=? AND camera_revision=? AND dataset_id IS ? AND expires_at>? ORDER BY created_at DESC LIMIT 1",
        (owner_id, query_json, revision, dataset_id, history.utcstamp(clock)),
    ).fetchone()
    if existing and existing["result_json"]:
        return json.loads(existing["result_json"])
    snapshot_id = str(uuid4())
    result = {
        "snapshot_id": snapshot_id,
        "dataset_id": dataset_id,
        "generated_at": history.utcstamp(clock),
        "category": query["category"],
        "history_used": any(i["history_used"] for i in items),
        "items": items,
        "next_cursor": None,
    }
    tx.execute(
        "INSERT INTO parking_snapshots (id,owner_id,query_json,dataset_id,camera_revision,result_json,expires_at,created_at) VALUES (?,?,?,?,?,?,?,?)",
        (
            snapshot_id,
            owner_id,
            query_json,
            dataset_id,
            revision,
            json.dumps(result, allow_nan=False),
            history.utcstamp(clock + timedelta(seconds=15)),
            history.utcstamp(clock),
        ),
    )
    return result


def compare_parking(owner_id, query):
    if near_venue(query):
        return sydney_compare(query)
    from autoeye.core import db
    import os

    with db.tx() as tx:
        fixture = (
            os.environ.get("AE_HISTORY_SOURCE", "fixture") == "fixture"
            and os.environ.get("AE_MODE", "replay") == "replay"
        )
        if fixture and not history.latest(tx, fixture=True):
            history.seed_fixture(tx)
        return compare_in_tx(tx, owner_id, query, fixture=fixture)


def review_in_tx(
    tx, owner_id, watch_id, incident_id, version, key, state="dismissed", trace_id=None
):
    from . import read
    from .common import dumps, problem, stamp
    from autoeye.core import events

    if (
        state not in ("dismissed", "reviewed")
        or type(version) is not int
        or version < 1
        or not isinstance(key, str)
        or not 1 <= len(key) <= 128
    ):
        raise problem(422, "invalid_review", "Provide a valid version and command key")
    flag = read.read_incident(tx, owner_id, incident_id)
    if flag["watch_id"] != watch_id:
        raise problem(404, "not_found", "Incident unavailable")
    scope = f"incident:{incident_id}"
    digest = hashlib.sha256(
        dumps([watch_id, incident_id, version, state]).encode()
    ).hexdigest()
    prior = tx.execute(
        "SELECT * FROM parking_commands WHERE owner_id=? AND scope=? AND command_key=?",
        (owner_id, scope, key),
    ).fetchone()
    if prior:
        if prior["body_hash"] != digest:
            raise problem(
                409,
                "idempotency_conflict",
                "This command key was used for another decision",
            )
        return json.loads(prior["result_json"])
    if not tx.execute(
        "UPDATE incidents SET state=?,version=version+1,updated_at=? WHERE id=? AND version=?",
        (state, stamp(), incident_id, version),
    ).rowcount:
        raise problem(
            409, "version_conflict", "This flag changed; refresh before reviewing"
        )
    result = read.read_incident(tx, owner_id, incident_id)
    tx.execute(
        "INSERT INTO parking_commands VALUES (?,?,?,?,?,?)",
        (owner_id, scope, key, digest, dumps(result), stamp()),
    )
    events.emit(
        tx,
        owner_id=owner_id,
        name="incident.updated",
        entity_id=incident_id,
        data={"watch_id": watch_id, "incident_id": incident_id, "state": state},
        trace_id=trace_id or str(uuid4()),
    )
    return result


def dismiss_incident(owner_id, watch_id, incident_id, version, key):
    from autoeye.core import db

    with db.tx() as tx:
        return review_in_tx(tx, owner_id, watch_id, incident_id, version, key)


def open_snapshot(tx, owner_id, snapshot_id, *, fixture=False):
    from .common import require

    old = require(
        tx.execute(
            "SELECT * FROM parking_snapshots WHERE id=? AND owner_id=?",
            (snapshot_id, owner_id),
        ).fetchone()
    )
    query = json.loads(old["query_json"])
    query.pop("fixture", None)
    previous = json.loads(old["result_json"])
    current = compare_in_tx(tx, owner_id, query, fixture=fixture)

    def figures(value):
        return [
            (i["lot"]["id"], i["lot"]["visible"], i["recordable"], i["history"])
            for i in value["items"]
        ]

    changed = figures(previous) != figures(current)
    return {
        **current,
        "query": query,
        "previous_snapshot_id": snapshot_id,
        "figures_changed": changed,
        "refresh_notice": "Coverage or report data changed since this comparison was saved."
        if changed
        else "Comparison rechecked; the displayed figures are unchanged.",
    }


# ── A · Sydney demo venue ────────────────────────────────────────────────────
# Demo venue: Oxford St, Paddington (Sydney). Every spot below is kerbside
# parking that a live public camera (Live Traffic NSW) can see.
VENUE = (-33.8860, 151.2230)
SPOTS = [
    # id, name, lat, lon, camera id, camera name, total, visible, recordable, theft, from_vehicle
    ("syd-oxford", "Oxford St & Young St", -33.88485, 151.22492,
     "nsw-bf8f8b63-e84a-4dfa-b6bf-d1a2566bf1d7", "Oxford St looking east", 8, 7, 7, 1, 2),
    ("syd-edgecliff", "New South Head Rd, Edgecliff", -33.87665, 151.23184,
     "nsw-53a272d1-f1cc-4776-aa81-5df10443672e", "New South Head Rd at New Beach Rd", 8, 5, 5, 2, 4),
    ("syd-cleveland", "Cleveland St, Surry Hills", -33.89157, 151.21286,
     "nsw-55001881-5556-46fd-8551-181b01359c5f", "Cleveland St at Crown St", 6, 3, 3, 3, 5),
]


def _metres(a, b):
    import math

    dlat, dlon = math.radians(b[0] - a[0]), math.radians(b[1] - a[1])
    h = math.sin(dlat / 2) ** 2 + math.cos(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.sin(dlon / 2) ** 2
    return round(2 * 6371000 * math.asin(math.sqrt(h)))


def near_venue(query) -> bool:
    """No point given, or a point within 20 km of the demo venue."""
    lat, lon = query.get("lat"), query.get("lon")
    return lat is None or lon is None or _metres((lat, lon), VENUE) <= 20000


def sydney_compare(query):
    """A · the demo venue's kerbside spots, each with its live public camera (sample report counts)."""
    here = (query.get("lat"), query.get("lon"))
    if here[0] is None or here[1] is None or _metres(here, VENUE) > 20000:
        here = VENUE  # outside the demo area: compare from the venue
    category = query.get("category") or "both"
    items = []
    for lot_id, name, lat, lon, cam_id, cam_name, total, visible, recordable, theft, from_vehicle in SPOTS:
        dist = _metres(here, (lat, lon))
        combined = {"theft": theft, "from_vehicle": from_vehicle}.get(category, theft + from_vehicle)
        pct = round(100 * visible / total)
        score = round(pct - 3 * combined - dist / 100, 2)
        items.append({
            "lot": {"id": lot_id, "name": name, "point": {"lat": lat, "lon": lon}, "distance_m": dist,
                    "total": total, "visible": visible, "coverage_pct": pct,
                    "estimated": True, "rank_score": score, "updated_at": "2026-12-18T21:00:00.000Z", "spaces": [],
                    "camera": {"id": cam_id, "name": cam_name, "provider": "Live Traffic NSW"}},
            "recordable": recordable,
            "history": {"theft": theft, "from_vehicle": from_vehicle, "combined": combined, "radius_m": 250,
                        "days": query.get("days") or 90, "start_date": "2026-09-19", "end_exclusive": "2026-12-18",
                        "as_of": "2026-12-18T08:00:00.000Z", "source": "fixture", "status": "fixture"},
            "reasons": [],
        })
    key = {
        "coverage": lambda i: -i["lot"]["coverage_pct"],
        "reports": lambda i: i["history"]["combined"],
        "distance": lambda i: i["lot"]["distance_m"],
    }.get(query.get("sort"), lambda i: -i["lot"]["rank_score"])
    items.sort(key=key)
    return {"snapshot_id": "snap-fixture", "dataset_id": "fixture-sydney-demo", "generated_at": "2026-12-18T21:00:00.000Z",
            "category": category, "history_used": True, "items": items, "next_cursor": None}

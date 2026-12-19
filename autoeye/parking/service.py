"""B · parking services used by HTTP routes and the Notification gateway. FIXTURE STUB.

Returns the synthetic West/East comparison from the masterplan. B replaces it with
the real Coverage computation; signatures are the contract.
"""

from ..core.errors import ApiError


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


def compare_parking(owner_id, query):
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


def dismiss_incident(owner_id, watch_id, incident_id, version, key):
    """Mark a flag as the owner's own action (same rules as PATCH /incidents/{id})."""
    from ..core import db, events
    from ..core.util import iso, now

    with db.tx() as tx:
        row = tx.execute(
            """SELECT i.id FROM incidents i JOIN watches w ON w.id = i.watch_id
               WHERE i.id = ? AND i.watch_id = ? AND w.owner_id = ? AND w.purge_requested = 0""",
            (incident_id, watch_id, owner_id),
        ).fetchone()
        if row is None:
            raise ApiError(404, "not_found", "That event is no longer available.")
        if not tx.execute(
            "UPDATE incidents SET state='dismissed', version=version+1, updated_at=? WHERE id=? AND version=?",
            (iso(now()), incident_id, version),
        ).rowcount:
            raise ApiError(409, "version_conflict", "This flag changed. Refresh it before reviewing.")
        events.emit(tx, owner_id=owner_id, name="incident.updated", entity_id=incident_id,
                    data={"watch_id": watch_id, "incident_id": incident_id, "state": "dismissed"}, trace_id=key)

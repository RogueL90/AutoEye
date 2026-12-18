"""B · parking services used by HTTP routes and the Notification gateway. FIXTURE STUB.

Returns the synthetic West/East comparison from the masterplan. B replaces it with
the real Coverage computation; signatures are the contract.
"""

from ..core.errors import ApiError


def compare_parking(owner_id, query):
    lots = [
        ("lot-west", "West demo lot", 37.7890, -122.3980, 8, 6, 4, 1, 2, 3, 180, 78.55),
        ("lot-east", "East demo lot", 37.7901, -122.3958, 5, 1, 1, 4, 7, 11, 100, 25.50),
    ]
    items = []
    for lot_id, name, lat, lon, total, visible, recordable, theft, from_vehicle, combined, dist, score in lots:
        items.append({
            "lot": {"id": lot_id, "name": name, "point": {"lat": lat, "lon": lon}, "distance_m": dist,
                    "total": total, "visible": visible, "coverage_pct": round(100 * visible / total),
                    "estimated": False, "rank_score": score, "updated_at": "2026-12-18T21:00:00.000Z", "spaces": []},
            "recordable": recordable,
            "history": {"theft": theft, "from_vehicle": from_vehicle, "combined": combined, "radius_m": 250,
                        "days": 90, "start_date": "2026-09-19", "end_exclusive": "2026-12-18",
                        "as_of": "2026-12-18T08:00:00.000Z", "source": "fixture", "status": "fixture"},
            "reasons": [],
        })
    return {"snapshot_id": "snap-fixture", "dataset_id": "fixture-sf-demo", "generated_at": "2026-12-18T21:00:00.000Z",
            "category": "both", "history_used": True, "items": items, "next_cursor": None}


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

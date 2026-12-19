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
    raise ApiError(503, "feature_pending", "Incident review arrives with the parking merge.", retryable=False)

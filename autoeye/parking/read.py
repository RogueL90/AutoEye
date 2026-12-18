"""B · owner-checked reads for Recovery and Notification. FIXTURE STUB from A's seed commit.

Returns the shared fixture for watch-demo / event-demo only. B replaces with real reads.
"""

FIXTURE_WATCH = "watch-demo"
FIXTURE_INCIDENT = "event-demo"


def guard_context(tx, owner_id, watch_id, incident_id):
    if owner_id != "owner-demo" or watch_id != FIXTURE_WATCH or incident_id != FIXTURE_INCIDENT:
        return None
    return {
        "point": {"lat": 37.7890, "lon": -122.3980}, "roi": [0.24, 0.31, 0.34, 0.39], "vehicle_id": "veh-demo",
        "reference_media_id": None, "observed_at": "2026-12-18T22:34:00.000Z", "start_ms": 25000,
        "end_ms": 29000, "through_ms": 40000, "camera_id": "park-01", "clip_id": None,
        "lot_id": "lot-west", "space_id": "W3",
    }


def read_incident(tx, owner_id, id):
    if owner_id != "owner-demo" or id != FIXTURE_INCIDENT:
        return None
    return {
        "id": FIXTURE_INCIDENT, "watch_id": FIXTURE_WATCH, "kind": "departure", "start_ms": 25000,
        "end_ms": 29000, "observed_at": "2026-12-18T22:34:00.000Z", "reason": "Car left W3; space stayed empty.",
        "state": "new", "clip_id": None, "image_id": None, "version": 1, "time_basis": "replay",
        "lot_id": "lot-west", "space_id": "W3",
    }

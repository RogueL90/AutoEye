"""C · cross-domain persistence used by Camera (B) and Geo (A). STUB from A's seed commit.

Importable with no agent or server side effects. C replaces the bodies; keep signatures.
"""


def register_source(tx, *, owner_id, case_id, kind, media_id, point, observed_at, time_basis, camera_id=None):
    """Register a media source for a case atomically → (source_id, created)."""
    raise NotImplementedError("register_source arrives with the recovery merge")


def case_snapshot(tx, owner_id, case_id):
    """{id, state, revision, origin, last_seen_at, area_id, ...} or None when not this owner's case."""
    return None


def attach_area(tx, owner_id, case_id, revision, area_id) -> bool:
    """Compare-and-swap: set the case's area only if its revision still matches."""
    return False

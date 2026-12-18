"""Owner-checked, transaction-local reads shared with Recovery and Notification."""

from json import loads

from .common import elapsed, require, storage_left

INCIDENT_FIELDS = """i.id,i.watch_id,i.kind,i.start_ms,i.end_ms,i.observed_at,i.reason,
                     i.state,i.clip_id,i.image_id,i.created_at,i.updated_at,i.version"""


def watch_row(tx, owner_id, watch_id):
    return require(
        tx.execute(
            "SELECT * FROM watches WHERE id=? AND owner_id=? AND purge_requested=0",
            (watch_id, owner_id),
        ).fetchone()
    )


def read_incident(tx, owner_id, id):
    return dict(
        require(
            tx.execute(
                f"""
        SELECT {INCIDENT_FIELDS} FROM incidents i JOIN watches w ON w.id=i.watch_id
        WHERE w.owner_id=? AND i.id=? AND w.purge_requested=0""",
                (owner_id, id),
            ).fetchone()
        )
    )


def through(tx, watch_id):
    return tx.execute(
        "SELECT coalesce(max(end_ms),0) FROM segments WHERE watch_id=?", (watch_id,)
    ).fetchone()[0]


def guard_context(tx, owner_id, watch_id, incident_id):
    watch = watch_row(tx, owner_id, watch_id)
    event = read_incident(tx, owner_id, incident_id)
    require(event if event["watch_id"] == watch_id else None)
    return {
        "point": loads(watch["point_json"]),
        "roi": loads(watch["roi_json"]),
        "vehicle_id": watch["vehicle_id"],
        "reference_media_id": watch["reference_media_id"],
        "camera_id": watch["camera_id"],
        "through_ms": through(tx, watch_id),
        **{k: event[k] for k in ("observed_at", "start_ms", "end_ms", "clip_id")},
    }


def watch_info(tx, row):
    data = {
        key: row[key]
        for key in (
            "id",
            "lot_id",
            "space_id",
            "camera_id",
            "vehicle_id",
            "state",
            "started_at",
            "ended_at",
            "reference_media_id",
            "last_frame_at",
            "reason",
            "expires_at",
            "created_at",
            "updated_at",
            "version",
        )
    }
    data.update(point=loads(row["point_json"]), roi=loads(row["roi_json"]))
    recorded, size = tx.execute(
        """
        SELECT coalesce(sum(s.end_ms-s.start_ms),0),coalesce(sum(m.bytes),0)
        FROM segments s JOIN media m ON m.id=s.media_id WHERE s.watch_id=? AND m.owner_id=?""",
        (row["id"], row["owner_id"]),
    ).fetchone()
    # A nominal 2 Mbit/s until the first part has been measured.
    bytes_s = size * 1000 / recorded if size and recorded else 250_000
    data.update(
        through_ms=through(tx, row["id"]),
        recorded_ms=recorded,
        remaining_minutes=int(storage_left() / bytes_s / 60),
        frame_age_ms=max(0, elapsed(row["last_frame_at"]))
        if row["last_frame_at"]
        else None,
    )
    return data


def incidents(tx, watch_id, start=0, end=None):
    return [
        dict(r)
        for r in tx.execute(
            f"""
        SELECT {INCIDENT_FIELDS} FROM incidents i WHERE watch_id=?
        AND coalesce(end_ms, start_ms) >= ? AND (? IS NULL OR start_ms < ?)
        ORDER BY start_ms,id""",
            (watch_id, start, end, end),
        )
    ]


def timeline(tx, owner_id, watch_id, start=0, end=None):
    watch = watch_row(tx, owner_id, watch_id)
    until = through(tx, watch_id)
    parts, gaps = [], []
    for r in tx.execute(
        """SELECT media_id,start_ms,end_ms,gap_reason FROM segments
        WHERE watch_id=? AND end_ms>? AND start_ms<? ORDER BY ordinal""",
        (watch_id, start, end if end is not None else until),
    ):
        bounds = {"start_ms": r["start_ms"], "end_ms": r["end_ms"]}
        if r["media_id"]:
            parts.append({**bounds, "media_id": r["media_id"]})
        else:
            gaps.append({**bounds, "reason": r["gap_reason"]})
    return {
        "watch_id": watch_id,
        "epoch": watch["started_at"],
        "through_ms": until,
        "segments": parts,
        "gaps": gaps,
        "incidents": incidents(tx, watch_id, start, end),
    }

"""Transaction-local seams called by the Geo and Camera agents."""

from .common import (
    digest,
    dumps,
    emit,
    error,
    media_row,
    now,
    pin,
    required,
    timestamp,
    uid,
    wire,
)


def owned_case(tx, owner_id, case_id):
    return required(
        tx.execute("SELECT * FROM cases WHERE owner_id=? AND id=?", (owner_id, case_id)).fetchone()
    )


def case_snapshot(tx, owner_id, case_id):
    data = wire(owned_case(tx, owner_id, case_id))
    params = (owner_id, case_id)
    data["source_count"], data["available_from"] = tx.execute(
        """SELECT count(*),min(CASE WHEN time_basis NOT IN ('unknown','received') THEN observed_at END)
           FROM sources WHERE owner_id=? AND case_id=?""",
        params,
    ).fetchone()
    data["candidate_count"] = tx.execute(
        "SELECT count(*) FROM sightings WHERE owner_id=? AND case_id=?", params
    ).fetchone()[0]
    area = tx.execute(
        "SELECT * FROM areas WHERE owner_id=? AND case_id=? AND id=? AND revision=?",
        (*params, data["area_id"], data["revision"]),
    ).fetchone()
    data["area"] = wire(area) if area else None
    return data


def attach_area(tx, owner_id, case_id, revision, area_id):
    return bool(
        tx.execute(
            """UPDATE cases SET area_id=?,updated_at=? WHERE owner_id=? AND id=? AND revision=?
        AND state='searching' AND search_until>? AND EXISTS
        (SELECT 1 FROM areas WHERE owner_id=? AND case_id=? AND revision=? AND id=?)""",
            (area_id, now(), owner_id, case_id, revision, now(), owner_id, case_id, revision, area_id),
        ).rowcount
    )


def register_source(
    tx, *, owner_id, case_id, kind, media_id, point, observed_at, time_basis, camera_id=None
):
    case = owned_case(tx, owner_id, case_id)
    if case["state"] != "searching" or case["search_until"] <= now():
        raise error(409, "inactive", "Search is inactive")
    media = media_row(tx, owner_id, media_id)
    observed_at = timestamp(observed_at)
    if not observed_at:
        time_basis = "unknown"
    if point is not None and (
        set(point) != {"lat", "lon"} or not -90 <= point["lat"] <= 90 or not -180 <= point["lon"] <= 180
    ):
        raise error(422, "point", "Invalid coordinates")
    key = ["upload", media["sha256"]]
    if kind == "camera":
        key = [
            kind,
            camera_id,
            media["sha256"],
            observed_at if time_basis not in ("received", "unknown") else None,
        ]
    if kind == "guard":
        key = [kind, case["incident_id"]]
    dedupe = digest(dumps(key))
    existing = tx.execute(
        "SELECT id,observed_at FROM sources WHERE case_id=? AND dedupe_key=?", (case_id, dedupe)
    ).fetchone()
    if existing:
        if observed_at and existing["observed_at"] and observed_at != existing["observed_at"]:
            tx.execute(
                "UPDATE sources SET reason='Conflicting reported times',version=version+1,updated_at=? WHERE id=?",
                (now(), existing["id"]),
            )
        return existing["id"], False
    sid, at = uid(), now()
    tx.execute(
        """INSERT INTO sources(id,owner_id,case_id,camera_id,kind,media_id,point_json,observed_at,
        time_basis,received_at,state,dedupe_key,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,'pending',?,?,?)""",
        (
            sid,
            owner_id,
            case_id,
            camera_id,
            kind,
            media_id,
            dumps(point),
            observed_at,
            time_basis,
            at,
            dedupe,
            at,
            at,
        ),
    )
    pin(tx, media_id, "source", sid)
    emit(tx, owner_id, "source.updated", sid, case_id, state="pending")
    return sid, True


def sighting(tx, owner, sid):
    row = tx.execute(
        """SELECT s.*,m.camera_id,m.point_json,m.observed_at,m.time_basis,m.kind AS source_kind
        FROM sightings s JOIN sources m ON m.id=s.source_id AND m.owner_id=s.owner_id AND m.case_id=s.case_id
        WHERE s.owner_id=? AND s.id=?""",
        (owner, sid),
    ).fetchone()
    item = wire(row)
    if item["state"] == "pending":
        alert = tx.execute(
            """SELECT a.message,p.status,p.derivative_id FROM alerts a LEFT JOIN preview_checks p
               ON p.owner_id=a.owner_id AND p.derivative_id=a.preview_id AND p.source_media_id=? AND p.expires_at>?
               WHERE a.owner_id=? AND a.context_type='case' AND a.context_id=? AND a.ref_id=?
               AND a.kind='sighting' ORDER BY a.created_at DESC LIMIT 1""",
            (item["frame_id"], now(), owner, item["case_id"], sid),
        ).fetchone()
        if alert:
            item["alert"] = alert["message"]
            item["preview_id"] = alert["derivative_id"] if alert["status"] == "approved" else None
    item["observed_at"] = timestamp(item["observed_at"], item["offset_ms"])
    return item

"""Shared owner actions for the HTTP router and verified Notification conversation."""

import json
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, ValidationError

from autoeye.config import get_bool

from .common import (
    digest,
    dumps,
    emit,
    error,
    lease,
    media_row,
    now,
    pin,
    queue,
    required,
    timestamp,
    uid,
    wire,
)
from .ingest import case_snapshot, owned_case, register_source, sighting


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True, str_max_length=180)


class Point(Input):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


class Vehicle(Input):
    photo_ids: list[str] = Field(min_length=1, max_length=5)
    make: str | None = None
    model: str | None = None
    year: int | None = Field(None, ge=1880, le=2100)
    color: str | None = None
    body: str | None = None
    plate: str | None = None
    features: list[str] = Field(default_factory=list, max_length=20)


class Case(Input):
    vehicle_id: str | None = None
    watch_id: str | None = None
    incident_id: str | None = None
    origin: Point | None = None
    last_seen_at: str | None = None
    owner_ack: StrictBool
    draft_version: int | None = None


class Review(Input):
    state: Literal["accepted", "dismissed"]
    version: int = Field(ge=1)
    note: str | None = Field(None, max_length=500)


def checked(model, value):
    try:
        return model.model_validate(value).model_dump()
    except ValidationError as exc:
        raise error(422, "validation", "Invalid recovery details") from exc


def vehicle(tx, owner, vid):
    return wire(tx.execute("SELECT * FROM vehicles WHERE id=? AND owner_id=?", (vid, owner)).fetchone())


def add_vehicle(tx, owner, body, *, fixture_id=None):
    info = checked(Vehicle, body)
    from .vision import WEIGHTS

    if any(not cue or cue.casefold() in WEIGHTS for cue in info["features"]):
        raise error(422, "feature", "Use distinguishing features separate from standard attributes")
    vid, at = fixture_id or uid(), now()
    for mid in info["photo_ids"]:
        if media_row(tx, owner, mid)["kind"] not in ("photo", "snapshot"):
            raise error(422, "reference_required", "Supply an original vehicle photo")
    tx.execute(
        """INSERT INTO vehicles (id,owner_id,photo_ids_json,make,model,year,color,body,plate,features_json,created_at,updated_at)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
        (
            vid,
            owner,
            dumps(info["photo_ids"]),
            *[info[k] for k in ("make", "model", "year", "color", "body", "plate")],
            dumps(info["features"]),
            at,
            at,
        ),
    )
    for mid in info["photo_ids"]:
        pin(tx, mid, "vehicle", vid)
    return vehicle(tx, owner, vid)


def guard(tx, owner, fields):
    from autoeye.parking.read import guard_context

    return required(guard_context(tx, owner, fields["watch_id"], fields["incident_id"]))


def draft(tx, owner, did):
    row = required(
        tx.execute(
            """SELECT * FROM asi_drafts WHERE id=? AND owner_id=? AND state='open' AND expires_at>?""",
            (did, owner, now()),
        ).fetchone()
    )
    fields = json.loads(row["fields_json"])
    for source, target in (("point", "origin"), ("observed_at", "last_seen_at")):
        if fields.get(source) and not fields.get(target):
            fields[target] = fields[source]
    missing = []
    if fields.get("watch_id") and fields.get("incident_id"):
        ctx = guard(tx, owner, fields)
        fields.update(origin=ctx["point"], last_seen_at=ctx["observed_at"])
        if not (
            ctx["reference_media_id"]
            or ctx["vehicle_id"]
            or fields.get("vehicle_id")
            or fields.get("photo_ids")
        ):
            missing.append("photo_ids")
    else:
        if fields.get("watch_id") or fields.get("incident_id"):
            missing.append("incident_id" if fields.get("watch_id") else "watch_id")
        if not fields.get("vehicle_id") and not fields.get("photo_ids"):
            missing.append("photo_ids")
    if fields.get("vehicle_id"):
        vehicle(tx, owner, fields["vehicle_id"])
    for mid in fields.get("photo_ids", []):
        if media_row(tx, owner, mid)["kind"] not in ("photo", "snapshot"):
            raise error(422, "reference_required", "Supply a vehicle photo")
    if fields.get("origin"):
        fields["origin"] = checked(Point, fields["origin"])
    else:
        missing.append("origin")
    if fields.get("last_seen_at"):
        fields["last_seen_at"] = timestamp(fields["last_seen_at"])
    else:
        missing.append("last_seen_at")
    return {
        "version": row["version"],
        "missing": missing,
        "normalized": fields,
        "uncertainties": missing,
        "recap": {
            "origin": fields.get("origin"),
            "last_seen_at": fields.get("last_seen_at"),
            "reference_count": len(fields.get("photo_ids", [])),
            "incident_id": fields.get("incident_id"),
        },
    }


def validate_draft(owner_id, draft_id, version=None):
    from autoeye.core import db

    with db.read() as tx:
        result = draft(tx, owner_id, draft_id)
        if version is not None and result["version"] != version:
            raise error(409, "draft_changed", "Review the latest draft before confirming")
        return result


def once(owner, verb, key, body, action):
    from autoeye.core import db

    if not key or len(key) > 256:
        raise error(400, "key_required", "A command key is required")
    scope = dumps([owner, verb])
    h = digest(dumps(body))
    with db.tx() as tx:
        prior = tx.execute(
            "SELECT * FROM recovery_actions WHERE scope=? AND key_hash=?", (scope, digest(key))
        ).fetchone()
        if prior:
            if prior["body_hash"] != h:
                raise error(409, "key_conflict", "Request changed")
            owned_case(tx, owner, prior["case_id"])
            return json.loads(prior["result_json"])
        data = action(tx)
        tx.execute(
            "INSERT INTO recovery_actions VALUES (?,?,?,?,?,?)",
            (scope, digest(key), h, dumps(data), data.get("case_id", data["id"]), now()),
        )
        return data


def anchor(tx, owner, cid):
    row = owned_case(tx, owner, cid)
    items = [
        sighting(tx, owner, r[0])
        for r in tx.execute(
            "SELECT id FROM sightings WHERE case_id=? AND owner_id=? AND state='accepted'", (cid, owner)
        )
    ]
    anchors = [
        (r["observed_at"], r["id"], r["point"])
        for r in items
        if r["point"]
        and r["time_basis"] not in ("received", "unknown")
        and r["observed_at"]
        and r["observed_at"] > row["last_seen_at"]
    ]
    return max(anchors, default=(row["last_seen_at"], "", json.loads(row["origin_json"])))


def area_job(tx, owner, cid):
    case = owned_case(tx, owner, cid)
    if case["state"] != "searching" or case["search_until"] <= now():
        return
    observed, _, point = anchor(tx, owner, cid)
    revision = case["revision"]
    queue(
        tx,
        owner,
        "geo",
        "area.compute",
        {"case_id": cid, "revision": revision, "origin": point, "observed_at": observed},
        f"area:{cid}:{revision}",
    )


def create_case(owner_id, body, key, draft_id=None):
    data = checked(Case, body)
    if not data["owner_ack"]:
        raise error(422, "confirmation", "Confirm permission before starting recovery")

    def create(tx):
        owner = owner_id
        facts = data
        if draft_id:
            current = draft(tx, owner, draft_id)
            if data["draft_version"] != current["version"] or current["missing"]:
                raise error(409, "draft_changed", "Review the latest draft before confirming")
            facts = current["normalized"]
            tx.execute(
                "UPDATE asi_drafts SET state='confirmed',updated_at=? WHERE id=? AND owner_id=?",
                (now(), draft_id, owner),
            )
        wid, iid, vid = (facts.get(k) for k in ("watch_id", "incident_id", "vehicle_id"))
        ctx = None
        if wid or iid:
            if not (wid and iid) or (
                not draft_id and (facts.get("origin") or facts.get("last_seen_at"))
            ):
                raise error(422, "guard_pair", "Select one watch and a corresponding incident")
            ctx = guard(tx, owner, facts)
            existing = tx.execute(
                "SELECT id FROM cases WHERE owner_id=? AND incident_id=? AND state!='closed'",
                (owner, iid),
            ).fetchone()
            if existing:
                return case_snapshot(tx, owner, existing[0])
            point, at = ctx["point"], ctx["observed_at"]
            vid = vid or ctx["vehicle_id"]
            if not vid and ctx["reference_media_id"]:
                vid = add_vehicle(tx, owner, {"photo_ids": [ctx["reference_media_id"]]})["id"]
        else:
            point, at = facts.get("origin"), facts.get("last_seen_at")
        if not vid and draft_id and facts.get("photo_ids"):
            vid = add_vehicle(tx, owner, {k: facts[k] for k in Vehicle.model_fields if k in facts})["id"]
        if not vid:
            raise error(422, "reference_required", "A usable vehicle photo is required")
        reference = vehicle(tx, owner, vid)
        if not reference["photo_ids"]:
            raise error(422, "reference_required", "A usable vehicle photo is required")
        for mid in reference["photo_ids"]:
            media_row(tx, owner, mid)
        at = timestamp(at)
        if not point or not at or at > now(120):
            raise error(422, "last_seen", "Verify last known time and point")
        cid, created = uid(), now()
        tx.execute(
            """INSERT INTO cases(id,owner_id,vehicle_id,watch_id,incident_id,origin_json,last_seen_at,
            state,search_until,created_at,updated_at) VALUES (?,?,?,?,?,?,?,'searching',?,?,?)""",
            (cid, owner, vid, wid, iid, dumps(point), at, lease(), created, created),
        )
        if facts.get("note"):
            tx.execute(
                "INSERT INTO case_notes VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    uid(),
                    owner,
                    cid,
                    "owner",
                    str(facts["note"])[:1000],
                    at,
                    "reported",
                    digest(key),
                    created,
                ),
            )
        if ctx:
            if ctx["clip_id"]:
                clip = media_row(tx, owner, ctx["clip_id"])
                sid, created_source = register_source(
                    tx,
                    owner_id=owner,
                    case_id=cid,
                    kind="guard",
                    media_id=clip["id"],
                    point=point,
                    observed_at=clip["observed_at"],
                    time_basis=clip["time_basis"],
                    camera_id=ctx["camera_id"],
                )
                if created_source:
                    queue(
                        tx,
                        owner,
                        "vision",
                        "vision.scan",
                        {"source_id": sid, "case_id": cid},
                        f"vision.scan:{cid}:{sid}",
                    )
            elif ctx["through_ms"] > ctx["start_ms"] and not get_bool("AE_LOCAL_WORKSPACE"):
                queue(
                    tx,
                    owner,
                    "camera",
                    "replay.render",
                    {
                        "watch_id": wid,
                        "case_id": cid,
                        "speed": 1,
                        "from_ms": max(0, ctx["start_ms"] - 5000),
                        "to_ms": min(ctx["through_ms"], (ctx["end_ms"] or ctx["start_ms"]) + 5000),
                    },
                    f"origin:{cid}:{iid}",
                )
        area_job(tx, owner, cid)
        emit(tx, owner, "case.updated", cid, cid, state="searching")
        return case_snapshot(tx, owner, cid)

    def confirmed(tx):
        result = create(tx)
        if draft_id:
            tx.execute(
                "UPDATE asi_drafts SET result_ref=? WHERE id=? AND owner_id=?",
                (result["id"], draft_id, owner_id),
            )
        return result

    return once(owner_id, "create", key, [data, draft_id], confirmed)


def review_sighting(owner_id, sighting_id, body, key):
    action = checked(Review, body)

    def review(tx):
        item = sighting(tx, owner_id, sighting_id)
        cid = item["case_id"]
        case = owned_case(tx, owner_id, cid)
        if case["state"] == "closed" or item["version"] != action["version"]:
            raise error(409, "stale", "Review has changed or the case is closed")
        before = anchor(tx, owner_id, cid)
        tx.execute(
            "UPDATE sightings SET state=?,note=?,version=version+1,updated_at=? WHERE id=? AND owner_id=?",
            (action["state"], action["note"], now(), sighting_id, owner_id),
        )
        if before != anchor(tx, owner_id, cid):
            tx.execute(
                "UPDATE cases SET area_id=NULL,revision=revision+1,version=version+1,updated_at=? WHERE id=?",
                (now(), cid),
            )
            area_job(tx, owner_id, cid)
        for export in tx.execute(
            "SELECT id,selection_json FROM exports WHERE case_id=? AND state!='blocked'", (cid,)
        ):
            if sighting_id in json.loads(export["selection_json"])["sighting_ids"]:
                tx.execute(
                    "UPDATE exports SET state='blocked',reason='Review changed',version=version+1 WHERE id=?",
                    (export["id"],),
                )
        emit(tx, owner_id, "sighting.reviewed", sighting_id, cid, state=action["state"])
        return sighting(tx, owner_id, sighting_id)

    return once(owner_id, "review:" + sighting_id, key, action, review)


def case_summary(owner_id, case_id):
    from autoeye.core import db

    from .evidence import timeline

    with db.read() as tx:
        case = case_snapshot(tx, owner_id, case_id)
        facts = [
            {
                "id": case_id,
                "source": "guard" if case["incident_id"] else "owner",
                "time_basis": "reported",
                "observed_at": case["last_seen_at"],
                "point": case["origin"],
            }
        ]
        facts += [
            wire(r)
            for r in tx.execute(
                "SELECT * FROM case_notes WHERE owner_id=? AND case_id=?", (owner_id, case_id)
            )
        ]
        for row in tx.execute(
            "SELECT id FROM sightings WHERE owner_id=? AND case_id=?", (owner_id, case_id)
        ):
            item = sighting(tx, owner_id, row[0])
            facts.append({**item, "source": "possible visual match"})
        return {"case": case, "facts": timeline(facts)}


class Change(Input):
    state: Literal["searching", "paused", "closed"] | None = None
    report_number: str | None = None
    version: int = Field(ge=1)


def change(tx, owner, cid, body):
    old = owned_case(tx, owner, cid)
    if old["version"] != body.version or old["state"] == "closed":
        raise error(409, "stale", "Refresh this case")
    state = body.state or old["state"]
    changed = state != old["state"] or (body.state == "searching" and old["search_until"] <= now())
    expiry = lease() if changed and state == "searching" else old["search_until"]
    number = body.report_number if "report_number" in body.model_fields_set else old["report_number"]
    tx.execute(
        """UPDATE cases SET state=?,report_number=?,search_until=?,version=version+1,
                revision=revision+?,updated_at=?,area_id=CASE WHEN ? THEN NULL ELSE area_id END WHERE id=?""",
        (state, number, expiry, int(changed), now(), changed, cid),
    )
    if number != old["report_number"]:
        tx.execute(
            "UPDATE exports SET state='blocked',reason='Report changed',version=version+1 WHERE case_id=?",
            (cid,),
        )
    if state == "closed":
        tx.execute("UPDATE invites SET revoked_at=? WHERE case_id=?", (now(), cid))
        tx.execute(
            """UPDATE jobs SET state='cancelled' WHERE owner_id=? AND state='queued' AND kind IN
              ('vision.scan','area.compute','search.plan') AND json_extract(payload_json,'$.case_id')=?""",
            (owner, cid),
        )
    elif changed and state == "searching":
        area_job(tx, owner, cid)
    emit(tx, owner, "case.updated", cid, cid, state=state)
    queue(
        tx,
        owner,
        "notification",
        "case.changed",
        {"case_id": cid, "version": body.version + 1, "reason": state},
        f"case:{cid}:{body.version + 1}",
    )
    return case_snapshot(tx, owner, cid)


def update_case(owner_id, case_id, body, key):
    try:
        update = Change.model_validate(body)
    except ValidationError as exc:
        raise error(422, "validation", "Invalid recovery update") from exc
    return once(
        owner_id,
        "update:" + case_id,
        key,
        update.model_dump(exclude_unset=True),
        lambda tx: change(tx, owner_id, case_id, update),
    )

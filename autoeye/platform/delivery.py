"""Alerts and the ASI:One outbox.

stage_alert   persist one logical alert (unique per owner/kind/context/ref/revision)
              and queue one text delivery per verified, alert-enabled binding.
flush         Notification's interval loop: re-check binding and permission, send in
              the binding's latest chat session, record sent/failed/unknown.
ack           a ChatAcknowledgement for the msg_id marks it acknowledged.
latest        the last alerts for `latest alerts`, whether or not live delivery worked.
"""

import logging
import uuid
from zoneinfo import ZoneInfo

from ..core import db, events
from ..core.util import iso, later, now, parse_iso, uid
from . import links, pairing

log = logging.getLogger("autoeye.delivery")
PACIFIC = ZoneInfo("America/Los_Angeles")
RETRY_S = (2, 10, 30)

WATCH_KINDS = {"departure", "movement", "interaction", "impact", "glass_change", "obstruction", "outage",
               "restored", "recording_failed"}
TITLES = {
    "departure": "Possible departure", "movement": "Car movement", "interaction": "Possible interaction",
    "impact": "Possible impact", "glass_change": "Possible glass change", "obstruction": "Camera view blocked",
    "outage": "Camera outage", "restored": "Camera restored", "recording_failed": "Recording problem",
    "sighting": "Possible sighting", "car_moved": "Your car may have moved",
    "car_break_in": "🚨 Possible break-in at your car",
    "car_ai_review": "🤖 AI review of your car alert", "case_changed": "Case update",
    "police_escalation": "Police evidence packet ready", "test": "AutoEye test alert",
}


CAR_KINDS = {"car_moved", "car_break_in", "car_ai_review"}


def local_time(observed_at: str | None) -> str:
    if not observed_at:
        return "time unknown"
    dt = parse_iso(observed_at).astimezone(PACIFIC)
    return dt.strftime("%-I:%M %p %Z, %a %-d %b")


def _context(intent: dict) -> tuple[str, str]:
    if intent.get("watch_id"):
        return "watch", intent["watch_id"]
    if intent.get("case_id"):
        return "case", intent["case_id"]
    if intent.get("pairing_id"):
        return "pairing", intent["pairing_id"]
    raise ValueError("alert needs watch_id, case_id or pairing_id")


def incident_facts(tx, owner_id, incident_id):
    """Owner-checked incident with its watch's space and camera, or None (never raises)."""
    if not incident_id:
        return None
    try:
        row = tx.execute(
            """SELECT i.id, i.watch_id, i.kind, i.reason, i.state, i.observed_at, i.version,
                      w.space_id, w.camera_id, w.lot_id
               FROM incidents i JOIN watches w ON w.id = i.watch_id
               WHERE i.id = ? AND w.owner_id = ? AND w.purge_requested = 0""",
            (incident_id, owner_id),
        ).fetchone()
    except Exception:  # parking tables absent (parking not merged in this checkout)
        return None
    return dict(row) if row else None


def render(tx, owner_id: str, intent: dict) -> str:
    """Owner-facing text. No plates, home addresses or bystander details."""
    kind = intent["kind"]
    title = TITLES.get(kind, "AutoEye update")
    when = local_time(intent.get("observed_at"))
    basis = intent.get("time_basis", "unknown")
    clock = " (demo replay clock)" if basis == "replay" else ""
    if kind == "test":
        return (f"**{title} · synthetic**\n\nThis is a paired delivery test sent at {when}. "
                "Nothing real is being monitored.")
    if kind == "car_ai_review":
        car = intent.get("label") or "your car"
        sim = " *(simulation: AI-generated footage)*" if intent.get("simulated") else ""
        words = {"person_at_car": "person at the car", "door_open": "door open", "window_broken": "window broken",
                 "car_gone": "car gone"}
        seen = ", ".join(words[f] for f in intent.get("flags") or [] if f in words)
        return (f"### {title}{sim}\n{intent.get('model') or 'The vision model'} compared the picture of **{car}** "
                f"from when you started watching with the latest one from **{intent.get('camera') or 'your camera'}**:"
                f"\n\n> {intent.get('summary') or 'No clear change.'}\n\n"
                + (f"Seen: **{seen}**. " if seen else "")
                + "This is an automated reading of a low-resolution camera picture, not a determination.")
    if kind == "car_break_in":
        car = intent.get("label") or "the car you marked"
        sim = " *(simulation: AI-generated footage)*" if intent.get("simulated") else ""
        return (f"### {title}{sim}\nAt {when}, camera **{intent.get('camera') or 'your camera'}** saw someone at "
                f"**{car}** and the car no longer looks the way it did. Someone may be breaking in.\n\n"
                "If it is not you, call the police "
                "(000 in Australia, 911 in the US). Reply **escalate to police** to prepare a reviewed evidence "
                "packet, or **latest alerts** for more.")
    if kind == "police_escalation":
        car = intent.get("label") or "your vehicle"
        sim = " *(simulation: demo footage only — do not submit to real police)*" if intent.get("simulated") else ""
        jur = intent.get("jurisdiction_name") or "your local police department"
        return (f"### {title}{sim}\nYour reviewed police evidence packet for **{car}** at "
                f"**{intent.get('camera') or 'the recorded camera'}** ({when}) is ready to download.\n\n"
                f"AutoEye does not file police reports automatically. Download the ZIP and submit it to **{jur}** "
                "using the reporting instructions in AutoEye.")
    if kind == "car_moved":
        car = intent.get("label") or "the car you marked"
        return (f"### {title}\nAt {when}, {car} no longer matches what camera **{intent.get('camera') or 'your camera'}** "
                "saw when you started watching. It may have driven away, or something may be blocking the view.\n\n"
                "Open **Parking Guard** in AutoEye to compare the two pictures. Reply **latest alerts** for more.")
    if kind in WATCH_KINDS:
        inc = incident_facts(tx, owner_id, intent.get("incident_id"))
        space = (inc or {}).get("space_id") or "your space"
        reason = (inc or {}).get("reason") or ""
        body = {
            "departure": f"At {when}{clock}, the car moved out of {space} and the space stayed empty. **Was that you?**",
            "interaction": f"At {when}{clock}, someone stayed beside the car in {space}.",
            "obstruction": f"At {when}{clock}, the camera view of {space} became blocked. Monitoring is degraded.",
            "outage": f"At {when}{clock}, the camera feed for {space} stopped. The recording shows a gap.",
            "restored": f"At {when}{clock}, the camera view of {space} is back.",
        }.get(kind, f"At {when}{clock}: {reason or kind.replace('_', ' ')} at {space}.")
        actions = {
            "departure": "Reply **this was me**, **start recovery**, **show map** or **what happened**.",
        }.get(kind, "Reply **show map** or **what happened**.")
        return (f"### {title}\n{body}\n\nSource: camera {(inc or {}).get('camera_id') or 'on this watch'} · "
                f"camera flags describe what was seen, not who was driving.\n\n{actions}")
    if kind == "sighting":
        facts = _sighting_facts(tx, owner_id, intent.get("sighting_id"))
        lines = [f"### {title}", f"Observed {facts.get('where') or 'at a camera in the search area'}, {when}{clock}."]
        if facts.get("matched"):
            lines.append("Matches: " + ", ".join(facts["matched"]) + ".")
        if facts.get("conflicts"):
            lines.append("Conflicts: " + ", ".join(facts["conflicts"]) + ".")
        if facts.get("unknown"):
            lines.append("Unknown: " + ", ".join(facts["unknown"]) + ".")
        lines.append("\nThis is a possible sighting, not a confirmed location. Reply **show location**, "
                     "**relevant** or **dismiss**.")
        return "\n".join(lines)
    if kind == "case_changed":
        return f"### {title}\nYour recovery case changed ({intent.get('reason') or 'updated'}). Reply **what happened**."
    return f"### {title}\n{when}"


def _sighting_facts(tx, owner_id, sighting_id) -> dict:
    try:
        from ..recovery import read as recovery_read

        return recovery_read.sighting_facts(tx, owner_id, sighting_id) or {}
    except (ImportError, AttributeError):
        return {}


def wire(row) -> dict:
    return {"id": row["id"], "created_at": row["created_at"], "kind": row["kind"], "watch_id": row["watch_id"],
            "case_id": row["case_id"], "ref_id": row["ref_id"], "message": row["message"], "read": bool(row["read"]),
            "delivery": row["delivery"]}


def stage_alert(tx, owner_id: str, intent: dict) -> dict:
    """Create one logical alert and queue its text for the owner's verified binding."""
    context_type, context_id = _context(intent)
    revision = int(intent.get("revision") or 1)
    existing = tx.execute(
        "SELECT * FROM alerts WHERE owner_id=? AND kind=? AND context_id=? AND ref_id=? AND logical_revision=?",
        (owner_id, intent["kind"], context_id, intent["ref_id"], revision),
    ).fetchone()
    if existing is not None:
        return wire(existing)
    alert_id, ts = uid(), iso()
    message = render(tx, owner_id, intent)
    tx.execute(
        "INSERT INTO alerts(id, owner_id, kind, context_type, context_id, ref_id, logical_revision, watch_id, case_id, "
        "incident_id, sighting_id, observed_at, time_basis, preview_id, message, created_at, updated_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (alert_id, owner_id, intent["kind"], context_type, context_id, intent["ref_id"], revision,
         intent.get("watch_id"), intent.get("case_id"), intent.get("incident_id"), intent.get("sighting_id"),
         intent.get("observed_at"), intent.get("time_basis", "unknown"), intent.get("preview_id"), message, ts, ts),
    )
    bindings = tx.execute(
        "SELECT id FROM asi_bindings WHERE owner_id=? AND state='verified' AND allow_alerts=1", (owner_id,)
    ).fetchall()
    for b in bindings:
        body = message
        if intent["kind"] in CAR_KINDS and intent.get("watch_id"):
            # Each chat gets its own single-use link straight to the car (1 hour).
            link = links.issue_link(owner_id, b["id"], {"view": "car_watch", "watch_id": intent["watch_id"]},
                                    tx=tx, ttl_seconds=3600)
            if link:
                body = f"{message}\n\n**Watch it in AutoEye:** {link}"
        elif intent["kind"] == "police_escalation" and intent.get("escalation_id"):
            link = links.issue_link(owner_id, b["id"],
                                    {"view": "escalation", "escalation_id": intent["escalation_id"]},
                                    tx=tx, ttl_seconds=3600)
            if link:
                body = f"{message}\n\n**Open police packet in AutoEye:** {link}"
        tx.execute(
            "INSERT OR IGNORE INTO asi_outbox(id, owner_id, binding_id, alert_id, effect_key, body, next_at, msg_id, "
            "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (uid(), owner_id, b["id"], alert_id, f"alert:{alert_id}:text", body, ts, str(uuid.uuid4()), ts, ts),
        )
    events.emit(tx, owner_id=owner_id, name="alert.created", entity_id=alert_id,
                data={"alert_id": alert_id, "kind": intent["kind"], context_type + "_id": context_id})
    return wire(tx.execute("SELECT * FROM alerts WHERE id=?", (alert_id,)).fetchone())


def queue_followup(tx, owner_id: str, alert_id: str, body: str, effect: str) -> None:
    for b in tx.execute("SELECT id FROM asi_bindings WHERE owner_id=? AND state='verified' AND allow_alerts=1",
                        (owner_id,)).fetchall():
        ts = iso()
        tx.execute(
            "INSERT OR IGNORE INTO asi_outbox(id, owner_id, binding_id, alert_id, effect_key, body, next_at, msg_id, "
            "created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
            (uid(), owner_id, b["id"], alert_id, f"alert:{alert_id}:{effect}", body, ts, str(uuid.uuid4()), ts, ts),
        )


def _set_state(tx, row, state, **extra):
    sets = ", ".join(f"{k}=?" for k in extra)
    tx.execute(f"UPDATE asi_outbox SET state=?, updated_at=?, version=version+1{', ' + sets if sets else ''} WHERE id=?",
               (state, iso(), *extra.values(), row["id"]))
    if row["alert_id"] and row["effect_key"].endswith(":text"):
        tx.execute("UPDATE alerts SET delivery=?, updated_at=? WHERE id=?", (state if state != "cancelled" else "failed",
                                                                            iso(), row["alert_id"]))
        events.emit(tx, owner_id=row["owner_id"], name="alert.updated", entity_id=row["alert_id"],
                    data={"alert_id": row["alert_id"], "delivery": state})


async def send_in_session(ctx, destination: str, message, session: str | None):
    """Send with the chat's session id so ASI:One attaches it to the right conversation."""
    if not session:
        return await ctx.send(destination, message)
    previous = getattr(ctx, "_session", None)
    ctx._session = uuid.UUID(session)
    try:
        return await ctx.send(destination, message)
    finally:
        ctx._session = previous


async def flush(ctx, limit: int = 10) -> int:
    from ..agent import chat_message

    if not db.db_path().exists():
        return 0
    with db.tx() as tx:
        if not db.table_exists(tx, "asi_outbox"):
            return 0
        due = tx.execute("SELECT * FROM asi_outbox WHERE state='queued' AND next_at<=? ORDER BY created_at LIMIT ?",
                         (iso(), limit)).fetchall()
    sent = 0
    for row in due:
        with db.read() as rd:
            b = rd.execute("SELECT * FROM asi_bindings WHERE id=?", (row["binding_id"],)).fetchone()
        route = pairing.open_route(b["route_ciphertext"]) if b else None
        if (b is None or b["state"] != "verified" or not b["allow_alerts"] or b["owner_id"] != row["owner_id"]
                or parse_iso(b["expires_at"]) <= now() or route is None):
            with db.tx() as tx:
                _set_state(tx, row, "cancelled", error_code="binding_inactive")
            continue
        message = chat_message(row["body"], end_session=False)
        message.msg_id = uuid.UUID(row["msg_id"])
        try:
            status = await send_in_session(ctx, route["sender"], message, route.get("session"))
            outcome = str(getattr(status, "status", "")).lower()
        except Exception:
            log.exception("outbox send raised")
            outcome = "unknown"
        with db.tx() as tx:
            if "delivered" in outcome or "sent" in outcome:
                _set_state(tx, row, "sent", attempt=row["attempt"] + 1)
                sent += 1
            elif "failed" in outcome and row["attempt"] < len(RETRY_S):
                tx.execute("UPDATE asi_outbox SET attempt=attempt+1, next_at=?, error_code=?, updated_at=? WHERE id=?",
                           (later(seconds=RETRY_S[row["attempt"]]), "transient", iso(), row["id"]))
            elif "failed" in outcome:
                _set_state(tx, row, "failed", attempt=row["attempt"] + 1, error_code="send_failed")
            else:
                _set_state(tx, row, "unknown", attempt=row["attempt"] + 1, error_code="ambiguous")
    return sent


def ack(msg_id: str) -> None:
    if not db.db_path().exists():
        return
    with db.tx() as tx:
        if not db.table_exists(tx, "asi_outbox"):
            return
        row = tx.execute("SELECT * FROM asi_outbox WHERE msg_id=?", (msg_id,)).fetchone()
        if row is not None and row["state"] in ("sent", "unknown"):
            _set_state(tx, row, "acknowledged", ack_at=iso())


def latest(owner_id: str, limit: int = 5) -> list[dict]:
    with db.tx() as tx:
        rows = tx.execute("SELECT * FROM alerts WHERE owner_id=? ORDER BY created_at DESC LIMIT ?",
                          (owner_id, limit)).fetchall()
        tx.execute("UPDATE alerts SET read=1 WHERE owner_id=? AND read=0", (owner_id,))
    return [wire(r) for r in rows]


def latest_context(owner_id: str, kinds: set[str] | None = None) -> dict | None:
    with db.read() as rd:
        rows = rd.execute("SELECT * FROM alerts WHERE owner_id=? AND kind!='test' ORDER BY created_at DESC LIMIT 20",
                          (owner_id,)).fetchall()
    for r in rows:
        if kinds is None or r["kind"] in kinds:
            return dict(r)
    return None


# ── Notification job handlers ───────────────────────────────────────────────


async def handle_alert_deliver(job, ctx) -> dict:
    from ..contracts import AlertIntent

    intent = AlertIntent.model_validate(job.payload).model_dump()
    with db.tx() as tx:
        alert = stage_alert(tx, job.owner_id, intent)
        ctx.finish(tx, {"alert_id": alert["id"]})
    return {"alert_id": alert["id"]}


async def handle_alert_test(job, ctx) -> dict:
    p = job.payload
    with db.tx() as tx:
        b = tx.execute("SELECT * FROM asi_bindings WHERE id=? AND owner_id=? AND state='verified'",
                       (p["pairing_id"], job.owner_id)).fetchone()
        if b is None:
            ctx.finish(tx, {"skipped": "pairing not verified"})
            return {"skipped": "pairing not verified"}
        alert = stage_alert(tx, job.owner_id, {"kind": "test", "ref_id": job.id, "pairing_id": b["id"],
                                               "observed_at": iso(), "time_basis": "received"})
        ctx.finish(tx, {"alert_id": alert["id"]})
    return {"alert_id": alert["id"]}


async def handle_alert_preview(job, ctx) -> dict:
    """Privacy → Notification: one safe image follow-up if allowed, else a withheld note."""
    p = job.payload
    with db.tx() as tx:
        alert = tx.execute("SELECT * FROM alerts WHERE id=? AND owner_id=?", (p["alert_id"], job.owner_id)).fetchone()
        if alert is None:
            ctx.finish(tx, {"skipped": "unknown alert"})
            return {"skipped": "unknown alert"}
        b = tx.execute("SELECT * FROM asi_bindings WHERE owner_id=? AND state='verified' AND allow_photos=1",
                       (job.owner_id,)).fetchone()
        if p.get("preview_id") and b is not None:
            link = links.issue_link(job.owner_id, b["id"], {"view": "photo", "media_id": p["preview_id"]}, tx=tx)
            body = (f"Masked photo for this alert ({local_time(alert['observed_at'])}): [view photo]({link})\n\n"
                    "_Copies shared in chat may persist in your chat history._") if link else None
        else:
            body = "Preview withheld: AutoEye could not confirm every face and plate was masked."
        if body:
            queue_followup(tx, job.owner_id, alert["id"], body, "image")
        ctx.finish(tx, {"alert_id": alert["id"], "image": bool(p.get("preview_id"))})
    return {"alert_id": alert["id"]}


async def handle_case_changed(job, ctx) -> dict:
    p = job.payload
    with db.tx() as tx:
        alert = stage_alert(tx, job.owner_id, {"kind": "case_changed", "ref_id": p["case_id"], "case_id": p["case_id"],
                                               "revision": int(p.get("version") or 1), "observed_at": iso(),
                                               "time_basis": "received", "reason": p.get("reason")})
        ctx.finish(tx, {"alert_id": alert["id"]})
    return {"alert_id": alert["id"]}


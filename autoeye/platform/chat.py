"""Notification's three paths: public sample, pairing, and the verified private router.

Every private action is chosen from a fixed allowlist, bound to a specific alert,
watch or case owned by the verified binding's owner, and mutations need an
explicit confirmation. Text in messages never selects an owner or a case id.
"""

import logging
import re

from ..core import db
from ..core.errors import ApiError
from ..core.util import dumps, iso, later, loads, uid
from . import delivery, links, marketplace, pairing
from .notification import notification_public_demo

log = logging.getLogger("autoeye.chat")
DRAFT_TTL_MIN = 30

INTENTS = [
    ("latest_alerts", r"\b(latest|recent|any|missed)\b.*\balerts?\b|^alerts?$"),
    ("this_was_me", r"\b(this|that|it) was me\b|\bit'?s me\b"),
    ("start_recovery", r"\bstart recovery\b|\brecover(y)?\b.*\b(start|begin|open)\b|\bmy car (is|was) (gone|stolen|missing)\b|\bstolen\b"),
    ("confirm", r"^\s*(confirm|yes,? (start|confirm)|i confirm|go ahead)\b"),
    ("cancel", r"^\s*(cancel|never ?mind|stop that)\b"),
    ("show_map", r"\bshow (map|location|me)\b|\bopen (the )?map\b|\bcompare on map\b|\bwhere\b.*\b(seen|sighting)\b"),
    ("what_happened", r"\bwhat happened\b|\btimeline\b|\bsummary\b"),
    ("relevant", r"^\s*(relevant|that'?s (it|my car)|accept)\b"),
    ("dismiss", r"^\s*(dismiss|not (it|my car)|wrong car)\b"),
    ("pause", r"^\s*pause\b"),
    ("resume", r"^\s*resume\b"),
    ("close_case", r"\bclose (the )?case\b"),
    ("escalate", r"\bescalate\b|\breport\b.*\bpolice\b|\bsend\b.*\bpolice\b|\bpolice (packet|escalation|report)\b"),
    ("prepare_report", r"\b(prepare|build|make) (a |the )?(police )?report\b"),
    ("weather", r"\bweather\b|\bmetar\b|\bvisibility\b|\bforecast\b"),
    ("transit", r"\btransit\b|\bsubway\b|\bbus\b|\bmetro\b|\btrain\b"),
    ("redact", r"\b(redact|sanitize|scrub|pii|promptshield)\b"),
    ("parking", r"\bpark(ing)?\b|\bwhere should i\b|\bwhich lot\b"),
    ("recovery", r"^\s*recovery\s*$"),
    ("help", r"^\s*(hi|hello|hey|help|menu|start|\?)\W*$"),
]
_COMPILED = [(name, re.compile(rx, re.I)) for name, rx in INTENTS]


def classify(text: str) -> str | None:
    for name, rx in _COMPILED:
        if rx.search(text):
            return name
    return None


async def respond(ctx, sender: str, text: str):
    """Responder for the Notification role (see autoeye.agent.Reply)."""
    from ..agent import Reply

    session = str(getattr(ctx, "session", "") or "") or None
    challenge = pairing.parse_pair(text)
    if challenge:
        try:
            return Reply(pairing.claim(challenge, sender, session), end_session=False)
        except ApiError as err:
            return Reply(f"Pairing is unavailable right now ({err.message}).")
    binding = pairing.binding_for(sender)
    if binding is None:
        return Reply(notification_public_demo(text))
    pairing.touch_session(binding["id"], sender, session)
    intent = classify(text)
    if intent in ("weather", "transit", "redact"):
        try:
            reply = await _marketplace_chat(binding, intent, text)
        except ApiError as err:
            reply = f"I couldn't reach that partner agent yet: {err.message}"
        except Exception:
            log.exception("marketplace chat action failed")
            reply = "Partner agent check failed right now. Try again in a moment."
        return Reply(reply, end_session=False)
    try:
        reply = private(binding, text)
    except ApiError as err:
        reply = f"I couldn't do that yet: {err.message}"
    except Exception:
        log.exception("private chat action failed")
        reply = "Something went wrong on the AutoEye host. Nothing was changed. Try again in a moment."
    return Reply(reply, end_session=False)  # keep the paired conversation open for alerts


# ── private router ──────────────────────────────────────────────────────────


def _link(binding, target) -> str:
    url = links.issue_link(binding["owner_id"], binding["id"], target)
    return f"[Open in AutoEye]({url}) (single use, 10 min)" if url else "Open the AutoEye dashboard to see it."


def _open_draft(owner_id: str, binding_id: str, intent: str):
    with db.read() as rd:
        row = rd.execute("SELECT * FROM asi_drafts WHERE owner_id=? AND binding_id=? AND intent=? AND state='open' "
                         "AND expires_at>? ORDER BY created_at DESC LIMIT 1", (owner_id, binding_id, intent, iso())
                         ).fetchone()
    return dict(row) if row else None


def private(binding: dict, text: str) -> str:
    owner = binding["owner_id"]
    intent = classify(text)
    draft = _open_draft(owner, binding["id"], "recovery")

    if intent == "help" or intent is None and draft is None:
        return _menu()
    if intent == "latest_alerts":
        return _latest(owner)
    if intent == "parking":
        return _parking(binding)
    if intent == "show_map":
        return _show_map(binding)
    if intent == "what_happened":
        return _what_happened(owner)
    if intent == "this_was_me":
        return _this_was_me(owner)
    if intent in ("start_recovery", "recovery"):
        return _start_recovery(binding, text)
    if intent == "cancel" and draft:
        with db.tx() as tx:
            tx.execute("UPDATE asi_drafts SET state='cancelled', updated_at=? WHERE id=?", (iso(), draft["id"]))
        return "Recovery draft cancelled. Nothing was created."
    if intent == "confirm" and draft:
        return _confirm_recovery(binding, draft)
    if intent in ("relevant", "dismiss"):
        return _review(owner, "accepted" if intent == "relevant" else "dismissed")
    if intent in ("pause", "resume", "close_case"):
        return _case_action(owner, intent, text)
    if intent in ("escalate", "prepare_report"):
        return _escalate(binding)
    if draft is not None:
        return _add_to_draft(draft, text)
    return _menu()


def _menu() -> str:
    return ("**AutoEye (paired)**\n\n- **parking**: compare nearby lots\n- **weather** / **transit**: check partner agents near your lot\n"
            "- **redact <note>**: scrub PII & secrets via PromptShield\n- **latest alerts** / **what happened**\n"
            "- **show map**\n- **this was me** / **start recovery**\n"
            "- **escalate to police**: prepare a reviewed police evidence packet\n"
            "- **relevant** / **dismiss** a sighting\n"
            "- **pause** / **resume** / **close case**\n\nLive alerts arrive here. If one seems missing, "
            "ask for **latest alerts** at any time.")


async def _marketplace_chat(binding: dict, intent: str, text: str) -> str:
    from ..parking import service

    key = "shield" if intent == "redact" else intent
    if key == "weather":
        ctx = {"lat": service.VENUE[0], "lon": service.VENUE[1]}
        prompt = text if any(ch.isdigit() for ch in text) or " in " in text.lower() else None
    elif key == "transit":
        ctx = {"address": "Oxford St, Darlinghurst NSW, Australia"}
        prompt = text if len(text.split()) > 3 else None
    else:
        cleaned = re.sub(r"^\s*(redact|sanitize|scrub|pii|promptshield)\s*:?\s*", "", text, flags=re.I).strip()
        ctx = {"text": cleaned} if cleaned else {}
        prompt = None
    call = await marketplace.ask_and_wait(binding["owner_id"], key, prompt=prompt, context=ctx, wait_s=15.0)
    header = f"**{call['agent_name']}** (by @{call['creator']} · Fetch.ai A2A)"
    if call["status"] == "replied" and call["reply_text"]:
        return f"{header}\n\n{call['reply_text']}"
    return f"{header}\n\nStatus: {call['status']}. {call.get('error') or 'Check the AutoEye dashboard for the response.'}"


def _latest(owner) -> str:
    alerts = delivery.latest(owner)
    if not alerts:
        return "No alerts yet."
    lines = ["**Latest alerts**"]
    for a in alerts:
        first = a["message"].splitlines()[0].lstrip("# ").strip()
        second = next((ln for ln in a["message"].splitlines()[1:] if ln.strip()), "")
        lines.append(f"- **{first}**: {second}")
    return "\n".join(lines)


def _parking(binding) -> str:
    from ..parking import service

    comp = service.compare_parking(binding["owner_id"], {"lat": service.VENUE[0], "lon": service.VENUE[1], "radius_m": 1000,
                                                         "days": 90, "category": "both", "sort": "recommended"})
    items = comp["items"][:2]
    if not items:
        return "No mapped lots near that destination."
    parts = []
    for it in items:
        lot, h = it["lot"], it["history"]
        cov = f"{lot['visible']} of {lot['total']} spaces" if lot.get("coverage_pct") is not None else "coverage unknown"
        hist = f"{h['combined']} vehicle-related reports" if h.get("combined") is not None else "report data unavailable"
        parts.append(f"**{lot['name']}**: camera views of {cov}; {hist} within {h['radius_m']} m over the last "
                     f"{h['days']} days; {lot['distance_m']} m away.")
    label = " (synthetic fixture data)" if items[0]["history"].get("status") == "fixture" else ""
    link = _link(binding, {"view": "compare", "snapshot_id": comp["snapshot_id"]})
    return ("\n".join(parts) + f"\n\nReports don't measure how many cars park there or unreported crime, and "
            f"this is not a safety guarantee{label}. Compare on map: {link}")


def _show_map(binding) -> str:
    ctx = delivery.latest_context(binding["owner_id"])
    if ctx is None:
        return "Compare lots on the map: " + _link(binding, {"view": "compare"})
    if ctx["kind"] == "sighting" and ctx["sighting_id"]:
        target = {"view": "observation", "case_id": ctx["case_id"], "sighting_id": ctx["sighting_id"]}
    elif ctx["watch_id"]:
        target = {"view": "pin", "watch_id": ctx["watch_id"], "incident_id": ctx["incident_id"]}
    elif ctx["case_id"]:
        target = {"view": "pin", "case_id": ctx["case_id"]}
    else:
        return "No location was recorded for the latest alert."
    return f"Location for the latest {delivery.TITLES.get(ctx['kind'], 'alert').lower()}: " + _link(binding, target)


def _what_happened(owner) -> str:
    ctx = delivery.latest_context(owner)
    if ctx is None:
        return "Nothing has happened on an active watch or case yet."
    if ctx["case_id"]:
        from ..recovery import service as recovery

        summary = recovery.case_summary(owner, ctx["case_id"])
        facts = summary.get("facts", summary) if isinstance(summary, dict) else summary
        return "**What happened**\n" + "\n".join(f"- {f}" for f in (facts if isinstance(facts, list) else [facts]))
    with db.read() as rd:
        inc = delivery.incident_facts(rd, owner, ctx["incident_id"])
    if inc is None:
        return ctx["message"]
    return (f"**What happened** (camera observation)\n- {delivery.local_time(inc['observed_at'])}: "
            f"{inc['reason']}\n- State: {inc['state']}. Camera flags describe what was seen, not who was driving.")


def _this_was_me(owner) -> str:
    ctx = delivery.latest_context(owner, delivery.WATCH_KINDS)
    if ctx is None or not ctx["incident_id"]:
        return "Which event? I don't see a recent watch alert to dismiss."
    from ..parking import service

    with db.read() as rd:
        inc = delivery.incident_facts(rd, owner, ctx["incident_id"])
    if inc is None:
        return "That event is no longer available."
    service.dismiss_incident(owner, ctx["watch_id"], ctx["incident_id"], inc["version"], f"chat:{ctx['id']}:dismiss")
    return "Got it. I marked that event as you. The recording continues."


def _start_recovery(binding, text) -> str:
    owner = binding["owner_id"]
    ctx = delivery.latest_context(owner, {"departure", "movement"})
    fields = {"notes": [text.strip()]}
    if ctx and ctx["watch_id"]:
        fields.update(watch_id=ctx["watch_id"], incident_id=ctx["incident_id"], observed_at=ctx["observed_at"])
    existing = _open_draft(owner, binding["id"], "recovery")
    with db.tx() as tx:
        if existing:
            merged = {**loads(existing["fields_json"], {}), **{k: v for k, v in fields.items() if k != "notes"}}
            merged["notes"] = loads(existing["fields_json"], {}).get("notes", []) + fields["notes"]
            tx.execute("UPDATE asi_drafts SET fields_json=?, updated_at=?, version=version+1 WHERE id=?",
                       (dumps(merged), iso(), existing["id"]))
            fields = merged
        else:
            ts = iso()
            tx.execute("INSERT INTO asi_drafts(id, owner_id, binding_id, intent, fields_json, expires_at, created_at, "
                       "updated_at) VALUES (?,?,?,?,?,?,?,?)",
                       (uid(), owner, binding["id"], "recovery", dumps(fields), later(minutes=DRAFT_TTL_MIN), ts, ts))
    return _recap(fields)


def _recap(fields) -> str:
    if fields.get("watch_id"):
        place = "your monitored space (saved by Parking Guard)"
        when = delivery.local_time(fields.get("observed_at"))
        missing = []
    else:
        place, when = "not given yet", "not given yet"
        missing = ["the last place you saw the car (or drop a pin on the dashboard)", "the date and local time"]
    notes = "; ".join(n for n in fields.get("notes", []) if n)
    lines = ["**Recovery recap (not started yet)**", f"- Last known place: {place}", f"- Last seen: {when}",
             f"- Your description: {notes or 'none yet'}", "- Photo: the saved reference photo, if Parking Guard has one"]
    if missing:
        lines.append("\nStill needed: " + "; ".join(missing) + ".")
        return "\n".join(lines)
    lines.append("\nAutoEye will search permitted cameras and contributed clips in a bounded area. It will not "
                 "contact police. Reply **confirm** to start the search, or **cancel**.")
    return "\n".join(lines)


def _add_to_draft(draft, text) -> str:
    fields = loads(draft["fields_json"], {})
    fields.setdefault("notes", []).append(text.strip())
    with db.tx() as tx:
        tx.execute("UPDATE asi_drafts SET fields_json=?, updated_at=?, version=version+1 WHERE id=? AND state='open'",
                   (dumps(fields), iso(), draft["id"]))
    return "Noted.\n\n" + _recap(fields)


def _confirm_recovery(binding, draft) -> str:
    from ..recovery import service as recovery

    owner = binding["owner_id"]
    fields = loads(draft["fields_json"], {})
    if not fields.get("watch_id"):
        return _recap(fields)
    body = {"watch_id": fields["watch_id"], "incident_id": fields["incident_id"], "owner_ack": True}
    case = recovery.create_case(owner, body, f"chat-draft:{draft['id']}")  # same key on retry → same case
    with db.tx() as tx:
        tx.execute("UPDATE asi_drafts SET state='confirmed', result_ref=?, updated_at=? WHERE id=?",
                   (case["id"], iso(), draft["id"]))
    link = _link(binding, {"view": "pin", "case_id": case["id"]})
    return (f"**Recovery case started.** Searching from {delivery.local_time(case.get('last_seen_at'))}. "
            f"Possible sightings will arrive here for your review. Map: {link}")


def _review(owner, state) -> str:
    ctx = delivery.latest_context(owner, {"sighting"})
    if ctx is None or not ctx["sighting_id"]:
        return "Which sighting? I don't see one waiting for review."
    from ..recovery import service as recovery

    recovery.review_sighting(owner, ctx["sighting_id"], {"state": state, "version": None},
                             f"chat:{ctx['id']}:{state}")
    return "Marked **relevant**. The search will prioritise around it." if state == "accepted" else \
        "Dismissed. It won't be used as a lead."


def _escalate(binding) -> str:
    from . import escalation
    from .escalation_routes import EscalationCreate

    owner = binding["owner_id"]
    ctx = delivery.latest_context(
        owner,
        {"car_break_in", "car_moved", "car_ai_review", "departure", "interaction", "impact", "glass_change",
         "movement", "sighting", "police_escalation"},
    )
    if ctx is None:
        link = _link(binding, {"view": "escalation"})
        return (
            "No recent break-in or clip alert found yet. Open **Police Escalation** in AutoEye to review past "
            f"packets or escalate a watched car: {link}\n\n"
            "If a crime is in progress right now, call emergency services (000 in Australia, 911 in the US)."
        )
    if ctx["kind"] == "police_escalation":
        esc = escalation.get(owner, ctx["ref_id"])
    else:
        source_type, source_id = None, None
        if ctx["kind"] in delivery.CAR_KINDS and ctx["watch_id"]:
            source_type, source_id = "car_watch", ctx["watch_id"]
        elif ctx["sighting_id"]:
            source_type, source_id = "sighting", ctx["sighting_id"]
        elif ctx["incident_id"]:
            source_type, source_id = "incident", ctx["incident_id"]
        if not source_type:
            link = _link(binding, {"view": "escalation"})
            return f"Open **Police Escalation** in AutoEye to prepare a reviewed evidence packet: {link}"
        existing = [
            e for e in escalation.list_for(owner)
            if e["source_type"] == source_type and e["source_id"] == source_id
        ]
        if existing:
            esc = existing[0]
        else:
            esc = escalation.create_escalation(owner, EscalationCreate(source_type=source_type, source_id=source_id))
    jur = esc["jurisdiction"]
    link = _link(binding, {"view": "escalation", "escalation_id": esc["id"]})
    sim = " *(demo simulation — do not submit to real police)*" if esc["simulated"] else ""
    return (
        f"**Police escalation draft ready for your review{sim}**\n"
        f"- Incident: {esc['incident_label']}\n"
        f"- Camera: {esc['camera_name'] or esc['camera_id'] or 'Unknown'}\n"
        f"- Jurisdiction: {jur['name']} (emergency: **{jur['emergency']}**, non-emergency: {jur['non_emergency']})\n\n"
        f"AutoEye never contacts police automatically. Review the clip, confirm your statement, and download the "
        f"evidence ZIP in AutoEye: {link}"
    )


def _case_action(owner, intent, text) -> str:
    ctx = delivery.latest_context(owner)
    if ctx is None or not ctx["case_id"]:
        return "There is no active recovery case."
    if intent == "close_case" and "confirm" not in text.lower():
        return "Closing stops the search and revokes upload links. Reply **close case confirm** to close it."
    from ..recovery import service as recovery

    state = {"pause": "paused", "resume": "searching", "close_case": "closed"}[intent]
    recovery.update_case(owner, ctx["case_id"], {"state": state}, f"chat:{ctx['case_id']}:{state}:{ctx['id']}")
    return f"Case is now **{state}**."

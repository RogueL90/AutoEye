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
from . import delivery, links, pairing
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
    ("prepare_report", r"\b(prepare|build|make) (a |the )?(police )?report\b"),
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
    if intent == "prepare_report":
        ctx = delivery.latest_context(owner)
        if ctx and ctx["case_id"]:
            return "Review your evidence in AutoEye. " + _link(binding, {"view": "export", "case_id": ctx["case_id"]})
        return "Start a recovery case before preparing evidence."
    if draft is not None:
        return _add_to_draft(draft, text)
    return _menu()


def _menu() -> str:
    return ("**AutoEye (paired)**\n\n- **parking**: compare nearby lots\n- **latest alerts** / **what happened**\n"
            "- **show map**\n- **this was me** / **start recovery**\n- **relevant** / **dismiss** a sighting\n"
            "- **pause** / **resume** / **close case**\n\nLive alerts arrive here. If one seems missing, "
            "ask for **latest alerts** at any time.")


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

    comp = service.compare_parking(binding["owner_id"], {"lat": 37.7895, "lon": -122.3969, "radius_m": 1000,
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
        lines = ["**What happened**"]
        for fact in summary["facts"]:
            basis = fact["time_basis"]
            when = delivery.local_time(fact.get("observed_at"))
            if basis == "received":
                when = f"received {when}"
            if fact.get("source") == "possible visual match":
                label = f"Possible sighting ({fact['state']})"
            else:
                label = "Last seen" if fact.get("id") == ctx["case_id"] else "Case note"
            lines.append(f"- {label} · {when}")
        return "\n".join(lines)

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
    validated = recovery.validate_draft(owner, draft["id"], draft["version"])
    if "photo_ids" in validated["missing"]:
        link = _link(binding, {"view": "upload", "draft_id": draft["id"]})
        return f"Add a reference photo you have permission to use, then reply **confirm**. {link}"
    if validated["missing"]:
        return "Please complete the missing recovery details in AutoEye before confirming."
    body = {"owner_ack": True, "draft_version": validated["version"]}
    case = recovery.create_case(owner, body, f"chat-draft:{draft['id']}", draft_id=draft["id"])
    link = _link(binding, {"view": "pin", "case_id": case["id"]})
    return (f"**Recovery case started.** Searching from {delivery.local_time(case.get('last_seen_at'))}. "
            f"Possible sightings will arrive here for your review. Map: {link}")


def _review(owner, state) -> str:
    ctx = delivery.latest_context(owner, {"sighting"})
    if ctx is None or not ctx["sighting_id"]:
        return "Which sighting? I don't see one waiting for review."
    from ..recovery import service as recovery

    from ..recovery.ingest import sighting

    with db.read() as rd:
        lead = sighting(rd, owner, ctx["sighting_id"])
    if lead["state"] != "pending":
        return "That sighting was already reviewed. Open AutoEye to change the review."
    recovery.review_sighting(owner, lead["id"], {"state": state, "version": lead["version"]},
                             f"chat:{ctx['id']}:{state}:{lead['version']}")
    return "Marked **relevant**. The search will prioritise around it." if state == "accepted" else \
        "Dismissed. It won't be used as a lead."


def _case_action(owner, intent, text) -> str:
    ctx = delivery.latest_context(owner)
    if ctx is None or not ctx["case_id"]:
        return "There is no active recovery case."
    if intent == "close_case" and "confirm" not in text.lower():
        return "Closing stops the search and revokes upload links. Reply **close case confirm** to close it."
    from ..recovery import service as recovery

    state = {"pause": "paused", "resume": "searching", "close_case": "closed"}[intent]
    from ..recovery.ingest import owned_case

    with db.read() as rd:
        version = owned_case(rd, owner, ctx["case_id"])["version"]
    recovery.update_case(owner, ctx["case_id"], {"state": state, "version": version},
                         f"chat:{ctx['case_id']}:{state}:{version}")
    return f"Case is now **{state}**."

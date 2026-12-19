"""Notification role: the driver's AutoEye conversation.

Phase 1 holds the unpaired public sample. Pairing, the private command router
and the delivery outbox arrive with the gateway (chat.py, pairing.py, delivery.py).
"""

import re

from .demo_data import FIXTURE_DATE, FIXTURE_LABEL, PLACES, SPACES, cameras_for, recordable_camera_for

DEFAULT_TIME = "2:34 PM"
DEFAULT_SPACE = "W3"

_TIME_12 = re.compile(r"\b(\d{1,2})(?::(\d{2}))?\s*([ap])\.?\s*m\.?(?![a-z])", re.IGNORECASE)
_TIME_24 = re.compile(r"\b(\d{1,2}):(\d{2})\b")
_SPACE = re.compile(r"\b(?:space\s*)?([WE])\s*-?\s*(\d{1,2})\b", re.IGNORECASE)

KINDS = {
    "departure": re.compile(r"depart|leav|left|drove|gone|moved out|preview", re.I),
    "interaction": re.compile(r"interact|door|someone (at|near|by)|touch", re.I),
    "obstruction": re.compile(r"block|obstruct|\bcovered\b|\bcover\b", re.I),
    "outage": re.compile(r"outage|offline|camera (down|lost)|no feed", re.I),
}
_HELP = re.compile(r"^\s*(hi|hello|hey|help|start|what can you do|\?)\W*$", re.I)
_PAIR = re.compile(r"^\s*pair\s+\S+", re.I)


class DemoInputError(ValueError):
    pass


def _parse_time(text: str) -> tuple[str, bool]:
    m = _TIME_12.search(text)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        if not (1 <= hour <= 12 and 0 <= minute <= 59):
            raise DemoInputError(f"“{m.group(0).strip()}” is not a valid clock time.")
        return f"{hour}:{minute:02d} {m.group(3).upper()}M", False
    m = _TIME_24.search(text)
    if m:
        hour, minute = int(m.group(1)), int(m.group(2))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise DemoInputError(f"“{m.group(0)}” is not a valid clock time.")
        suffix = "AM" if hour < 12 else "PM"
        return f"{(hour % 12) or 12}:{minute:02d} {suffix}", False
    return DEFAULT_TIME, True


def _parse_space(text: str) -> tuple[str, bool]:
    m = _SPACE.search(text)
    if not m:
        return DEFAULT_SPACE, True
    space = f"{m.group(1).upper()}{int(m.group(2))}"
    if space not in SPACES:
        raise DemoInputError(
            f"{space} is not a demo space. The demo has W1–W8 in the West lot and E1–E5 in the East lot."
        )
    return space, False


def _parse_kind(text: str) -> str:
    for kind, pattern in KINDS.items():
        if kind != "departure" and pattern.search(text):
            return kind
    return "departure"


def _intro() -> str:
    return "\n".join(
        [
            "**AutoEye** watches a parked car through permitted cameras and helps if it goes missing.",
            "",
            "- **Parking Guard:** compare nearby lots by camera coverage and reported vehicle crime, then monitor your space.",
            "- **Vehicle Recovery:** describe the car, last place and time, and review possible sightings.",
            "",
            "This public sample uses synthetic demo data only. Private alerts need pairing from the AutoEye dashboard.",
            "Try: “Preview a departure at 2:34 PM in W3.”",
        ]
    )


_TEMPLATES = {
    "departure": (
        "Possible departure",
        "At {time} Pacific, the car moved out of {space} and the space stayed empty. Was that you?",
        "The camera saw movement followed by an empty space. It cannot tell who was driving.",
        ["**Replay**: open the full recording around {time} (1× to 32×)",
         "**This was me**: dismiss the flag, recording continues",
         "**Start recovery**: open a recovery case with this place and time"],
    ),
    "interaction": (
        "Possible interaction",
        "At {time} Pacific, a person stayed beside the car in {space} near the driver door.",
        "Presence near a door is not proof of tampering. Passers-by alone are not flagged.",
        ["**Replay**: watch the flagged moment",
         "**This was me**: dismiss the flag",
         "**Keep watching**: no action needed now"],
    ),
    "obstruction": (
        "Camera view blocked",
        "At {time} Pacific, the view of {space} became blocked. Monitoring is degraded until it clears.",
        "A blocked view is not a theft signal. AutoEye cannot see the car while it lasts.",
        ["**Replay**: see when the view changed",
         "**Show map**: check other cameras on this lot"],
    ),
    "outage": (
        "Camera outage",
        "At {time} Pacific, the feed for {space} stopped. The recording shows a gap from that time.",
        "Nothing was observed during the gap. That neither confirms nor rules out an event.",
        ["**Replay**: review footage up to the gap",
         "**Latest alerts**: check whether the feed has been restored"],
    ),
}


def notification_public_demo(text: str) -> str:
    if not text.strip() or _HELP.match(text):
        return _intro()
    if _PAIR.match(text):
        return (
            "**Pairing is not open for this conversation.** Start pairing from the signed-in AutoEye "
            "dashboard, then send the exact `pair <code>` shown there. Never paste a login code, seed or "
            "API key into chat."
        )
    try:
        space, space_default = _parse_space(text)
        time, time_default = _parse_time(text)
    except DemoInputError as err:
        return f"**Not previewed.** {err}\n\nTry: “Preview a departure at 2:34 PM in W3.”"
    lot_id = SPACES[space]
    lot_label = PLACES[lot_id][2]
    camera = recordable_camera_for(space)
    if camera is None:
        seen_by = cameras_for(space)
        reason = (
            f"{space} is only seen by preview-only camera {', '.join(seen_by)}, which cannot record."
            if seen_by
            else f"No demo camera has a verified view of {space}."
        )
        return (
            f"**Not previewed. {space} can't be monitored.** {reason} "
            "Parking Guard can only start on a space with a fresh, recordable, verified view. "
            f"In {lot_label}, try {'W1–W4' if lot_id == 'lot-west' else 'E2'}."
        )
    kind = _parse_kind(text)
    title, body, limit, actions = _TEMPLATES[kind]
    fill = {"time": time, "space": space}
    lines = [
        f"**{FIXTURE_LABEL} · no car is being monitored**",
        "",
        f"### {title}: {space}, {lot_label}",
        body.format(**fill),
        "",
        f"- **When:** {time} Pacific, {FIXTURE_DATE} (demo replay clock)",
        f"- **Source:** {camera} (synthetic replay feed)",
        f"- **Limits:** {limit}",
        "- **Photo:** withheld in the public sample. Paired drivers get a masked frame.",
        "",
        "**In a paired session you could reply:**",
        *[f"{i}. {a.format(**fill)}" for i, a in enumerate(actions, 1)],
    ]
    defaults = [n for n, d in (("time", time_default), ("space", space_default)) if d]
    if defaults:
        lines += ["", f"_No {' or '.join(defaults)} given, so I used the demo default._"]
    return "\n".join(lines)

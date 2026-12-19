"""Side-effect-free public examples. Never read private configuration or watch state."""

import json
import re
from datetime import datetime, timedelta

from .common import ROOT
from .coverage import distance, percentage
from .rules import step

EXAMPLES = {
    "coverage": "Which demo lot has better coverage and fewer theft reports?",
    "camera": "What history can a 60-second snapshot feed give me if connected at noon?",
    "guard": "Compare a blocked camera and a car leaving.",
}
PORTS = {"coverage": 8203, "camera": 8202, "guard": 8204}


def coverage_sample(text):
    if not re.search(
        r"\b(lots?|reports?|theft|coverage|spaces?|visible|west|east)\b", text
    ):
        return None
    days = 30 if re.search(r"\b30\b", text) else 90
    fixture = ROOT / "fixtures/parking"
    settings = json.loads((fixture / "sources.json").read_text())
    reports = json.loads((fixture / "reports.json").read_text())
    visible = {
        v["space_id"]
        for camera in settings["cameras"]
        for v in camera["views"]
        if v["visible"]
    }
    lines = []
    for lot in settings["lots"]:
        seen = visible.intersection(lot["spaces_m"])
        count = len(
            {
                r["incident_id"]
                for r in reports
                if 0 < r["days_ago"] <= days
                and distance(
                    lot["point"], {"lat": r["latitude"], "lon": r["longitude"]}
                )
                <= 250
            }
        )
        lines.append(
            f"{lot['name']} has {len(seen)} of {lot['total']} visible ({percentage(seen, lot['total'])}%) and {count} reports."
        )
    return (
        "Synthetic example. "
        + " ".join(lines)
        + f" West has more coverage and fewer reported incidents within 250 m over {days} completed Pacific days. "
        "Overlapping views and reports count once. Counts do not predict safety."
    )


def camera_sample(text):
    if not re.search(r"snapshot|feed|camera|noon|footage|history", text):
        return None
    match = re.search(r"(-?\d+)\s*[- ]?\s*(?:second|sec\b|s\b)", text)
    seconds = int(match[1]) if match else 60
    if not 1 <= seconds <= 86400:
        return None
    start = datetime(2000, 1, 1, 12)
    following = start + timedelta(seconds=seconds)
    return (
        f"Synthetic example. Connected at noon, the earliest possible image is 12:00:00 PM. "
        f"At {seconds}-second intervals the next could arrive at {following:%I:%M:%S %p}. "
        "There is no 11 AM history. Snapshots can miss activity between images and cannot record continuously."
    )


def guard_sample(text):
    if not re.search(
        r"block|camera|occlud|departure|leav|parked|movement|obstruct", text
    ):
        return None

    def sequence(block):
        state = {}
        flags = []
        for ms in range(0, 6000, 200):
            event = step(
                state,
                ms,
                blocked=block and ms >= 1000,
                shift=min(1, max(0, (ms - 1000) / 1600)),
                empty=ms >= 2800,
                tracked=ms < 2800,
            )
            if event:
                flags.append(event[0])
        return flags[-1]

    return (
        f"Synthetic example. A blocked view gives {sequence(True)}. Vehicle conclusions pause. "
        f"A tracked exit followed by two seconds visibly empty gives a possible {sequence(False)}. "
        "Review the original recording before deciding what happened."
    )


async def public_demo(role, text):
    if role not in EXAMPLES:
        return "Unknown parking role."
    reply = None
    if isinstance(text, str) and 0 < len(text) <= 512:
        reply = {
            "coverage": coverage_sample,
            "camera": camera_sample,
            "guard": guard_sample,
        }[role](text.casefold())
    return reply or f"Try this synthetic example. {EXAMPLES[role]}"

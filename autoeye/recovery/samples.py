"""Fixed, fictional public demos without owner data access."""

import re

from PIL import Image

from .evidence import timeline
from .privacy import mask
from .vision import sample

EXAMPLES = {
    "vision": "Compare the demo SUV with the bare-roof lookalike.",
    "privacy": "Mask the demo frame.",
    "evidence": "Build a timeline from the demo sightings.",
}
PORTS = {"vision": 8205, "privacy": 8206, "evidence": 8207}


async def public_demo(role, text):
    if role not in EXAMPLES:
        return "Unknown role."
    text = text.casefold() if isinstance(text, str) and len(text) <= 512 else ""
    if role == "vision" and re.search("suv|rack|vehicle|lookalike", text):
        rack = "rack" in text and not re.search("bare|lookalike|without|no rack", text)
        result = sample(rack)
        return (
            f"Synthetic SUV comparison. {result['matched_weight']:g}/{result['known_weight']:g} known points "
            f"({result['score']}% similarity). Color, body and make match. "
            + ("Roof rack matches." if rack else "Bare roof conflicts with the rack.")
            + " Plate and sticker unknown. Human review required."
        )
    if role == "privacy" and re.search("mask|frame|clip|redact", text):
        safe = mask(
            Image.new("RGB", (320, 180), "white"),
            [(0.1, 0.2, 0.18, 0.6), (0.6, 0.6, 0.2, 0.1)],
            verified=not re.search("unresolved|uncertain|missing", text),
        )
        return (
            "Synthetic frame. Two solid masks verified over the person and plate. Original unchanged."
            if safe
            else "Synthetic frame withheld. Sensitive regions unresolved."
        )
    if role == "evidence" and re.search("report|timeline|sighting|evidence", text):
        rows = [
            {"id": name, "observed_at": when, "time_basis": "replay" if when else "unknown"}
            for name, when in [
                ("Upload", None),
                ("Exit", "2026-12-18T22:36:00Z"),
                ("Lot", "2026-12-18T22:34:00Z"),
            ]
        ]
        return "Fictional timeline. " + " → ".join(
            f"{r['id']} " + (r["observed_at"][11:16] + " UTC" if r["observed_at"] else "time unknown")
            for r in timeline(rows)
        )
    return "Try this synthetic example. " + EXAMPLES[role]

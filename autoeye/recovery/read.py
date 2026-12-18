"""Owner-scoped reads for the notification gateway."""

from .ingest import sighting


def sighting_facts(tx, owner_id, sighting_id):
    lead = sighting(tx, owner_id, sighting_id)
    # Only disclose known attribute labels in notification text.
    labels = {
        "rack": "roof rack",
        "sticker": "blue sticker",
        "color": "color",
        "body": "body style",
        "make": "make",
        "model": "model",
        "plate": "plate",
    }
    facts = {
        key: [labels[cue] for cue in lead[key] if cue in labels]
        for key in ("matched", "conflicts", "unknown")
    }
    facts["where"] = "in contributed footage" if not lead["camera_id"] else "in camera footage"
    return facts

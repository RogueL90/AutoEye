"""Evidence order uses observation time. Receipt timestamps are not substitutes."""

from datetime import datetime


def timeline(items):
    def key(item):
        time = item.get("observed_at") if item["time_basis"] not in ("unknown", "received") else None
        return (time is None, datetime.fromisoformat(time).timestamp() if time else 0, item["id"])

    return sorted((item for item in items if item.get("state") != "dismissed"), key=key)

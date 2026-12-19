"""Useful standalone public calculations; no owner records or network access."""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .guard import GuardRules, Observation
from .metrics import distance, percentage, rank_comparisons

PUBLIC_EXAMPLES = {
    "coverage": "Which demo lot has better coverage and fewer theft reports?",
    "camera": "What history can a 60-second snapshot feed give me if connected at noon?",
    "guard": "Compare a blocked camera and a car leaving.",
}


def integer(value, name, minimum=0, maximum=100000):
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{name} must be an integer between {minimum} and {maximum}")
    return value


def coverage_sample(payload):
    allowed = {"total", "views", "days", "sort", "category"}
    if set(payload) - allowed:
        raise ValueError("Unknown coverage fields")
    if "total" in payload or "views" in payload:
        total = integer(payload.get("total"), "total", 1, 10000)
        views = payload.get("views")
        if (
            not isinstance(views, list)
            or len(views) > 100
            or any(not isinstance(v, list) or len(v) > total for v in views)
        ):
            raise ValueError("views must be a bounded list of space-id lists")
        for view in views:
            for space in view:
                integer(space, "space id", 1, total)
        union = sorted({s for v in views for s in v})
        return {
            "mode": "synthetic_public_sample",
            "visible": len(union),
            "total": total,
            "space_ids": union,
            "coverage_pct": percentage(union, total),
        }
    days = integer(payload.get("days", 90), "days", 30, 90)
    if days not in (30, 90):
        raise ValueError("days must be 30 or 90")
    end = datetime(2026, 12, 18, tzinfo=timezone.utc).date()
    history = {
        "radius_m": 250,
        "days": days,
        "start_date": str(end - timedelta(days=days)),
        "end_exclusive": str(end),
        "source": "sf-demo (synthetic)",
        "status": "fixture",
        "as_of": "2026-12-18T08:00:00.000Z",
    }
    reports = json.loads(
        (
            Path(__file__).resolve().parents[2] / "fixtures/parking/reports.json"
        ).read_text(encoding="utf-8")
    )

    def counts(point):
        selected = {
            r["incident_id"]: r
            for r in reports
            if 0 < r["days_ago"] <= days
            and distance(point, {"lat": r["latitude"], "lon": r["longitude"]}) <= 250
        }
        theft = sum(r["incident_code"] == "07021" for r in selected.values())
        return {
            "theft": theft,
            "from_vehicle": len(selected) - theft,
            "combined": len(selected),
        }

    west_counts = counts({"lat": 37.789, "lon": -122.398})
    east_counts = counts({"lat": 37.7901, "lon": -122.3958})
    west_views = [[1, 2, 3, 4], [3, 4, 5, 6]]
    items = [
        {
            "lot": {
                "id": "lot-west",
                "name": "West",
                "visible": len(set(sum(west_views, []))),
                "total": 8,
                "coverage_pct": percentage(sum(west_views, []), 8),
                "distance_m": 180,
            },
            "recordable": 4,
            "history": {**history, **west_counts},
            "reasons": ["Synthetic example; coverage measures sight lines."],
        },
        {
            "lot": {
                "id": "lot-east",
                "name": "East",
                "visible": 1,
                "total": 5,
                "coverage_pct": percentage([2], 5),
                "distance_m": 100,
            },
            "recordable": 1,
            "history": {**history, **east_counts},
            "reasons": ["Reported incident counts are not a theft probability."],
        },
    ]
    ranked = rank_comparisons(
        items, 1000, payload.get("category", "both"), payload.get("sort", "recommended")
    )
    return {
        "mode": "synthetic_public_sample",
        "items": ranked,
        "explanation": f"West: 6/8 (75%); East: 1/5 (20%). Within 250 m over {days} completed local days: {west_counts['combined']} versus {east_counts['combined']} distinct fixture reports. West is 80 m farther. Counts are historical reports, not safety scores.",
    }


def camera_sample(payload):
    if set(payload) - {"connected_at", "requested_at", "snapshot_seconds"}:
        raise ValueError("Unknown camera fields")

    def parse(value):
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if result.tzinfo is None:
            raise ValueError("Times require a timezone")
        return result.astimezone(timezone.utc)

    connected = parse(payload.get("connected_at", "2026-12-18T12:00:00-08:00"))
    requested = parse(payload.get("requested_at", "2026-12-18T11:00:00-08:00"))
    interval = integer(
        payload.get("snapshot_seconds", 60), "snapshot_seconds", 1, 86400
    )
    return {
        "mode": "synthetic_public_sample",
        "earliest_possible_capture": connected.isoformat(),
        "snapshot_seconds": interval,
        "requested_at": requested.isoformat(),
        "prior_history_possible": requested >= connected,
        "actual_available_from": None,
        "continuous_video": False,
        "explanation": f"At best one authorized snapshot per {interval} seconds, starting at connection or later successful capture. No earlier archive is implied. Actual availability must be checked in stored media; snapshots cannot provide continuous Guard recording.",
    }


def guard_sample(payload):
    if set(payload) - {"observations"}:
        raise ValueError("Unknown guard fields")
    blocked = [
        {"at_ms": 0, "occupied": True},
        {"at_ms": 1000, "occupied": None, "observable": False},
        {"at_ms": 4000, "occupied": None, "observable": False},
    ]
    departure = [
        {"at_ms": 0, "occupied": True},
        {"at_ms": 1000, "occupied": True, "movement": True},
        {"at_ms": 2000, "occupied": True, "movement": True},
        {"at_ms": 3000, "occupied": False},
        {"at_ms": 5000, "occupied": False},
    ]
    sequences = (
        {"supplied": payload["observations"]}
        if "observations" in payload
        else {"blocked": blocked, "departure": departure}
    )
    results = {}
    for name, values in sequences.items():
        if not isinstance(values, list) or not 1 <= len(values) <= 100:
            raise ValueError("observations must contain 1 to 100 samples")
        rules = GuardRules()
        flags = []
        previous = -1
        for value in values:
            observation = Observation(**value)
            if observation.at_ms <= previous:
                raise ValueError("Sample times must strictly increase")
            previous = observation.at_ms
            flags.extend(rules.inspect(observation))
        results[name] = flags
    return {
        "mode": "synthetic_public_sample",
        "results": results,
        "explanation": "An unavailable view suspends departure conclusions. A visible empty space after tracked movement supports a possible departure. These rules do not establish theft or demonstrate model accuracy.",
    }


def evaluate(role, text):
    if role not in PUBLIC_EXAMPLES:
        raise ValueError("Unknown parking role")
    if not isinstance(text, str) or not text.strip() or len(text) > 8192:
        raise ValueError("Provide 1 to 8192 characters")
    payload = json.loads(text) if text.lstrip().startswith(("{", "[")) else {}
    if not isinstance(payload, dict):
        raise ValueError("Expected a JSON object")
    if (
        role == "coverage"
        and not payload
        and any(
            word in text.lower() for word in ("eight spaces", "8 spaces", "1–4", "1-4")
        )
    ):
        payload = {"total": 8, "views": [[1, 2, 3, 4], [3, 4, 5, 6]]}
    return {
        "coverage": coverage_sample,
        "camera": camera_sample,
        "guard": guard_sample,
    }[role](payload)


async def public_demo(role, text):
    try:
        return json.dumps(
            evaluate(role, text), indent=2, ensure_ascii=True, allow_nan=False
        )
    except (ValueError, TypeError, KeyError) as exc:
        return json.dumps(
            {
                "error": "invalid_sample",
                "message": str(exc),
                "example": PUBLIC_EXAMPLES.get(role),
            },
            ensure_ascii=True,
        )

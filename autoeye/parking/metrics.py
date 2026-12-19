"""Dependency-free parking calculations shared by public samples and services."""

import math
from decimal import Decimal, ROUND_HALF_UP


def distance(a, b):
    lat1, lat2 = map(math.radians, (a["lat"], b["lat"]))
    dlon = math.radians(b["lon"] - a["lon"])
    term = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    )
    return 12_742_000 * math.asin(math.sqrt(min(1, max(0, term))))


def percentage(visible, total):
    if total is None or total <= 0:
        return None
    count = len(set(visible)) if not isinstance(visible, int) else visible
    return int(
        (Decimal(count) * 100 / Decimal(total)).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )


def rank_comparisons(items, radius_m, category="both", sort="recommended"):
    """Rank all candidates before pagination; compare history within eligibility groups."""
    if not 50 <= radius_m <= 5000:
        raise ValueError("radius_m must be between 50 and 5000")
    if category not in ("theft", "from_vehicle", "both") or sort not in (
        "recommended",
        "coverage",
        "reports",
        "distance",
    ):
        raise ValueError("Unsupported category or sort")
    field = "combined" if category == "both" else category
    result = []
    for item in items:
        lot = dict(item["lot"])
        meters = lot["distance_m"]
        if meters < 0 or meters > radius_m:
            continue
        result.append({**item, "lot": lot, "history_used": False})
    groups = {}
    for item in result:
        lot = item["lot"]
        known = bool(lot.get("total")) and lot.get("coverage_pct") is not None
        key = (bool(item["recordable"]), known)
        groups.setdefault(key, []).append(item)
    for (_, known), group in groups.items():
        counts = [x["history"].get(field) for x in group]
        histories = [x["history"] for x in group]
        comparable = (
            known
            and all(type(c) is int and c >= 0 for c in counts)
            and all(h.get("status") in ("current", "fixture") for h in histories)
            and len(
                {
                    (
                        h.get("start_date"),
                        h.get("end_exclusive"),
                        h.get("source"),
                        h.get("radius_m"),
                    )
                    for h in histories
                }
            )
            == 1
        )
        use_history = comparable and max(counts) > min(counts)
        for item in group:
            lot = item["lot"]
            if not known:
                lot["rank_score"] = None
                continue
            v = lot["visible"] / lot["total"]
            r = item["recordable"] / lot["total"]
            d = max(0, 1 - lot["distance_m"] / radius_m)
            base = 0.45 * v + 0.15 * r + 0.15 * d
            score = (
                base
                + 0.25
                * (max(counts) - item["history"][field])
                / (max(counts) - min(counts))
                if use_history
                else base / 0.75
            )
            lot["rank_score"] = round(100 * score, 2)
            item["history_used"] = bool(use_history)

    def key(item):
        lot = item["lot"]
        meters = lot["distance_m"]
        known = lot.get("coverage_pct") is not None
        if sort == "distance":
            return (meters, lot["id"])
        if sort == "coverage":
            return (not known, -(lot["coverage_pct"] or 0), meters, lot["id"])
        if sort == "reports":
            h = item["history"]
            value = h.get(field) if h.get("status") in ("current", "fixture") else None
            return (value is None, value if value is not None else 0, meters, lot["id"])
        return (
            not bool(item["recordable"]),
            not known,
            -(lot["rank_score"] or 0),
            meters,
            lot["id"],
        )

    return sorted(result, key=key)

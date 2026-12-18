"""Only observed cues contribute weight. A score never authorizes an action."""

from fractions import Fraction

WEIGHTS = {"color": 15, "body": 15, "make": 10, "model": 10, "plate": 10}


def score(features, observations):
    features = list(dict.fromkeys(features))
    if set(features).intersection(WEIGHTS):
        raise ValueError("Duplicate base attribute")
    weights = {**WEIGHTS, **{f: Fraction(40, len(features)) for f in features}}
    if set(observations) - weights.keys():
        raise ValueError("Unrequested attribute")
    groups = {"match": [], "conflict": [], "unknown": []}
    for cue in weights:
        status = observations.get(cue, "unknown")
        if status not in groups:
            raise ValueError("Invalid cue status")
        groups[status].append(cue)
    hit = sum(weights[k] for k in groups["match"])
    known = hit + sum(weights[k] for k in groups["conflict"])
    points = round(100 * hit / known) if known else None
    unique = set(features) | {"plate"}
    distinct = unique.intersection(groups["match"])
    strong = (
        known >= 55
        and points >= 75
        and bool(distinct)
        and not set(features).intersection(groups["conflict"])
    )
    return {
        "score": points,
        "known_weight": float(known),
        "matched_weight": float(hit),
        "matched": groups["match"],
        "conflicts": groups["conflict"],
        "unknown": groups["unknown"],
        "insufficient": known < 40 or not unique.intersection(groups["match"] + groups["conflict"]),
        "strong": bool(strong),
    }


def sample(rack):
    return score(
        ["rack", "sticker"],
        {"color": "match", "body": "match", "make": "match", "rack": "match" if rack else "conflict"},
    )

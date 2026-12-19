"""Temporal evidence rules shared by the public sample and private image tracker."""


def step(
    state, ms, *, blocked=False, shift=0.0, empty=False, activity=False, tracked=True
):
    if ms <= state.get("last_ms", -1):
        return None
    if ms - state.get("last_ms", ms) > 650:
        state.clear()  # Never bridge a period without frames.
    state["last_ms"] = ms

    def sustained(name, condition, threshold):
        if not condition:
            state.pop(name, None)
            return False
        return ms - state.setdefault(name, ms) >= threshold

    if blocked:
        for key in ("motion", "empty", "touch", "moving", "far", "touch_sent"):
            state.pop(key, None)
        if sustained("blocked", True, 600) and not state.get("obstructed"):
            state["obstructed"] = True
            return ("obstruction", state["blocked"])
        return None
    state.pop("blocked", None)
    if state.pop("obstructed", False):
        return ("restored", ms)
    if state.get("departed"):
        return None
    if sustained("empty", empty and state.get("far", False), 2000):
        state["departed"] = True
        return ("departure", state["motion"])
    if tracked and shift > 0.15:
        state.setdefault("motion", ms)
        if shift > 0.65:
            state["far"] = True
        if ms - state["motion"] >= 1000 and not state.get("moving"):
            state["moving"] = True
            return ("movement", state["motion"])
    elif tracked and not empty:
        for key in ("motion", "moving", "far"):
            state.pop(key, None)
    if not activity:
        state.pop("touch_sent", None)
    if sustained(
        "touch", activity and tracked and shift < 0.10, 1800
    ) and not state.get("touch_sent"):
        state["touch_sent"] = True
        return ("interaction", state["touch"])
    return None

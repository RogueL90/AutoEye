"""Stateful, conservative rules. Observations must come from a media adapter.

Public samples are synthetic rule demonstrations, not measured vision accuracy.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Observation:
    at_ms: int
    occupied: bool | None
    observable: bool = True
    scene_stable: bool = True
    movement: bool = False
    interaction: bool = False

    def __post_init__(self):
        if type(self.at_ms) is not int or self.at_ms < 0:
            raise ValueError("at_ms must be a non-negative integer")
        if self.occupied is not None and type(self.occupied) is not bool:
            raise ValueError("occupied must be true, false or null")
        for key in ("observable", "scene_stable", "movement", "interaction"):
            if type(getattr(self, key)) is not bool:
                raise ValueError(f"{key} must be a boolean")


class GuardRules:
    def __init__(self):
        self.last_ms = -1
        self.had_vehicle = False
        self.seen_exit_motion = False
        self.empty_since = None
        self.motion_since = None
        self.interaction_since = None
        self.degraded = False
        self.departed = False
        self.emitted = set()

    def inspect(self, observation):
        o = (
            observation
            if isinstance(observation, Observation)
            else Observation(**observation)
        )
        if o.at_ms <= self.last_ms:
            return []
        self.last_ms = o.at_ms
        flags = []

        def emit(kind, since, reason):
            key = (kind, since)
            if key not in self.emitted:
                self.emitted.add(key)
                flags.append(
                    {
                        "kind": kind,
                        "start_ms": since,
                        "end_ms": o.at_ms,
                        "reason": reason,
                    }
                )

        if not o.observable or not o.scene_stable or o.occupied is None:
            if not self.degraded:
                emit(
                    "obstruction",
                    o.at_ms,
                    "View unavailable or scene unstable; vehicle conclusions suspended.",
                )
            self.degraded = True
            self.empty_since = self.motion_since = self.interaction_since = None
            self.seen_exit_motion = False
            return flags
        if self.degraded:
            emit(
                "restoration",
                o.at_ms,
                "Usable view restored; observation restarts here.",
            )
        self.degraded = False
        if o.occupied:
            if self.departed:
                self.departed = False
                self.emitted.clear()
            self.had_vehicle = True
            self.empty_since = None
        if o.movement and self.had_vehicle:
            self.seen_exit_motion = True
            if self.motion_since is None:
                self.motion_since = o.at_ms
            if o.at_ms - self.motion_since >= 1000:
                emit(
                    "movement",
                    self.motion_since,
                    "Sustained vehicle movement in a stable view.",
                )
        else:
            self.motion_since = None
        if o.interaction and o.occupied:
            if self.interaction_since is None:
                self.interaction_since = o.at_ms
            if o.at_ms - self.interaction_since >= 2000:
                emit(
                    "interaction",
                    self.interaction_since,
                    "Sustained activity in the vehicle interaction zone; review required.",
                )
        else:
            self.interaction_since = None
        if (
            o.occupied is False
            and self.had_vehicle
            and self.seen_exit_motion
            and not self.departed
        ):
            if self.empty_since is None:
                self.empty_since = o.at_ms
            if o.at_ms - self.empty_since >= 2000:
                emit(
                    "departure",
                    self.empty_since,
                    "Possible departure: tracked movement followed by a visibly empty space.",
                )
                self.departed = True
        return flags

    def snapshot(self):
        return {**vars(self), "emitted": [list(x) for x in sorted(self.emitted)]}

    @classmethod
    def restore(cls, state):
        obj = cls()
        if set(state) != set(vars(obj)):
            raise ValueError("Unsupported guard state")
        obj.__dict__.update(state)
        obj.emitted = {tuple(x) for x in state["emitted"]}
        return obj

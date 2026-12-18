"""Cross-domain records shared by all three owners.

Phase 1 holds the role registry and the internal Fetch envelope. The HTTP wire
shapes are added with the shared scaffold.
"""

from enum import Enum

from uagents import Model


class Role(str, Enum):
    """Agent roles in port order: AE_AGENT_PORT_BASE + index."""

    GEO = "geo"
    NOTIFICATION = "notification"
    CAMERA = "camera"
    COVERAGE = "coverage"
    GUARD = "guard"
    VISION = "vision"
    PRIVACY = "privacy"
    EVIDENCE = "evidence"

    @property
    def index(self) -> int:
        return list(Role).index(self)

    @property
    def domain(self) -> str:
        return DOMAIN_BY_ROLE[self]


DOMAIN_BY_ROLE = {
    Role.GEO: "platform",
    Role.NOTIFICATION: "platform",
    Role.CAMERA: "parking",
    Role.COVERAGE: "parking",
    Role.GUARD: "parking",
    Role.VISION: "recovery",
    Role.PRIVACY: "recovery",
    Role.EVIDENCE: "recovery",
}

OWNER_BY_ROLE = {
    Role.NOTIFICATION: "A",
    Role.GEO: "A",
    Role.COVERAGE: "B",
    Role.CAMERA: "B",
    Role.GUARD: "B",
    Role.VISION: "C",
    Role.PRIVACY: "C",
    Role.EVIDENCE: "C",
}


class WorkNotice(Model):
    """Internal typed signal. Carries opaque ids only, never media or owner data."""

    v: int = 1
    job_id: str
    trace_id: str
    from_role: str
    to_role: str
    kind: str


# Fixed producer → consumer allowlist for internal notices (masterplan "Durable messages").
WORK_EDGES: dict[tuple[Role, Role], frozenset[str]] = {
    (Role.CAMERA, Role.GUARD): frozenset({"guard.inspect"}),
    (Role.GUARD, Role.NOTIFICATION): frozenset({"alert.deliver"}),
    (Role.CAMERA, Role.NOTIFICATION): frozenset({"alert.deliver"}),
    (Role.VISION, Role.NOTIFICATION): frozenset({"alert.deliver"}),
    (Role.EVIDENCE, Role.NOTIFICATION): frozenset({"alert.deliver"}),
    (Role.GEO, Role.CAMERA): frozenset({"search.plan"}),
    (Role.CAMERA, Role.VISION): frozenset({"vision.scan"}),
    (Role.EVIDENCE, Role.PRIVACY): frozenset({"privacy.redact"}),
    (Role.NOTIFICATION, Role.PRIVACY): frozenset({"privacy.preview"}),
    (Role.PRIVACY, Role.NOTIFICATION): frozenset({"alert.preview"}),
    (Role.NOTIFICATION, Role.COVERAGE): frozenset({"parking.compare"}),
}


def edge_allowed(from_role: str, to_role: str, kind: str) -> bool:
    try:
        key = (Role(from_role), Role(to_role))
    except ValueError:
        return False
    return kind in WORK_EDGES.get(key, frozenset())

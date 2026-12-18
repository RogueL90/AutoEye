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


# ── HTTP wire shapes (Pydantic v2). Inputs reject unexpected keys. ───────────

from datetime import datetime, timedelta, timezone  # noqa: E402
from typing import Any, Literal  # noqa: E402

from pydantic import BaseModel, ConfigDict, Field, field_validator  # noqa: E402

TimeBasis = Literal["camera", "uploader", "reported", "received", "replay", "unknown"]
Redaction = Literal["original", "masked", "approved"]
CLOCK_SKEW = timedelta(minutes=2)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Open(BaseModel):
    model_config = ConfigDict(extra="allow")


def parse_utc(value: str) -> datetime:
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if dt.tzinfo is None:
        raise ValueError("timestamp needs a timezone (use ISO 8601 UTC with Z)")
    return dt.astimezone(timezone.utc)


def not_future(value: str) -> str:
    if parse_utc(value) > datetime.now(timezone.utc) + CLOCK_SKEW:
        raise ValueError("time is in the future")
    return value


class Point(Strict):
    lat: float = Field(ge=-90, le=90)
    lon: float = Field(ge=-180, le=180)


Rect = list[float]  # [x, y, width, height] fractions in [0, 1]


class LoginBody(Strict):
    code: str = Field(min_length=4, max_length=200)


class AreaRequest(Strict):
    origin: Point
    observed_at: str
    case_id: str | None = None

    _when = field_validator("observed_at")(lambda cls, v: not_future(v))


class PairingConfirm(Strict):
    fingerprint: str = Field(min_length=4, max_length=32)
    allow_photos: bool
    allow_alerts: bool
    version: int = Field(ge=1)


class AsiTestBody(Strict):
    pairing_id: str
    delay_s: int = Field(ge=1, le=120)


class OpenResolve(Strict):
    token: str = Field(min_length=16, max_length=200)


class DraftPointInput(Strict):
    point: Point | None = None
    photo_id: str | None = Field(None, min_length=1, max_length=180)
    version: int = Field(ge=1)


class Error(Open):
    code: str
    message: str
    retryable: bool
    fields: dict | None = None
    request_id: str


class Job(Open):
    id: str
    created_at: str
    role: str
    kind: str
    state: Literal["queued", "running", "done", "failed", "cancelled"]
    progress: int
    result: dict | None
    error: dict | None


class Media(Open):
    id: str
    created_at: str
    kind: Literal["photo", "stream_part", "clip", "snapshot", "mask", "preview", "archive"]
    mime: str
    bytes: int
    sha256: str
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    observed_at: str | None = None
    time_basis: TimeBasis
    redaction: Redaction
    expires_at: str | None = None


class Area(Open):
    id: str | None = None
    origin: Point
    observed_at: str
    requested_s: int
    effective_s: int
    method: Literal["road", "radius"]
    limited: bool
    geometry: dict
    revision: int
    assumptions: list[str] = []


class Capabilities(Open):
    live_chat: bool = True
    delayed_send: bool = False
    inline_images: bool = False


class Binding(Open):
    id: str
    version: int
    state: Literal["pending", "claimed", "verified", "revoked", "expired"]
    expires_at: str
    allow_alerts: bool
    allow_photos: bool
    capabilities: Capabilities


class OpenTarget(Open):
    view: Literal["compare", "pin", "replay", "observation", "photo", "upload", "export"]
    lot_id: str | None = None
    watch_id: str | None = None
    incident_id: str | None = None
    case_id: str | None = None
    sighting_id: str | None = None
    draft_id: str | None = None
    media_id: str | None = None
    offset_ms: int | None = None
    snapshot_id: str | None = None


class AlertIntent(Strict):
    kind: str
    ref_id: str
    watch_id: str | None = None
    incident_id: str | None = None
    case_id: str | None = None
    sighting_id: str | None = None
    observed_at: str | None = None
    time_basis: TimeBasis = "unknown"
    revision: int = 1
    preview_id: str | None = None


class ChatAction(Strict):
    binding_id: str
    inbound_id: str
    intent: str
    ref_id: str | None = None
    expected_version: int | None = None
    fields: dict[str, Any] = {}
    confirmed: bool = False

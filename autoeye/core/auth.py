"""Owner sign-in, sessions and CSRF.

Only this module (and the verified ASI:One binding) may create an owner context.
Never trust an owner_id supplied by a client, a model or a chat message.
"""

from dataclasses import dataclass
from urllib.parse import urlsplit

from fastapi import Request, Response

from .. import config
from . import db
from .errors import ApiError
from .util import equal, iso, keyed_hash, later, now, parse_iso, sha256_hex, token, uid

COOKIE = "ae_session"
DEMO_OWNER = "owner-demo"
UNSAFE = {"POST", "PUT", "PATCH", "DELETE"}
LOGIN_LIMIT_PER_MIN = 5


@dataclass(frozen=True)
class Owner:
    owner_id: str
    session_id: str


def session_secret() -> str:
    secret = config.get("AE_SESSION_SECRET")
    if not secret:
        raise ApiError(503, "not_configured", "AE_SESSION_SECRET is not set. Run `python scripts/ae.py init`.")
    return secret


def allowed_origins() -> set[str]:
    origins = {config.get("AE_ORIGIN", "http://localhost:4173").rstrip("/")}
    if config.get_bool("AE_LOCAL_WORKSPACE"):
        origins.update({"http://localhost:4173", "http://127.0.0.1:4173"})
    https = config.get("AE_OWNER_HTTPS_ORIGIN").rstrip("/")
    if https:
        origins.add(https)
    return origins


def allowed_hosts() -> list[str]:
    hosts = {"127.0.0.1", "localhost", "testserver"}
    for origin in allowed_origins() | {config.get("AE_DROP_ORIGIN")}:
        if origin:
            host = urlsplit(origin).hostname
            if host:
                hosts.add(host)
    return sorted(hosts)


def _csrf_for(session_token: str) -> str:
    return keyed_hash(session_secret(), "csrf:" + session_token)


def _secure_cookie() -> bool:
    return bool(config.get("AE_OWNER_HTTPS_ORIGIN"))


def check_origin(request: Request) -> None:
    origin = (request.headers.get("origin") or "").rstrip("/")
    if origin not in allowed_origins():
        raise ApiError(403, "origin_rejected", "Request origin is not allowed.")


def _client_bucket(request: Request) -> str:
    return "login:" + (request.client.host if request.client else "unknown")


def login(request: Request, response: Response, code: str) -> dict:
    check_origin(request)
    expected = config.get("AE_LOGIN_CODE")
    if not expected:
        raise ApiError(503, "not_configured", "AE_LOGIN_CODE is not set. Run `python scripts/ae.py init`.")
    bucket = _client_bucket(request)
    with db.tx() as tx:
        cutoff = later(minutes=-1)
        tx.execute("DELETE FROM login_attempts WHERE at < ?", (later(minutes=-10),))
        failures = tx.execute(
            "SELECT COUNT(*) FROM login_attempts WHERE bucket=? AND at >= ?", (bucket, cutoff)
        ).fetchone()[0]
        if failures >= LOGIN_LIMIT_PER_MIN:
            raise ApiError(429, "rate_limited", "Too many sign-in attempts. Wait a minute.",
                           headers={"Retry-After": "60"})
        if not equal(code.strip(), expected):
            tx.execute("INSERT INTO login_attempts(bucket, at) VALUES (?, ?)", (bucket, iso()))
            failed = True
        else:
            failed = False
    if failed:
        raise ApiError(401, "bad_code", "That sign-in code is not valid.")
    return create_session(DEMO_OWNER, response)


def create_session(owner_id: str, response: Response | None = None) -> dict:
    raw = token(32)
    csrf = _csrf_for(raw)
    hours = config.get_int("AE_SESSION_HOURS", 12)
    expires_at = later(hours=hours)
    with db.tx() as tx:
        tx.execute(
            "INSERT INTO sessions(id, owner_id, token_hash, csrf_hash, expires_at, created_at) VALUES (?,?,?,?,?,?)",
            (uid(), owner_id, sha256_hex(raw), sha256_hex(csrf), expires_at, iso()),
        )
    if response is not None:
        response.set_cookie(
            COOKIE, raw, max_age=hours * 3600, httponly=True, samesite="strict",
            secure=_secure_cookie(), path="/ae/v1",
        )
    return {"owner_id": owner_id, "csrf": csrf, "expires_at": expires_at, "token": raw}


def lookup(raw: str | None):
    if not raw:
        return None
    with db.read() as rd:
        row = rd.execute(
            "SELECT * FROM sessions WHERE token_hash=? AND revoked_at IS NULL", (sha256_hex(raw),)
        ).fetchone()
    if row is None or parse_iso(row["expires_at"]) <= now():
        return None
    return row


def owner(request: Request) -> Owner:
    """FastAPI dependency: a valid session, plus Origin and CSRF checks on writes."""
    raw = request.cookies.get(COOKIE)
    row = lookup(raw)
    if row is None:
        raise ApiError(401, "unauthenticated", "Sign in to AutoEye.")
    if request.method in UNSAFE:
        check_origin(request)
        sent = request.headers.get("x-csrf-token", "")
        if not sent or not equal(sha256_hex(sent), row["csrf_hash"]):
            raise ApiError(403, "csrf_failed", "Missing or invalid X-CSRF-Token.")
    return Owner(owner_id=row["owner_id"], session_id=row["id"])


def restore(request: Request) -> dict:
    raw = request.cookies.get(COOKIE)
    row = lookup(raw)
    if row is None:
        raise ApiError(401, "unauthenticated", "Sign in to AutoEye.")
    return {
        "owner_id": row["owner_id"],
        "csrf": _csrf_for(raw),
        "expires_at": row["expires_at"],
        "mode": config.get("AE_MODE", "replay"),
    }


def logout(request: Request, response: Response, who: Owner) -> None:
    with db.tx() as tx:
        tx.execute("UPDATE sessions SET revoked_at=? WHERE id=?", (iso(), who.session_id))
    response.delete_cookie(COOKIE, path="/ae/v1")


def scope_for(request_headers: dict, path: str) -> str | None:
    """Idempotency scope from raw ASGI headers: owner session or upload invite."""
    auth = request_headers.get("authorization", "")
    if path.startswith("/ae/v1/drop/") and auth.lower().startswith("bearer "):
        return "invite:" + sha256_hex(auth[7:].strip())[:40]
    cookie = request_headers.get("cookie", "")
    raw = None
    for part in cookie.split(";"):
        name, _, value = part.strip().partition("=")
        if name == COOKIE:
            raw = value
    row = lookup(raw)
    return f"owner:{row['owner_id']}" if row else None

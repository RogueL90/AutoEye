"""Single-use, short-lived dashboard links sent in ASI:One.

The chat carries only an opaque token in the URL fragment (never coordinates or
ids). The signed-in dashboard POSTs it to /open/resolve once; the server returns
the stored target after checking owner, scope and expiry.
"""

from .. import config
from ..contracts import OpenTarget
from ..core import db
from ..core.errors import ApiError
from ..core.util import dumps, iso, later, loads, now, parse_iso, sha256_hex, token, uid


def dashboard_origin() -> str | None:
    https = config.get("AE_OWNER_HTTPS_ORIGIN").rstrip("/")
    if https:
        return https
    if config.get("AE_MODE", "replay") == "replay":
        return config.get("AE_ORIGIN", "http://localhost:4173").rstrip("/")  # demo laptop only
    return None


def issue_link(owner_id: str, binding_id: str | None, target: dict, tx=None, ttl_seconds: int | None = None) -> str | None:
    """Store a single-use token for `target` (10 minutes unless `ttl_seconds`) and return the HTTPS link."""
    origin = dashboard_origin()
    if origin is None:
        return None
    OpenTarget.model_validate(target)
    raw = token(24)
    ttl = ttl_seconds or config.get_int("AE_ASI_LINK_TTL_SECONDS", 600)
    values = (uid(), owner_id, binding_id, sha256_hex(raw), dumps(target), later(seconds=ttl), iso())
    sql = ("INSERT INTO asi_links(id, owner_id, binding_id, token_hash, target_json, expires_at, created_at) "
           "VALUES (?,?,?,?,?,?,?)")
    if tx is not None:
        tx.execute(sql, values)
    else:
        with db.tx() as t:
            t.execute(sql, values)
    return f"{origin}/autoeye.html?autoeye=open#t={raw}"


def resolve(owner_id: str, raw: str, request_key: str | None) -> dict:
    with db.tx() as tx:
        row = tx.execute("SELECT * FROM asi_links WHERE token_hash=?", (sha256_hex(raw),)).fetchone()
        if row is None:
            raise ApiError(404, "not_found", "Link not found.")
        if row["owner_id"] != owner_id:
            raise ApiError(404, "not_found", "Link not found.")
        if row["used_at"]:
            if request_key and row["used_key"] == request_key and parse_iso(row["expires_at"]) > now():
                return loads(row["response_json"])  # same owner retrying the same request
            raise ApiError(410, "link_used", "This link was already opened. Ask AutoEye to “show map” for a new one.")
        if parse_iso(row["expires_at"]) <= now():
            raise ApiError(410, "link_expired", "This link expired. Ask AutoEye to “show map” for a new one.")
        target = loads(row["target_json"])
        if target.get("draft_id"):
            d = tx.execute("SELECT version FROM asi_drafts WHERE id=? AND owner_id=?",
                           (target["draft_id"], owner_id)).fetchone()
            if d is not None:
                target["draft_version"] = d["version"]
        tx.execute("UPDATE asi_links SET used_at=?, used_key=?, response_json=? WHERE id=?",
                   (iso(), request_key, dumps(target), row["id"]))
        return target

"""ASI:One pairing: bind a signed-in owner to one ASI:One sender.

1. Dashboard: POST /asi/pairings → single-use challenge (128-bit, 5 min).
2. Driver sends `pair <challenge>` to the published Notification handle.
   The agent records the encrypted route (sender + chat session) and replies
   with a short fingerprint. State: claimed. No private data flows yet.
3. Owner compares the fingerprint on the dashboard and confirms → verified.

Only a digest of the challenge is stored. Route details are encrypted with
AE_ASI_ROUTE_KEY; lookups use an HMAC of the sender address.
"""

import base64
import hashlib
import json
import re
import secrets

from cryptography.fernet import Fernet, InvalidToken

from .. import config
from ..core import db, events
from ..core.errors import ApiError, not_found
from ..core.util import dumps, iso, keyed_hash, later, loads, now, parse_iso, sha256_hex, uid

CHALLENGE_TTL_MIN = 5
VERIFIED_TTL_H = 12
MAX_CLAIM_ATTEMPTS = 5
CREATE_LIMIT_PER_MIN = 5
_CHALLENGE = re.compile(r"^\s*pair\s+([A-Za-z0-9-]{8,64})\s*$", re.I)
ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


# ── crypto helpers ──────────────────────────────────────────────────────────


def _route_key() -> str:
    key = config.get("AE_ASI_ROUTE_KEY")
    if not key:
        raise ApiError(503, "not_configured", "AE_ASI_ROUTE_KEY is not set. Run `python scripts/ae.py init`.")
    return key


def _fernet() -> Fernet:
    raw = _route_key().encode()
    try:
        return Fernet(raw)
    except ValueError:
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(raw).digest()))


def route_hash(sender: str) -> str:
    return keyed_hash(_route_key(), "route:" + sender)


def seal_route(sender: str, session: str | None) -> str:
    return _fernet().encrypt(dumps({"sender": sender, "session": session}).encode()).decode()


def open_route(ciphertext: str | None) -> dict | None:
    if not ciphertext:
        return None
    try:
        return json.loads(_fernet().decrypt(ciphertext.encode()))
    except InvalidToken:
        return None


def new_challenge() -> str:
    raw = secrets.token_bytes(16)  # 128 bits
    n = int.from_bytes(raw, "big")
    chars = []
    while len(chars) < 26:
        n, r = divmod(n, len(ALPHABET))
        chars.append(ALPHABET[r])
    s = "".join(chars)
    return f"AE-{s[:6]}-{s[6:12]}-{s[12:18]}-{s[18:26]}"


def fingerprint(challenge: str, sender: str) -> str:
    digest = keyed_hash(_route_key(), f"fp:{challenge.upper()}:{sender}")
    n = int(digest[:12], 16)
    chars = []
    for _ in range(6):
        n, r = divmod(n, len(ALPHABET))
        chars.append(ALPHABET[r])
    return "".join(chars[:3]) + "-" + "".join(chars[3:])


# ── shapes ──────────────────────────────────────────────────────────────────


def _expired(row) -> bool:
    return parse_iso(row["expires_at"]) <= now()


def wire(row, include_fingerprint: bool = False) -> dict:
    state = row["state"]
    if state in ("pending", "claimed", "verified") and _expired(row):
        state = "expired"
    out = {
        "id": row["id"], "created_at": row["created_at"], "version": row["version"], "state": state,
        "expires_at": row["expires_at"], "allow_alerts": bool(row["allow_alerts"]),
        "allow_photos": bool(row["allow_photos"]), "capabilities": loads(row["capabilities_json"], {}),
    }
    if include_fingerprint and state == "claimed":
        out["fingerprint"] = row["fingerprint"]
    return out


def capabilities() -> dict:
    return {
        "live_chat": True,
        "delayed_send": config.get_bool("AE_ASI_DELAYED_SEND", True),
        "inline_images": config.get_bool("AE_ASI_INLINE_IMAGES"),
    }


# ── dashboard side ──────────────────────────────────────────────────────────


def create(owner_id: str) -> dict:
    challenge = new_challenge()
    with db.tx() as tx:
        recent = tx.execute(
            "SELECT COUNT(*) FROM asi_bindings WHERE owner_id=? AND created_at>=?", (owner_id, later(minutes=-1))
        ).fetchone()[0]
        if recent >= CREATE_LIMIT_PER_MIN:
            raise ApiError(429, "rate_limited", "Too many pairing requests. Wait a minute.", headers={"Retry-After": "60"})
        pid, ts = uid(), iso()
        expires = later(minutes=CHALLENGE_TTL_MIN)
        tx.execute(
            "INSERT INTO asi_bindings(id, owner_id, challenge_hash, state, expires_at, capabilities_json, created_at, "
            "updated_at) VALUES (?,?,?,'pending',?,?,?,?)",
            (pid, owner_id, sha256_hex(challenge.upper()), expires, dumps(capabilities()), ts, ts),
        )
    return {"id": pid, "challenge": challenge, "expires_at": expires,
            "instruction": f"Send `pair {challenge}` to AutoEye Notification in ASI:One."}


def _owned(rd, owner_id: str, pairing_id: str):
    row = rd.execute("SELECT * FROM asi_bindings WHERE id=? AND owner_id=?", (pairing_id, owner_id)).fetchone()
    if row is None:
        raise not_found("Pairing not found")
    return row


def get(owner_id: str, pairing_id: str) -> dict:
    with db.read() as rd:
        return wire(_owned(rd, owner_id, pairing_id), include_fingerprint=True)


def current(owner_id: str) -> dict | None:
    with db.read() as rd:
        row = rd.execute(
            "SELECT * FROM asi_bindings WHERE owner_id=? AND state IN ('pending','claimed','verified') "
            "ORDER BY created_at DESC LIMIT 1", (owner_id,)
        ).fetchone()
    return wire(row) if row else None


def confirm(owner_id: str, pairing_id: str, fp: str, allow_photos: bool, allow_alerts: bool, version: int) -> dict:
    with db.tx() as tx:
        row = _owned(tx, owner_id, pairing_id)
        if row["state"] == "verified" and row["fingerprint"] == fp.strip().upper():
            return wire(row)  # repeated confirmation returns the same binding
        if row["state"] != "claimed" or _expired(row):
            raise ApiError(409, "pairing_not_ready", "Send the pair message in ASI:One first, or start a new pairing.")
        if row["version"] != version:
            raise ApiError(409, "version_conflict", "Pairing changed. Reload and compare again.")
        if fp.strip().upper() != (row["fingerprint"] or ""):
            tx.execute("UPDATE asi_bindings SET attempts=attempts+1 WHERE id=?", (pairing_id,))
            raise ApiError(409, "fingerprint_mismatch", "The code does not match what AutoEye sent in ASI:One.")
        # One verified route per owner: revoke older bindings and their pending deliveries and links.
        _revoke_others(tx, owner_id, keep=pairing_id)
        tx.execute(
            "UPDATE asi_bindings SET state='verified', allow_photos=?, allow_alerts=?, expires_at=?, updated_at=?, "
            "version=version+1 WHERE id=?",
            (1 if allow_photos else 0, 1 if allow_alerts else 0, later(hours=VERIFIED_TTL_H), iso(), pairing_id),
        )
        events.emit(tx, owner_id=owner_id, name="pairing.updated", entity_id=pairing_id, data={"state": "verified"})
        return wire(tx.execute("SELECT * FROM asi_bindings WHERE id=?", (pairing_id,)).fetchone())


def _revoke_others(tx, owner_id: str, keep: str | None = None):
    rows = tx.execute(
        "SELECT id FROM asi_bindings WHERE owner_id=? AND state IN ('pending','claimed','verified') AND id IS NOT ?",
        (owner_id, keep),
    ).fetchall()
    for r in rows:
        _revoke(tx, owner_id, r["id"])


def _revoke(tx, owner_id: str, binding_id: str):
    ts = iso()
    tx.execute("UPDATE asi_bindings SET state='revoked', route_ciphertext=NULL, updated_at=?, version=version+1 "
               "WHERE id=? AND owner_id=?", (ts, binding_id, owner_id))
    tx.execute("UPDATE asi_outbox SET state='cancelled', updated_at=? WHERE binding_id=? AND state IN ('queued','unknown')",
               (ts, binding_id))
    tx.execute("UPDATE asi_links SET expires_at=? WHERE binding_id=? AND used_at IS NULL", (ts, binding_id))
    tx.execute("UPDATE asi_drafts SET state='cancelled', updated_at=? WHERE binding_id=? AND state='open'", (ts, binding_id))


def revoke(owner_id: str, pairing_id: str) -> None:
    with db.tx() as tx:
        _owned(tx, owner_id, pairing_id)
        _revoke(tx, owner_id, pairing_id)
        events.emit(tx, owner_id=owner_id, name="pairing.updated", entity_id=pairing_id, data={"state": "revoked"})


# ── agent side ──────────────────────────────────────────────────────────────


def parse_pair(text: str) -> str | None:
    m = _CHALLENGE.match(text)
    return m.group(1).upper() if m else None


def claim(challenge: str, sender: str, session: str | None) -> str:
    """Handle `pair <challenge>` from ASI:One. Returns the chat reply text."""
    with db.tx() as tx:
        row = tx.execute("SELECT * FROM asi_bindings WHERE challenge_hash=?", (sha256_hex(challenge),)).fetchone()
        if row is None or row["state"] != "pending" or _expired(row) or row["attempts"] >= MAX_CLAIM_ATTEMPTS:
            return ("**That pairing code is not valid or has expired.** Start a new pairing on the AutoEye "
                    "dashboard and send the new `pair` message here.")
        fp = fingerprint(challenge, sender)
        tx.execute(
            "UPDATE asi_bindings SET state='claimed', route_ciphertext=?, route_hash=?, fingerprint=?, updated_at=?, "
            "version=version+1 WHERE id=? AND state='pending'",
            (seal_route(sender, session), route_hash(sender), fp, iso(), row["id"]),
        )
        events.emit(tx, owner_id=row["owner_id"], name="pairing.updated", entity_id=row["id"], data={"state": "claimed"})
    return (f"**Pairing code received.** Check that the AutoEye dashboard shows **{fp}**, then confirm it there.\n\n"
            "Until you confirm, this chat gets no private alerts or photos. If you did not start this, ignore it.")


def binding_for(sender: str) -> dict | None:
    """Verified, unexpired binding for this ASI:One sender, or None."""
    try:
        rh = route_hash(sender)
    except ApiError:
        return None
    if not db.db_path().exists():
        return None
    with db.read() as rd:
        if not db.table_exists(rd, "asi_bindings"):
            return None
        row = rd.execute(
            "SELECT * FROM asi_bindings WHERE route_hash=? AND state='verified' ORDER BY updated_at DESC LIMIT 1", (rh,)
        ).fetchone()
    if row is None or _expired(row):
        return None
    route = open_route(row["route_ciphertext"])
    if route is None or route.get("sender") != sender:
        return None
    return {"id": row["id"], "owner_id": row["owner_id"], "allow_alerts": bool(row["allow_alerts"]),
            "allow_photos": bool(row["allow_photos"]), "session": route.get("session")}


def touch_session(binding_id: str, sender: str, session: str | None) -> None:
    """Remember the latest chat session; proactive alerts reuse it (see docs/asi-delivery-matrix.md)."""
    if not session:
        return
    with db.tx() as tx:
        tx.execute("UPDATE asi_bindings SET route_ciphertext=?, updated_at=? WHERE id=? AND state='verified'",
                   (seal_route(sender, session), iso(), binding_id))

"""Short-lived write-only invites. A guest never receives a case, source or media id."""

import base64
import hmac
import io
import os
from pathlib import Path
from urllib.parse import urlparse

import qrcode
from pydantic import Field, ValidationError

from .common import digest, dumps, error, now, queue, timestamp, uid
from .ingest import owned_case, register_source
from .media_tools import scratch, store, validate
from .service import Input, Point


class Meta(Input):
    consent: bool
    point: Point | None = None
    observed_at: str | None = None
    time_basis: str | None = None


class Invite(Input):
    ttl_minutes: int = Field(60, ge=1, le=180)


def invite(owner, cid, ttl, key):
    from autoeye.core import db

    secret = os.getenv("AE_SESSION_SECRET", "")
    origin = os.getenv("AE_DROP_ORIGIN", "").rstrip("/")
    target = urlparse(origin)
    if (
        len(secret) < 32
        or not target.hostname
        or target.username
        or target.password
        or target.path
        or target.fragment
        or target.query
        or not (
            target.scheme == "https"
            or (target.scheme == "http" and target.hostname in ("localhost", "127.0.0.1", "::1"))
        )
    ):
        raise error(503, "drop_disabled", "Configure a secure upload origin and private session secret")
    with db.tx() as tx:
        case = owned_case(tx, owner, cid)
        if case["state"] != "searching" or case["search_until"] <= now():
            raise error(409, "inactive", "Search is inactive")
        old = tx.execute(
            "SELECT * FROM invites WHERE case_id=? AND action_key=?", (cid, digest(key))
        ).fetchone()
        invite_id, expiry = (old["id"], old["expires_at"]) if old else (uid(), now(ttl * 60))
        token = hmac.digest(secret.encode(), ("recovery-upload:" + invite_id).encode(), "sha256").hex()
        if old:
            if old["revoked_at"] or expiry <= now() or old["token_hash"] != digest(token):
                raise error(410, "expired", "Invite unavailable")
            if ttl != old["ttl_minutes"]:
                raise error(409, "changed", "Request changed")
        else:
            tx.execute(
                "INSERT INTO invites(id,case_id,token_hash,expires_at,created_at,action_key,ttl_minutes) VALUES (?,?,?,?,?,?,?)",
                (invite_id, cid, digest(token), expiry, now(), digest(key), ttl),
            )
    url = origin + "/ae/v1/drop#token=" + token
    image = io.BytesIO()
    qrcode.make(url).save(image, format="PNG")
    return {
        "id": invite_id,
        "url": url,
        "expires_at": expiry,
        "qr": "data:image/png;base64," + base64.b64encode(image.getvalue()).decode(),
    }


def authorize(tx, token):
    row = tx.execute(
        """SELECT i.*,c.owner_id,c.state,c.search_until FROM invites i JOIN cases c ON c.id=i.case_id WHERE i.token_hash=?""",
        (digest(token),),
    ).fetchone()
    if not row:
        raise error(401, "invalid_invite", "Invite unavailable")
    if (
        row["revoked_at"]
        or row["expires_at"] <= now()
        or row["state"] != "searching"
        or row["search_until"] <= now()
    ):
        raise error(410, "expired", "Invite unavailable")
    return row


def receipt(tx, inv, key_hash, body_hash, client):
    old = tx.execute(
        "SELECT * FROM recovery_receipts WHERE invite_id=? AND key_hash=?", (inv["id"], key_hash)
    ).fetchone()
    if old:
        if old["body_hash"] != body_hash:
            raise error(409, "changed", "Request changed")
        return {"receipt_id": old["receipt_id"]}
    recent = tx.execute(
        "SELECT count(*) FROM recovery_receipts WHERE (invite_id=? OR client_hash=?) AND created_at>?",
        (inv["id"], client, now(-60)),
    ).fetchone()[0]
    if inv["used_count"] >= 20 or recent >= 5:
        exc = error(429, "limited", "Upload limit reached")
        exc.headers = {"Retry-After": "60"}
        raise exc


def upload(file, meta, key, *, owner=None, cid=None, token=None, client=""):
    from autoeye.core import db

    try:
        data = Meta.model_validate_json(meta)
    except ValidationError as exc:
        raise error(422, "invalid_meta", "Invalid upload details") from exc
    observed = timestamp(data.observed_at)
    if not data.consent or (observed and observed > now(120)):
        raise error(422, "consent_time", "Confirm permission and check the recording time")
    with db.read() as tx:
        if token is not None:
            inv = authorize(tx, token)
            owner, cid = inv["owner_id"], inv["case_id"]
        else:
            case = owned_case(tx, owner, cid)
            if case["state"] != "searching" or case["search_until"] <= now():
                raise error(409, "inactive", "Search is inactive")
    basis = "uploader" if observed else "unknown"
    import hashlib

    key_hash = digest(key)
    client = digest(client)
    hasher = hashlib.sha256()
    with scratch() as folder:
        path = Path(folder) / "input"
        size = 0
        with path.open("wb") as dest:
            while chunk := file.read(1024**2):
                size += len(chunk)
                if size > int(os.getenv("AE_MAX_UPLOAD_MB", "100")) * 1024**2:
                    raise error(413, "size", "Upload too large")
                dest.write(chunk)
                hasher.update(chunk)
        body_hash = digest(dumps([hasher.hexdigest(), data.model_dump()]))
        if token is not None:
            with db.read() as tx:
                old = receipt(tx, authorize(tx, token), key_hash, body_hash, client)
                if old:
                    return old
        ext = validate(path)
        path = path.rename(path.with_suffix(ext))
        mid = store(owner, path, "snapshot" if ext in (".jpg", ".png") else "clip", observed, basis)
    linked = False
    try:
        with db.tx() as tx:
            if token is not None:
                inv = authorize(tx, token)
                old = receipt(tx, inv, key_hash, body_hash, client)
                if old:
                    return old
            sid, created = register_source(
                tx,
                owner_id=owner,
                case_id=cid,
                kind="community" if token is not None else "owner",
                media_id=mid,
                point=data.point.model_dump() if data.point else None,
                observed_at=observed,
                time_basis=basis,
            )
            if created or token is None:
                job = queue(
                    tx,
                    owner,
                    "vision",
                    "vision.scan",
                    {"case_id": cid, "source_id": sid},
                    f"vision.scan:{cid}:{sid}",
                )
            if token is not None:
                rid = uid()
                tx.execute(
                    "INSERT INTO recovery_receipts VALUES(?,?,?,?,?,?)",
                    (inv["id"], key_hash, body_hash, rid, client, now()),
                )
                tx.execute("UPDATE invites SET used_count=used_count+1 WHERE id=?", (inv["id"],))
                result = {"receipt_id": rid}
            else:
                result = job
        linked = created
        return result
    finally:
        if not linked:
            from autoeye.core import media

            path = Path(media.path(owner, mid))
            with db.tx() as tx:
                removed = tx.execute(
                    "DELETE FROM media WHERE owner_id=? AND id=? AND NOT EXISTS (SELECT 1 FROM media_refs WHERE media_id=?)",
                    (owner, mid, mid),
                ).rowcount
            if removed:
                path.unlink(missing_ok=True)

"""Pure ASGI middleware (no response buffering for SSE or media streams).

RequestContext  request id, security headers, size cap.
Idempotency     Idempotency-Key on POST/PATCH/DELETE: same request replays the
                stored response, a changed body returns 409.
"""

import json
from urllib.parse import urlsplit

from .. import config
from . import auth, db
from .errors import body as error_body, request_id_var
from .util import dumps, iso, later, now, parse_iso, sha256_hex, uid

SECURITY_HEADERS = [
    (b"cache-control", b"private, no-store"),
    (b"x-content-type-options", b"nosniff"),
    (b"referrer-policy", b"no-referrer"),
]
EXEMPT = {("POST", "/ae/v1/session"), ("DELETE", "/ae/v1/session")}
MUTATING = {"POST", "PATCH", "DELETE", "PUT"}
PROCESSING_TIMEOUT_S = 120


async def _send_json(send, status: int, payload: dict, extra_headers=()):
    raw = json.dumps(payload).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode())]
    headers += SECURITY_HEADERS + [(b"x-request-id", request_id_var.get().encode())] + list(extra_headers)
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": raw})


class RequestContext:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope["headers"])
        drop_host = urlsplit(config.get("AE_DROP_ORIGIN")).hostname
        if drop_host and drop_host not in {urlsplit(origin).hostname for origin in auth.allowed_origins()}:
            host = headers.get(b"host", b"").decode("latin-1").split(":")[0].lower()
            if host == drop_host and (scope["method"], scope["path"]) not in {
                ("GET", "/ae/v1/drop"), ("POST", "/ae/v1/drop/uploads")
            }:
                return await _send_json(send, 404, error_body("not_found", "Unknown upload route.", False))
        rid = headers.get(b"x-request-id", b"").decode()[:64] or "req-" + uid()[:12]
        token = request_id_var.set(rid)
        limit = config.get_int("AE_MAX_UPLOAD_MB", 100) * 1024 * 1024 + 64 * 1024
        length = headers.get(b"content-length")
        if length and length.isdigit() and int(length) > limit:
            await _send_json(send, 413, error_body("too_large", "Request body is too large.", False))
            request_id_var.reset(token)
            return

        async def wrapped(message):
            if message["type"] == "http.response.start":
                present = {k.lower() for k, _ in message.get("headers", [])}
                extra = [(k, v) for k, v in SECURITY_HEADERS if k not in present]
                message["headers"] = list(message.get("headers", [])) + extra + [(b"x-request-id", rid.encode())]
            await send(message)

        try:
            await self.app(scope, receive, wrapped)
        finally:
            request_id_var.reset(token)


class Idempotency:
    def __init__(self, app, prefix: str = "/ae/v1"):
        self.app = app
        self.prefix = prefix

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http" or scope["method"] not in MUTATING:
            return await self.app(scope, receive, send)
        path, method = scope["path"], scope["method"]
        if not path.startswith(self.prefix) or (method, path) in EXEMPT:
            return await self.app(scope, receive, send)
        # Recovery verifies expiry/revocation on every guest retry and hashes the file
        # independently of multipart boundaries. Never cache an invite URL or its QR.
        if method == "POST" and (path == self.prefix + "/drop/uploads" or
                                 (path.startswith(self.prefix + "/cases/") and path.endswith("/invites"))):
            return await self.app(scope, receive, send)
        headers = {k.decode().lower(): v.decode("latin-1") for k, v in scope["headers"]}
        owner_scope = auth.scope_for(headers, path)
        if owner_scope is None:  # unauthenticated: the route's own dependency answers 401
            return await self.app(scope, receive, send)
        key = headers.get("idempotency-key", "").strip()
        if not key or len(key) > 128:
            return await _send_json(
                send, 400, error_body("idempotency_key_required", "Send an Idempotency-Key header (UUID).", False)
            )

        # Buffer the request body once to hash it, then replay it to the app.
        chunks, more = [], True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunks.append(message.get("body", b""))
            more = message.get("more_body", False)
        raw_body = b"".join(chunks)
        body_hash = sha256_hex(headers.get("content-type", "").split(";")[0].encode() + b"\n" + raw_body)

        state = _claim(owner_scope, method, path, key, body_hash)
        if state["action"] == "replay":
            await send({"type": "http.response.start", "status": state["status"], "headers": state["headers"]})
            await send({"type": "http.response.body", "body": state["body"]})
            return
        if state["action"] == "conflict":
            return await _send_json(send, 409, error_body(state["code"], state["message"], state["retryable"]))

        replayed = False

        async def replay_receive():
            nonlocal replayed
            if not replayed:
                replayed = True
                return {"type": "http.request", "body": raw_body, "more_body": False}
            return await receive()

        captured = {"status": 500, "headers": [], "body": []}

        async def capture(message):
            if message["type"] == "http.response.start":
                captured["status"] = message["status"]
                captured["headers"] = [
                    (k, v) for k, v in message.get("headers", []) if k.lower() != b"set-cookie"
                ]
            elif message["type"] == "http.response.body":
                captured["body"].append(message.get("body", b""))
            await send(message)

        try:
            await self.app(scope, replay_receive, capture)
        finally:
            _finish(state["id"], captured["status"], captured["headers"], b"".join(captured["body"]))


def _claim(owner_scope, method, path, key, body_hash) -> dict:
    with db.tx() as tx:
        tx.execute("DELETE FROM idem WHERE expires_at < ?", (iso(),))
        row = tx.execute(
            "SELECT * FROM idem WHERE scope=? AND verb=? AND path=? AND key=?", (owner_scope, method, path, key)
        ).fetchone()
        if row is None:
            rid = uid()
            tx.execute(
                "INSERT INTO idem(id, scope, verb, path, key, body_hash, state, expires_at, created_at) "
                "VALUES (?,?,?,?,?,?, 'processing', ?, ?)",
                (rid, owner_scope, method, path, key, body_hash, later(hours=24), iso()),
            )
            return {"action": "run", "id": rid}
        if row["body_hash"] != body_hash:
            return {"action": "conflict", "code": "idempotency_mismatch",
                    "message": "This Idempotency-Key was used with a different request.", "retryable": False}
        if row["state"] == "processing":
            started = parse_iso(row["created_at"])
            if (now() - started).total_seconds() < PROCESSING_TIMEOUT_S:
                return {"action": "conflict", "code": "in_progress",
                        "message": "The original request is still running. Retry shortly.", "retryable": True}
            tx.execute("UPDATE idem SET created_at=? WHERE id=?", (iso(), row["id"]))
            return {"action": "run", "id": row["id"]}
        headers = [(k.encode("latin-1"), v.encode("latin-1")) for k, v in json.loads(row["headers_json"] or "[]")]
        headers.append((b"idempotent-replay", b"true"))
        return {"action": "replay", "status": row["status"], "headers": headers,
                "body": (row["response"] or "").encode("latin-1")}


def _finish(idem_id, status, headers, raw):
    with db.tx() as tx:
        if status >= 500 or status == 409 and b"in_progress" in raw:
            tx.execute("DELETE FROM idem WHERE id=? AND state='processing'", (idem_id,))
            return
        stored = [(k.decode("latin-1"), v.decode("latin-1")) for k, v in headers
                  if k.lower() != b"x-request-id"]
        tx.execute(
            "UPDATE idem SET state='done', status=?, response=?, headers_json=? WHERE id=?",
            (status, raw.decode("latin-1"), dumps(stored), idem_id),
        )

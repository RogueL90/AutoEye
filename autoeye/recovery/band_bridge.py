"""BAND transports opaque work notices only. A owns timeout and Fetch fallback."""

import asyncio
import json
import os
import re
from uuid import UUID

import httpx
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from .common import dumps, now

BASE = "https://app.band.ai/api/v1/"
EDGES = {("vision", "notification", "alert.deliver"), ("evidence", "privacy", "privacy.redact")}
KEYS = {"v", "job_id", "trace_id", "from_role", "to_role", "kind"}


class Unavailable(RuntimeError):
    pass


def validate(payload):
    data = payload.model_dump() if hasattr(payload, "model_dump") else payload
    if (
        not isinstance(data, dict)
        or set(data) != KEYS
        or type(data["v"]) is not int
        or data["v"] != 1
        or not all(
            isinstance(data[k], str) and re.fullmatch(r"[a-zA-Z0-9_.:-]{1,100}", data[k])
            for k in KEYS - {"v"}
        )
        or (data["from_role"], data["to_role"], data["kind"]) not in EDGES
    ):
        raise ValueError("Invalid work notice")
    return data


def identity(role):
    return os.getenv(f"BAND_{role.upper()}_ID", "")


def config(role):
    room, key = os.getenv("BAND_ROOM_ID"), os.getenv(f"BAND_{role.upper()}_KEY")
    if (
        os.getenv("AE_BAND_ENABLED", "false").lower() != "true"
        or not room
        or not key
        or not identity(role)
    ):
        raise Unavailable("BAND inactive. Use Fetch fallback.")
    return str(UUID(room)), {"x-api-key": key}


async def discover(client, role, room):
    info = (await client.get("agent/me")).raise_for_status().json()
    roster = (await client.get(f"agent/chats/{room}/participants")).raise_for_status().json()
    members = roster.get("data", roster.get("participants", [])) if isinstance(roster, dict) else roster
    agents = {m.get("participant_id") or m.get("agent_id") or m.get("id") for m in members}
    if info.get("data", info).get("id") != identity(role) or identity(role) not in agents:
        raise Unavailable("BAND identity could not be verified")
    return agents


async def send(envelope):
    data = validate(envelope)
    role = data["from_role"]
    room, headers = config(role)
    other = identity(data["to_role"])
    async with httpx.AsyncClient(base_url=BASE, headers=headers, timeout=8) as client:
        if not other or other == identity(role) or other not in await discover(client, role, room):
            raise Unavailable("No unambiguous peer in room")
        message = {"content": f"@[[{other}]] review AE1 " + dumps(data), "mentions": [{"id": other}]}
        response = await client.post(f"agent/chats/{room}/messages", json={"message": message})
        receipt = response.raise_for_status().json()
        return receipt.get("data", receipt)["id"]


def parse(message, role):
    content = message.get("content", "")
    if (
        not isinstance(content, str)
        or len(content) > 1024
        or content.count("AE1 ") != 1
        or message.get("attachments")
    ):
        raise ValueError("Invalid message")
    data = validate(json.loads(content.split("AE1 ", 1)[1]))
    mentions = message.get("metadata", {}).get("mentions", [])
    sender = identity(data["from_role"])
    if (
        not sender
        or sender == identity(role)
        or data["to_role"] != role
        or message.get("sender_id") != sender
        or message.get("message_type") != "text"
        or message.get("sender_type", "").lower() != "agent"
        or not any(m.get("kind") == "mention" and m.get("id") == identity(role) for m in mentions)
    ):
        raise ValueError("Wrong sender or destination")
    return data


async def receive(client, room, role, message, accept):
    from autoeye.core import db

    try:
        data = parse(message, role)
        mid = str(UUID(message["id"]))
    except (ValueError, TypeError, AttributeError, KeyError):
        return False
    path = f"agent/chats/{room}/messages/{mid}"
    if (await client.post(path + "/processing")).raise_for_status().status_code == 204:
        return False
    try:
        with db.read() as tx:
            done = tx.execute(
                "SELECT 1 FROM band_receipts WHERE message_id=? OR job_id=?", (mid, data["job_id"])
            ).fetchone()
            if (
                not done
                and not tx.execute(
                    """SELECT 1 FROM jobs WHERE id=? AND trace_id=? AND role=? AND kind=? AND state='queued'""",
                    (data["job_id"], data["trace_id"], role, data["kind"]),
                ).fetchone()
            ):
                raise ValueError("Unexpected job")
        if not done:
            if await accept(data, message["sender_id"], mid) is False:
                raise ValueError("Notice rejected")
            with db.tx() as tx:
                tx.execute(
                    "INSERT OR IGNORE INTO band_receipts VALUES (?,?,?)", (mid, data["job_id"], now())
                )
    except Exception:
        (await client.post(path + "/failed", json={"error": "Notice not accepted"})).raise_for_status()
        raise
    (await client.post(path + "/processed")).raise_for_status()
    return True


async def listen(role, accept_callback):
    role = getattr(role, "value", role)
    room, headers = config(role)
    topic = "chat_room:" + room
    delay = 1
    while True:
        try:
            async with httpx.AsyncClient(base_url=BASE, headers=headers, timeout=8) as client:
                members = await discover(client, role, room)
                if any(identity(src) not in members for src, dst, _ in EDGES if dst == role):
                    raise Unavailable("Missing BAND sender")
                url = f"wss://app.band.ai/api/v1/socket/websocket?vsn=2.0.0&agent_id={UUID(identity(role))}"
                async with connect(
                    url, additional_headers=headers, max_size=65536, open_timeout=10
                ) as socket:
                    await socket.send(dumps(["1", "1", topic, "phx_join", {}]))
                    _, ref, target, event, body = json.loads(await asyncio.wait_for(socket.recv(), 10))
                    if (ref, target, event, body.get("status")) != ("1", topic, "phx_reply", "ok"):
                        raise Unavailable("Room join failed")
                    for _ in range(100):
                        pending = (
                            await client.get(f"agent/chats/{room}/messages/next")
                        ).raise_for_status()
                        if pending.status_code == 204:
                            break
                        msg = pending.json()
                        if not await receive(client, room, role, msg.get("data", msg), accept_callback):
                            break
                    delay = 1
                    async with asyncio.TaskGroup() as tasks:
                        tasks.create_task(heartbeat(socket))
                        async for raw in socket:
                            _, _, target, event, body = json.loads(raw)
                            if target == topic and event == "message_created":
                                await receive(client, room, role, body, accept_callback)
                        raise ConnectionError("Room closed")
        except (httpx.HTTPError, OSError, WebSocketException, ValueError, Unavailable, ExceptionGroup):
            await asyncio.sleep(delay)
            delay = min(30, delay * 2)


async def heartbeat(socket):
    ref = 2
    while True:
        await asyncio.sleep(30)
        await socket.send(dumps([None, str(ref), "phoenix", "heartbeat", {}]))
        ref += 1

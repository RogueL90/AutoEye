"""Standalone B agents. Public samples work before A's application scaffold exists.

Run one role per process: python -m autoeye.parking.agents run coverage.
No owner operations are reachable through the public chat protocol.
"""

import argparse
import hashlib
import importlib.metadata
import json
import os
import secrets
import sqlite3
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .public import PUBLIC_EXAMPLES, public_demo

ROOT = Path(__file__).resolve().parents[2]
ROLES = {"coverage": 8203, "camera": 8202, "guard": 8204}


def runtime_root():
    return Path(os.environ.get("AE_ROOT", ROOT / ".autoeye")).resolve()


def seed_for(role):
    if role not in ROLES:
        raise ValueError("Unknown parking role")
    supplied = os.environ.get(f"AE_SEED_{role.upper()}") or os.environ.get(
        f"AE_{role.upper()}_SEED"
    )
    if supplied:
        if len(supplied) < 32:
            raise ValueError("Configured seed must contain at least 32 characters")
        return supplied
    directory = runtime_root() / "agent-seeds"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / (role + ".seed")
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        value = path.read_text(encoding="utf-8").strip()
        if len(value) < 32:
            raise ValueError(
                "Stored seed is invalid; preserve the identity and repair its configuration"
            )
        return value
    value = secrets.token_urlsafe(48)
    with os.fdopen(fd, "w", encoding="utf-8") as stream:
        stream.write(value)
    return value


class Inbox:
    """Persist completed message fingerprints across process restarts, without text."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as tx:
            tx.execute(
                "CREATE TABLE IF NOT EXISTS seen (key TEXT PRIMARY KEY, at REAL NOT NULL)"
            )

    @staticmethod
    def key(sender, message_id):
        return hashlib.sha256(f"{sender}:{message_id}".encode()).hexdigest()

    def contains(self, sender, message_id):
        with sqlite3.connect(self.path) as tx:
            return (
                tx.execute(
                    "SELECT 1 FROM seen WHERE key=? AND at>?",
                    (self.key(sender, message_id), time.time() - 86400),
                ).fetchone()
                is not None
            )

    def complete(self, sender, message_id):
        with sqlite3.connect(self.path) as tx:
            tx.execute("DELETE FROM seen WHERE at<?", (time.time() - 86400,))
            tx.execute(
                "INSERT OR REPLACE INTO seen VALUES (?,?)",
                (self.key(sender, message_id), time.time()),
            )
            tx.execute(
                "DELETE FROM seen WHERE key IN (SELECT key FROM seen ORDER BY at DESC LIMIT -1 OFFSET 10000)"
            )


def create_chat_protocol(role):
    if role not in ROLES:
        raise ValueError("Unknown parking role")
    from uagents import Context, Protocol
    from uagents_core.contrib.protocols.chat import (
        ChatAcknowledgement,
        ChatMessage,
        EndSessionContent,
        TextContent,
        chat_protocol_spec,
    )

    protocol = Protocol(spec=chat_protocol_spec)
    inbox = Inbox(runtime_root() / "public-inbox" / (role + ".sqlite3"))
    pending = set()

    @protocol.on_message(ChatMessage)
    async def on_message(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(
            sender,
            ChatAcknowledgement(
                timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id
            ),
        )
        text = "\n".join(
            item.text for item in msg.content if isinstance(item, TextContent)
        )
        key = inbox.key(sender, msg.msg_id)
        if not text.strip() or key in pending or inbox.contains(sender, msg.msg_id):
            return
        pending.add(key)
        try:
            answer = await public_demo(role, text)
            response = ChatMessage(
                timestamp=datetime.now(timezone.utc),
                msg_id=uuid4(),
                content=[
                    TextContent(type="text", text=answer),
                    EndSessionContent(type="end-session"),
                ],
            )
            result = await ctx.send(sender, response)
            # A failed transport attempt must remain retryable on a repeated input.
            status = getattr(result, "status", None)
            if status is not None and "fail" in str(status).lower():
                ctx.logger.warning("Public reply delivery failed")
            else:
                inbox.complete(sender, msg.msg_id)
        finally:
            pending.discard(key)

    @protocol.on_message(ChatAcknowledgement)
    async def on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        pass

    return protocol


def make_agent(role, *, mailbox=True):
    if role not in ROLES:
        raise ValueError("Unknown parking role")
    from uagents import Agent

    kwargs = {
        "name": f"AutoEye {role.title()}",
        "seed": seed_for(role),
        "port": ROLES[role],
        "mailbox": mailbox,
        "publish_agent_details": mailbox,
        "host": "127.0.0.1",
        "description": f"AutoEye {role}: isolated synthetic parking calculations. Example: {PUBLIC_EXAMPLES[role]}",
    }
    if not mailbox:
        kwargs["endpoint"] = [f"http://127.0.0.1:{ROLES[role]}/submit"]
    profile = ROOT / "autoeye" / "parking" / "profiles" / (role + ".md")
    if profile.is_file():
        kwargs["readme_path"] = str(profile)
    agent = Agent(**kwargs)
    agent.include(create_chat_protocol(role), publish_manifest=mailbox)
    return agent


def prepare_record(role):
    agent = make_agent(role, mailbox=False)
    path = ROOT / "release" / "agents" / (role + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.get("address") not in (None, agent.address):
            raise ValueError(
                "Identity differs from release record; refusing to replace it"
            )
        if old.get("address") == agent.address:
            return old
    value = {
        "role": role,
        "owner": "B",
        "address": agent.address,
        "handle": None,
        "profile_url": None,
        "listing_url": None,
        "example": PUBLIC_EXAMPLES[role],
        "observed_result": None,
        "checked_at_utc": None,
        "tested_commit": None,
        "status": "local_ready_publication_pending",
        "port": ROLES[role],
        "sdk_version": importlib.metadata.version("uagents"),
        "verification": {
            "local_sample": "pending",
            "agentverse": "pending",
            "asi1_second_account": "pending",
            "event_listing": "pending",
        },
    }
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sample = sub.add_parser("sample")
    sample.add_argument("role", choices=ROLES)
    sample.add_argument("text", nargs="?")
    prepare = sub.add_parser("prepare")
    prepare.add_argument("role", choices=[*ROLES, "all"])
    run = sub.add_parser("run")
    run.add_argument("role", choices=ROLES)
    run.add_argument(
        "--local",
        action="store_true",
        help="Local transport only; does not establish publication",
    )
    args = parser.parse_args()
    if args.command == "sample":
        import asyncio

        print(
            asyncio.run(public_demo(args.role, args.text or PUBLIC_EXAMPLES[args.role]))
        )
    elif args.command == "prepare":
        roles = ROLES if args.role == "all" else [args.role]
        for role in roles:
            value = prepare_record(role)
            print(
                json.dumps(
                    {
                        "role": role,
                        "address": value["address"],
                        "status": value["status"],
                    }
                )
            )
    else:
        from autoeye import config
        from autoeye.agent import acquire_lock, create_agent
        from autoeye.contracts import Role

        config.load_env()
        role = Role(args.role)
        os.environ.setdefault(f"AE_SEED_{role.name}", seed_for(args.role))
        os.environ["AE_AGENT_MODE"] = "local" if args.local else "mailbox"
        lock = acquire_lock(role)
        create_agent(role).run()


if __name__ == "__main__":
    try:
        main()
    except ImportError:
        sys.exit(
            "Missing agent dependencies. Install autoeye/parking/requirements.in in the virtual environment."
        )

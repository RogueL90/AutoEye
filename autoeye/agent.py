"""Shared uAgent factory and launcher for all eight AutoEye roles.

    python -m autoeye.agent --role notification          # run one role
    python -m autoeye.agent --seeds geo,notification     # create missing seeds in .env.autoeye
    python -m autoeye.agent --addresses                  # print public addresses for configured seeds

Each role runs as its own process with a stable seed (AE_SEED_<ROLE>) on port
AE_AGENT_PORT_BASE + role index. Public chat uses the Fetch Chat Protocol; internal
WorkNotice signals use a separate protocol restricted to configured peer addresses.
Domains plug in by exporting `public_demo(role, text)` from `autoeye.<domain>`.
"""

import argparse
import asyncio
import importlib
import json
import logging
import os
import re
import secrets
import sys
import time
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Awaitable, Callable
from uuid import uuid4

from uagents import Agent, Context, Protocol
from uagents.crypto import Identity
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

from . import config
from .core.locking import exclusive
from .contracts import OWNER_BY_ROLE, Role, WorkNotice, edge_allowed
from .core import worker

log = logging.getLogger("autoeye.agent")

REPLY_TIMEOUT_S = 10
GENERIC_FAILURE = "Sorry, AutoEye could not compute that sample right now. Please try again."

DESCRIPTIONS = {
    Role.NOTIFICATION: "AutoEye driver chat: parking-guard alerts and vehicle-recovery updates. Public sample previews a labeled demo alert.",
    Role.GEO: "AutoEye geo: bounded search areas after a car goes missing. Public sample computes an illustrative radius on demo coordinates.",
    Role.COVERAGE: "AutoEye coverage: compares parking lots by camera sight lines and reported vehicle incidents.",
    Role.CAMERA: "AutoEye camera: explains which permitted feeds can record and how far back AutoEye footage starts.",
    Role.GUARD: "AutoEye guard: rule-based flags for departure, interaction, obstruction and outage on a watched space.",
    Role.VISION: "AutoEye vision: compares a candidate vehicle against the owner's reference attributes and explains conflicts.",
    Role.PRIVACY: "AutoEye privacy: masks faces, plates and bystanders before any frame is shared.",
    Role.EVIDENCE: "AutoEye evidence: builds an ordered timeline from reviewed sightings for a police update.",
}


# ── configuration ───────────────────────────────────────────────────────────


def seed_var(role: Role) -> str:
    return f"AE_SEED_{role.name}"


def port_for(role: Role) -> int:
    return config.get_int("AE_AGENT_PORT_BASE", 8200) + role.index


def address_for_seed(seed: str) -> str:
    return Identity.from_seed(seed, 0).address


def mask(address: str) -> str:
    return f"{address[:10]}…{address[-6:]}" if len(address) > 20 else address


def peer_addresses() -> dict[str, Role]:
    """Configured AE_ADDRESS_<ROLE> → role, used to authenticate internal senders."""
    peers = {}
    for role in Role:
        addr = config.get(f"AE_ADDRESS_{role.name}")
        if addr:
            peers[addr] = role
    return peers


def profile_path(role: Role) -> str | None:
    path = config.REPO_ROOT / "autoeye" / role.domain / "profiles" / f"{role.value}.md"
    return str(path) if path.exists() else None


# ── chat protocol ───────────────────────────────────────────────────────────


@dataclass
class Reply:
    text: str
    end_session: bool = True


Responder = Callable[[Context, str, str], Awaitable[Reply | None]]


class Deduper:
    """Bounded memory of (sender, msg_id) pairs already handled."""

    def __init__(self, size: int = 2048):
        self.size = size
        self._seen: OrderedDict[tuple[str, str], None] = OrderedDict()

    def first(self, sender: str, msg_id: str) -> bool:
        key = (sender, msg_id)
        if key in self._seen:
            self._seen.move_to_end(key)
            return False
        self._seen[key] = None
        if len(self._seen) > self.size:
            self._seen.popitem(last=False)
        return True


def chat_message(text: str, end_session: bool) -> ChatMessage:
    content = [TextContent(type="text", text=text)]
    if end_session:
        content.append(EndSessionContent(type="end-session"))
    return ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(), content=content)


def build_chat_protocol(role: Role, responder: Responder, on_ack=None) -> Protocol:
    chat = Protocol(spec=chat_protocol_spec)
    dedupe = Deduper()

    @chat.on_message(ChatMessage)
    async def _on_chat(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(
            sender,
            ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id),
        )
        if not dedupe.first(sender, str(msg.msg_id)):
            return
        text = msg.text().strip()
        if not text:
            return  # start-session or resource-only turn with nothing to answer yet
        try:
            reply = await asyncio.wait_for(responder(ctx, sender, text), REPLY_TIMEOUT_S)
        except Exception:  # never leak internals into chat
            ctx.logger.exception("chat reply failed for role %s", role.value)
            reply = Reply(GENERIC_FAILURE)
        if reply is not None:
            await ctx.send(sender, chat_message(reply.text, reply.end_session))

    @chat.on_message(ChatAcknowledgement)
    async def _on_ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        if on_ack is not None:
            await on_ack(ctx, sender, msg)

    return chat


def public_responder(role: Role) -> Responder:
    domain = importlib.import_module(f"autoeye.{role.domain}")

    async def respond(ctx: Context, sender: str, text: str) -> Reply:
        return Reply(await domain.public_demo(role.value, text))

    return respond


# ── internal typed notices ──────────────────────────────────────────────────


def build_internal_protocol(role: Role, on_notice=None) -> Protocol:
    internal = Protocol(name="autoeye-internal", version="1.0.0")

    @internal.on_message(WorkNotice)
    async def _on_notice(ctx: Context, sender: str, msg: WorkNotice):
        peer = peer_addresses().get(sender)
        if (
            peer is None
            or peer.value != msg.from_role
            or msg.to_role != role.value
            or msg.v != 1
            or not edge_allowed(msg.from_role, msg.to_role, msg.kind)
        ):
            ctx.logger.warning("rejected notice kind=%s from %s", msg.kind, mask(sender))
            return
        if on_notice is not None:
            await on_notice(ctx, msg)
        elif worker.accept_notice(msg):
            ctx.logger.info("delivered job=%s kind=%s trace=%s", msg.job_id, msg.kind, msg.trace_id)
        else:
            ctx.logger.warning("notice for unknown or mismatched job=%s kind=%s", msg.job_id, msg.kind)

    return internal


# ── delayed-delivery device test (Notification only) ───────────────────────

_DELAY_CMD = re.compile(r"^\s*delay\s+test(?:\s+(\d{1,3}))?(?:\s+(end))?\s*$", re.I)


class DelayedTest:
    """Synthetic unsolicited message to an allowlisted test account (AE_ASI_TEST_SENDERS).

    `delay test 60` keeps the session open; `delay test 60 end` ends it first. The
    follow-up is sent from the agent's interval loop with no new user input.
    """

    def __init__(self):
        # (due, sender, delay, test_id, origin ctx). Sending through the original
        # message's context keeps its session id, which ASI:One uses to route replies.
        self.pending: list[tuple] = []

    @staticmethod
    def allowed(sender: str) -> bool:
        allow = {a.strip() for a in config.get("AE_ASI_TEST_SENDERS").split(",") if a.strip()}
        return sender in allow

    def handle(self, sender: str, text: str, ctx: Context | None = None) -> Reply | None:
        m = _DELAY_CMD.match(text)
        if not m:
            return None
        if not self.allowed(sender):
            log.warning("delay test refused; add this sender to AE_ASI_TEST_SENDERS: %s", sender)
            return Reply(
                "Delayed-delivery tests are limited to registered test accounts. "
                f"This sender ends in …{sender[-6:]}."
            )
        delay = max(1, min(int(m.group(1) or 60), 900))
        end = bool(m.group(2))
        test_id = uuid4().hex[:8]
        self.pending.append((time.time() + delay, sender, delay, test_id, ctx))
        return Reply(
            f"Synthetic test `{test_id}` scheduled. I'll send one unprompted message in {delay} s "
            f"({'session ended now' if end else 'session left open'}). Nothing real is being monitored.",
            end_session=end,
        )

    async def flush(self, ctx: Context):
        now = time.time()
        due = [p for p in self.pending if p[0] <= now]
        self.pending = [p for p in self.pending if p[0] > now]
        for _, sender, delay, test_id, origin in due:
            sent_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
            text = (
                f"**AutoEye test alert `{test_id}` · synthetic**\n\n"
                f"This message was sent {delay} s after your request with no new input from you "
                f"(sent {sent_at} UTC). If your phone showed a notification, note the app state."
            )
            via = origin or ctx
            status = await via.send(sender, chat_message(text, end_session=False))
            session = getattr(via, "session", None)
            ctx.logger.info(
                "delay test %s sent after %ss session=%s status=%s detail=%s", test_id, delay,
                str(session)[:8] if session else None, getattr(status, "status", status),
                getattr(status, "detail", ""),
            )


# ── factory ────────────────────────────────────────────────────────────────


def create_agent(role: Role, responder: Responder | None = None, on_notice=None) -> Agent:
    seed = config.get(seed_var(role))
    if not seed:
        raise SystemExit(
            f"{seed_var(role)} is not set. Run `python -m autoeye.agent --seeds {role.value}` first."
        )
    mode = config.get(f"AE_AGENT_MODE_{role.name}") or config.get("AE_AGENT_MODE", "local")
    port = port_for(role)
    kwargs = dict(
        name=f"AutoEye {role.value.capitalize()}",
        seed=seed,
        port=port,
        description=config.get(f"AE_DESCRIPTION_{role.name}") or DESCRIPTIONS[role],
        publish_agent_details=(mode == 'mailbox'),
        host='127.0.0.1',
        enable_agent_inspector=(mode == 'mailbox'),
        report_events=(mode == 'mailbox'),
        readme_path=profile_path(role),
    )
    handle = config.get(f"AE_HANDLE_{role.name}")
    if handle:
        kwargs["handle"] = handle
    if mode == "mailbox":
        kwargs["mailbox"] = True
    else:
        kwargs["endpoint"] = [f"http://127.0.0.1:{port}/submit"]
        from uagents.resolver import RulesBasedResolver
        from .core.local_registration import LocalOnlyRegistration
        kwargs['registration_policy']=LocalOnlyRegistration()
        kwargs['resolve']=RulesBasedResolver({address:f"http://127.0.0.1:{port_for(peer)}/submit" for address,peer in peer_addresses().items()})
    agent = Agent(**kwargs)

    on_ack = None
    if role is Role.NOTIFICATION:
        from .platform import chat as gateway, delivery

        delayed = DelayedTest()
        base = responder or gateway.respond

        async def responder(ctx, sender, text):  # noqa: F811 - test hook, then gateway
            return delayed.handle(sender, text, ctx) or await base(ctx, sender, text)

        @agent.on_interval(period=1.0)
        async def _deliver(ctx: Context):
            await delayed.flush(ctx)
            try:
                await delivery.flush(ctx)
            except Exception:
                ctx.logger.exception("outbox flush failed")

        async def on_ack(ctx, sender, msg):
            delivery.ack(str(msg.acknowledged_msg_id))
    elif role is Role.GEO:
        from .platform import marketplace

        base_geo = responder or public_responder(role)

        async def responder(ctx, sender, text):  # noqa: F811 - handle A2A partner replies first
            if marketplace.is_marketplace_sender(sender):
                marketplace.record_reply(sender, text)
                return None
            return await base_geo(ctx, sender, text)

        @agent.on_interval(period=0.5)
        async def _marketplace_flush(ctx: Context):
            try:
                await marketplace.flush(ctx, mode=mode)
            except Exception:
                ctx.logger.exception("marketplace A2A flush failed")
    else:
        responder = responder or public_responder(role)

    domain = importlib.import_module(f"autoeye.{role.domain}")
    public_protocol = getattr(domain,"public_chat_protocol",None)
    chat = public_protocol(role.value) if public_protocol else build_chat_protocol(role, responder, on_ack)
    agent.include(chat, publish_manifest=(mode == 'mailbox'))
    agent.include(build_internal_protocol(role, on_notice))
    _install_worker(agent, role)
    _install_heartbeat(agent, role, mode)
    domain = importlib.import_module(f"autoeye.{role.domain}")
    install = getattr(domain, "install_agent", None)
    if install:
        install(agent, role)
    return agent


def _install_worker(agent: Agent, role: Role):
    jobs_worker = worker.Worker(role)
    band_task = None

    if role in (Role.PRIVACY, Role.NOTIFICATION) and config.get_bool("AE_BAND_ENABLED"):
        @agent.on_event("startup")
        async def _receive_band(ctx: Context):
            nonlocal band_task
            from .recovery.band_bridge import listen

            async def accept(data, sender_id, message_id):
                return worker.accept_notice(WorkNotice(**data))

            band_task = asyncio.create_task(listen(role.value, accept))

    @agent.on_interval(period=0.5)
    async def _work(ctx: Context):
        try:
            await jobs_worker.tick(ctx)
            await worker.dispatch_tick(role, ctx)
        except Exception:
            ctx.logger.exception("worker tick failed")

    @agent.on_event("shutdown")
    async def _drain(ctx: Context):
        if band_task is not None:
            band_task.cancel()
            await asyncio.gather(band_task, return_exceptions=True)
        await jobs_worker.drain()


# ── run lock and heartbeat ──────────────────────────────────────────────────


def _run_dir() -> Path:
    path = config.root() / "run"
    path.mkdir(parents=True, exist_ok=True)
    return path


def acquire_lock(role: Role):
    """Prevent two local processes with the same live identity."""
    handle = open(_run_dir() / f"{role.value}.lock", "a+")
    try:
        exclusive(handle,blocking=False)
    except BlockingIOError:
        raise SystemExit(f"{role.value} is already running on this host.")
    handle.seek(0)
    handle.write(str(os.getpid()))
    handle.truncate()
    handle.flush()
    return handle


def _install_heartbeat(agent: Agent, role: Role, mode: str):
    beat = _run_dir() / f"{role.value}.json"

    @agent.on_interval(period=15.0)
    async def _heartbeat(ctx: Context):
        try:
            worker.record_heartbeat(role, agent.address, mode)
        except Exception:
            ctx.logger.exception("heartbeat write failed")
        beat.write_text(
            json.dumps(
                {
                    "role": role.value,
                    "address": agent.address,
                    "mode": mode,
                    "pid": os.getpid(),
                    "heartbeat": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
                }
            )
        )


# ── CLI ────────────────────────────────────────────────────────────────────


def parse_roles(value: str) -> list[Role]:
    if value == "all":
        return list(Role)
    try:
        return [Role(r.strip()) for r in value.split(",") if r.strip()]
    except ValueError as err:
        raise SystemExit(f"unknown role: {err}")


def write_missing_seeds(roles: list[Role], env_file: Path = config.ENV_FILE) -> list[Role]:
    existing = env_file.read_text() if env_file.exists() else ""
    created = []
    lines = []
    for role in roles:
        if re.search(rf"^{seed_var(role)}=\S+", existing, re.M) or config.get(seed_var(role)):
            continue
        lines.append(f"{seed_var(role)}={secrets.token_urlsafe(48)}")
        created.append(role)
    if lines:
        with open(env_file, "a") as f:
            if existing and not existing.endswith("\n"):
                f.write("\n")
            f.write("\n".join(lines) + "\n")
        os.chmod(env_file, 0o600)
    return created


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m autoeye.agent")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--role", help="run one role")
    group.add_argument("--seeds", metavar="ROLES", help="create missing seeds, e.g. geo,notification or all")
    group.add_argument("--addresses", action="store_true", help="print addresses for configured seeds")
    args = parser.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")
    config.load_env()

    if args.seeds:
        created = write_missing_seeds(parse_roles(args.seeds))
        print("created seeds for: " + (", ".join(r.value for r in created) or "none (all present)"))
        config.load_env()
        args.addresses = True
    if args.addresses:
        for role in Role:
            seed = config.get(seed_var(role))
            if seed:
                print(f"{role.value:13} {OWNER_BY_ROLE[role]}  port {port_for(role)}  {address_for_seed(seed)}")
        return

    role = parse_roles(args.role)[0]
    lock = acquire_lock(role)  # noqa: F841 - held for process lifetime
    agent = create_agent(role)
    log.info("starting %s at %s (port %s)", role.value, agent.address, port_for(role))
    agent.run()


if __name__ == "__main__":
    sys.exit(main())

from uuid import uuid4

import pytest

from autoeye import agent as factory
from autoeye.contracts import Role, edge_allowed
from uagents_core.contrib.protocols.chat import ChatAcknowledgement, ChatMessage, TextContent


class FakeCtx:
    def __init__(self):
        self.sent = []

        class _L:
            def exception(self, *a, **k): ...
            def warning(self, *a, **k): ...
            def info(self, *a, **k): ...
            def debug(self, *a, **k): ...

        self.logger = _L()

    async def send(self, to, msg):
        self.sent.append((to, msg))


def _chat_handler(proto):
    for digest, model in proto.models.items():
        if model is ChatMessage:
            return proto.signed_message_handlers.get(digest) or proto.unsigned_message_handlers.get(digest)
    raise AssertionError("no ChatMessage handler")


def test_ports_follow_role_order(monkeypatch):
    monkeypatch.delenv("AE_AGENT_PORT_BASE", raising=False)
    assert factory.port_for(Role.GEO) == 8200
    assert factory.port_for(Role.NOTIFICATION) == 8201
    assert factory.port_for(Role.EVIDENCE) == 8207


def test_deduper_bounded():
    d = factory.Deduper(size=2)
    assert d.first("a", "1") and not d.first("a", "1")
    assert d.first("b", "1")  # different sender, same msg id
    d.first("c", "1")
    assert d.first("a", "1")  # evicted


def test_edge_allowlist():
    assert edge_allowed("guard", "notification", "alert.deliver")
    assert not edge_allowed("notification", "guard", "alert.deliver")
    assert not edge_allowed("guard", "notification", "export.build")
    assert not edge_allowed("bogus", "notification", "alert.deliver")


async def test_chat_acks_replies_dedupes_and_ends_session():
    async def responder(ctx, sender, text):
        return factory.Reply(f"echo:{text}")

    proto = factory.build_chat_protocol(Role.GEO, responder)
    handle = _chat_handler(proto)
    ctx = FakeCtx()
    msg = ChatMessage(content=[TextContent(type="text", text="hi")], msg_id=uuid4())
    await handle(ctx, "agent1sender", msg)
    await handle(ctx, "agent1sender", msg)  # duplicate delivery

    acks = [m for _, m in ctx.sent if isinstance(m, ChatAcknowledgement)]
    replies = [m for _, m in ctx.sent if isinstance(m, ChatMessage)]
    assert len(acks) == 2 and all(a.acknowledged_msg_id == msg.msg_id for a in acks)
    assert len(replies) == 1
    reply = replies[0]
    assert reply.msg_id != msg.msg_id
    assert reply.timestamp.tzinfo is not None
    assert reply.content[0].text == "echo:hi"
    assert reply.content[-1].type == "end-session"


async def test_chat_failure_is_generic():
    async def responder(ctx, sender, text):
        raise RuntimeError("secret path /Users/x")

    handle = _chat_handler(factory.build_chat_protocol(Role.GEO, responder))
    ctx = FakeCtx()
    await handle(ctx, "s", ChatMessage(content=[TextContent(type="text", text="x")]))
    reply = [m for _, m in ctx.sent if isinstance(m, ChatMessage)][0]
    assert reply.content[0].text == factory.GENERIC_FAILURE


def test_delayed_test_requires_allowlist(monkeypatch):
    monkeypatch.setenv("AE_ASI_TEST_SENDERS", "agent1allowed")
    d = factory.DelayedTest()
    assert d.handle("agent1other", "delay test 60").text.startswith("Delayed-delivery tests are limited")
    assert not d.pending
    r = d.handle("agent1allowed", "delay test 60 end")
    assert r.end_session and len(d.pending) == 1
    assert d.handle("agent1allowed", "hello") is None


async def test_delayed_test_flushes_when_due(monkeypatch):
    monkeypatch.setenv("AE_ASI_TEST_SENDERS", "agent1allowed")
    d = factory.DelayedTest()
    d.handle("agent1allowed", "delay test 1")
    d.pending = [(0, *p[1:]) for p in d.pending]
    ctx = FakeCtx()
    await d.flush(ctx)
    assert len(ctx.sent) == 1 and ctx.sent[0][0] == "agent1allowed"
    assert not d.pending


def test_write_missing_seeds_is_idempotent(tmp_path, monkeypatch):
    monkeypatch.delenv("AE_SEED_GEO", raising=False)
    monkeypatch.delenv("AE_SEED_NOTIFICATION", raising=False)
    env = tmp_path / ".env.autoeye"
    env.write_text("AE_MODE=replay")
    created = factory.write_missing_seeds([Role.GEO, Role.NOTIFICATION], env)
    assert created == [Role.GEO, Role.NOTIFICATION]
    assert factory.write_missing_seeds([Role.GEO], env) == []
    text = env.read_text()
    assert text.startswith("AE_MODE=replay\n") and text.count("AE_SEED_") == 2
    # Windows exposes DOS attributes here, rather than POSIX permission bits.
    if __import__('os').name != 'nt':
        assert oct(env.stat().st_mode)[-3:] == "600"


def test_address_is_stable_for_seed():
    assert factory.address_for_seed("x" * 40) == factory.address_for_seed("x" * 40)
    assert factory.address_for_seed("x" * 40).startswith("agent1")

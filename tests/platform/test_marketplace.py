"""Tests for the SUBLET community marketplace Fetch.ai A2A integration."""

import asyncio
from types import SimpleNamespace

from autoeye.platform import chat, marketplace


class _FakeCtx:
    def __init__(self, fail: bool = False):
        self.sent = []
        self.fail = fail

    async def send(self, address, message):
        self.sent.append((address, message))
        if self.fail:
            return SimpleNamespace(status="failed", detail="simulated delivery error")
        return SimpleNamespace(status="delivered", detail="")


def test_marketplace_registry_has_three_distinct_builders(signed_in):
    r = signed_in.get("/ae/v1/marketplace/agents")
    assert r.status_code == 200, r.text
    agents = r.json()["agents"]
    assert len(agents) == 3
    assert {a["key"] for a in agents} == {"weather", "transit", "shield"}
    creators = {a["creator"] for a in agents}
    assert len(creators) == 3  # Rule 5 requires >= 2 different builders; we have 3
    assert sum(a["price_credits"] for a in agents) <= 100
    for a in agents:
        assert a["address"].startswith("agent1q")
        assert a["profile_url"].startswith("https://")

    st = signed_in.get("/ae/v1/status")
    assert st.status_code == 200
    assert len(st.json()["marketplace_agents"]) == 3


def test_marketplace_a2a_roundtrip_and_isolation(signed_in, client):
    r = signed_in.post(
        "/ae/v1/marketplace/ask",
        headers={"Idempotency-Key": "mkt-test-1"},
        json={"agent_key": "weather", "context": {"lat": 37.789, "lon": -122.398}, "wait_s": 0},
    )
    assert r.status_code == 200, r.text
    call = r.json()["call"]
    assert call["status"] == "pending"
    assert "37.7890" in call["prompt"]

    ctx = _FakeCtx()
    sent_n = asyncio.run(marketplace.flush(ctx, mode="mailbox"))
    assert sent_n == 1
    assert len(ctx.sent) == 1
    dest, msg = ctx.sent[0]
    assert dest == marketplace.AGENTS["weather"].address
    assert "37.7890" in msg.text()

    mid = signed_in.get(f"/ae/v1/marketplace/calls/{call['id']}")
    assert mid.status_code == 200
    assert mid.json()["call"]["status"] == "sent"

    # Unrelated sender is ignored
    assert marketplace.record_reply("agent1q00000000000000000000000000000000000000000000000000000000", "nope") is None

    # Real marketplace partner reply correlates and completes
    replied = marketplace.record_reply(dest, "KSFO 182356Z 29012KT 10SM FEW015 14/09 — Clear visibility.")
    assert replied is not None
    assert replied["id"] == call["id"]
    assert replied["status"] == "replied"
    assert "KSFO" in replied["reply_text"]

    done = signed_in.get(f"/ae/v1/marketplace/calls/{call['id']}")
    assert done.status_code == 200
    assert done.json()["call"]["status"] == "replied"
    assert "Clear visibility" in done.json()["call"]["reply_text"]


def test_marketplace_local_mode_and_timeout_handling(env):
    c1 = marketplace.enqueue("owner-demo", "transit", context={"lot_name": "Oxford St", "city": "Sydney"})
    ctx = _FakeCtx()
    assert asyncio.run(marketplace.flush(ctx, mode="local")) == 0
    assert marketplace.get_call("owner-demo", c1["id"])["status"] == "failed"

    c2 = marketplace.enqueue("owner-demo", "shield", context={"summary": "Call 415-555-0192"})
    assert asyncio.run(marketplace.flush(ctx, mode="mailbox")) == 1
    assert marketplace.expire_stale(timeout_s=0) == 1
    assert marketplace.get_call("owner-demo", c2["id"])["status"] == "timeout"


def test_marketplace_chat_intents():
    assert chat.classify("What is the weather near parking?") == "weather"
    assert chat.classify("check transit near the lot") == "transit"
    assert chat.classify("redact Call me at 415-555-0192") == "redact"

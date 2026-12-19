import asyncio
import json
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest

from autoeye.parking.agents import create_chat_protocol, make_agent
from uagents import Model
from uagents_core.contrib.protocols.chat import (
    ChatMessage,
    ChatAcknowledgement,
    TextContent,
    EndSessionContent,
)


class Context:
    def __init__(self, failed=False):
        self.sent = []
        self.failed = failed
        self.logger = SimpleNamespace(warning=lambda *a: None)

    async def send(self, recipient, message):
        self.sent.append((recipient, message))
        return SimpleNamespace(status="failed" if self.failed else "delivered")


@pytest.mark.parametrize("role", ["coverage", "camera", "guard"])
def test_sdk_protocol_ack_response_and_restart_deduplication(
    role, tmp_path, monkeypatch
):
    monkeypatch.setenv("AE_ROOT", str(tmp_path))
    protocol = create_chat_protocol(role)
    handler = protocol.signed_message_handlers[Model.build_schema_digest(ChatMessage)]
    request = ChatMessage(
        timestamp=datetime.now(timezone.utc),
        msg_id=uuid4(),
        content=[TextContent(type="text", text="Run your parking sample")],
    )
    ctx = Context()
    asyncio.run(handler(ctx, "test-sender", request))
    assert len(ctx.sent) == 2
    ack, response = [x[1] for x in ctx.sent]
    assert (
        isinstance(ack, ChatAcknowledgement)
        and ack.acknowledged_msg_id == request.msg_id
    )
    assert isinstance(response, ChatMessage) and response.msg_id != request.msg_id
    assert response.timestamp.utcoffset().total_seconds() == 0
    assert isinstance(response.content[-1], EndSessionContent)
    assert json.loads(response.content[0].text)["mode"] == "synthetic_public_sample"
    again = create_chat_protocol(role).signed_message_handlers[
        Model.build_schema_digest(ChatMessage)
    ]
    ctx = Context()
    asyncio.run(again(ctx, "test-sender", request))
    assert len(ctx.sent) == 1 and isinstance(ctx.sent[0][1], ChatAcknowledgement)


def test_transport_failure_is_retryable_and_ack_does_not_reply(tmp_path, monkeypatch):
    monkeypatch.setenv("AE_ROOT", str(tmp_path))
    protocol = create_chat_protocol("camera")
    handler = protocol.signed_message_handlers[Model.build_schema_digest(ChatMessage)]
    request = ChatMessage(
        timestamp=datetime.now(timezone.utc),
        msg_id=uuid4(),
        content=[TextContent(type="text", text="sample")],
    )
    asyncio.run(handler(Context(failed=True), "sender", request))
    ctx = Context()
    asyncio.run(handler(ctx, "sender", request))
    assert len(ctx.sent) == 2
    ctx = Context()
    ack = ChatAcknowledgement(
        timestamp=datetime.now(timezone.utc), acknowledged_msg_id=request.msg_id
    )
    asyncio.run(
        protocol.signed_message_handlers[
            Model.build_schema_digest(ChatAcknowledgement)
        ](ctx, "sender", ack)
    )
    assert ctx.sent == []


def test_three_distinct_stable_sdk_identities(tmp_path, monkeypatch):
    monkeypatch.setenv("AE_ROOT", str(tmp_path))

    async def check():
        addresses = {
            role: make_agent(role, mailbox=False).address
            for role in ("coverage", "camera", "guard")
        }
        assert len(set(addresses.values())) == 3
        assert all(
            make_agent(role, mailbox=False).address == address
            for role, address in addresses.items()
        )

    asyncio.run(check())

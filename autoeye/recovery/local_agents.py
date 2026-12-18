"""Verify Fetch Chat Protocol locally. No registration, network listener or private tools."""

import asyncio
import os
import secrets
from collections import OrderedDict
from pathlib import Path
from uuid import uuid4

from uagents import Agent, Model, Protocol
from uagents.dispatch import dispatcher
from uagents_core.contrib.protocols.chat import (
    ChatAcknowledgement,
    ChatMessage,
    EndSessionContent,
    TextContent,
    chat_protocol_spec,
)

from .samples import EXAMPLES, PORTS, public_demo


def chat_protocol(role):
    protocol = Protocol(spec=chat_protocol_spec)
    seen = OrderedDict()

    @protocol.on_message(ChatMessage)
    async def respond(ctx, sender, msg):
        await ctx.send(sender, ChatAcknowledgement(acknowledged_msg_id=msg.msg_id))
        key = (sender, msg.msg_id)
        if key in seen:
            return
        seen[key] = True
        if len(seen) > 1024:
            seen.popitem(last=False)
        text = " ".join(item.text for item in msg.content if isinstance(item, TextContent))
        reply = await public_demo(role, text)
        await ctx.send(sender, ChatMessage(content=[TextContent(text=reply), EndSessionContent()]))

    @protocol.on_message(ChatAcknowledgement)
    async def acknowledged(ctx, sender, msg):
        pass

    return protocol


def private_seed(role):
    path = Path(os.getenv("AE_ROOT", ".autoeye")) / "recovery-seeds" / role
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    (path.parent / ".gitignore").write_text("*\n")
    try:
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(48))
    except FileExistsError:
        pass
    seed = path.read_text().strip()
    if len(seed) < 32:
        raise ValueError("Missing local agent seed")
    return seed


def local_agent(role):
    agent = Agent(
        name=f"autoeye-{role}",
        seed=private_seed(role),
        port=PORTS[role],
        mailbox=False,
        publish_agent_details=False,
        enable_agent_inspector=False,
        mark_inactive_on_shutdown=False,
        loop=asyncio.get_running_loop(),
    )
    agent.include(chat_protocol(role), publish_manifest=False)
    return agent


class Inbox:
    def __init__(self):
        self.messages = asyncio.Queue()

    async def handle_message(self, sender, schema_digest, message, session):
        await self.messages.put((sender, schema_digest, message, session))

    async def read(self, model, sender, session):
        got, digest, raw, context = await asyncio.wait_for(self.messages.get(), 3)
        assert got == sender and session == context and digest == Model.build_schema_digest(model)
        return model.model_validate_json(raw)


async def verify():
    # Exercise real SDK dispatch without Agent.setup(), whose startup announces status remotely.
    inbox = Inbox()
    sender = Agent(
        name="local-test-client",
        seed=secrets.token_urlsafe(48),
        enable_agent_inspector=False,
        loop=asyncio.get_running_loop(),
    )
    dispatcher.unregister(sender.address, sender)
    dispatcher.register(sender.address, inbox)
    results = {}
    try:
        for role, example in EXAMPLES.items():
            agent = local_agent(role)
            try:
                agent.start_message_receivers()
                session = uuid4()
                question = ChatMessage(content=[TextContent(text=example)])
                for attempt in range(2):
                    await dispatcher.dispatch_msg(
                        sender.address,
                        agent.address,
                        Model.build_schema_digest(question),
                        question.model_dump_json(),
                        session,
                    )
                    ack = await inbox.read(ChatAcknowledgement, agent.address, session)
                    assert ack.acknowledged_msg_id == question.msg_id
                    if attempt == 0:
                        reply = await inbox.read(ChatMessage, agent.address, session)
                        assert (
                            isinstance(reply.content[-1], EndSessionContent)
                            and reply.msg_id != question.msg_id
                        )
                        results[role] = {
                            "address": agent.address,
                            "example": example,
                            "observed_result": reply.text(),
                        }
                assert inbox.messages.empty()
            finally:
                dispatcher.unregister(agent.address, agent)
                receiver = agent._message_queue_task
                receiver.cancel()
                await asyncio.gather(receiver, return_exceptions=True)
    finally:
        dispatcher.unregister(sender.address, inbox)
    return results


if __name__ == "__main__":
    import json

    print(json.dumps(asyncio.run(verify()), indent=2))

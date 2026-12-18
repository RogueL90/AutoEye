"""Send one Chat Protocol message to a locally running role and print the reply.

    python -m autoeye.agent --role notification            # terminal 1 (AE_AGENT_MODE=local)
    python scripts/chat_smoke.py notification "Preview a departure at 2:34 PM in W3."

Uses a throwaway client identity on port 8299. Local mode only; it proves the
handler and protocol, not Agentverse or ASI:One publication.
"""

import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from uagents import Agent, Context, Protocol  # noqa: E402
from uagents_core.contrib.protocols.chat import (  # noqa: E402
    ChatAcknowledgement,
    ChatMessage,
    TextContent,
    chat_protocol_spec,
)

from autoeye import config  # noqa: E402
from autoeye.agent import address_for_seed, seed_var  # noqa: E402
from autoeye.contracts import Role  # noqa: E402


def main():
    role, text = Role(sys.argv[1]), " ".join(sys.argv[2:])
    config.load_env()
    target = address_for_seed(config.get(seed_var(role)))
    client = Agent(
        name="autoeye-smoke-client",
        seed=f"autoeye-smoke-client-{uuid4()}",
        port=8299,
        endpoint=["http://127.0.0.1:8299/submit"],
        publish_agent_details=False,
        enable_agent_inspector=False,
    )
    state = {"acked": False}

    proto = Protocol(spec=chat_protocol_spec)

    @proto.on_message(ChatMessage)
    async def _print(ctx: Context, sender: str, msg: ChatMessage):
        await ctx.send(sender, ChatAcknowledgement(timestamp=datetime.now(timezone.utc), acknowledged_msg_id=msg.msg_id))
        kinds = [c.type for c in msg.content]
        print(f"\n--- reply from {sender[:14]}… content={kinds} acked={state['acked']}\n{msg.text()}\n---", flush=True)
        os._exit(0)

    @proto.on_message(ChatAcknowledgement)
    async def _ack(ctx: Context, sender: str, msg: ChatAcknowledgement):
        state["acked"] = True

    client.include(proto)

    @client.on_event("startup")
    async def _send(ctx: Context):
        await ctx.send(target, ChatMessage(timestamp=datetime.now(timezone.utc), msg_id=uuid4(),
                                           content=[TextContent(type="text", text=text)]))

    client.run()


if __name__ == "__main__":
    main()

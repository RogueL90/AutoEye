import json
from unittest.mock import AsyncMock

import httpx
import pytest

from autoeye.recovery import band_bridge as bridge
from autoeye.recovery.common import uid


async def test_delivery(core, monkeypatch):
    src, dst, room = uid(), uid(), uid()
    monkeypatch.setenv("BAND_EVIDENCE_ID", src)
    monkeypatch.setenv("BAND_PRIVACY_ID", dst)
    monkeypatch.setenv("AE_BAND_ENABLED", "false")
    trace = uid()
    with core.tx() as tx:
        job = core.enqueue(
            tx,
            owner_id="me",
            role="privacy",
            kind="privacy.redact",
            payload={},
            dedupe="one",
            trace_id=trace,
        )
    env = {
        "v": 1,
        "job_id": job["id"],
        "trace_id": trace,
        "from_role": "evidence",
        "to_role": "privacy",
        "kind": "privacy.redact",
    }
    with pytest.raises(bridge.Unavailable):
        await bridge.send(env)
    with pytest.raises(ValueError):
        bridge.validate({**env, "media_id": "forbidden"})
    msg = {
        "id": uid(),
        "content": "review AE1 " + json.dumps(env),
        "message_type": "text",
        "sender_id": src,
        "sender_type": "Agent",
        "metadata": {"mentions": [{"id": dst, "kind": "mention"}]},
    }
    callback = AsyncMock(return_value=True)
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200)), base_url=bridge.BASE
    ) as client:
        assert not await bridge.receive(client, room, "privacy", {**msg, "sender_id": uid()}, callback)
        assert await bridge.receive(client, room, "privacy", msg, callback)
        assert await bridge.receive(client, room, "privacy", msg, callback)
    callback.assert_awaited_once()

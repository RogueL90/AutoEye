import json

import httpx
import pytest
from PIL import Image

from autoeye.recovery.providers import (
    StagedComparisons,
    classify_activity,
    cutout_request,
    parse_attributes,
)


async def test_staged_comparison(monkeypatch):
    hits = []

    def send(req):
        hits.append(req)
        if len(hits) == 1:
            return httpx.Response(429)
        if len(hits) == 2:
            return httpx.Response(200, json={})
        assert "responseMimeType" not in json.loads(req.content)["generationConfig"]
        text = json.dumps(
            {"attributes": [{"name": "rack", "status": "match", "reason": "Both visible"}]}
        )
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})

    monkeypatch.setenv("AE_ALLOW_REMOTE_MEDIA", "false")
    monkeypatch.setenv("AISA_API_KEY", "test")
    monkeypatch.setenv("AE_AISA_MODEL", "test-model")
    provider = StagedComparisons(transport=httpx.MockTransport(send))
    with (
        Image.open("fixtures/recovery/rear.jpg") as ref,
        Image.open("fixtures/recovery/exit-02.jpg") as other,
    ):
        args = (ref, other, ["rack"])
        assert await provider.compare(*args, approved=True) is None
        monkeypatch.setenv("AE_ALLOW_REMOTE_MEDIA", "true")
        assert await provider.compare(*args) is None and not hits
        result = await provider.compare(*args, approved=True)
        assert result["rack"] == "match" and result["plate"] == "unknown"
        assert await provider.compare(*args, approved=True) == result and len(hits) == 3
        assert cutout_request(ref)[0]["taskUUID"] != cutout_request(ref)[0]["taskUUID"]
        assert (await classify_activity([ref, other], [0, 0, 1, 1]))["kind"] == "movement"
        assert (await classify_activity([ref, ref], [0, 0, 1, 1]))["kind"] == "uncertain"
    with pytest.raises(ValueError):
        parse_attributes("invalid JSON", ["plate"])
    with pytest.raises(ValueError):
        parse_attributes('{"attributes":[{"name":"intent","status":"match","reason":"x"}]}', ["plate"])

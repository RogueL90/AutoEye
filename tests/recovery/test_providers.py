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
        assert req.url.host == "api.openai.com" and req.headers["authorization"] == "Bearer test"
        body = json.loads(req.content)
        assert body["response_format"] == {"type": "json_object"}
        assert sum(part["type"] == "image_url" for part in body["messages"][0]["content"]) == 2
        if len(hits) == 1:
            return httpx.Response(429)
        text = json.dumps({"attributes": [{"name": "rack", "status": "match", "reason": "Both visible"}]})
        return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})

    monkeypatch.setenv("AE_ALLOW_REMOTE_MEDIA", "false")
    monkeypatch.setenv("OPENAI_KEY", "test")
    provider = StagedComparisons(transport=httpx.MockTransport(send))
    with (
        Image.open("fixtures/recovery/rear.jpg") as ref,
        Image.open("fixtures/recovery/exit-02.jpg") as other,
    ):
        ref.thumbnail((640, 640))
        other.thumbnail((640, 640))
        args = (ref, other, ["rack"])
        assert await provider.compare(*args, approved=True) is None  # remote media not allowed
        assert hits == []
        monkeypatch.setenv("AE_ALLOW_REMOTE_MEDIA", "true")
        assert await provider.compare(*args, approved=False) is None  # owner did not approve
        result = await provider.compare(*args, approved=True)
        assert result["rack"] == "match" and set(result) >= {"rack"}
        assert len(hits) == 2  # one 429 retry
        assert await provider.compare(*args, approved=True) == result and len(hits) == 2  # cached


async def test_review_activity_and_cutout(monkeypatch):
    from autoeye.recovery import providers

    def send(req):
        if req.url.host == "api.openai.com":
            answer = {"kind": "glass_change", "confidence": 0.9, "cue_visible": True, "corroborating_frames": [1, 2, 7]}
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(answer)}}]})
        assert req.url.host == "api.runware.ai"
        task = json.loads(req.content)[0]
        assert task["taskType"] == "removeBackground" and task["outputType"] == "base64Data"
        return httpx.Response(200, json={"data": [{"imageBase64Data": "iVBORw0KGgo="}]})

    transport = httpx.MockTransport(send)
    real = httpx.AsyncClient
    monkeypatch.setattr(providers.httpx, "AsyncClient", lambda **kw: real(**{**kw, "transport": transport}))
    monkeypatch.setenv("OPENAI_KEY", "test")
    monkeypatch.setenv("AE_ALLOW_REMOTE_MEDIA", "false")
    off = await providers.classify_activity([b"a", b"b", b"c"], {"roi": [0, 0, 1, 1]})
    assert off["kind"] == "unknown" and off["cue_visible"] is False  # private media stays local
    monkeypatch.setenv("AE_ALLOW_REMOTE_MEDIA", "true")
    on = await providers.classify_activity([b"a", b"b", b"c"], {"roi": [0, 0, 1, 1]})
    assert on == {"kind": "glass_change", "confidence": 0.9, "cue_visible": True, "corroborating_frames": [1, 2]}
    monkeypatch.setenv("RUNWARE_API_KEY", "rw-test")
    with Image.open("fixtures/recovery/rear.jpg") as ref:
        ref.thumbnail((320, 320))
        assert (await providers.cutout(ref)).startswith(b"\x89PNG")


    with pytest.raises(ValueError):
        parse_attributes("invalid JSON", ["plate"])
    with pytest.raises(ValueError):
        parse_attributes('{"attributes":[{"name":"intent","status":"match","reason":"x"}]}', ["plate"])

"""media.generator against a fake HTTP server. Nothing reaches Google -- and nothing here
proves the real API accepts this request shape beyond what was verified live (see the
module's own docstring), only that this code handles whatever comes back correctly."""

from __future__ import annotations

import base64
import io
import json

import httpx
import pytest
from PIL import Image

import config
from media import generator


def _valid_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (10, 10), (1, 2, 3)).save(buf, "PNG")
    return buf.getvalue()


class FakeGemini:
    """Scripted Gemini generateContent endpoint. `reply` controls what it returns."""

    def __init__(self, reply=None):
        self.reply = reply if reply is not None else (200, {"candidates": [{"content": {"parts": [
            {"inlineData": {"mimeType": "image/png",
                            "data": base64.b64encode(_valid_png_bytes()).decode()}}]}}]})
        self.calls: list[tuple[str, dict]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        parsed = json.loads(request.content) if request.content else None
        self.calls.append((str(request.url), parsed))
        code, payload = self.reply
        if isinstance(payload, (dict, list)):
            return httpx.Response(code, json=payload)
        return httpx.Response(code, text=str(payload))


def client_for(fake: FakeGemini) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(fake.handler))


@pytest.fixture(autouse=True)
def _with_key(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(config, "GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image")


def test_without_a_key_it_returns_none_and_makes_no_call(monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    calls = []
    fake = FakeGemini()
    fake.handler = lambda r: (calls.append(1), httpx.Response(500))[1]
    assert generator.generate_background("a bright kitchen", http=client_for(fake)) is None
    assert calls == []


def test_a_successful_call_returns_a_real_image():
    fake = FakeGemini()
    img = generator.generate_background("a bright modern kitchen", http=client_for(fake))
    assert img is not None
    assert img.size == (10, 10)


def test_the_request_carries_the_prompt_the_configured_model_and_the_key():
    fake = FakeGemini()
    generator.generate_background("a coffee cup on a wooden table", http=client_for(fake))
    url, body = fake.calls[0]
    assert "gemini-3.1-flash-image:generateContent" in url
    assert "key=test-key" in url
    assert "a coffee cup on a wooden table" in body["contents"][0]["parts"][0]["text"]


def test_an_http_error_status_raises_generation_error():
    fake = FakeGemini(reply=(500, {"error": {"message": "internal"}}))
    with pytest.raises(generator.GenerationError, match="HTTP 500"):
        generator.generate_background("anything", http=client_for(fake))


def test_a_response_with_no_image_part_raises_generation_error():
    fake = FakeGemini(reply=(200, {"candidates": [{"content": {"parts": [{"text": "sorry, no image"}]}}]}))
    with pytest.raises(generator.GenerationError, match="no image"):
        generator.generate_background("anything", http=client_for(fake))


def test_a_response_with_no_candidates_at_all_raises_generation_error():
    fake = FakeGemini(reply=(200, {"candidates": []}))
    with pytest.raises(generator.GenerationError, match="no image"):
        generator.generate_background("anything", http=client_for(fake))


def test_undecodable_image_bytes_raise_generation_error():
    fake = FakeGemini(reply=(200, {"candidates": [{"content": {"parts": [
        {"inlineData": {"mimeType": "image/png", "data": base64.b64encode(b"not an image").decode()}}]}}]}))
    with pytest.raises(generator.GenerationError, match="decodable image"):
        generator.generate_background("anything", http=client_for(fake))


def test_a_non_json_response_raises_generation_error():
    fake = FakeGemini(reply=(200, "not json at all"))
    with pytest.raises(generator.GenerationError):
        generator.generate_background("anything", http=client_for(fake))

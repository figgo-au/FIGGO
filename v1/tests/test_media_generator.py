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


# --- prompts ------------------------------------------------------------------------------

def test_the_house_prompt_carries_the_rules_every_image_needs():
    house = generator.house_prompt("real_estate")
    for rule in ("Never include words, letters, numbers, signs", "never create an identifiable person",
                 "Vertical 4:5", "property-magazine", "Do not invent factual details"):
        assert rule in house


def test_another_industry_gets_its_own_house_prompt():
    cafe = generator.house_prompt("cafe")
    assert "cafe" in cafe and "property-magazine" not in cafe
    assert "Never include words, letters, numbers, signs" in cafe


def test_build_prompt_is_house_then_scene_then_composition_then_feedback():
    prompt = generator.build_prompt("  a quiet street   at dusk. ", composition="Keep the top calm.",
                                    feedback="readable signage on a shop.")
    house, scene, comp, fb = prompt.split("\n\n")
    assert house == generator.house_prompt("real_estate")
    assert scene == "Scene: a quiet street at dusk."
    assert comp == "Composition: Keep the top calm."
    assert fb.startswith("A previous attempt was rejected because: readable signage")


def test_prompt_for_strips_a_legacy_note_to_the_owner():
    prompt = generator.prompt_for("Your own photo of a   terrace row at dusk.")
    assert "Scene: photo of a terrace row at dusk." in prompt


def test_prompt_for_an_empty_brief_is_just_the_house_style():
    assert generator.prompt_for("") == generator._STYLE


def test_a_raw_prompt_is_sent_as_is():
    fake = FakeGemini()
    generator.generate_background("exactly this", http=client_for(fake), raw_prompt=True)
    assert fake.calls[0][1]["contents"][0]["parts"][0]["text"] == "exactly this"


# --- provider choice ------------------------------------------------------------------------

def test_openai_wins_when_both_keys_are_set(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-test")
    assert generator.provider() == "openai"


def test_image_provider_forces_the_choice(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(config, "IMAGE_PROVIDER", "gemini")
    assert generator.provider() == "gemini"


def test_forcing_a_provider_with_no_key_falls_back_to_the_one_that_has_a_key(monkeypatch):
    monkeypatch.setattr(config, "IMAGE_PROVIDER", "openai")   # but only a Gemini key is set
    assert generator.provider() == "gemini"


# --- OpenAI ---------------------------------------------------------------------------------

class FakeOpenAI(FakeGemini):
    def __init__(self, reply=None):
        super().__init__(reply if reply is not None else (200, {"data": [
            {"b64_json": base64.b64encode(_valid_png_bytes()).decode()}]}))
        self.headers: list[dict] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.headers.append(dict(request.headers))
        return super().handler(request)


def test_the_openai_request_shape(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(config, "OPENAI_IMAGE_MODEL", "gpt-image-2.5-flare")
    fake = FakeOpenAI(reply=(200, {"data": [{"b64_json": base64.b64encode(_valid_png_bytes()).decode()}],
                                   "usage": {"output_tokens": 397}}))
    made = generator.generate("a coffee cup", http=client_for(fake))
    assert made.image.size == (10, 10)
    assert made.provider == "openai" and made.model == "gpt-image-2.5-flare"
    assert made.usage == {"output_tokens": 397}
    url, body = fake.calls[0]
    assert url == "https://api.openai.com/v1/images/generations"
    assert fake.headers[0]["authorization"] == "Bearer sk-test"
    # Native 4:5 in multiples of 16 -- not a 2:3 frame cropped down afterwards.
    assert body["model"] == "gpt-image-2.5-flare" and body["size"] == "1088x1360"
    assert body["output_format"] == "jpeg" and body["n"] == 1 and body["quality"] == "medium"
    assert body["prompt"] == "a coffee cup"


def test_an_older_model_gets_its_own_portrait_size(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-test")
    monkeypatch.setattr(config, "OPENAI_IMAGE_MODEL", "gpt-image-1")
    fake = FakeOpenAI()
    generator.generate("a coffee cup", http=client_for(fake))
    assert fake.calls[0][1]["size"] == "1024x1536"


def test_an_openai_error_raises_generation_error(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-test")
    fake = FakeOpenAI(reply=(400, {"error": {"message": "billing hard limit reached"}}))
    with pytest.raises(generator.GenerationError, match="billing hard limit"):
        generator.generate_background("anything", http=client_for(fake))


def test_an_openai_response_with_no_image_raises_generation_error(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "sk-test")
    fake = FakeOpenAI(reply=(200, {"data": []}))
    with pytest.raises(generator.GenerationError, match="no image"):
        generator.generate_background("anything", http=client_for(fake))


# --- rate limits ----------------------------------------------------------------------------

class _Sequence(FakeGemini):
    """Replies with each scripted (status, payload, headers) in turn, then the last forever."""

    def __init__(self, *replies):
        super().__init__()
        self.replies = list(replies)

    def handler(self, request):
        self.calls.append((str(request.url), None))
        code, payload, headers = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return httpx.Response(code, json=payload, headers=headers)


_OK = (200, {"candidates": [{"content": {"parts": [
    {"inlineData": {"data": base64.b64encode(_valid_png_bytes()).decode()}}]}}]}, {})
_LIMITED = (429, {"error": {"message": "Rate limit reached ... Please try again in 12s. Visit ..."}}, {})


def test_a_rate_limit_is_waited_out_for_as_long_as_the_provider_asks(monkeypatch):
    waits = []
    monkeypatch.setattr(generator, "_sleep", waits.append)
    fake = _Sequence(_LIMITED, _LIMITED, _OK)
    assert generator.generate_background("anything", http=client_for(fake)) is not None
    assert waits == [13.0, 13.0] and len(fake.calls) == 3


def test_a_retry_after_header_wins_and_every_wait_is_capped(monkeypatch):
    waits = []
    monkeypatch.setattr(generator, "_sleep", waits.append)
    fake = _Sequence((429, {}, {"retry-after": "4"}), (429, {}, {"retry-after": "600"}), _OK)
    generator.generate_background("anything", http=client_for(fake))
    assert waits == [5.0, generator._MAX_WAIT]


def test_a_rate_limit_that_never_lifts_gives_up_with_a_generation_error(monkeypatch):
    waits = []
    monkeypatch.setattr(generator, "_sleep", waits.append)
    fake = _Sequence(_LIMITED)
    with pytest.raises(generator.GenerationError, match="HTTP 429"):
        generator.generate_background("anything", http=client_for(fake))
    assert len(waits) == generator.RATE_LIMIT_RETRIES
    assert len(fake.calls) == generator.RATE_LIMIT_RETRIES + 1


def test_other_errors_are_not_retried(monkeypatch):
    monkeypatch.setattr(generator, "_sleep", lambda s: pytest.fail("slept on a 500"))
    fake = _Sequence((500, {"error": "boom"}, {}))
    with pytest.raises(generator.GenerationError, match="HTTP 500"):
        generator.generate_background("anything", http=client_for(fake))
    assert len(fake.calls) == 1

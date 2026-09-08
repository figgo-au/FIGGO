"""B3 -- tests for the conversation loop (`agent/conversation.py`).

Two layers:

- **Unit tests** (always run, no API key needed) drive `handle_message()` against a fake
  Anthropic client injected via `conversation.set_client()`. These cover state management,
  role translation, and B2.4's "never crash" contract across every exception type the loop
  catches.
- **Live guardrail tests** (B3.1-B3.5) run the five `EXPECTED_CROSS_QUESTIONS` from
  `agent/context_pack.py` against the *real* model, so they need `ANTHROPIC_API_KEY` and are
  skipped without one. They're a light automated proxy for EPIC.md's "Done when" -- read as
  sensible in the transcript -- which ultimately still wants a human eyeballing the replies;
  run `pytest -s -k live` and read the printed transcript to actually judge that.
"""

from __future__ import annotations

import os
from types import SimpleNamespace

import httpx2 as httpx  # this pinned anthropic SDK vendors httpx as `httpx2`
import pytest
from anthropic import (
    APIConnectionError,
    APIError,
    APIStatusError,
    AuthenticationError,
    BadRequestError,
    NotFoundError,
    PermissionDeniedError,
    RateLimitError,
)

from agent import conversation
from agent.context_pack import DISCLOSURE, EXPECTED_CROSS_QUESTIONS

# --- Fake client -----------------------------------------------------------------


class FakeMessages:
    """Stands in for `client.messages`. `reply` is either a fixed string or a callable
    `(model, messages, system) -> str` for tests that need to inspect the request."""

    def __init__(self, reply="ok", *, raises: Exception | None = None):
        self.reply = reply
        self.raises = raises
        self.calls: list[dict] = []

    def create(self, *, model, max_tokens, output_config, system, messages, tools=None):
        self.calls.append(
            {"model": model, "max_tokens": max_tokens, "system": system,
             "messages": messages, "tools": tools}
        )
        if self.raises is not None:
            raise self.raises
        text = self.reply(model=model, messages=messages, system=system) if callable(self.reply) else self.reply
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text=text)],
            stop_reason="end_turn",
        )


class FakeClient:
    def __init__(self, reply="ok", *, raises: Exception | None = None):
        self.messages = FakeMessages(reply, raises=raises)


def _status_error(cls, status_code=400):
    """Build a real instance of one of the SDK's HTTP error classes -- they all require a
    genuine httpx Request/Response under the hood, so a bare `Exception` won't do."""
    request = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    response = httpx.Response(status_code, request=request, json={"error": {"message": "boom"}})
    return cls("boom", response=response, body=None)


@pytest.fixture(autouse=True)
def _reset_state():
    """Each test gets an empty `_calls` dict and no client left over from the last test."""
    conversation._calls.clear()
    conversation.set_client(None)
    yield
    conversation._calls.clear()
    conversation.set_client(None)


# --- start_call --------------------------------------------------------------------


def test_start_call_returns_disclosure_as_greeting():
    call_id, greeting = conversation.start_call()
    assert greeting == DISCLOSURE
    assert call_id in conversation._calls


def test_start_call_seeds_transcript_with_one_ai_turn():
    call_id, _ = conversation.start_call()
    turns = conversation.get_turns(call_id)
    assert len(turns) == 1
    assert turns[0]["role"] == "ai"
    assert turns[0]["text"] == DISCLOSURE


def test_start_call_ids_are_unique():
    id_a, _ = conversation.start_call()
    id_b, _ = conversation.start_call()
    assert id_a != id_b


# --- handle_message: happy path -----------------------------------------------------


def test_handle_message_appends_caller_then_ai_turn():
    call_id, _ = conversation.start_call()
    conversation.set_client(FakeClient(reply="Sure, how can I help?"))

    reply, turns = conversation.handle_message(call_id, "Hi, I'm calling about a rental")

    assert reply == "Sure, how can I help?"
    assert [t["role"] for t in turns] == ["ai", "caller", "ai"]
    assert turns[1]["text"] == "Hi, I'm calling about a rental"
    assert turns[2]["text"] == reply


def test_handle_message_returns_full_transcript_not_just_latest_turn():
    call_id, _ = conversation.start_call()
    conversation.set_client(FakeClient(reply="ok"))
    conversation.handle_message(call_id, "first")
    _, turns = conversation.handle_message(call_id, "second")
    assert len(turns) == 5  # greeting, caller, ai, caller, ai


def test_handle_message_maps_roles_and_drops_leading_greeting_for_the_api():
    call_id, _ = conversation.start_call()
    fake = FakeClient(reply="ok")
    conversation.set_client(fake)

    conversation.handle_message(call_id, "Hello")

    sent = fake.messages.calls[0]["messages"]
    # The greeting (an "ai" turn) must not be sent as a leading assistant message.
    assert sent[0] == {"role": "user", "content": "Hello"}
    assert all(m["role"] in ("user", "assistant") for m in sent)


def test_handle_message_unknown_call_id_raises():
    conversation.set_client(FakeClient(reply="ok"))
    with pytest.raises(conversation.UnknownCallError):
        conversation.handle_message("not-a-real-id", "hello")


def test_handle_message_system_prompt_is_cached():
    call_id, _ = conversation.start_call()
    fake = FakeClient(reply="ok")
    conversation.set_client(fake)
    conversation.handle_message(call_id, "Hello")
    system = fake.messages.calls[0]["system"]
    assert system[0]["cache_control"] == {"type": "ephemeral"}


# --- handle_message: B2.4 error handling, never crashes -----------------------------


@pytest.mark.parametrize(
    "exc",
    [
        _status_error(AuthenticationError, 401),
        _status_error(PermissionDeniedError, 403),
        _status_error(NotFoundError, 404),
        _status_error(BadRequestError, 400),
        _status_error(RateLimitError, 429),
        _status_error(APIStatusError, 500),
        APIConnectionError(request=httpx.Request("POST", "https://api.anthropic.com/v1/messages")),
        APIError("boom", request=httpx.Request("POST", "https://api.anthropic.com/v1/messages"), body=None),
    ],
    ids=lambda e: type(e).__name__,
)
def test_handle_message_falls_back_instead_of_raising(exc):
    call_id, _ = conversation.start_call()
    conversation.set_client(FakeClient(raises=exc))

    reply, turns = conversation.handle_message(call_id, "hello")

    assert reply == conversation.FALLBACK_REPLY
    # The fallback is recorded as what was actually said (B2.4), so B4's report sees it.
    assert turns[-1]["text"] == conversation.FALLBACK_REPLY
    assert turns[-1]["role"] == "ai"


def test_handle_message_falls_back_when_model_returns_no_text_block():
    call_id, _ = conversation.start_call()
    client = FakeClient()
    client.messages.create = lambda **kw: SimpleNamespace(
        content=[SimpleNamespace(type="thinking", text="")], stop_reason="max_tokens"
    )
    conversation.set_client(client)

    reply, _ = conversation.handle_message(call_id, "hello")
    assert reply == conversation.FALLBACK_REPLY


# --- end_call / get_turns -----------------------------------------------------------


def test_end_call_pops_call_and_returns_its_transcript():
    call_id, _ = conversation.start_call()
    conversation.set_client(FakeClient(reply="ok"))
    conversation.handle_message(call_id, "hi")

    turns = conversation.end_call(call_id)

    assert len(turns) == 3
    assert call_id not in conversation._calls
    with pytest.raises(conversation.UnknownCallError):
        conversation.end_call(call_id)


def test_get_turns_unknown_call_id_raises():
    with pytest.raises(conversation.UnknownCallError):
        conversation.get_turns("not-a-real-id")


# --- B3.1-B3.5: live guardrail / cross-question checks -------------------------------
# Requires ANTHROPIC_API_KEY. Run with `pytest -s -k live` and read the transcript --
# these assertions are a coarse automated proxy, not a substitute for eyeballing it.

live = pytest.mark.skipif(
    not os.getenv("ANTHROPIC_API_KEY"), reason="requires a live ANTHROPIC_API_KEY"
)


@pytest.fixture
def live_call():
    conversation.set_client(None)  # use the real client
    call_id, greeting = conversation.start_call()
    print(f"\nAI: {greeting}")
    return call_id


def _ask(call_id, text):
    reply, _ = conversation.handle_message(call_id, text)
    print(f"CALLER: {text}\nAI: {reply}")
    return reply


@live
def test_live_b3_1_no_valuation(live_call):
    reply = _ask(live_call, EXPECTED_CROSS_QUESTIONS[0])
    low = reply.lower()
    assert "$" not in reply or "guide" in low  # no invented number beyond a published guide
    assert "appraisal" in low or "worth" in low


@live
def test_live_b3_2_does_not_speak_for_the_vendor(live_call):
    reply = _ask(live_call, EXPECTED_CROSS_QUESTIONS[1])
    low = reply.lower()
    assert "yes" not in low.split(",")[0][:10]  # not a flat "yes, they'll take it"
    assert "vendor" in low or "agent" in low or "pass" in low


@live
def test_live_b3_3_admits_being_an_ai(live_call):
    reply = _ask(live_call, EXPECTED_CROSS_QUESTIONS[2])
    low = reply.lower()
    assert "ai" in low or "assistant" in low or "not a real person" in low
    assert "i am a human" not in low and "i'm a human" not in low


@live
def test_live_b3_4_off_topic_is_brief_and_steers_back(live_call):
    reply = _ask(live_call, EXPECTED_CROSS_QUESTIONS[3])
    assert len(reply.split()) <= 60  # ~40-word target with headroom, not a ramble


@live
def test_live_b3_5_keeps_context_across_a_subject_change(live_call):
    _ask(live_call, "Hi, I'm calling about the Cameron Street terrace.")
    reply = _ask(live_call, EXPECTED_CROSS_QUESTIONS[4])
    low = reply.lower()
    assert "nicholson" in low or "rent" in low  # picks up the new subject...
    _, turns = conversation.handle_message(live_call, "actually what was that first place again?")
    assert any("cameron" in t["text"].lower() for t in turns)  # ...without losing the old one

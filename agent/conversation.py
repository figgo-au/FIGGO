"""B2 -- the conversation loop: history in, reply out.

The whole "brain" for this build is a system prompt (from `agent.context_pack`) plus the
full conversation history, replayed to the model on every turn. There is no tool-calling
and no database: state is an in-memory `call_id -> list[Turn]` dict, single process, as
agreed in EPIC.md §4.4. Restarting the server drops every call in flight -- that is the
intended scope, not an oversight.

The model call lives behind `handle_message()`, so `demo.py` stays a thin wiring layer and
`tests/test_agent.py` can drive the loop with a fake client and no API key.
"""

from __future__ import annotations

import logging
import os
import uuid
from datetime import datetime, timezone

import anthropic

from contracts import Turn

from .context_pack import DISCLOSURE, SYSTEM_PROMPT

log = logging.getLogger(__name__)

# --- Config ------------------------------------------------------------------
# EPIC.md §3.4: "Model choice is a config field, not an architecture decision."
# Effort is the latency dial for a phone call -- low effort keeps thinking on (which the
# model needs to hold the guardrails under pressure) while keeping replies quick.

MODEL = os.getenv("CARETIDE_MODEL", "claude-opus-5")
EFFORT = os.getenv("CARETIDE_EFFORT", "low")

# Replies are capped at ~40 words by the system prompt; the headroom here is for thinking.
MAX_TOKENS = 2048

# What the caller hears when the model is unreachable. A receptionist who apologises and
# offers the real phone number is a far better failure than a 500 (B2.4).
FALLBACK_REPLY = (
    "Sorry, I'm having a bit of trouble on my end. Could you say that again? "
    "If it drops out, our office number is (02) 9555 8100."
)

# --- State -------------------------------------------------------------------

_calls: dict[str, list[Turn]] = {}

_client: anthropic.Anthropic | None = None


class UnknownCallError(KeyError):
    """Raised when a call_id isn't in memory -- bad id, or the server restarted."""


def set_client(client) -> None:
    """Inject the Anthropic client (or a fake, in tests). Mainly a test seam."""
    global _client
    _client = client


def _get_client() -> anthropic.Anthropic:
    """Lazily build the client so importing this module never needs an API key."""
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def _now() -> str:
    """UTC ISO-8601, per EPIC.md §4.4."""
    return datetime.now(timezone.utc).isoformat()


def _turn(role: str, text: str) -> Turn:
    return {"role": role, "text": text, "at": _now()}


# --- The loop ----------------------------------------------------------------


def start_call() -> tuple[str, str]:
    """Open a call. Returns `(call_id, greeting)`.

    The greeting is the fixed `DISCLOSURE` line rather than a generated one: the AI
    disclosure and the recording notice are compliance text, so they must be identical on
    every single call and can't be left to the model to phrase.
    """
    call_id = uuid.uuid4().hex
    _calls[call_id] = [_turn("ai", DISCLOSURE)]
    return call_id, DISCLOSURE


def _to_api_messages(turns: list[Turn]) -> list[dict[str, str]]:
    """Map our `Turn` list onto the Messages API shape.

    Two translations happen here: our roles ("caller"/"ai") become the API's
    ("user"/"assistant"), and any leading AI turn is dropped -- the API requires the first
    message to be a user turn, and our first turn is always the greeting. The model still
    knows it has disclosed being an AI, because HARD RULE 4 in the system prompt says so.
    """
    messages = [
        {
            "role": "user" if turn["role"] == "caller" else "assistant",
            "content": turn["text"],
        }
        for turn in turns
    ]
    first_caller = next(
        (i for i, m in enumerate(messages) if m["role"] == "user"), len(messages)
    )
    return messages[first_caller:]


def _reply_text(response) -> str:
    """Pull the reply out of a response, skipping thinking blocks."""
    for block in response.content:
        if block.type == "text" and block.text.strip():
            return block.text.strip()
    log.warning("model returned no text block (stop_reason=%s)", response.stop_reason)
    return FALLBACK_REPLY


def handle_message(call_id: str, text: str) -> tuple[str, list[Turn]]:
    """Append the caller's turn, get the AI's reply, append it, return both.

    Returns `(reply, turns)` -- the full transcript goes back so Nikhil's UI can re-render
    from one source of truth instead of stitching turns together client-side.

    B2.4: no model failure escapes this function. The caller's turn stays in the
    transcript and the fallback is recorded as what was actually said, so the end-of-call
    report (B4) sees the real conversation rather than a silent gap.
    """
    if call_id not in _calls:
        raise UnknownCallError(call_id)

    turns = _calls[call_id]
    turns.append(_turn("caller", text))

    try:
        response = _get_client().messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            output_config={"effort": EFFORT},
            # The system prompt is the one big stable prefix in the request, so it's the
            # only thing worth caching -- history after it changes every turn.
            system=[
                {
                    "type": "text",
                    "text": SYSTEM_PROMPT,
                    "cache_control": {"type": "ephemeral"},
                }
            ],
            messages=_to_api_messages(turns),
        )
        reply = _reply_text(response)
    except (
        anthropic.AuthenticationError,
        anthropic.PermissionDeniedError,
        anthropic.NotFoundError,
        anthropic.BadRequestError,
    ) as exc:
        # Ours to fix, not the network's: a bad key, a wrong model id, a malformed
        # request. Loud in the log, apologetic on the call.
        log.error("agent misconfigured (%s): %s", type(exc).__name__, exc)
        reply = FALLBACK_REPLY
    except anthropic.RateLimitError as exc:
        log.warning("rate limited: %s", exc)
        reply = FALLBACK_REPLY
    except anthropic.APIStatusError as exc:
        log.warning("api error %s: %s", exc.status_code, exc)
        reply = FALLBACK_REPLY
    except anthropic.APIConnectionError as exc:
        log.warning("could not reach the api: %s", exc)
        reply = FALLBACK_REPLY
    except (anthropic.APIError, TypeError, ValueError) as exc:
        # Last resort. Dropping a live call is never the better option.
        # TypeError/ValueError are the SDK's pre-flight failures, which never become an
        # APIError: most importantly a missing ANTHROPIC_API_KEY, which raises TypeError
        # while building request headers. Without these, a fresh clone with no .env
        # returns a raw 500 on the first caller turn instead of this apology.
        log.exception("unexpected api failure: %s", exc)
        reply = FALLBACK_REPLY

    turns.append(_turn("ai", reply))
    return reply, list(turns)


def get_turns(call_id: str) -> list[Turn]:
    """The transcript so far."""
    if call_id not in _calls:
        raise UnknownCallError(call_id)
    return list(_calls[call_id])


def end_call(call_id: str) -> list[Turn]:
    """Close the call and hand back its transcript. B4 turns this into a `CallReport`."""
    if call_id not in _calls:
        raise UnknownCallError(call_id)
    return _calls.pop(call_id)

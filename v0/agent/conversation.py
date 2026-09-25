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

from contracts import Turn

from . import llm, shortlist, tools

from .context_pack import DISCLOSURE, SYSTEM_PROMPT

log = logging.getLogger(__name__)

# --- Config ------------------------------------------------------------------
# EPIC.md 3.4: "Model choice is a config field, not an architecture decision."
# Provider and model are resolved in `agent/llm.py` from the environment
# (CARETIDE_PROVIDER plus that provider's key/model vars), so this module never imports
# a vendor SDK and doesn't change when we switch providers.

# What the caller hears when the model is unreachable. A receptionist who apologises and
# offers the real phone number is a far better failure than a 500 (B2.4).
FALLBACK_REPLY = (
    "Sorry, I'm having a bit of trouble on my end. Could you say that again? "
    "If it drops out, our office number is (02) 9555 8100."
)

# Ceiling on tool calls per caller turn. A search, then a follow-up search after the
# caller's criteria are relaxed, is normal; more than a handful means the model is looping,
# and a caller is sitting in silence while it does.
MAX_TOOL_ROUNDS = 4

# --- State -------------------------------------------------------------------

_calls: dict[str, list[Turn]] = {}



class UnknownCallError(KeyError):
    """Raised when a call_id isn't in memory -- bad id, or the server restarted."""


def set_client(client) -> None:
    """Inject a fake LLM client in tests. Delegates to the provider shim."""
    llm.set_client(client)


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


def _to_api_messages(turns: list[Turn], call_id: str | None = None) -> list[dict[str, str]]:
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
    messages = messages[first_caller:]

    # Put the call's shortlist in front of the newest caller turn. It goes in the message
    # list rather than the system prompt on purpose: the system prompt is cached, and
    # appending something that changes every turn would break that cache on every request.
    block = shortlist.context_block(call_id) if call_id else ""
    if block and messages:
        messages.insert(
            len(messages) - 1,
            {"role": "user", "content": "[Call notes]\n" + block},
        )
    return messages


def _run_turn(messages: list[dict], call_id: str) -> str:
    """Drive the model until it answers with words rather than another tool call.

    The loop lives here rather than inside the SDK so every tool call is logged, argument
    errors come back to the model as text it can recover from, and a model that keeps
    calling tools is cut off instead of leaving the caller in silence.
    """
    working = list(messages)

    for _ in range(MAX_TOOL_ROUNDS):
        text, calls = llm.chat_with_tools(SYSTEM_PROMPT, working, tools.TOOL_SPECS)
        if not calls:
            return text or FALLBACK_REPLY

        working.append({"role": "assistant_tool_call", "calls": calls})
        for call in calls:
            outcome = tools.dispatch(call["name"], call["input"], call_id)
            # Anything a tool surfaced is now on the table for the rest of the call, so
            # "repeat those" and "the second one" are answerable without searching again.
            if outcome.listing_ids:
                shortlist.record_shown(call_id, outcome.listing_ids)
            working.append({
                "role": "tool_result",
                "id": call["id"],
                "name": call["name"],
                "content": outcome.text,
            })

    # Out of rounds. Ask once more with no tools so it has to speak to the caller.
    log.warning("hit MAX_TOOL_ROUNDS, forcing a spoken reply")
    plain = [m for m in working if m["role"] in ("user", "assistant")]
    return llm.chat(SYSTEM_PROMPT, plain) or FALLBACK_REPLY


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
        reply = _run_turn(_to_api_messages(turns, call_id), call_id)
    except llm.LLMError as exc:
        # B2.4: no provider failure escapes this function. The caller's turn stays in the
        # transcript and the fallback is recorded as what was actually said, so the
        # end-of-call report (B4) sees the real conversation, not a silent gap.
        log.warning("conversation turn failed: %s", exc)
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


def call_shortlist(call_id: str) -> dict[str, list[str]]:
    """What was actually shown, liked and ruled out on this call.

    Read before `end_call`. This is a record of tool calls that really happened, so the
    report can state which properties came up as fact rather than the model recalling its
    own conversation.
    """
    return {
        "discussed": shortlist.discussed_ids(call_id),
        "interested": shortlist.interested_ids(call_id),
        "rejected": shortlist.rejected_ids(call_id),
    }

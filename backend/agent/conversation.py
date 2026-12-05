"""A conversation with the agent, saved: what the API calls (step A3 adds the routes).

`send` claims the session for one turn, runs it (loop.py), and saves the result. If the
turn fails, nothing is saved: the conversation stays as it was before the owner's message,
so they can simply send it again.
"""

from __future__ import annotations

import json
import logging

from agent import llm, loop, sessions
from agent.tools import ToolContext

log = logging.getLogger(__name__)


class ConversationError(Exception):
    """Why a message couldn't be handled. `kind`: not_found, busy, not_configured,
    unavailable, rejected. The message is safe to show the owner."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


def start(business: dict, product_id: str, user_id: str | None) -> dict:
    """A new conversation about one of the business's products."""
    return sessions.create(business["id"], product_id, user_id)


def _plan_saved(message: dict) -> dict | None:
    """A tool result that saved a plan, as the card the owner sees: {role: "plan", pieces,
    credits_needed}. None for any other message."""
    if message.get("role") != "tool":
        return None
    try:
        result = json.loads(message.get("content") or "")
    except ValueError:
        return None
    if not isinstance(result, dict) or result.get("saved") is not True:
        return None
    return {"role": "plan", "pieces": result.get("pieces") or [],
            "credits_needed": result.get("credits_needed")}


def history(business: dict, session_id: str) -> list[dict]:
    """The conversation as the owner sees it, in order: their messages, the agent's replies,
    and a card for each time the agent saved the plan ({role: "plan", pieces,
    credits_needed}), so it's clear what the agent actually did. Other tool calls are left
    out."""
    session = sessions.get(business["id"], session_id)
    if session is None:
        raise ConversationError("not_found", "That conversation doesn't exist.")
    shown = []
    for m in session["messages"]:
        if m.get("role") in ("user", "assistant") and m.get("content"):
            shown.append({"role": m["role"], "text": m["content"]})
        elif (card := _plan_saved(m)) is not None:
            shown.append(card)
    return shown


def _owner_words(messages: list[dict], text: str) -> str:
    """Everything the owner typed in the conversation, this message included."""
    said = [m["content"] for m in messages
            if m.get("role") == "user" and isinstance(m.get("content"), str)]
    return "\n".join([*said, text])


def send(business: dict, session_id: str, text: str,
         on_event: loop.Event | None = None, user_id: str | None = None) -> loop.TurnResult:
    """The owner's message: run one turn and save it. `user_id` is who sent it (what the
    agent saves for them is theirs); without one, whoever started the conversation."""
    if not llm.is_configured():
        raise ConversationError("not_configured", "The assistant isn't set up on this server yet.")
    session = sessions.begin_turn(business["id"], session_id)
    if session is None:
        if sessions.get(business["id"], session_id) is None:
            raise ConversationError("not_found", "That conversation doesn't exist.")
        raise ConversationError("busy", "The assistant is still answering your last message.")

    ctx = ToolContext(business=business, product_id=session["product_id"], session_id=session_id,
                      user_id=user_id or session.get("started_by"),
                      owner_words=_owner_words(session["messages"], text))
    try:
        result = loop.run_turn(session["messages"], text, ctx, on_event=on_event)
    except llm.LLMError as exc:
        sessions.end_turn(business["id"], session_id)
        log.error("agent turn failed (session %s): %s", session_id, exc)
        if exc.kind == "unavailable":
            raise ConversationError("unavailable", "The assistant couldn't be reached. "
                                                   "Please try again in a minute.") from exc
        raise ConversationError("rejected", "Something went wrong on our side. "
                                            "Please try again.") from exc
    except BaseException:
        sessions.end_turn(business["id"], session_id)
        raise

    usage = llm.Usage.from_dict(session["usage"])
    usage.add(result.usage)
    sessions.end_turn(business["id"], session_id, result.messages, usage.as_dict(),
                      llm.model_name())
    return result

"""A conversation with the agent, saved: what the API calls (step A3 adds the routes).

`send` claims the session for one turn, runs it (loop.py), and saves the result. If the
turn fails, nothing is saved: the conversation stays as it was before the owner's message,
so they can simply send it again.
"""

from __future__ import annotations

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


def history(business: dict, session_id: str) -> list[dict]:
    """The conversation as the owner sees it: their messages and the agent's replies, in
    order, without tool calls and tool results."""
    session = sessions.get(business["id"], session_id)
    if session is None:
        raise ConversationError("not_found", "That conversation doesn't exist.")
    return [{"role": m["role"], "text": m["content"]} for m in session["messages"]
            if m.get("role") in ("user", "assistant") and m.get("content")]


def send(business: dict, session_id: str, text: str,
         on_event: loop.Event | None = None) -> loop.TurnResult:
    """The owner's message: run one turn and save it."""
    if not llm.is_configured():
        raise ConversationError("not_configured", "The assistant isn't set up on this server yet.")
    session = sessions.begin_turn(business["id"], session_id)
    if session is None:
        if sessions.get(business["id"], session_id) is None:
            raise ConversationError("not_found", "That conversation doesn't exist.")
        raise ConversationError("busy", "The assistant is still answering your last message.")

    ctx = ToolContext(business=business, product_id=session["product_id"], session_id=session_id)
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

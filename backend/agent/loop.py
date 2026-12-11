"""One turn of the conversation: the owner's message in, the agent's reply out.

Our own loop, not a library's hidden one, so every step is ours to limit, record and stop:
the model answers; if it asked for tools, they run and their results go back to it; repeat
until it replies in words or a limit is reached.

Pure: it works on a list of messages and touches no database, so it is tested with a
scripted fake model, and `conversation.py` wraps it with saving. Limits are code, not
instructions: a model that keeps calling tools is stopped, whatever it intends.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from agent import llm, tools
from agent.tools import Tool, ToolContext

log = logging.getLogger(__name__)

# One turn may ask the model at most this many times (each answer can call several tools).
MAX_MODEL_CALLS_PER_TURN = 8
# And run at most this many tool calls in all.
MAX_TOOL_CALLS_PER_TURN = 20
# A tool's result larger than this is cut before the model sees it.
MAX_TOOL_RESULT_CHARS = 20_000

SYSTEM_PROMPT = (Path(__file__).resolve().parent / "system_prompt.md").read_text(encoding="utf-8")

STOPPED_AT_LIMIT = ("I've stopped here because this step was taking too many actions. "
                    "Could you tell me a little more about what you'd like, and I'll pick it up?")

# What a turn ended by a tool (ends_turn) says, when the model said nothing with it.
ENDED_BY_TOOL = "A few quick questions first."

# What the owner's screen receives while a turn runs (sent on to the browser by the API).
Event = Callable[[str, dict], None]


@dataclass
class TurnResult:
    reply: str                                         # what the agent said, in the end
    messages: list[dict]                               # the whole conversation, updated
    usage: llm.Usage = field(default_factory=llm.Usage)
    tool_calls: list[str] = field(default_factory=list)   # names, in order
    stopped_at_limit: bool = False


def _ignore(kind: str, data: dict) -> None:
    pass


def _result_text(result: dict) -> str:
    text = json.dumps(result, ensure_ascii=False, default=str)
    if len(text) > MAX_TOOL_RESULT_CHARS:
        text = text[:MAX_TOOL_RESULT_CHARS] + "… [cut: too long]"
    return text


def run_turn(messages: list[dict], text: str, ctx: ToolContext, *,
             on_event: Event | None = None, tool_list: list[Tool] | None = None,
             system_prompt: str = SYSTEM_PROMPT) -> TurnResult:
    """Add the owner's `text` to `messages` and run the agent until it replies.

    `messages` is the saved conversation in OpenAI's format, without the system prompt
    (that is added fresh on every call, so a better prompt applies to old conversations
    too). It is not changed; the result has the new list. Raises llm.LLMError if the model
    can't be reached: the caller then keeps the conversation as it was before this turn.
    """
    emit = on_event or _ignore
    available = tools.TOOLS if tool_list is None else tool_list
    by_name = {t.name: t for t in available}
    definitions = tools.definitions(available)

    history = [*messages, {"role": "user", "content": text}]
    result = TurnResult(reply="", messages=history)

    for _ in range(MAX_MODEL_CALLS_PER_TURN):
        reply = llm.complete([{"role": "system", "content": system_prompt}, *history],
                             definitions, on_text=lambda piece: emit("text", {"text": piece}))
        result.usage.add(reply.usage)
        history.append(reply.as_message())

        if not reply.tool_calls:
            result.reply = reply.text
            emit("done", {})
            return result

        ends_turn = False
        for call in reply.tool_calls:
            if len(result.tool_calls) >= MAX_TOOL_CALLS_PER_TURN:
                outcome = {"error": "too many actions in one turn: stop and reply to the owner"}
            else:
                result.tool_calls.append(call.name)
                tool = by_name.get(call.name)
                emit("status", {"tool": call.name,
                                "text": tool.status if tool else "Working…"})
                outcome = tools.call(ctx, call.name, call.arguments, tools=by_name)
                ends_turn = ends_turn or bool(tool and tool.ends_turn and "error" not in outcome)
            history.append({"role": "tool", "tool_call_id": call.id,
                            "content": _result_text(outcome)})

        if ends_turn:
            # A tool that waits for the owner (a question card): end here, in words, so the
            # conversation stays well-formed and no model call is spent saying "see above".
            # The last message is the agent's, as after any turn, so the owner's next message
            # follows it as usual.
            said = reply.text.strip() or ENDED_BY_TOOL
            history.append({"role": "assistant", "content": said})
            result.reply = said
            emit("done", {})
            return result

    # Out of model calls: end the turn in words, so the conversation stays well-formed
    # (every tool call answered, the last message the agent's).
    log.warning("turn stopped at its limit (session %s, tools %s)", ctx.session_id,
                result.tool_calls)
    history.append({"role": "assistant", "content": STOPPED_AT_LIMIT})
    emit("text", {"text": STOPPED_AT_LIMIT})
    emit("done", {})
    result.reply = STOPPED_AT_LIMIT
    result.stopped_at_limit = True
    return result

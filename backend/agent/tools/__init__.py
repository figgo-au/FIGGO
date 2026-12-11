"""The agent's tools: what it can look up or do, each as ordinary code.

A tool exists only for something the model can't do alone: read facts, check work against
fixed rules, save, or start a paid job. Writing is the model's own job, so there is no
"write a caption" tool.

Every tool gets a `ToolContext` naming the business and product the conversation is
about. Tools take the business from there, never from the model's arguments, so a model
can't ask about another business, whatever it writes.

The order of TOOLS is fixed, so the request's tool list is the same on every call (the
model service can then reuse its cache of it).

Schemas follow OpenAI's strict rules: every property listed in `required`, no extra
properties. An optional value is a required one that may be null.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass

from agent import llm

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class ToolContext:
    """What a tool knows about the conversation it runs in. Set by the server, never by
    the model."""
    business: dict                         # {id, name, category}
    product_id: str
    session_id: str
    user_id: str | None = None             # who sent the message (what they save is theirs)
    owner_words: str = ""                  # everything the owner typed in this conversation,
                                           # so tools can check a figure is theirs (rules.py)

    @property
    def business_id(self) -> str:
        return self.business["id"]


class ToolRefused(Exception):
    """A tool's clear refusal ("no such photo"). The message goes back to the model, which
    can correct itself. Anything else a tool raises is a fault: logged, and the model is
    only told the tool failed."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    parameters: dict                       # JSON Schema, OpenAI strict style
    run: Callable[[ToolContext, dict], dict]
    status: str                            # shown to the owner while it runs: "Reading your product…"
    # The turn ends once this tool has run (the campaign planner's question card: the owner
    # answers before the model goes on). Off for every other tool.
    ends_turn: bool = False

    def definition(self) -> dict:
        return {"name": self.name, "description": self.description,
                "parameters": self.parameters}


NO_INPUT = {"type": "object", "properties": {}, "required": [], "additionalProperties": False}


def _all_tools() -> list[Tool]:
    from agent.tools import context, request
    return [context.GET_CONTEXT, request.SAVE_REQUEST]


TOOLS: list[Tool] = _all_tools()
BY_NAME: dict[str, Tool] = {t.name: t for t in TOOLS}


def definitions(tools: list[Tool] | None = None) -> list[dict]:
    return [t.definition() for t in (TOOLS if tools is None else tools)]


def call(ctx: ToolContext, name: str, raw_arguments: str,
         tools: dict[str, Tool] | None = None) -> dict:
    """Run one tool call from the model. Always returns a dict for the model to read:
    the tool's result, or {"error": "..."} saying what went wrong."""
    tool = (BY_NAME if tools is None else tools).get(name)
    if tool is None:
        return {"error": f"there is no tool called {name!r}"}
    try:
        arguments = llm.parse_arguments(raw_arguments)
    except ValueError as exc:
        return {"error": f"{name}: {exc}"}
    try:
        return tool.run(ctx, arguments)
    except ToolRefused as exc:
        return {"error": str(exc)}
    except Exception:
        log.exception("tool %s failed (session %s)", name, ctx.session_id)
        return {"error": f"{name} failed on our side. Don't retry it; tell the owner "
                         "something went wrong."}

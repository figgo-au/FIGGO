"""The Claude client and the agent loop.

One function, `run_turn`, drives a single customer turn: call Claude, run whatever tools it
asks for, feed the results back, repeat until it answers in words. The loop is written out
by hand rather than using the SDK's beta tool runner, so every step is visible and there is
no dependency on a beta API.

Request shape, and why:
- Adaptive thinking is on by default on Claude Opus 5, so `thinking` is omitted.
- `effort` is the quality/cost dial (config.EFFORT).
- Streaming + `get_final_message()`: a full campaign is thousands of output tokens, and
  streaming keeps long requests clear of HTTP timeouts.
- Top-level `cache_control`: every tool round re-sends the whole conversation, so caching the
  growing prefix is where the saving is.
- `fallbacks: "default"`: if Opus 5's safety classifiers decline, the API re-runs the request
  on Anthropic's recommended fallback model instead of returning a refusal.

`eager_input_streaming` is deliberately NOT set on the tools. It makes the API skip input
validation, which would throw away the guarantee `strict: true` gives `save_campaign`.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Callable

import anthropic

import config

log = logging.getLogger(__name__)

# $ per million tokens: (input, output). Cache writes cost 1.25x input, reads 0.1x input.
_PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-opus-5": (5.00, 25.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-sonnet-5": (2.00, 10.00),
    "claude-haiku-4-5": (1.00, 5.00),
}

# Not every model accepts `effort`. Haiku 4.5 and the 4.5-generation Sonnet reject it with
# a 400, which in an agent loop looks like the model failing rather than a bad request.
# Anything that takes it: Fable 5/5.1, Opus 5/4.8/4.7/4.6, Sonnet 5.
_NO_EFFORT_PREFIXES = ("claude-haiku", "claude-sonnet-4-5", "claude-3")


def supports_effort(model: str) -> bool:
    return not model.startswith(_NO_EFFORT_PREFIXES)


_client: anthropic.Anthropic | None = None


def client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def set_client(fake) -> None:
    """Swap in a fake client for tests."""
    global _client
    _client = fake


class AgentError(Exception):
    """The turn could not complete: refusal, output budget exhausted, or too many rounds."""


@dataclass
class ToolReply:
    content: str
    is_error: bool = False


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cache_write_tokens: int = 0
    cache_read_tokens: int = 0
    requests: int = 0

    def add(self, u) -> None:
        self.input_tokens += getattr(u, "input_tokens", 0) or 0
        self.output_tokens += getattr(u, "output_tokens", 0) or 0
        self.cache_write_tokens += getattr(u, "cache_creation_input_tokens", 0) or 0
        self.cache_read_tokens += getattr(u, "cache_read_input_tokens", 0) or 0
        self.requests += 1

    def cost_usd(self, model: str = config.MODEL) -> float:
        inp, out = _PRICES.get(model, _PRICES["claude-opus-5"])
        return (
            self.input_tokens * inp
            + self.cache_write_tokens * inp * 1.25
            + self.cache_read_tokens * inp * 0.10
            + self.output_tokens * out
        ) / 1_000_000

    def as_dict(self) -> dict:
        return {
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cache_write_tokens": self.cache_write_tokens,
            "cache_read_tokens": self.cache_read_tokens,
            "requests": self.requests,
            "cost_usd": round(self.cost_usd(), 4),
        }


@dataclass
class TurnResult:
    text: str
    stop_reason: str
    usage: Usage = field(default_factory=Usage)
    seconds: float = 0.0


def _request_params(system: str, tools: list[dict], messages: list, *, model: str | None = None,
                    effort: str | None = None, max_tokens: int | None = None) -> dict:
    model = model or config.MODEL
    params = dict(
        model=model,
        max_tokens=max_tokens or config.MAX_TOKENS,
        system=system,
        tools=tools,
        messages=messages,
        cache_control={"type": "ephemeral"},
    )
    if supports_effort(model):
        params["output_config"] = {"effort": effort or config.EFFORT}
    if config.FALLBACKS == "default":
        # The scalar "default" form needs this header; the older array form uses
        # server-side-fallback-2026-06-01. Passed raw because SDK typings lag the feature.
        params["extra_headers"] = {"anthropic-beta": "server-side-fallback-2026-07-01"}
        params["extra_body"] = {"fallbacks": "default"}
    return params


def _text_of(content) -> str:
    return "".join(b.text for b in content if getattr(b, "type", None) == "text").strip()


def run_turn(
    *,
    system: str,
    tools: list[dict],
    messages: list,
    dispatch: Callable[[str, dict], ToolReply],
    max_rounds: int = 10,
    on_event: Callable[[str, dict], None] | None = None,
    model: str | None = None,
    effort: str | None = None,
    max_tokens: int | None = None,
    log_tool_results: bool = True,
) -> TurnResult:
    """Run one customer turn to completion. Mutates `messages` (append-only).

    `on_event(kind, data)` is called as the turn unfolds, so a caller can show progress
    instead of a blank screen for a minute and a half:
        ("delta",     {"text": ...})    text as the model writes it
        ("tool_start",{"name": ...})    the model began calling a tool
        ("tool_done", {"name": ..., "is_error": bool})
    Without it the turn runs exactly as before.

    model/effort/max_tokens default to the campaign settings. log_tool_results=False keeps
    tool output out of the log -- for the customer-facing assistant, whose tool results hold
    names and phone numbers.
    """
    usage = Usage()
    started = time.monotonic()

    for _ in range(max_rounds):
        with client().messages.stream(**_request_params(system, tools, messages, model=model, effort=effort,
                                                        max_tokens=max_tokens)) as stream:
            if on_event:
                # Iterating surfaces text as it is written, and tells us the moment the
                # model starts building a tool call -- which is most of the wait on a
                # campaign, and otherwise looks like the app has frozen.
                for event in stream:
                    kind = getattr(event, "type", "")
                    if kind == "text" and getattr(event, "text", ""):
                        on_event("delta", {"text": event.text})
                    elif kind == "content_block_start":
                        block = getattr(event, "content_block", None)
                        if getattr(block, "type", "") == "tool_use":
                            on_event("tool_start", {"name": block.name})
            response = stream.get_final_message()
        usage.add(response.usage)

        # Always append the full content, thinking blocks included, unchanged.
        messages.append({"role": "assistant", "content": response.content})
        stop = response.stop_reason

        if stop == "refusal":
            details = getattr(response, "stop_details", None)
            raise AgentError(f"Claude declined this request ({getattr(details, 'category', None)}).")
        if stop == "max_tokens":
            raise AgentError("Claude ran out of output budget mid-answer; raise CAMPAIGN_MAX_TOKENS.")
        if stop == "pause_turn":
            continue
        if stop != "tool_use":
            return TurnResult(_text_of(response.content), stop, usage, time.monotonic() - started)

        # Run every requested tool, then send all results back in ONE user message.
        results = []
        for block in response.content:
            if getattr(block, "type", None) != "tool_use":
                continue
            try:
                reply = dispatch(block.name, dict(block.input or {}))
            except Exception as exc:  # a broken tool must not kill the turn
                log.exception("tool %s crashed", block.name)
                reply = ToolReply(f"Tool {block.name} failed: {type(exc).__name__}: {exc}", True)
            log.info("tool %s -> %s%s", block.name, "ERROR " if reply.is_error else "",
                     reply.content[:120].replace("\n", " "))
            if on_event:
                on_event("tool_done", {"name": block.name, "is_error": reply.is_error})
            results.append({
                "type": "tool_result",
                "tool_use_id": block.id,
                "content": reply.content,
                "is_error": reply.is_error,
            })
        messages.append({"role": "user", "content": results})

    raise AgentError(f"No final answer after {max_rounds} rounds.")


def structured(*, system: str, content, schema: dict, model: str, effort: str = "low",
               max_tokens: int = 4000) -> tuple[dict, Usage]:
    """One call whose answer is JSON in exactly `schema` (structured outputs), parsed.

    Streams and takes the final message, like run_turn, so the tests' fake client covers it.
    Raises AgentError on a refusal or a cut-off answer; the caller decides the fallback."""
    usage = Usage()
    output_config: dict = {"format": {"type": "json_schema", "schema": schema}}
    if supports_effort(model):
        output_config["effort"] = effort
    params = dict(model=model, max_tokens=max_tokens, system=system,
                  messages=[{"role": "user", "content": content}], output_config=output_config)
    if config.FALLBACKS == "default":
        params["extra_headers"] = {"anthropic-beta": "server-side-fallback-2026-07-01"}
        params["extra_body"] = {"fallbacks": "default"}
    with client().messages.stream(**params) as stream:
        response = stream.get_final_message()
    usage.add(response.usage)
    if response.stop_reason == "refusal":
        raise AgentError("Claude declined this request.")
    if response.stop_reason == "max_tokens":
        raise AgentError("the structured answer was cut off")
    import json as _json
    return _json.loads(_text_of(response.content)), usage

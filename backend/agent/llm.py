"""The agent's chat model: anything that speaks OpenAI's Chat Completions API.

OpenAI is the target. Until it is set up, a free stand-in with an OpenAI-compatible
endpoint (Gemini) is used. Switching is three settings (config.AGENT_LLM_*), never code. So
this module uses only what OpenAI's own API supports, and sends nothing else:

- model, messages, tools, tool_choice "auto", streaming with usage at the end;
- no temperature or max_tokens: some OpenAI models refuse them, and the defaults suit us;
- `strict` tool schemas only when talking to OpenAI itself, since other services may not
  accept the field. The schemas are written to OpenAI's strict rules either way
  (tests/agent/test_tools.py checks).

Messages are kept in OpenAI's own format ({"role": "user" | "assistant" | "tool", ...}), so
a saved conversation carries over unchanged when the model changes.

`_send` is the one network call. Tests replace it (tests/conftest.py refuses it outright),
and `assemble` turns the stream into one `Reply`, so it is tested without a network.
"""

from __future__ import annotations

import json
import logging
import threading
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Any

import config

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 90.0
RETRIES = 2                                # the library's own retry on 429 and 5xx


class LLMError(Exception):
    """The chat model couldn't answer. `kind`: not_configured, rejected (a bad key, model
    or request: retrying won't help), unavailable (network, rate limit, the service's own
    failure: try again later)."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: str                         # JSON text, as the model wrote it (may be invalid)
    # Anything else the service attached to the call that it needs back on the next
    # request. Gemini 3 sends a "thought signature" here and refuses the next request
    # (400) without it. OpenAI sends nothing; see build_request.
    extra_content: dict | None = None


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    calls: int = 0

    def add(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.calls += other.calls

    def as_dict(self) -> dict:
        return {"input_tokens": self.input_tokens, "output_tokens": self.output_tokens,
                "calls": self.calls}

    @classmethod
    def from_dict(cls, data: dict | None) -> Usage:
        data = data or {}
        return cls(int(data.get("input_tokens", 0)), int(data.get("output_tokens", 0)),
                   int(data.get("calls", 0)))


@dataclass
class Reply:
    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    finish_reason: str | None = None
    usage: Usage = field(default_factory=Usage)

    def as_message(self) -> dict:
        """The reply as an assistant message, to keep in the conversation."""
        message: dict[str, Any] = {"role": "assistant", "content": self.text or None}
        if self.tool_calls:
            message["tool_calls"] = []
            for c in self.tool_calls:
                call = {"id": c.id, "type": "function",
                        "function": {"name": c.name, "arguments": c.arguments}}
                if c.extra_content:
                    call["extra_content"] = c.extra_content
                message["tool_calls"].append(call)
        return message


def is_configured() -> bool:
    # Read on every call, not at import, so a test or a late-loaded setting is seen.
    return bool(config.AGENT_LLM_API_KEY and config.AGENT_LLM_MODEL)


def model_name() -> str:
    return config.AGENT_LLM_MODEL


def is_openai() -> bool:
    """Talking to OpenAI itself (no other address set)."""
    base = config.AGENT_LLM_BASE_URL
    return not base or "api.openai.com" in base


def tool_specs(tools: Iterable[dict]) -> list[dict]:
    """Tool definitions ({name, description, parameters}) in OpenAI's request format."""
    strict = is_openai()
    specs = []
    for tool in tools:
        function = {"name": tool["name"], "description": tool["description"],
                    "parameters": tool["parameters"]}
        if strict:
            function["strict"] = True
        specs.append({"type": "function", "function": function})
    return specs


def _for_openai(messages: list[dict]) -> list[dict]:
    """The messages without fields only other services use (a conversation started on
    Gemini carries its thought signatures), so OpenAI never sees a field it doesn't know."""
    cleaned = []
    for message in messages:
        if any("extra_content" in call for call in message.get("tool_calls") or []):
            message = {**message, "tool_calls": [
                {k: v for k, v in call.items() if k != "extra_content"}
                for call in message["tool_calls"]]}
        cleaned.append(message)
    return cleaned


def build_request(messages: list[dict], tools: list[dict]) -> dict:
    """The request body, without the streaming options `_send` adds."""
    if is_openai():
        messages = _for_openai(messages)
    request: dict[str, Any] = {"model": config.AGENT_LLM_MODEL, "messages": messages}
    if tools:
        request["tools"] = tool_specs(tools)
        request["tool_choice"] = "auto"
    return request


# --- The one network call ---------------------------------------------------------------

_client = None
_client_lock = threading.Lock()
_client_settings: tuple[str, str] | None = None


def _openai_client():
    global _client, _client_settings
    import openai                          # imported here: only a live call needs it

    settings = (config.AGENT_LLM_BASE_URL, config.AGENT_LLM_API_KEY)
    with _client_lock:
        if _client is None or _client_settings != settings:
            _client = openai.OpenAI(api_key=config.AGENT_LLM_API_KEY,
                                    base_url=config.AGENT_LLM_BASE_URL or None,
                                    timeout=TIMEOUT_SECONDS, max_retries=RETRIES)
            _client_settings = settings
        return _client


def _send(request: dict) -> Iterator[Any]:
    """Start a streamed answer. Returns the library's stream of chunks."""
    import openai

    try:
        return _openai_client().chat.completions.create(
            **request, stream=True, stream_options={"include_usage": True})
    except (openai.AuthenticationError, openai.PermissionDeniedError,
            openai.NotFoundError, openai.BadRequestError) as exc:
        raise LLMError("rejected", f"the chat model refused the request: {exc}") from exc
    except openai.OpenAIError as exc:
        raise LLMError("unavailable", f"the chat model couldn't answer: {exc}") from exc


# --- Reading the stream -----------------------------------------------------------------

def _get(obj: Any, name: str, default: Any = None) -> Any:
    """A field of a chunk, whether the chunk is the library's object or a plain dict."""
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def assemble(chunks: Iterable[Any], on_text: Callable[[str], None] | None = None) -> Reply:
    """One Reply from a stream of chunks, calling `on_text` with each piece of text as it
    arrives.

    Tool calls arrive in pieces (OpenAI) or whole (Gemini), keyed by `index`. Gemini may
    leave out the index and the id; then the call's position is used, and an id is made
    up, because the tool's result must name the call it answers. Whatever the service
    attached to a call (`extra_content`) is kept, to be sent back with it.
    """
    reply = Reply()
    parts: dict[int, dict] = {}
    for chunk in chunks:
        usage = _get(chunk, "usage")
        if usage is not None:
            reply.usage = Usage(int(_get(usage, "prompt_tokens", 0) or 0),
                                int(_get(usage, "completion_tokens", 0) or 0), 1)
        for choice in _get(chunk, "choices", None) or []:
            delta = _get(choice, "delta")
            if delta is not None:
                text = _get(delta, "content")
                if text:
                    reply.text += text
                    if on_text:
                        on_text(text)
                for piece in _get(delta, "tool_calls", None) or []:
                    function = _get(piece, "function")
                    index = _get(piece, "index")
                    if index is None:
                        # No index: a piece with an id or a name starts a new call; any
                        # other piece continues the latest one.
                        starts = _get(piece, "id") or (function is not None and _get(function, "name"))
                        index = (max(parts) + 1 if parts else 0) if starts or not parts \
                            else max(parts)
                    part = parts.setdefault(index, {"id": "", "name": "", "arguments": "",
                                                    "extra_content": None})
                    if _get(piece, "id"):
                        part["id"] = _get(piece, "id")
                    if _get(piece, "extra_content"):
                        part["extra_content"] = _get(piece, "extra_content")
                    if function is not None:
                        if _get(function, "name"):
                            part["name"] = _get(function, "name")
                        if _get(function, "arguments"):
                            part["arguments"] += _get(function, "arguments")
            if _get(choice, "finish_reason"):
                reply.finish_reason = _get(choice, "finish_reason")
    for n, index in enumerate(sorted(parts)):
        part = parts[index]
        reply.tool_calls.append(ToolCall(id=part["id"] or f"call_{n + 1}", name=part["name"],
                                         arguments=part["arguments"] or "{}",
                                         extra_content=part["extra_content"]))
    if not reply.usage.calls:
        reply.usage.calls = 1
    return reply


def complete(messages: list[dict], tools: list[dict],
             on_text: Callable[[str], None] | None = None) -> Reply:
    """Ask the model for its next message, streaming its text to `on_text`."""
    if not is_configured():
        raise LLMError("not_configured", "AGENT_LLM_API_KEY or AGENT_LLM_MODEL is not set")
    stream = _send(build_request(messages, tools))
    try:
        return assemble(stream, on_text)
    except LLMError:
        raise
    except Exception as exc:                # the stream broke part-way
        import openai
        if isinstance(exc, openai.OpenAIError):
            raise LLMError("unavailable", f"the chat model's answer broke off: {exc}") from exc
        raise


def parse_arguments(raw: str) -> dict:
    """A tool call's arguments as a dict. Raises ValueError with a reason the model can act on."""
    try:
        value = json.loads(raw or "{}")
    except json.JSONDecodeError as exc:
        raise ValueError(f"the arguments are not valid JSON ({exc.msg})") from exc
    if not isinstance(value, dict):
        raise ValueError("the arguments must be a JSON object")
    return value

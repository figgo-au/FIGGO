"""Provider-agnostic LLM access.

`conversation.py` and `report.py` talk to this module, never to a vendor SDK directly, so
swapping providers is an env var rather than a rewrite:

    CARETIDE_PROVIDER=gemini      (default)
    CARETIDE_PROVIDER=anthropic

Two calls cover everything this build needs:

    chat(system, messages)                  -> str    the receptionist's next line
    structured(system, user_text, schema)   -> dict   the end-of-call report

Every provider failure is normalised into `LLMError`, so callers keep the one
never-crash-the-call except clause they already had instead of importing a vendor's
exception tree.
"""

from __future__ import annotations

import json
import logging
import os

log = logging.getLogger(__name__)


class LLMError(Exception):
    """Any provider-side failure: auth, quota, network, malformed response."""


def provider() -> str:
    return os.getenv("CARETIDE_PROVIDER", "gemini").strip().lower()


# --- Schema translation -------------------------------------------------------


def _to_gemini_schema(schema: dict) -> dict:
    """JSON Schema -> the subset Gemini's `response_schema` accepts.

    The only real incompatibility in our schema is nullable fields: JSON Schema writes
    them as a type union, Gemini wants a scalar type plus `nullable: true`. Everything
    else passes through untouched.
    """
    if not isinstance(schema, dict):
        return schema

    out: dict = {}
    for key, value in schema.items():
        if key == "type" and isinstance(value, list):
            non_null = [t for t in value if t != "null"]
            out["type"] = non_null[0] if non_null else "string"
            if "null" in value:
                out["nullable"] = True
        elif key == "properties" and isinstance(value, dict):
            out["properties"] = {k: _to_gemini_schema(v) for k, v in value.items()}
        elif key == "items":
            out["items"] = _to_gemini_schema(value)
        else:
            out[key] = value
    return out


# --- Gemini -------------------------------------------------------------------

_gemini_client = None


def _gemini():
    global _gemini_client
    if _gemini_client is None:
        try:
            from google import genai
        except ImportError as exc:  # pragma: no cover - dependency is in requirements
            raise LLMError("google-genai is not installed") from exc

        key = os.getenv("GEMINI_API_KEY")
        if not key:
            raise LLMError("GEMINI_API_KEY is not set")
        _gemini_client = genai.Client(api_key=key)
    return _gemini_client


def _gemini_model() -> str:
    return os.getenv("CARETIDE_GEMINI_MODEL", "gemini-2.5-flash")


def _gemini_chat(system: str, messages: list[dict]) -> str:
    from google.genai import types

    # Gemini calls the assistant turn "model"; our callers use the OpenAI-ish "assistant".
    contents = [
        types.Content(
            role="model" if m["role"] == "assistant" else "user",
            parts=[types.Part(text=m["content"])],
        )
        for m in messages
    ]
    resp = _gemini().models.generate_content(
        model=_gemini_model(),
        contents=contents,
        config=types.GenerateContentConfig(system_instruction=system),
    )
    text = (resp.text or "").strip()
    if not text:
        raise LLMError("gemini returned an empty response")
    return text


def _gemini_chat_tools(system: str, messages: list[dict], tools: list[dict]):
    """One turn that may return tool calls instead of text.

    Returns (text, tool_calls) where tool_calls is [{id, name, input}, ...].
    """
    from google.genai import types

    contents = []
    for m in messages:
        if m["role"] == "tool_result":
            # Gemini models a tool result as a user-role function_response part.
            contents.append(types.Content(role="user", parts=[
                types.Part.from_function_response(
                    name=m["name"], response={"result": m["content"]}
                )
            ]))
        elif m["role"] == "assistant_tool_call":
            contents.append(types.Content(role="model", parts=[
                types.Part.from_function_call(name=c["name"], args=c["input"])
                for c in m["calls"]
            ]))
        else:
            contents.append(types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part(text=m["content"])],
            ))

    declarations = [
        types.FunctionDeclaration(
            name=t["name"],
            description=t["description"],
            parameters=_to_gemini_schema(t["input_schema"]),
        )
        for t in tools
    ]

    resp = _gemini().models.generate_content(
        model=_gemini_model(),
        contents=contents,
        config=types.GenerateContentConfig(
            system_instruction=system,
            tools=[types.Tool(function_declarations=declarations)],
            # We drive the tool loop ourselves so every call is logged and validated;
            # the SDK's automatic calling would hide it.
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        ),
    )

    calls, text = [], ""
    for part in (resp.candidates[0].content.parts or []):
        if getattr(part, "function_call", None):
            fc = part.function_call
            calls.append({"id": fc.name, "name": fc.name, "input": dict(fc.args or {})})
        elif getattr(part, "text", None):
            text += part.text
    return text.strip(), calls


def _gemini_structured(system: str, user_text: str, schema: dict) -> dict:
    from google.genai import types

    resp = _gemini().models.generate_content(
        model=_gemini_model(),
        contents=user_text,
        config=types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=_to_gemini_schema(schema),
        ),
    )
    raw = (resp.text or "").strip()
    if not raw:
        raise LLMError("gemini returned an empty structured response")
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise LLMError("gemini returned invalid JSON: " + raw[:200]) from exc


# --- Anthropic ----------------------------------------------------------------

_anthropic_client = None


def _anthropic():
    global _anthropic_client
    if _anthropic_client is None:
        import anthropic

        _anthropic_client = anthropic.Anthropic()
    return _anthropic_client


def _anthropic_model() -> str:
    return os.getenv("CARETIDE_MODEL", "claude-sonnet-5")


# Not every model accepts `effort`. Haiku 4.5 and the 4.5-generation Sonnet reject it with
# a 400, which in an agent loop looks like the model failing rather than a bad request.
# Anything that takes it: Fable 5/5.1, Opus 5/4.8/4.7/4.6, Sonnet 5.
_NO_EFFORT_PREFIXES = ("claude-haiku", "claude-sonnet-4-5", "claude-3")


def supports_effort(model: str) -> bool:
    return not model.startswith(_NO_EFFORT_PREFIXES)


def _anthropic_effort() -> str:
    """Kalam's latency dial: low effort keeps thinking on but replies quick (B2)."""
    return os.getenv("CARETIDE_EFFORT", "low")


def _anthropic_chat(system: str, messages: list[dict]) -> str:
    resp = _anthropic().messages.create(
        model=_anthropic_model(),
        max_tokens=2048,
        **({"output_config": {"effort": _anthropic_effort()}} if supports_effort(_anthropic_model()) else {}),
        # The system prompt is the one stable prefix in the request, so it's the only
        # thing worth caching -- history after it changes every turn.
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        messages=messages,
    )
    for block in resp.content:
        if block.type == "text" and block.text.strip():
            return block.text.strip()
    raise LLMError("anthropic returned no text block")


def _anthropic_chat_tools(system: str, messages: list[dict], tools: list[dict]):
    """One turn that may return tool_use blocks instead of text."""
    api_messages = []
    for m in messages:
        if m["role"] == "tool_result":
            api_messages.append({"role": "user", "content": [{
                "type": "tool_result", "tool_use_id": m["id"], "content": m["content"],
            }]})
        elif m["role"] == "assistant_tool_call":
            api_messages.append({"role": "assistant", "content": [
                {"type": "tool_use", "id": c["id"], "name": c["name"], "input": c["input"]}
                for c in m["calls"]
            ]})
        else:
            api_messages.append({"role": m["role"], "content": m["content"]})

    resp = _anthropic().messages.create(
        model=_anthropic_model(),
        max_tokens=2048,
        **({"output_config": {"effort": _anthropic_effort()}} if supports_effort(_anthropic_model()) else {}),
        system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
        tools=[{"name": t["name"], "description": t["description"],
                "input_schema": t["input_schema"]} for t in tools],
        messages=api_messages,
    )

    calls, text = [], ""
    for block in resp.content:
        if block.type == "tool_use":
            calls.append({"id": block.id, "name": block.name, "input": dict(block.input)})
        elif block.type == "text":
            text += block.text
    return text.strip(), calls


def _anthropic_structured(system: str, user_text: str, schema: dict) -> dict:
    tool = {
        "name": "record_call_report",
        "description": "Record the structured summary of a finished call.",
        "input_schema": schema,
    }
    resp = _anthropic().messages.create(
        model=_anthropic_model(),
        max_tokens=1024,
        **({"output_config": {"effort": _anthropic_effort()}} if supports_effort(_anthropic_model()) else {}),
        system=system,
        tools=[tool],
        tool_choice={"type": "tool", "name": "record_call_report"},
        messages=[{"role": "user", "content": user_text}],
    )
    for block in resp.content:
        if block.type == "tool_use" and block.name == "record_call_report":
            return dict(block.input)
    raise LLMError("anthropic returned no record_call_report tool_use block")


# --- Public API ---------------------------------------------------------------

# Pre-flight SDK failures (a missing key raises TypeError from inside the header
# builder, never an APIError) have to be caught here or they escape as raw 500s.
_WRAPPED = (Exception,)


def chat(system: str, messages: list[dict]) -> str:
    """One conversational turn. `messages` is [{"role": "user"|"assistant", "content": str}]."""
    fn = _gemini_chat if provider() == "gemini" else _anthropic_chat
    try:
        return fn(system, messages)
    except LLMError:
        raise
    except _WRAPPED as exc:
        log.warning("chat failed (%s): %s", type(exc).__name__, exc)
        raise LLMError(str(exc)) from exc


def chat_with_tools(system: str, messages: list[dict], tools: list[dict]):
    """A turn the model may answer with text, tool calls, or both.

    Returns `(text, tool_calls)`. The caller runs the tools and calls again with the
    results appended -- the loop lives in `agent/conversation.py` so every tool call is
    logged and validated rather than hidden inside an SDK.
    """
    fn = _gemini_chat_tools if provider() == "gemini" else _anthropic_chat_tools
    try:
        return fn(system, messages, tools)
    except LLMError:
        raise
    except _WRAPPED as exc:
        log.warning("tool turn failed (%s): %s", type(exc).__name__, exc)
        raise LLMError(str(exc)) from exc


def structured(system: str, user_text: str, schema: dict) -> dict:
    """Force a JSON object matching `schema` out of the model."""
    fn = _gemini_structured if provider() == "gemini" else _anthropic_structured
    try:
        return fn(system, user_text, schema)
    except LLMError:
        raise
    except _WRAPPED as exc:
        log.warning("structured call failed (%s): %s", type(exc).__name__, exc)
        raise LLMError(str(exc)) from exc


def set_client(client, which: str | None = None) -> None:
    """Inject a fake client for tests."""
    global _gemini_client, _anthropic_client
    target = (which or provider()).lower()
    if target == "gemini":
        _gemini_client = client
    else:
        _anthropic_client = client

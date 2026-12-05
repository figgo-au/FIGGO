"""One answer, in an exact JSON shape, from the configured chat model.

The listing writer (enhance.py) and the agent's final prompts (agent/final_prompt.py) used
Claude until 5 Dec 2026. There is no Anthropic key, so both now ask the same chat model as
the agent: AGENT_LLM_BASE_URL / AGENT_LLM_API_KEY / AGENT_LLM_MODEL. That is Gemini's free
tier for now and OpenAI later, a settings change only (docs/AGENT_BACKEND_PLAN.md, section 4).

Content is a list of blocks in a neutral shape, turned into the OpenAI format here:

    {"type": "text", "text": "..."}
    {"type": "image", "jpeg": b"..."}          # sent as a data URI

The answer must match a JSON schema (response_format json_schema), so callers never guess
at it. `_send` is the one network call; tests replace it.
"""

from __future__ import annotations

import base64
import json
import logging

import config

log = logging.getLogger(__name__)


class TextAIError(Exception):
    """No usable answer. `kind`: not_configured, unavailable (unreachable, busy, refused
    the key, or an unreadable answer) or declined (the model's safety check)."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


def is_configured() -> bool:
    return bool(config.AGENT_LLM_API_KEY and config.AGENT_LLM_MODEL)


def model_name() -> str:
    return config.AGENT_LLM_MODEL


def _part(block: dict) -> dict:
    if block["type"] == "image":
        uri = "data:image/jpeg;base64," + base64.b64encode(block["jpeg"]).decode("ascii")
        return {"type": "image_url", "image_url": {"url": uri}}
    return {"type": "text", "text": block["text"]}


def build_request(system: str, content: list[dict], schema: dict, name: str) -> dict:
    return {
        "model": config.AGENT_LLM_MODEL,
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": [_part(b) for b in content]}],
        "response_format": {"type": "json_schema",
                            "json_schema": {"name": name, "schema": schema, "strict": True}},
    }


def _send(request: dict):
    """The one network call. Tests replace it."""
    from agent import llm                  # the agent's client: same settings, same key
    return llm._openai_client().chat.completions.create(**request)


def _get(obj, name, default=None):
    return obj.get(name, default) if isinstance(obj, dict) else getattr(obj, name, default)


def _json_in(text: str) -> dict:
    """The answer's JSON. Some models wrap it in a ```json fence despite the schema."""
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[-1].rsplit("```", 1)[0]
    answer = json.loads(text)
    if not isinstance(answer, dict):
        raise ValueError("not a JSON object")
    return answer


def ask_json(system: str, content: list[dict], schema: dict, name: str) -> dict:
    """The model's answer as the dict `schema` describes. Raises TextAIError."""
    if not is_configured():
        raise TextAIError("not_configured", "the AI model isn't set up (AGENT_LLM_*)")
    import openai

    try:
        response = _send(build_request(system, content, schema, name))
    except (openai.AuthenticationError, openai.PermissionDeniedError) as exc:
        log.error("the AI model refused the key: %s", exc)
        raise TextAIError("unavailable", "the API key was rejected") from exc
    except openai.RateLimitError as exc:
        log.warning("the AI model is rate-limiting us: %s", exc)
        raise TextAIError("unavailable", "rate limited") from exc
    except openai.APIStatusError as exc:
        log.error("the AI model answered %s: %s", exc.status_code, exc)
        raise TextAIError("unavailable", f"the AI model answered {exc.status_code}") from exc
    except openai.APIConnectionError as exc:
        log.warning("couldn't reach the AI model: %s", exc)
        raise TextAIError("unavailable", "couldn't reach the AI model") from exc

    choices = _get(response, "choices") or []
    if not choices:
        raise TextAIError("unavailable", "the AI model's answer was empty")
    choice = choices[0]
    message = _get(choice, "message")
    finish = _get(choice, "finish_reason")
    if _get(message, "refusal") or finish == "content_filter":
        log.warning("the AI model declined (%s)", finish)
        raise TextAIError("declined", "the AI model declined")
    text = _get(message, "content")
    if finish == "length" or not text:
        raise TextAIError("unavailable", "the AI model's answer was incomplete")
    try:
        return _json_in(text)
    except ValueError as exc:
        log.error("the AI model's answer wasn't JSON: %s", str(text)[:200])
        raise TextAIError("unavailable", "the AI model's answer was unreadable") from exc

"""A fake chat model for text_ai.ask_json (the listing writer and the agent's final prompts).

It answers in the shape OpenAI's library returns, so the real reading code runs. Answers
come from `answers` in turn (a dict becomes the JSON answer, an Exception is raised);
`finish_reason` and `refusal` can be changed. Every request is kept.
"""

from __future__ import annotations

import json
from types import SimpleNamespace


class FakeModel:
    def __init__(self, *answers):
        self.requests: list[dict] = []
        self.answers: list = list(answers)
        self.finish_reason = "stop"
        self.refusal: str | None = None

    def __call__(self, request: dict):
        self.requests.append(request)
        answer = self.answers[min(len(self.requests), len(self.answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        message = SimpleNamespace(content=json.dumps(answer), refusal=self.refusal)
        return SimpleNamespace(choices=[SimpleNamespace(message=message, finish_reason=self.finish_reason)])

    def _user(self, n: int) -> list[dict]:
        return self.requests[n]["messages"][1]["content"]

    def system(self, n: int = 0) -> str:
        return self.requests[n]["messages"][0]["content"]

    def text_sent(self, n: int = 0) -> str:
        return "\n".join(b["text"] for b in self._user(n) if b["type"] == "text")

    def images_sent(self, n: int = 0) -> list[dict]:
        return [b for b in self._user(n) if b["type"] == "image_url"]

    def last_text(self, n: int) -> str:
        return self._user(n)[-1]["text"]


def connection_error():
    import httpx
    import openai
    return openai.APIConnectionError(request=httpx.Request("POST", "https://example.test/v1/chat/completions"))


def server_error(status: int = 503):
    import httpx
    import openai
    request = httpx.Request("POST", "https://example.test/v1/chat/completions")
    return openai.InternalServerError("overloaded", body=None, response=httpx.Response(status, request=request))

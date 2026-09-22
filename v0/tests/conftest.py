"""Load `.env` for the test session, same as `demo.py` does at runtime.

Without this, the live guardrail tests in `test_agent.py` always skip -- pytest never goes
through `demo.py`, so `ANTHROPIC_API_KEY` would only be visible if it were exported in the
shell, not just sitting in `.env`.
"""

from dotenv import load_dotenv

load_dotenv()


# The suites in `test_agent.py` and `test_report.py` were written against the Anthropic
# SDK's shape (`client.messages.create`, tool_use blocks, its exception tree), so they pin
# the provider rather than following the runtime default. `test_llm.py` covers the Gemini
# path separately. Switching the app's provider must not silently stop exercising these.
import os

import pytest


@pytest.fixture(autouse=True)
def _anthropic_provider(monkeypatch, request):
    if request.node.get_closest_marker("gemini"):
        return
    monkeypatch.setenv("CARETIDE_PROVIDER", "anthropic")

"""Load `.env` for the test session, same as `demo.py` does at runtime.

Without this, the live guardrail tests in `test_agent.py` always skip -- pytest never goes
through `demo.py`, so `ANTHROPIC_API_KEY` would only be visible if it were exported in the
shell, not just sitting in `.env`.
"""

from dotenv import load_dotenv

load_dotenv()

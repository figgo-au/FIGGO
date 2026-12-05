"""Shared test set-up.

No test may reach a real Supabase (accounts, database or file storage), Zernio or Claude,
whatever is in a developer's backend/.env: a suite whose results depend on the machine it
runs on (and that creates real accounts, links real Instagram accounts, or reads a real
business's numbers) is worse than no suite. So every test starts with made-up settings and
network calls that fail loudly. Tests that need one install a fake (`fake_supabase` in
test_signup.py, `supabase` in test_login.py, `table` in test_business.py,
test_connections.py and test_products.py, `fake_zernio` in test_zernio.py and
test_insights_*.py, `fake_storage` in test_photos.py, `claude` in test_enhance.py and
test_agent_final_prompt.py, `openai_api` in test_agent_maker_openai.py, `runware_api` in
test_agent_maker_runware.py, `ScriptedModel` in tests/agent/agent_fakes.py).
"""

from __future__ import annotations

from contextlib import contextmanager

import pytest

import auth
import config
import db
import enhance
import storage
import zernio
from agent import final_prompt as agent_final_prompt
from agent import llm as agent_llm
from agent import maker_openai, maker_runware
from insights import kept, zernio_analytics


@pytest.fixture(autouse=True)
def no_real_supabase(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "https://test-project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "test-anon-key")
    monkeypatch.setattr(config, "APP_URL", "http://localhost:5173")

    def refuse(url, payload, token=None):
        raise AssertionError(f"a test tried to call the real auth service: {url}")

    monkeypatch.setattr(auth, "_send", refuse)


@pytest.fixture(autouse=True)
def no_real_database(monkeypatch):
    monkeypatch.setattr(config, "DATABASE_URL", "postgresql://test-database")

    @contextmanager
    def refuse():
        raise AssertionError("a test tried to use the real database")
        yield

    monkeypatch.setattr(db, "connection", refuse)


@pytest.fixture(autouse=True)
def no_real_zernio(monkeypatch):
    monkeypatch.setattr(config, "ZERNIO_API_KEY", "sk_test")

    def refuse(method, url, **kwargs):
        raise AssertionError(f"a test tried to call the real Zernio: {method} {url}")

    monkeypatch.setattr(zernio, "_send", refuse)
    # The upload to Zernio's storage (publishing) has its own door: refused too.
    monkeypatch.setattr(zernio, "_put", lambda url, data, content_type: refuse("PUT", url))


@pytest.fixture(autouse=True)
def no_real_zernio_insights(monkeypatch):
    # The insights dashboard calls Zernio's analytics through its own client.
    # Nothing kept in memory from an earlier test.
    kept.forget()

    def refuse(method, url, **kwargs):
        raise AssertionError(f"a test tried to call the real Zernio: {method} {url}")

    monkeypatch.setattr(zernio_analytics, "_send", refuse)


@pytest.fixture(autouse=True)
def no_real_storage(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "test-service-key")

    def refuse(method, url, **kwargs):
        raise AssertionError(f"a test tried to call the real file storage: {method} {url}")

    monkeypatch.setattr(storage, "_send", refuse)


@pytest.fixture(autouse=True)
def no_real_publishing(monkeypatch):
    # Every test publishes with DryRun, whatever PUBLISHER says in a developer's .env, and
    # starts with a fresh one (nothing recorded from an earlier test).
    import publishing
    monkeypatch.setattr(config, "PUBLISHER", "dryrun")
    monkeypatch.setattr(publishing, "_dryrun", None)


@pytest.fixture(autouse=True)
def no_real_claude(monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "test-anthropic-key")

    def refuse(**request):
        raise AssertionError("a test tried to call the real Claude")

    monkeypatch.setattr(enhance, "_send", refuse)
    # The agent's final prompts call Claude through their own door: refused too.
    monkeypatch.setattr(agent_final_prompt, "_send", refuse)


@pytest.fixture(autouse=True)
def no_real_image_or_video_models(monkeypatch):
    # The picture and video tools: dry run unless a test picks a tool, test keys, and the
    # network calls refused. Every real call costs money.
    monkeypatch.setattr(config, "AGENT_IMAGE_TOOL", "dryrun")
    monkeypatch.setattr(config, "AGENT_VIDEO_TOOL", "dryrun")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-openai-key")
    monkeypatch.setattr(config, "OPENAI_IMAGE_MODEL", "gpt-image-2.5-flare")
    monkeypatch.setattr(config, "RUNWARE_API_KEY", "test-runware-key")

    def refuse(method, url, **kwargs):
        raise AssertionError(f"a test tried to call a real image or video model: {method} {url}")

    monkeypatch.setattr(maker_openai, "_send", refuse)
    monkeypatch.setattr(maker_runware, "_send", refuse)


@pytest.fixture(autouse=True)
def no_real_chat_model(monkeypatch):
    # The agent's chat model: test settings, and the network call refused. Agent tests
    # script the model's answers instead (tests/agent/agent_fakes.py).
    monkeypatch.setattr(config, "AGENT_LLM_BASE_URL", "")
    monkeypatch.setattr(config, "AGENT_LLM_API_KEY", "test-llm-key")
    monkeypatch.setattr(config, "AGENT_LLM_MODEL", "test-model")

    def refuse(request):
        raise AssertionError("a test tried to call the real chat model")

    monkeypatch.setattr(agent_llm, "_send", refuse)

"""Shared test set-up.

No test may reach a real Supabase or a real Zernio, whatever is in a developer's
backend/.env: a suite whose results depend on the machine it runs on (and that creates real
accounts, or reads a real business's numbers) is worse than no suite. So every test starts
with made-up settings and network calls that fail loudly. Tests that need one install a
fake (`fake_supabase` in test_signup.py, `fake_zernio` in test_insights_*.py).
"""

from __future__ import annotations

import pytest

import auth
import config
from insights import demo, zernio_analytics


@pytest.fixture(autouse=True)
def no_real_supabase(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "https://test-project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "test-anon-key")
    monkeypatch.setattr(config, "APP_URL", "http://localhost:5173")

    def refuse(url, payload, token=None):
        raise AssertionError(f"a test tried to call the real auth service: {url}")

    monkeypatch.setattr(auth, "_send", refuse)


@pytest.fixture(autouse=True)
def no_real_zernio_insights(monkeypatch):
    monkeypatch.setattr(config, "ZERNIO_API_KEY", "sk_test")
    # The demo dashboard's accounts: none unless a test names them, and nothing kept in
    # memory from an earlier test.
    monkeypatch.setattr(config, "INSIGHTS_DEMO_ACCOUNTS", "")
    demo.forget()

    def refuse(method, url, **kwargs):
        raise AssertionError(f"a test tried to call the real Zernio: {method} {url}")

    monkeypatch.setattr(zernio_analytics, "_send", refuse)

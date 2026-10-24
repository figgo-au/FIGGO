"""Shared test set-up.

No test may reach a real Supabase (accounts or database), whatever is in a developer's
backend/.env: a suite whose results depend on the machine it runs on (and that creates real
accounts) is worse than no suite. So every test starts with made-up settings and network
calls that fail loudly. Tests that need one install a fake (`fake_supabase` in
test_signup.py, `supabase` in test_login.py, `table` in test_business.py).
"""

from __future__ import annotations

from contextlib import contextmanager

import pytest

import auth
import config
import db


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

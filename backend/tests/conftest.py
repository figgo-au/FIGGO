"""Shared test set-up.

No test may reach a real Supabase (accounts or database) or a real Zernio, whatever is in
a developer's backend/.env: a suite whose results depend on the machine it runs on (and
that creates real accounts, or links real Instagram accounts) is worse than no suite. So
every test starts with made-up settings and network calls that fail loudly. Tests that
need one of them install a fake (`fake_supabase` in test_signup.py, `fake_zernio` in
test_zernio.py, `table` in test_connections.py).
"""

from __future__ import annotations

from contextlib import contextmanager

import pytest

import auth
import config
import db
import zernio


@pytest.fixture(autouse=True)
def no_real_supabase(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "https://test-project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "test-anon-key")
    monkeypatch.setattr(config, "APP_URL", "http://localhost:5173")

    def refuse(url, payload):
        raise AssertionError(f"a test tried to call the real auth service: {url}")

    monkeypatch.setattr(auth, "_send", refuse)


@pytest.fixture(autouse=True)
def no_real_zernio(monkeypatch):
    monkeypatch.setattr(config, "ZERNIO_API_KEY", "sk_test")

    def refuse(method, url, **kwargs):
        raise AssertionError(f"a test tried to call the real Zernio: {method} {url}")

    monkeypatch.setattr(zernio, "_send", refuse)


@pytest.fixture(autouse=True)
def no_real_database(monkeypatch):
    monkeypatch.setattr(config, "DATABASE_URL", "postgresql://test-database")
    # Nobody is "signed in" unless a test says so (the stand-in until login, FIGG-6).
    monkeypatch.setattr(config, "DEV_BUSINESS_ID", "")

    @contextmanager
    def refuse():
        raise AssertionError("a test tried to use the real database")
        yield

    monkeypatch.setattr(db, "connection", refuse)

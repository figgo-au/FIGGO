"""Shared test set-up.

No test may reach a real Supabase, whatever is in a developer's backend/.env: a suite whose
results depend on the machine it runs on (and that creates real accounts) is worse than no
suite. So every test starts with made-up settings and a network call that fails loudly.
Tests that need Supabase install a fake one (`fake_supabase` in test_signup.py).
"""

from __future__ import annotations

import pytest

import auth
import config


@pytest.fixture(autouse=True)
def no_real_supabase(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "https://test-project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "test-anon-key")
    monkeypatch.setattr(config, "APP_URL", "http://localhost:5173")

    def refuse(url, payload, token=None):
        raise AssertionError(f"a test tried to call the real auth service: {url}")

    monkeypatch.setattr(auth, "_send", refuse)

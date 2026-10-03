"""What a hosted deployment relies on: sign-up confirmation links that come back to the app,
and a switch so only one running copy ever publishes."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

import app as app_module
import auth
import config
import scheduler


@pytest.fixture
def accounts_on(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_JWT_SECRET", "test-secret-long-enough-for-hs256-in-tests")
    monkeypatch.setattr(config, "SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "anon-key")


def test_signup_asks_supabase_to_send_the_confirmation_link_back_to_our_login(accounts_on, monkeypatch):
    seen = []

    def fake_post(url, **kw):
        seen.append(url)
        return httpx.Response(200, json={"user": {"id": "u1"}}, request=httpx.Request("POST", url))

    monkeypatch.setattr(auth.httpx, "post", fake_post)
    monkeypatch.setattr(config, "APP_URL", "https://caretide.example.app")
    r = TestClient(app_module.app).post("/api/auth/signup",
                                        json={"email": "owner@example.com", "password": "long-enough-1"})
    assert r.status_code == 200 and r.json()["confirm_email"] is True
    assert seen[0].endswith("/signup?redirect_to=https%3A%2F%2Fcaretide.example.app%2Flogin")


def test_without_app_url_the_link_comes_back_to_whichever_host_was_used(accounts_on, monkeypatch):
    seen = []
    monkeypatch.setattr(auth, "signup", lambda email, password, redirect_to="": seen.append(redirect_to) or {})
    monkeypatch.setattr(config, "APP_URL", "")
    TestClient(app_module.app).post("/api/auth/signup", json={"email": "owner@example.com", "password": "long-enough-1"})
    assert seen == ["http://testserver/login"]


@pytest.mark.parametrize("enabled, started", [(True, 1), (False, 0)])
def test_only_a_copy_with_the_scheduler_enabled_ever_publishes(monkeypatch, enabled, started):
    starts = []
    monkeypatch.setattr(config, "SCHEDULER_ENABLED", enabled)
    monkeypatch.setattr(scheduler.Scheduler, "start", lambda self: starts.append(1))
    monkeypatch.setattr(scheduler.Scheduler, "stop", lambda self: None)
    with TestClient(app_module.app):
        pass
    assert len(starts) == started

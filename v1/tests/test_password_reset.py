"""Forgotten password: request a reset email, then set a new password from its link.

Supabase is faked here (its two calls are monkeypatched), so these run with or without
credentials. What matters: the request answers the same whether or not the account
exists, the link comes back to our reset page, an expired or forged link is refused
before Supabase is asked anything, and a successful reset signs the owner in.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient

import app as app_module
import auth
import config

SECRET = "test-secret-long-enough-for-hs256-in-tests"
GOOD_PASSWORD = "a-brand-new-password"


@pytest.fixture
def accounts_on(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setattr(config, "APP_URL", "")
    monkeypatch.setattr(auth, "business_for_user", lambda user_id: "biz-1")


@pytest.fixture
def sent(monkeypatch):
    calls = []
    monkeypatch.setattr(auth, "request_password_reset", lambda email, redirect_to: calls.append((email, redirect_to)))
    return calls


@pytest.fixture
def updated(monkeypatch):
    calls = []
    monkeypatch.setattr(auth, "update_password", lambda token, password: calls.append((token, password)))
    return calls


def recovery_token(secret=SECRET, minutes=60):
    claims = {"sub": str(uuid.uuid4()), "aud": "authenticated", "email": "owner@example.com",
              "iss": "https://project.supabase.co/auth/v1",
              "exp": datetime.now(timezone.utc) + timedelta(minutes=minutes)}
    return jwt.encode(claims, secret, algorithm="HS256")


# --- asking for the email ---------------------------------------------------------------

def test_asking_for_a_reset_sends_a_link_back_to_our_reset_page(accounts_on, sent):
    r = TestClient(app_module.app).post("/api/auth/forgot", json={"email": "owner@example.com"})
    assert r.status_code == 200
    assert r.json()["sent"] is True
    assert sent == [("owner@example.com", "http://testserver/reset-password")]


def test_the_link_uses_the_configured_app_address_when_there_is_one(accounts_on, sent, monkeypatch):
    monkeypatch.setattr(config, "APP_URL", "https://app.example.com.au")
    TestClient(app_module.app).post("/api/auth/forgot", json={"email": "owner@example.com"})
    assert sent[0][1] == "https://app.example.com.au/reset-password"


def test_an_upstream_failure_answers_exactly_like_success(accounts_on, monkeypatch):
    """Never reveal whether an email has an account, even through an error."""
    def refuse(email, redirect_to):
        raise auth.AuthError("User not found")
    monkeypatch.setattr(auth, "request_password_reset", refuse)
    client = TestClient(app_module.app)
    r = client.post("/api/auth/forgot", json={"email": "nobody@example.com"})
    assert r.status_code == 200
    assert r.json()["message"] == app_module.RESET_SENT


def test_too_many_emails_says_so(accounts_on, monkeypatch):
    def limited(email, redirect_to):
        raise auth.AuthError("email rate limit exceeded")
    monkeypatch.setattr(auth, "request_password_reset", limited)
    r = TestClient(app_module.app).post("/api/auth/forgot", json={"email": "owner@example.com"})
    assert r.status_code == 429
    assert "try again" in r.json()["detail"].lower()


def test_a_reset_request_needs_a_real_email_address(accounts_on, sent):
    r = TestClient(app_module.app).post("/api/auth/forgot", json={"email": "not-an-email"})
    assert r.status_code == 422
    assert sent == []


# --- setting the new password -------------------------------------------------------------

def test_a_valid_link_sets_the_password_and_signs_you_in(accounts_on, updated):
    token = recovery_token()
    client = TestClient(app_module.app)
    r = client.post("/api/auth/reset", json={"access_token": token, "refresh_token": "rt-1",
                                             "password": GOOD_PASSWORD})
    assert r.status_code == 200
    assert r.json() == {"signed_in": True, "needs_onboarding": False}
    assert updated == [(token, GOOD_PASSWORD)]
    assert client.cookies.get(config.SESSION_COOKIE) == token
    assert client.cookies.get(config.REFRESH_COOKIE) == "rt-1"


@pytest.mark.parametrize("token", [
    recovery_token(minutes=-5),                     # expired
    recovery_token(secret="forged-" + SECRET),      # not signed by the project
    "not.a.token",                                   # garbage
])
def test_an_expired_or_forged_link_is_refused_before_supabase_is_asked(accounts_on, updated, token):
    r = TestClient(app_module.app).post("/api/auth/reset", json={"access_token": token, "password": GOOD_PASSWORD})
    assert r.status_code == 400
    assert "expired" in r.json()["detail"]
    assert updated == []


def test_supabase_refusing_the_new_password_is_shown(accounts_on, monkeypatch):
    def refuse(token, password):
        raise auth.AuthError("New password should be different from the old password.")
    monkeypatch.setattr(auth, "update_password", refuse)
    r = TestClient(app_module.app).post("/api/auth/reset", json={"access_token": recovery_token(), "password": GOOD_PASSWORD})
    assert r.status_code == 400
    assert "different" in r.json()["detail"]


def test_a_short_password_is_refused_before_anything_else(accounts_on, updated):
    r = TestClient(app_module.app).post("/api/auth/reset", json={"access_token": recovery_token(), "password": "short"})
    assert r.status_code == 422
    assert updated == []


def test_both_endpoints_work_while_signed_out():
    assert auth.is_public("/api/auth/forgot")
    assert auth.is_public("/api/auth/reset")
    assert auth.is_public("/forgot-password")
    assert auth.is_public("/reset-password")

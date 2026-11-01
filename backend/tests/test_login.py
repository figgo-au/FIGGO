"""Logging in and out (FIGG-6): /api/auth/login, /api/auth/me, /api/auth/logout.

Supabase is replaced by a FAKE that keeps a few sessions in memory and answers the way the
real one does (shapes from Supabase's auth API). The real service has not been called by
these tests.
"""

from __future__ import annotations

import logging

import httpx
import pytest
from fastapi.testclient import TestClient

import app as app_module
import auth

EMAIL, PASSWORD = "priya@example.com", "correct-horse-1"
USER = {"id": "11111111-2222-3333-4444-555555555555", "email": EMAIL,
        "user_metadata": {"full_name": "Priya Sharma"}}


class FakeSupabase:
    """Stands in for Supabase's auth API: one account, sessions in memory. Set
    `unconfirmed` for an account whose email isn't confirmed yet, or `fail` to an
    exception to simulate the network failing."""

    def __init__(self):
        self.calls: list[tuple[str, dict | None, str | None]] = []
        self.live_tokens: set[str] = set()      # access tokens Supabase still accepts
        self.refresh_tokens: set[str] = set()
        self.unconfirmed = False
        self.fail: Exception | None = None
        self._n = 0

    def _session(self):
        self._n += 1
        access, refresh = f"access-{self._n}", f"refresh-{self._n}"
        self.live_tokens.add(access)
        self.refresh_tokens.add(refresh)
        return httpx.Response(200, json={"access_token": access, "refresh_token": refresh,
                                         "expires_in": 3600, "token_type": "bearer",
                                         "user": USER})

    def __call__(self, url, payload, token=None):
        self.calls.append((url, payload, token))
        if self.fail:
            raise self.fail
        path = url.split("/auth/v1", 1)[1]
        if path == "/token?grant_type=password":
            if payload != {"email": EMAIL, "password": PASSWORD}:
                return httpx.Response(400, json={"code": 400, "error_code": "invalid_credentials",
                                                 "msg": "Invalid login credentials"})
            if self.unconfirmed:
                return httpx.Response(400, json={"code": 400, "error_code": "email_not_confirmed",
                                                 "msg": "Email not confirmed"})
            return self._session()
        if path == "/token?grant_type=refresh_token":
            if payload["refresh_token"] not in self.refresh_tokens:
                return httpx.Response(400, json={"code": 400, "error_code": "refresh_token_not_found",
                                                 "msg": "Invalid Refresh Token: Refresh Token Not Found"})
            self.refresh_tokens.discard(payload["refresh_token"])     # each one works once
            return self._session()
        if path == "/user":
            if token not in self.live_tokens:
                return httpx.Response(403, json={"code": 403, "error_code": "bad_jwt",
                                                 "msg": "invalid JWT: token is expired"})
            return httpx.Response(200, json=USER)
        if path == "/logout?scope=local":
            self.live_tokens.discard(token)
            self.refresh_tokens.clear()
            return httpx.Response(204)
        return httpx.Response(404, json={"msg": "not found"})


@pytest.fixture
def supabase(monkeypatch) -> FakeSupabase:
    fake = FakeSupabase()
    monkeypatch.setattr(auth, "_send", fake)
    return fake


@pytest.fixture
def client(supabase) -> TestClient:
    return TestClient(app_module.app)


def log_in(client, email=EMAIL, password=PASSWORD):
    return client.post("/api/auth/login", json={"email": email, "password": password})


# --- Scenario 1: logging in ----------------------------------------------------------------

def test_logging_in_sets_the_session_and_says_who_you_are(client):
    r = log_in(client)
    assert r.status_code == 200
    assert r.json() == {"email": EMAIL, "name": "Priya Sharma"}
    assert client.get("/api/auth/me").json() == {"email": EMAIL, "name": "Priya Sharma"}


def test_the_session_is_in_httponly_cookies_and_never_in_the_answer(client):
    r = log_in(client)
    cookies = r.headers.get_list("set-cookie")
    assert any(c.startswith("figgo_session=") for c in cookies)
    assert any(c.startswith("figgo_refresh=") for c in cookies)
    assert all("HttpOnly" in c and "SameSite=lax" in c for c in cookies)
    assert "access-" not in r.text and "refresh-" not in r.text


def test_cookies_are_https_only_once_the_app_is_on_https(client, monkeypatch):
    monkeypatch.setattr(app_module.config, "APP_URL", "https://app.figgo.com.au")
    assert all("Secure" in c for c in log_in(client).headers.get_list("set-cookie"))


# --- Scenario 2: wrong details ---------------------------------------------------------------

def test_a_wrong_password_gets_a_plain_message(client):
    r = log_in(client, password="wrong-password")
    assert r.status_code == 400
    assert r.json()["detail"] == app_module.WRONG_LOGIN
    assert client.get("/api/auth/me").status_code == 401


def test_an_unknown_email_gets_the_same_message_as_a_wrong_password(client):
    unknown = log_in(client, email="nobody@example.com")
    wrong = log_in(client, password="wrong-password")
    assert unknown.status_code == wrong.status_code == 400
    assert unknown.json() == wrong.json()


def test_an_unconfirmed_email_is_told_to_confirm_it(client, supabase):
    supabase.unconfirmed = True
    r = log_in(client)
    assert r.status_code == 403
    assert "Confirm your email" in r.json()["detail"]


def test_you_can_retry_after_a_wrong_password(client):
    log_in(client, password="wrong-password")
    assert log_in(client).status_code == 200


# --- Scenario 3: missing fields ----------------------------------------------------------------

@pytest.mark.parametrize("body", [
    {"email": EMAIL}, {"password": PASSWORD}, {"email": "", "password": PASSWORD},
    {"email": EMAIL, "password": ""}, {"email": "not-an-email", "password": PASSWORD}])
def test_missing_or_bad_fields_are_refused_before_supabase_is_asked(client, supabase, body):
    assert client.post("/api/auth/login", json=body).status_code == 422
    assert supabase.calls == []


# --- Staying logged in ---------------------------------------------------------------------------

def test_nobody_logged_in_is_refused(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert r.json()["detail"] == "Log in first."


def test_an_expired_session_is_renewed_with_the_refresh_cookie(client, supabase):
    log_in(client)
    supabase.live_tokens.clear()                        # the hour is up
    r = client.get("/api/auth/me")
    assert r.status_code == 200
    assert any(c.startswith("figgo_session=access-2") for c in r.headers.get_list("set-cookie"))
    assert client.get("/api/auth/me").status_code == 200


def test_without_a_working_refresh_cookie_you_must_log_in_again(client, supabase):
    log_in(client)
    supabase.live_tokens.clear()
    supabase.refresh_tokens.clear()
    assert client.get("/api/auth/me").status_code == 401


def test_a_made_up_cookie_is_not_a_session(client):
    client.cookies.set("figgo_session", "made-up")
    assert client.get("/api/auth/me").status_code == 401


# --- Scenario 7: logging out -----------------------------------------------------------------------

def test_logging_out_ends_the_session_at_supabase_and_clears_the_cookies(client, supabase):
    log_in(client)
    stolen = client.cookies.get("figgo_session")
    r = client.post("/api/auth/logout")
    assert r.status_code == 200
    assert client.get("/api/auth/me").status_code == 401
    # Even a copy of the old cookie no longer works: Supabase ended the session.
    assert stolen not in supabase.live_tokens


def test_logging_out_when_not_logged_in_is_fine(client):
    assert client.post("/api/auth/logout").status_code == 200


def test_logging_out_still_clears_cookies_if_supabase_is_down(client, supabase):
    log_in(client)
    supabase.fail = httpx.ConnectError("down")
    assert client.post("/api/auth/logout").status_code == 200
    assert client.cookies.get("figgo_session") is None


# --- When Supabase isn't there ---------------------------------------------------------------------

def test_supabase_unreachable_at_login_says_try_again(client, supabase):
    supabase.fail = httpx.ConnectError("refused")
    r = log_in(client)
    assert r.status_code == 503
    assert "try again" in r.json()["detail"]


def test_without_supabase_settings_login_says_so(client, supabase, monkeypatch):
    monkeypatch.setattr(app_module.config, "SUPABASE_ANON_KEY", "")
    assert log_in(client).status_code == 503
    assert supabase.calls == []


# --- Privacy and the page ------------------------------------------------------------------------------

def test_the_password_never_reaches_the_logs(client, supabase, caplog):
    caplog.set_level(logging.DEBUG)
    log_in(client, password="a-secret-password")
    supabase.fail = httpx.ConnectError("down")
    log_in(client, password="a-secret-password")
    assert "a-secret-password" not in caplog.text


def test_the_login_page_is_served(client, tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<!doctype html><title>FIGGO</title>")
    monkeypatch.setattr(app_module, "FRONTEND", tmp_path)
    assert client.get("/login").status_code == 200

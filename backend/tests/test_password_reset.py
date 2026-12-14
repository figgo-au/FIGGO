"""A forgotten password (FIGG-6): /api/auth/forgot-password and /api/auth/reset-password.

Supabase is replaced by a FAKE that records what it was sent and answers the way the real
one does (shapes from Supabase's auth API). These tests never call the real service.
"""

from __future__ import annotations

import logging

import httpx
import pytest
from fastapi.testclient import TestClient

import app as app_module
import auth
import config

EMAIL = "priya@example.com"
LINK_TOKEN = "token-from-the-emailed-link"
NEW_PASSWORD = "a-brand-new-password"


class FakeSupabase:
    """Stands in for Supabase's /recover, /user and /logout. Set `answers[path]` to a
    (status, body) to choose an answer, or `fail` to an exception for a network failure."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict | None, str | None]] = []
        self.answers: dict[str, tuple[int, dict]] = {}
        self.fail: Exception | None = None

    def __call__(self, url, payload, token=None, method="POST"):
        path = url.split("/auth/v1", 1)[1]
        self.calls.append((method, path, payload, token))
        if self.fail:
            raise self.fail
        status, body = self.answers.get(path.split("?")[0], (200, {}))
        if status == 204:
            return httpx.Response(204)
        return httpx.Response(status, json=body)


@pytest.fixture
def supabase(monkeypatch) -> FakeSupabase:
    fake = FakeSupabase()
    monkeypatch.setattr(auth, "_send", fake)
    return fake


@pytest.fixture
def client() -> TestClient:
    return TestClient(app_module.app)


def reset(client, **change):
    return client.post("/api/auth/reset-password",
                       json={"token": LINK_TOKEN, "password": NEW_PASSWORD, **change})


# --- asking for the email ---------------------------------------------------------------

def test_asking_for_a_link_emails_it_and_says_to_check_email(client, supabase):
    r = client.post("/api/auth/forgot-password", json={"email": EMAIL})
    assert r.status_code == 200
    assert r.json() == {"message": app_module.RESET_SENT}
    method, path, payload, _ = supabase.calls[0]
    assert (method, payload) == ("POST", {"email": EMAIL})
    # The link brings the person to the reset page, from the APP_URL setting.
    assert path == "/recover?redirect_to=http%3A%2F%2Flocalhost%3A5173%2Freset-password"


def test_the_request_address_never_decides_where_the_link_goes(client, supabase):
    client.post("/api/auth/forgot-password", json={"email": EMAIL},
                headers={"Host": "evil.example.com"})
    assert "evil" not in supabase.calls[0][1]


def test_without_app_url_supabase_uses_its_own_site_url(client, supabase, monkeypatch):
    monkeypatch.setattr(config, "APP_URL", "")
    client.post("/api/auth/forgot-password", json={"email": EMAIL})
    assert supabase.calls[0][1] == "/recover"


def test_asking_again_within_a_minute_gets_the_same_answer(client, supabase):
    supabase.answers["/recover"] = (429, {"code": 429, "error_code": "over_email_send_rate_limit",
                                          "msg": "For security purposes, you can only request this after 41 seconds."})
    r = client.post("/api/auth/forgot-password", json={"email": EMAIL})
    assert r.status_code == 200
    assert r.json() == {"message": app_module.RESET_SENT}


def test_too_many_emails_overall_says_to_wait(client, supabase):
    supabase.answers["/recover"] = (429, {"code": 429, "error_code": "over_email_send_rate_limit",
                                          "msg": "email rate limit exceeded"})
    r = client.post("/api/auth/forgot-password", json={"email": EMAIL})
    assert r.status_code == 429
    assert "wait" in r.json()["detail"]


@pytest.mark.parametrize("email", ["", "not-an-email", "a@b"])
def test_a_bad_email_is_refused_before_supabase_is_asked(client, supabase, email):
    r = client.post("/api/auth/forgot-password", json={"email": email})
    assert r.status_code == 422
    assert supabase.calls == []


def test_supabase_unreachable_says_try_again_soon(client, supabase):
    supabase.fail = httpx.ConnectError("down")
    r = client.post("/api/auth/forgot-password", json={"email": EMAIL})
    assert r.status_code == 503


# --- choosing the new password ----------------------------------------------------------

def test_a_new_password_is_set_and_every_session_ends(client, supabase):
    supabase.answers["/logout"] = (204, {})
    r = reset(client)
    assert r.status_code == 200
    assert "Log in" in r.json()["message"]
    assert supabase.calls[0] == ("PUT", "/user", {"password": NEW_PASSWORD}, LINK_TOKEN)
    # Everywhere, not only this browser: anyone else who was logged in is out.
    assert supabase.calls[1] == ("POST", "/logout?scope=global", {}, LINK_TOKEN)


def test_after_a_reset_this_browser_is_logged_out_and_no_token_is_returned(client, supabase):
    r = reset(client)
    assert LINK_TOKEN not in r.text
    cookies = r.headers.get_list("set-cookie")
    assert cookies, "expected the session cookies to be removed"
    assert all("Max-Age=0" in c or "expires=" in c.lower() for c in cookies)


def test_an_expired_or_used_link_says_to_ask_for_a_new_one(client, supabase):
    supabase.answers["/user"] = (403, {"code": 403, "error_code": "bad_jwt",
                                       "msg": "invalid JWT: unable to parse or verify signature, "
                                              "token has invalid claims: token is expired"})
    r = reset(client)
    assert r.status_code == 400
    assert r.json()["detail"] == app_module.LINK_EXPIRED
    assert len(supabase.calls) == 1                      # no logout with a dead token


def test_the_same_password_as_before_says_why_against_the_password_field(client, supabase):
    supabase.answers["/user"] = (422, {"code": 422, "error_code": "same_password",
                                       "msg": "New password should be different from the old password."})
    r = reset(client)
    assert r.status_code == 400
    assert r.json()["detail"] == {"field": "password",
                                  "message": "New password should be different from the old password."}


@pytest.mark.parametrize("change", [
    {"password": "short"},
    {"password": "x" * 73},                              # over bcrypt's 72 bytes
    {"token": ""},
    {"token": "x" * 4001},
])
def test_a_bad_request_is_refused_before_supabase_is_asked(client, supabase, change):
    r = reset(client, **change)
    assert r.status_code == 422
    assert supabase.calls == []


def test_supabase_unreachable_while_resetting_says_try_again_soon(client, supabase):
    supabase.fail = httpx.ConnectError("down")
    r = reset(client)
    assert r.status_code == 503


def test_the_password_and_the_token_never_reach_the_logs(client, supabase, caplog):
    caplog.set_level(logging.DEBUG)
    supabase.answers["/user"] = (400, {"msg": "something went wrong"})
    reset(client)
    supabase.fail = httpx.ConnectError("down")
    reset(client)
    assert caplog.records, "expected the failures to be logged"
    assert NEW_PASSWORD not in caplog.text
    assert LINK_TOKEN not in caplog.text


def test_without_supabase_settings_the_server_says_so(client, supabase, monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_URL", "")
    assert client.post("/api/auth/forgot-password", json={"email": EMAIL}).status_code == 503
    assert reset(client).status_code == 503
    assert supabase.calls == []


# --- the pages --------------------------------------------------------------------------

@pytest.mark.parametrize("page", ["/forgot-password", "/reset-password"])
def test_the_pages_are_served(client, tmp_path, monkeypatch, page):
    (tmp_path / "index.html").write_text("<!doctype html><title>FIGGO</title>")
    monkeypatch.setattr(app_module, "FRONTEND", tmp_path)
    r = client.get(page)
    assert r.status_code == 200 and "<title>FIGGO</title>" in r.text

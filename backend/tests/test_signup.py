"""Sign-up: POST /api/auth/signup.

Supabase is replaced by a FAKE (a mock) that records what it was sent and answers the way
the real one does. The real service is checked by hand against the development project;
see the pull request.
"""

from __future__ import annotations

import logging

import httpx
import pytest
from fastapi.testclient import TestClient

import app as app_module
import auth
import config

GOOD = {"name": "Priya Sharma", "email": "priya@example.com", "password": "correct-horse-1"}


class FakeSupabase:
    """Stands in for Supabase's /auth/v1/signup. Set `status` and `body` to choose its
    answer, or `fail` to an exception to simulate the network failing."""

    def __init__(self):
        self.calls: list[tuple[str, dict]] = []
        self.status = 200
        # What Supabase returns with "Confirm email" on: the user, and no session. A new
        # account has one sign-in method, its email.
        self.body: object = {"id": "11111111-2222-3333-4444-555555555555",
                             "email": GOOD["email"], "confirmation_sent_at": "2026-10-18T00:00:00Z",
                             "identities": [{"provider": "email"}]}
        self.fail: Exception | None = None

    def __call__(self, url, payload):
        self.calls.append((url, payload))
        if self.fail:
            raise self.fail
        return httpx.Response(self.status, json=self.body)


@pytest.fixture
def fake_supabase(monkeypatch) -> FakeSupabase:
    fake = FakeSupabase()
    monkeypatch.setattr(auth, "_send", fake)
    return fake


@pytest.fixture
def client() -> TestClient:
    return TestClient(app_module.app)


# --- success ---------------------------------------------------------------------------

def test_a_valid_sign_up_creates_the_account_and_asks_to_check_email(client, fake_supabase):
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 200
    assert r.json() == {"confirm_email": True, "message": app_module.CHECK_EMAIL}

    url, payload = fake_supabase.calls[0]
    assert payload == {"email": "priya@example.com", "password": "correct-horse-1",
                       "data": {"full_name": "Priya Sharma"}}
    # The confirmation link comes back to the app's login page, from the APP_URL setting.
    assert url == ("https://test-project.supabase.co/auth/v1/signup"
                   "?redirect_to=http%3A%2F%2Flocalhost%3A5173%2Flogin")


def test_the_name_is_trimmed(client, fake_supabase):
    client.post("/api/auth/signup", json={**GOOD, "name": "  Priya Sharma  "})
    assert fake_supabase.calls[0][1]["data"] == {"full_name": "Priya Sharma"}


def test_without_app_url_supabase_uses_its_own_site_url(client, fake_supabase, monkeypatch):
    monkeypatch.setattr(config, "APP_URL", "")
    client.post("/api/auth/signup", json=GOOD)
    assert fake_supabase.calls[0][0] == "https://test-project.supabase.co/auth/v1/signup"


def test_the_request_address_never_decides_where_email_links_go(client, fake_supabase):
    client.post("/api/auth/signup", json=GOOD, headers={"Host": "evil.example.com"})
    assert "evil" not in fake_supabase.calls[0][0]


def test_the_answer_never_contains_a_token(client, fake_supabase):
    # With "Confirm email" off, Supabase hands back a live session. We must not pass it on.
    fake_supabase.body = {"access_token": "secret-token", "refresh_token": "secret-refresh",
                          "user": {"id": "x"}}
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 200
    assert r.json()["confirm_email"] is False
    assert "secret" not in r.text
    assert "set-cookie" not in r.headers


# --- an email that already has an account -----------------------------------------------

def test_an_email_with_an_account_is_told_so_against_the_email_field(client, fake_supabase):
    # Supabase's answer with "Confirm email" on: a made-up user with no sign-in methods.
    fake_supabase.body = {"id": "99999999-0000-0000-0000-000000000000", "email": GOOD["email"],
                          "identities": []}
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 409
    assert r.json()["detail"] == {"field": "email", "message": app_module.EMAIL_TAKEN}


def test_with_confirm_email_off_an_email_with_an_account_is_told_so_too(client, fake_supabase):
    fake_supabase.status = 422
    fake_supabase.body = {"code": 422, "error_code": "user_already_exists",
                          "msg": "User already registered"}
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 409
    assert r.json()["detail"] == {"field": "email", "message": app_module.EMAIL_TAKEN}


def test_an_account_that_never_confirmed_is_sent_a_new_link(client, fake_supabase):
    # Supabase answers with the real, unconfirmed user and emails a new link.
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 200
    assert r.json() == {"confirm_email": True, "message": app_module.CHECK_EMAIL}


def test_signing_up_again_within_a_minute_gets_the_same_answer_as_a_new_email(client, fake_supabase):
    # The real service's answer to a repeat inside its 60-second window, captured 18 Oct.
    # Answering "too many attempts" here (as the first version did) told a stranger that
    # this address had signed up in the last minute, while a new address got "check email".
    fake_supabase.status = 429
    fake_supabase.body = {"code": 429, "error_code": "over_email_send_rate_limit",
                          "msg": "For security purposes, you can only request this after 39 seconds."}
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 200
    assert r.json() == {"confirm_email": True, "message": app_module.CHECK_EMAIL}


# --- the server checks every field itself -------------------------------------------------

@pytest.mark.parametrize("change", [
    {"name": ""},
    {"name": "   "},                                  # only spaces is empty once trimmed
    {"name": "x" * 101},
    {"email": "not-an-email"},
    {"email": "priya@"},
    {"email": ""},
    {"password": "short1"},                           # under 8 characters
    {"password": "x" * 73},                           # over Supabase's 72-byte limit
    {"password": "🔑" * 19},                           # 19 characters but 76 bytes
])
def test_invalid_fields_are_refused_before_supabase_is_asked(client, fake_supabase, change):
    r = client.post("/api/auth/signup", json={**GOOD, **change})
    assert r.status_code == 422
    assert fake_supabase.calls == []


@pytest.mark.parametrize("missing", ["name", "email", "password"])
def test_every_field_is_required(client, fake_supabase, missing):
    body = {k: v for k, v in GOOD.items() if k != missing}
    assert client.post("/api/auth/signup", json=body).status_code == 422
    assert fake_supabase.calls == []


def test_a_password_of_exactly_72_bytes_is_accepted(client, fake_supabase):
    assert client.post("/api/auth/signup", json={**GOOD, "password": "x" * 72}).status_code == 200


# --- when Supabase says no, or isn't there --------------------------------------------------

def test_too_many_attempts_says_to_wait(client, fake_supabase):
    fake_supabase.status = 429
    fake_supabase.body = {"code": 429, "error_code": "over_email_send_rate_limit",
                          "msg": "email rate limit exceeded"}
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 429
    assert "try again" in r.json()["detail"]


def test_a_password_supabase_rejects_says_why_against_the_password_field(client, fake_supabase):
    fake_supabase.status = 422
    fake_supabase.body = {"code": 422, "error_code": "weak_password",
                          "msg": "Password should contain at least one number."}
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 400
    assert r.json()["detail"] == {"field": "password",
                                  "message": "Password should contain at least one number."}


def test_supabases_too_long_answer_is_treated_as_a_password_problem(client, fake_supabase):
    # The real service's answer, captured 18 Oct. Our own check stops such passwords first;
    # this guards the mapping in case Supabase's rules change.
    fake_supabase.status = 400
    fake_supabase.body = {"code": 400, "error_code": "validation_failed",
                          "msg": "Password cannot be longer than 72 characters"}
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 400
    assert r.json()["detail"]["field"] == "password"


def test_any_other_refusal_gets_a_plain_message(client, fake_supabase):
    fake_supabase.status = 400
    fake_supabase.body = {"code": 400, "error_code": "signup_disabled",
                          "msg": "Signups not allowed for this instance"}
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 400
    assert "couldn't create your account" in r.json()["detail"]
    assert "instance" not in r.text                    # Supabase's wording stays inside


@pytest.mark.parametrize("failure", [
    httpx.ConnectError("connection refused"),
    httpx.ReadTimeout("timed out"),
])
def test_supabase_unreachable_says_try_again_soon(client, fake_supabase, failure):
    fake_supabase.fail = failure
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 503
    assert "try again" in r.json()["detail"]
    assert "refused" not in r.text and "timed out" not in r.text


def test_supabase_failing_on_its_side_says_try_again_soon(client, fake_supabase):
    fake_supabase.status = 500
    fake_supabase.body = {"msg": "internal error"}
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 503


def test_an_unreadable_answer_from_supabase_is_handled(client, monkeypatch):
    monkeypatch.setattr(auth, "_send", lambda url, payload: httpx.Response(200, text="<html>"))
    assert client.post("/api/auth/signup", json=GOOD).status_code == 503


def test_without_supabase_settings_the_server_says_so(client, fake_supabase, monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "")
    r = client.post("/api/auth/signup", json=GOOD)
    assert r.status_code == 503
    assert fake_supabase.calls == []


# --- privacy ---------------------------------------------------------------------------

def test_the_password_never_reaches_the_logs(client, fake_supabase, caplog):
    caplog.set_level(logging.DEBUG)
    fake_supabase.status = 400
    fake_supabase.body = {"msg": "something went wrong"}
    client.post("/api/auth/signup", json=GOOD)
    fake_supabase.fail = httpx.ConnectError("down")
    client.post("/api/auth/signup", json=GOOD)
    assert caplog.records, "expected the failures to be logged"
    assert GOOD["password"] not in caplog.text


# --- the page itself ----------------------------------------------------------------------

def test_the_sign_up_page_is_served(client, tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<!doctype html><title>FIGGO</title>")
    monkeypatch.setattr(app_module, "FRONTEND", tmp_path)
    r = client.get("/signup")
    assert r.status_code == 200 and "<title>FIGGO</title>" in r.text

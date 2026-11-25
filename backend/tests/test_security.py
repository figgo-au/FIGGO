"""Session cookies on every answer, other websites refused, https off this computer (M2).

Supabase is the FAKE from test_login.py (sessions in memory; each refresh token works once,
like the real one). No real service is called.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient

import app as app_module
import config
import security
from test_login import FakeSupabase, log_in


@pytest.fixture
def supabase(monkeypatch) -> FakeSupabase:
    import auth
    fake = FakeSupabase()
    monkeypatch.setattr(auth, "_send", fake)
    return fake


@pytest.fixture
def client(supabase) -> TestClient:
    return TestClient(app_module.app)


def routes_like_business_setup() -> FastAPI:
    """The same log-in check and middleware as the real app, with two routes shaped like the
    ones business set-up brings: one answers with a redirect (the return from Instagram),
    one refuses after the log-in check (409 "Set up your business first.")."""
    small = FastAPI()
    small.middleware("http")(security.middleware)

    @small.get("/api/redirect")
    def redirect(user: app_module.User):
        return RedirectResponse("/settings/connections", status_code=303)

    @small.get("/api/not-set-up")
    def not_set_up(user: app_module.User):
        raise HTTPException(409, "Set up your business first.")

    return small


@pytest.fixture
def small(supabase) -> TestClient:
    return TestClient(routes_like_business_setup(), follow_redirects=False)


def cookies_set(response) -> dict[str, str]:
    """The cookies an answer sets: name -> the whole Set-Cookie line."""
    return {line.split("=", 1)[0]: line for line in response.headers.get_list("set-cookie")}


def removed(line: str) -> bool:
    return 'Max-Age=0' in line or "expires=Thu, 01 Jan 1970" in line


def logged_in_then_expired(client_: TestClient, supabase: FakeSupabase) -> None:
    """Log in (through the real app), then let the access token expire at Supabase."""
    r = log_in(TestClient(app_module.app))
    for name in (security.SESSION_COOKIE, security.REFRESH_COOKIE):
        client_.cookies.set(name, r.cookies[name])
    supabase.live_tokens.clear()


# --- 1. A renewed session reaches the browser, whatever the answer ---------------------------

def test_a_session_renewed_during_a_redirect_keeps_its_new_cookies(small, supabase):
    logged_in_then_expired(small, supabase)
    r = small.get("/api/redirect")
    assert r.status_code == 303
    sent = cookies_set(r)
    assert sent[security.SESSION_COOKIE].startswith("figgo_session=access-2")
    assert sent[security.REFRESH_COOKIE].startswith("figgo_refresh=refresh-2")


def test_a_session_renewed_before_an_error_keeps_its_new_cookies(small, supabase):
    logged_in_then_expired(small, supabase)
    r = small.get("/api/not-set-up")
    assert r.status_code == 409
    assert cookies_set(r)[security.REFRESH_COOKIE].startswith("figgo_refresh=refresh-2")


def test_after_that_the_person_is_still_logged_in(small, supabase):
    # The real failure: Supabase swaps each refresh token for a new one. If the browser kept
    # the old one, the next renewal failed and the person was logged out.
    logged_in_then_expired(small, supabase)
    small.get("/api/not-set-up")                  # renews; the client keeps the new cookies
    supabase.live_tokens.clear()                  # an hour later
    assert small.get("/api/not-set-up").status_code == 409       # logged in, not 401


def test_the_new_cookies_keep_their_protections(small, supabase):
    logged_in_then_expired(small, supabase)
    for line in cookies_set(small.get("/api/redirect")).values():
        assert "HttpOnly" in line and "SameSite=lax" in line and "Path=/" in line


# --- 2. Cookies that no longer work are removed --------------------------------------------

def test_a_dead_refresh_cookie_is_removed_with_the_401(small, supabase):
    logged_in_then_expired(small, supabase)
    supabase.refresh_tokens.clear()               # logged out elsewhere, or 30 days passed
    r = small.get("/api/not-set-up")
    assert r.status_code == 401
    sent = cookies_set(r)
    assert removed(sent[security.SESSION_COOKIE]) and removed(sent[security.REFRESH_COOKIE])


def test_a_made_up_session_cookie_is_removed(client):
    client.cookies.set(security.SESSION_COOKIE, "made-up")
    r = client.get("/api/auth/me")
    assert r.status_code == 401
    assert removed(cookies_set(r)[security.SESSION_COOKIE])


def test_nobody_logged_in_gets_a_401_and_no_cookies(client):
    r = client.get("/api/auth/me")
    assert r.status_code == 401 and "set-cookie" not in r.headers


def test_cookies_are_kept_when_supabase_cant_be_reached(small, supabase):
    # Not the person's fault: they are still logged in once Supabase is back.
    import httpx
    logged_in_then_expired(small, supabase)
    supabase.fail = httpx.ConnectError("down")
    r = small.get("/api/not-set-up")
    assert r.status_code == 503 and "set-cookie" not in r.headers


def test_cookies_are_kept_when_only_the_renewal_cant_reach_supabase(small, supabase, monkeypatch):
    # Supabase says the access token has expired, then can't be reached for the renewal:
    # the refresh cookie may still be good, so it must not be thrown away.
    import auth
    import httpx
    logged_in_then_expired(small, supabase)

    def renewal_down(url, payload, token=None):
        if "grant_type=refresh_token" in url:
            raise httpx.ConnectError("down")
        return supabase(url, payload, token)

    monkeypatch.setattr(auth, "_send", renewal_down)
    r = small.get("/api/not-set-up")
    assert r.status_code == 503 and "set-cookie" not in r.headers


# --- 3. Requests from other websites -------------------------------------------------------

@pytest.mark.parametrize("headers", [
    {"Origin": "https://evil.example"},
    {"Origin": "null"},
    {"Sec-Fetch-Site": "cross-site"},
    {"Origin": "http://testserver.evil.example"},
])
def test_another_website_cant_log_you_out(client, supabase, headers):
    log_in(client)
    asked = len(supabase.calls)
    r = client.post("/api/auth/logout", headers=headers)
    assert r.status_code == 403 and r.json()["detail"] == security.FROM_ANOTHER_SITE
    assert len(supabase.calls) == asked           # Supabase was never asked
    assert client.get("/api/auth/me").status_code == 200        # still logged in


def test_another_website_cant_log_you_in_as_someone_else(client, supabase):
    r = client.post("/api/auth/login", json={"email": "priya@example.com", "password": "correct-horse-1"},
                    headers={"Origin": "https://evil.example"})
    assert r.status_code == 403 and "set-cookie" not in r.headers and supabase.calls == []


@pytest.mark.parametrize("headers", [
    {"Origin": "http://testserver"},                       # the page this server served
    {"Origin": "http://localhost:5173"},                   # APP_URL (Vite's page in development)
    {"Sec-Fetch-Site": "same-origin", "Origin": "http://testserver"},
    {},                                                    # no Origin: not a browser page
])
def test_this_site_and_non_browsers_may_log_out(client, headers):
    log_in(client)
    assert client.post("/api/auth/logout", headers=headers).status_code == 200


def test_reading_is_never_refused_by_origin(client):
    # GETs change nothing (and the pages must load from links on other sites).
    assert client.get("/api/health", headers={"Origin": "https://evil.example"}).status_code == 200


# --- 4. https off this computer ----------------------------------------------------------

@pytest.mark.parametrize("url", ["https://app.figgo.com.au", "http://localhost:5173",
                                 "http://127.0.0.1:8000", ""])
def test_these_app_addresses_are_fine(url):
    security.check_app_url(url)


@pytest.mark.parametrize("url", ["http://app.figgo.com.au", "http://192.168.1.20:8000",
                                 "https://", "app.figgo.com.au"])
def test_the_server_refuses_to_start_without_https_elsewhere(url):
    with pytest.raises(RuntimeError, match="APP_URL must start with https://"):
        security.check_app_url(url)


def test_the_check_runs_when_the_server_starts(monkeypatch):
    monkeypatch.setattr(config, "APP_URL", "http://app.figgo.com.au")
    with pytest.raises(RuntimeError, match="APP_URL"):
        with TestClient(app_module.app):
            pass

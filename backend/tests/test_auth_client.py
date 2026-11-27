"""How auth.py reaches Supabase: one client for the whole server, so connections are reused
instead of opened afresh for every login check (7 Nov: about 1 second each from Kalam's
machine on a new connection, 0.3 seconds on a reused one).

The network is a MOCK (httpx.MockTransport): these tests prove which client the calls go
through and what they carry, not that Supabase answers. The speed itself was measured
against the real service by hand, read-only, and is not something a test here can show.
"""

from __future__ import annotations

import threading

import httpx
import pytest

import auth
import config

# conftest swaps auth._send for one that refuses to touch the network; these tests need the
# real one, kept here before any test runs.
REAL_SEND = auth._send
CREATED_WITH: list[dict] = []          # the settings each client was made with


@pytest.fixture
def fake_network(monkeypatch):
    """Makes auth's client the way auth does, but with a mock network that records each
    request. Returns the list of requests seen."""
    seen: list[httpx.Request] = []

    def answer(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"ok": True})

    made: list[httpx.Client] = []
    real_client = httpx.Client

    def client_with_mock(**kwargs):
        CREATED_WITH.append(kwargs)
        made.append(real_client(transport=httpx.MockTransport(answer), **kwargs))
        return made[-1]

    monkeypatch.setattr(auth, "_client", None)
    monkeypatch.setattr(auth.httpx, "Client", client_with_mock)
    yield seen, made
    for client in made:
        client.close()


def test_every_call_goes_through_one_client(fake_network):
    seen, made = fake_network
    REAL_SEND(f"{config.SUPABASE_URL}/auth/v1/user", None, token="access-1")
    REAL_SEND(f"{config.SUPABASE_URL}/auth/v1/user", None, token="access-2")
    REAL_SEND(f"{config.SUPABASE_URL}/auth/v1/token?grant_type=password", {"email": "a@b.co"})
    assert len(made) == 1, "a new client per call would open a new connection per call"
    assert len(seen) == 3


def test_the_client_keeps_idle_connections_for_a_minute_with_the_usual_caps(fake_network):
    REAL_SEND(f"{config.SUPABASE_URL}/auth/v1/user", None, token="access-1")
    limits = CREATED_WITH[-1]["limits"]
    # 5 seconds (the library's default) would close the connection between most clicks.
    assert limits.keepalive_expiry == 60
    # httpx.Limits() alone means no cap at all; the library's usual caps are kept.
    assert (limits.max_connections, limits.max_keepalive_connections) == (100, 20)


def test_calls_carry_the_key_and_the_persons_token(fake_network):
    seen, _ = fake_network
    REAL_SEND(f"{config.SUPABASE_URL}/auth/v1/user", None, token="access-1")
    REAL_SEND(f"{config.SUPABASE_URL}/auth/v1/token?grant_type=password", {"email": "a@b.co"})
    get, post = seen
    assert get.method == "GET" and get.headers["apikey"] == config.SUPABASE_ANON_KEY
    assert get.headers["Authorization"] == "Bearer access-1"
    assert post.method == "POST" and "Authorization" not in post.headers
    assert post.read() == b'{"email":"a@b.co"}'


def test_one_persons_token_never_rides_on_the_next_call(fake_network):
    # A shared client must not remember headers between calls: the next person's request
    # (or a call with no token at all) must not carry the previous person's token.
    seen, _ = fake_network
    REAL_SEND(f"{config.SUPABASE_URL}/auth/v1/user", None, token="person-a")
    REAL_SEND(f"{config.SUPABASE_URL}/auth/v1/token?grant_type=password", {"email": "b@c.co"})
    REAL_SEND(f"{config.SUPABASE_URL}/auth/v1/user", None, token="person-b")
    assert [r.headers.get("Authorization") for r in seen] == [
        "Bearer person-a", None, "Bearer person-b"]


def test_requests_at_the_same_time_still_make_one_client(fake_network):
    _, made = fake_network
    threads = [threading.Thread(target=REAL_SEND,
                                args=(f"{config.SUPABASE_URL}/auth/v1/user", None),
                                kwargs={"token": f"t{i}"}) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(made) == 1


def test_the_timeout_still_applies(fake_network):
    _, made = fake_network
    REAL_SEND(f"{config.SUPABASE_URL}/auth/v1/user", None, token="access-1")
    assert made[0].timeout == httpx.Timeout(auth.TIMEOUT_SECONDS)

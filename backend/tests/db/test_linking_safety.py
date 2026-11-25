"""Safer Instagram linking (prototype milestone M3), against the REAL database: the one-
account-one-business rule is enforced by Postgres itself (migrations/006), and the one-time
token is stored only as a hash. Zernio is a fake here: nothing is linked for real.

Business A (conftest.world) has Instagram account "test-account" connected.
"""

from __future__ import annotations

import hashlib
import json
import threading
from urllib.parse import parse_qs, urlsplit

import psycopg
import pytest

import config
import connections
import db
import zernio

pytestmark = pytest.mark.db

CALLBACK = "/api/connections/instagram/callback"


class FakeZernio:
    """B's side of Zernio: a profile, a sign-in link, and A's account showing as linked."""

    def __init__(self):
        self.return_addresses: list[str] = []
        self.profiles_used: list[str] = []
        self.profiles_made: list[str] = []
        self.chosen: list[tuple] = []

    def create_profile(self, name, business_id):
        self.profiles_made.append(business_id)
        return f"test-profile-{business_id}"

    def sign_in_url(self, platform, profile_id, return_address, *, headless=False):
        self.return_addresses.append(return_address)
        self.profiles_used.append(profile_id)
        return f"https://www.{platform}.com/oauth/authorize?state=zernio"

    def accounts(self, profile_id, platform):
        if platform == "facebook":
            return [zernio.Account(id="test-page", username="btestpage", display_name="B Test Page")]
        return [zernio.Account(id="test-account", username="a_test_cafe")]

    def facebook_pages(self, profile_id, temp_token, connect_token):
        return [zernio.Page(id="test-page", name="B Test Page")]

    def choose_facebook_page(self, profile_id, page_id, temp_token, user_profile, connect_token, redirect_url):
        self.chosen.append((page_id, temp_token, user_profile, connect_token))
        return page_id


@pytest.fixture
def fake_zernio(monkeypatch) -> FakeZernio:
    fake = FakeZernio()
    for name in ("create_profile", "sign_in_url", "accounts", "facebook_pages", "choose_facebook_page"):
        monkeypatch.setattr(zernio, name, getattr(fake, name))
    monkeypatch.setattr(config, "ZERNIO_ALLOW_PROFILE_CREATE", True)
    return fake


def row_of(business_id: str) -> dict | None:
    with db.connection() as conn:
        return conn.execute("SELECT status, zernio_account_id, last_error, connect_token_hash"
                            " FROM figgo.channel_connections WHERE business_id = %s AND platform = 'instagram'",
                            (business_id,)).fetchone()


def test_the_database_refuses_one_account_connected_to_two_businesses(world):
    with pytest.raises(psycopg.errors.UniqueViolation):
        connections._save(world.b.id, "instagram", {"status": "connected", "zernio_profile_id": "p",
                                       "zernio_account_id": "test-account", "handle": "a_test_cafe"})
    # Not connected (pending, error, disconnected) never clashes: only connected accounts count.
    connections._save(world.b.id, "instagram", {"status": "error", "zernio_profile_id": "p",
                                   "zernio_account_id": "test-account", "handle": None})
    with db.connection() as conn:
        conn.execute("DELETE FROM figgo.channel_connections WHERE business_id = %s", (world.b.id,))
        conn.execute("UPDATE figgo.businesses SET zernio_profile_id = NULL WHERE id = %s", (world.b.id,))


def test_linking_an_account_another_business_has_is_refused_end_to_end(world, fake_zernio):
    b = world.b.client
    assert b.post("/api/connections/instagram/start").status_code == 200
    token = parse_qs(urlsplit(fake_zernio.return_addresses[-1]).query)["state"][0]
    stored = row_of(world.b.id)
    assert stored["status"] == "pending"
    assert stored["connect_token_hash"] == hashlib.sha256(token.encode()).hexdigest()   # hash only

    r = b.get(CALLBACK, params={"state": token, "connected": "instagram", "accountId": "test-account"},
              follow_redirects=False)
    assert r.status_code == 303
    assert b.get("/api/connections/instagram").json() == {"status": "error", "handle": None,
                                                         "error": connections.ELSEWHERE}
    assert row_of(world.a.id)["status"] == "connected"            # A's link untouched
    with db.connection() as conn:
        conn.execute("DELETE FROM figgo.channel_connections WHERE business_id = %s", (world.b.id,))
        conn.execute("UPDATE figgo.businesses SET zernio_profile_id = NULL WHERE id = %s", (world.b.id,))


def test_a_replayed_return_address_does_nothing(world, fake_zernio):
    b = world.b.client
    b.post("/api/connections/instagram/start")
    token = parse_qs(urlsplit(fake_zernio.return_addresses[-1]).query)["state"][0]
    b.get(CALLBACK, params={"state": "forged", "accountId": "test-account"}, follow_redirects=False)
    assert row_of(world.b.id)["status"] == "pending"               # a wrong token changes nothing
    b.get(CALLBACK, params={"state": token, "accountId": "test-account"}, follow_redirects=False)
    b.get(CALLBACK, params={"state": token, "accountId": "test-account"}, follow_redirects=False)
    assert row_of(world.b.id)["connect_token_hash"] is None        # used once
    with db.connection() as conn:
        conn.execute("DELETE FROM figgo.channel_connections WHERE business_id = %s", (world.b.id,))
        conn.execute("UPDATE figgo.businesses SET zernio_profile_id = NULL WHERE id = %s", (world.b.id,))


# --- Facebook Pages (prototype milestone M4) -----------------------------------------------

def test_migration_007_gave_businesses_their_zernio_profile(world):
    with db.connection() as conn:
        column = conn.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = 'figgo'"
                              " AND table_name = 'businesses' AND column_name = 'zernio_profile_id'").fetchone()
    assert column is not None


def test_instagram_and_facebook_share_the_business_s_profile(world, fake_zernio):
    b = world.b.client
    assert b.post("/api/connections/instagram/start").status_code == 200
    assert b.post("/api/connections/facebook/start").status_code == 200
    assert fake_zernio.profiles_made == [world.b.id]                    # one profile
    assert fake_zernio.profiles_used == [f"test-profile-{world.b.id}"] * 2
    with db.connection() as conn:
        stored = conn.execute("SELECT zernio_profile_id FROM figgo.businesses WHERE id = %s", (world.b.id,)).fetchone()
        platforms = {r["platform"] for r in conn.execute(
            "SELECT platform FROM figgo.channel_connections WHERE business_id = %s", (world.b.id,))}
        conn.execute("DELETE FROM figgo.channel_connections WHERE business_id = %s", (world.b.id,))
        conn.execute("UPDATE figgo.businesses SET zernio_profile_id = NULL WHERE id = %s", (world.b.id,))
    assert stored["zernio_profile_id"] == f"test-profile-{world.b.id}"
    assert platforms == {"instagram", "facebook"}


def test_a_page_links_end_to_end_and_shows_its_name(world, fake_zernio):
    b = world.b.client
    b.post("/api/connections/facebook/start")
    token = parse_qs(urlsplit(fake_zernio.return_addresses[-1]).query)["state"][0]
    b.get("/api/connections/facebook/callback", params={"state": token, "accountId": "test-page"},
          follow_redirects=False)
    assert b.get("/api/connections/facebook").json() == {"status": "connected", "handle": "B Test Page", "error": None}
    assert connections.accounts_for(world.b.id) == {"facebook": {"zernio_account_id": "test-page", "handle": "B Test Page"}}
    with db.connection() as conn:
        conn.execute("DELETE FROM figgo.channel_connections WHERE business_id = %s", (world.b.id,))
        conn.execute("UPDATE figgo.businesses SET zernio_profile_id = NULL WHERE id = %s", (world.b.id,))


def test_the_same_id_on_two_platforms_is_not_a_clash(world):
    # The one-account rule is per platform: an Instagram id and a Facebook id never collide.
    connections._save(world.b.id, "facebook", {"status": "connected", "zernio_profile_id": "p",
                                               "zernio_account_id": "test-account", "handle": "x"})
    with db.connection() as conn:
        conn.execute("DELETE FROM figgo.channel_connections WHERE business_id = %s", (world.b.id,))


# --- FIGGO's own "which Page?" screen (migrations/008; 25 Nov 2026) -------------------------

CHOICE = {"temp_token": "EAAG-temp", "user_profile": {"id": "fb-1", "name": "Sam"}, "connect_token": "ct"}


def facebook_row(business_id: str) -> dict | None:
    with db.connection() as conn:
        return conn.execute("SELECT status, page_choice FROM figgo.channel_connections"
                            " WHERE business_id = %s AND platform = 'facebook'", (business_id,)).fetchone()


def forget_b(world) -> None:
    with db.connection() as conn:
        conn.execute("DELETE FROM figgo.channel_connections WHERE business_id = %s", (world.b.id,))
        conn.execute("UPDATE figgo.businesses SET zernio_profile_id = NULL WHERE id = %s", (world.b.id,))


def test_the_database_keeps_a_page_choice_only_while_linking_is_pending(world):
    with db.connection() as conn:
        with pytest.raises(psycopg.errors.CheckViolation):
            conn.execute("INSERT INTO figgo.channel_connections (business_id, platform, status, page_choice)"
                         " VALUES (%s, 'facebook', 'connected', '{\"temp_token\": \"t\"}')", (world.b.id,))
    forget_b(world)


def test_saving_a_row_that_is_no_longer_pending_drops_its_page_choice(world):
    connections._save(world.b.id, "facebook", {"status": "pending", "page_choice": CHOICE})
    assert facebook_row(world.b.id)["page_choice"] == CHOICE           # kept as JSON, read back as given
    connections._save(world.b.id, "facebook", {"status": "error", "page_choice": CHOICE, "last_error": "x"})
    assert facebook_row(world.b.id) == {"status": "error", "page_choice": None}
    forget_b(world)


def test_a_page_choice_is_taken_once(world):
    connections._save(world.b.id, "facebook", {"status": "pending", "page_choice": CHOICE})
    assert connections._take_page_choice(world.a.id) is None           # A can't take B's
    assert connections._take_page_choice(world.b.id) == CHOICE
    assert connections._take_page_choice(world.b.id) is None
    assert facebook_row(world.b.id) == {"status": "pending", "page_choice": None}
    forget_b(world)


def test_two_presses_at_the_same_moment_take_the_choice_once(world):
    connections._save(world.b.id, "facebook", {"status": "pending", "page_choice": CHOICE})
    taken, ready = [], threading.Barrier(4)

    def press():
        ready.wait()
        taken.append(connections._take_page_choice(world.b.id))

    presses = [threading.Thread(target=press) for _ in range(4)]
    for t in presses:
        t.start()
    for t in presses:
        t.join()
    assert sorted(taken, key=json.dumps) == sorted([CHOICE, None, None, None], key=json.dumps)
    forget_b(world)


def test_a_page_is_chosen_on_figgos_screen_end_to_end(world, fake_zernio):
    b = world.b.client
    b.post("/api/connections/facebook/start")
    token = parse_qs(urlsplit(fake_zernio.return_addresses[-1]).query)["state"][0]
    r = b.get("/api/connections/facebook/callback", follow_redirects=False,
              params={"state": token, "step": "select_page", "tempToken": "EAAG-temp",
                      "userProfile": json.dumps({"id": "fb-1"}), "connect_token": "ct"})
    assert r.status_code == 303
    stored = facebook_row(world.b.id)
    assert stored["status"] == "pending" and stored["page_choice"]["temp_token"] == "EAAG-temp"
    assert b.get("/api/connections/facebook").json()["status"] == "choose_page"
    assert world.a.client.get("/api/connections/facebook/pages").status_code == 409     # A can't see B's
    assert b.get("/api/connections/facebook/pages").json() == {
        "pages": [{"id": "test-page", "name": "B Test Page", "username": "", "category": ""}]}
    chose = b.post("/api/connections/facebook/page", json={"page_id": "test-page"})
    assert chose.json() == {"status": "connected", "handle": "B Test Page", "error": None}
    assert fake_zernio.chosen == [("test-page", "EAAG-temp", {"id": "fb-1"}, "ct")]
    assert facebook_row(world.b.id) == {"status": "connected", "page_choice": None}   # token gone
    forget_b(world)

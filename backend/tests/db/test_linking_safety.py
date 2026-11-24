"""Safer Instagram linking (prototype milestone M3), against the REAL database: the one-
account-one-business rule is enforced by Postgres itself (migrations/006), and the one-time
token is stored only as a hash. Zernio is a fake here: nothing is linked for real.

Business A (conftest.world) has Instagram account "test-account" connected.
"""

from __future__ import annotations

import hashlib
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

    def create_profile(self, name, business_id):
        self.profiles_made.append(business_id)
        return f"test-profile-{business_id}"

    def sign_in_url(self, platform, profile_id, return_address):
        self.return_addresses.append(return_address)
        self.profiles_used.append(profile_id)
        return f"https://www.{platform}.com/oauth/authorize?state=zernio"

    def accounts(self, profile_id, platform):
        if platform == "facebook":
            return [zernio.Account(id="test-page", username="btestpage", display_name="B Test Page")]
        return [zernio.Account(id="test-account", username="a_test_cafe")]


@pytest.fixture
def fake_zernio(monkeypatch) -> FakeZernio:
    fake = FakeZernio()
    for name in ("create_profile", "sign_in_url", "accounts"):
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

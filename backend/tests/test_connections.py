"""Linking Instagram (FIGG-4): the four endpoints, with a FAKE Zernio and a FAKE table.

The fake Zernio stands in for zernio.py's four calls (zernio.py itself is tested against a
fake Zernio service in test_zernio.py). The fake table stands in for channel_connections,
so the SQL in connections.py is NOT run by these tests: it is checked by hand against the
development database.

The logged-in business is FAKED too (FastAPI's dependency_overrides stands in for
current_business, which test_business.py tests).

Each test is one thing a customer does, through the API, as the page does it.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app as app_module
import businesses
import config
import connections
import zernio

BUSINESS = "8c1d6f3e-1a2b-4c3d-9e8f-000000000001"            # a business id (a uuid)
OTHER_BUSINESS = "5e2a9b7c-1a2b-4c3d-9e8f-000000000002"
STATUS = "/api/connections/instagram"
START = "/api/connections/instagram/start"
CALLBACK = "/api/connections/instagram/callback"
DISCONNECT = "/api/connections/instagram/disconnect"


class FakeZernioClient:
    """zernio.py's four calls, answered from memory. Set `down` to make every call fail
    as if Zernio couldn't be reached, or `disconnect_status` to make disconnect fail with
    that status."""

    def __init__(self):
        self.profiles_made: list[str] = []
        self.sign_in_requests: list[tuple[str, str]] = []
        self.accounts = [zernio.Account(id="acc_1", username="wren.realty")]
        self.disconnected: list[str] = []
        self.down = False
        self.disconnect_status: int | None = None

    def _check(self):
        if self.down:
            raise zernio.ZernioError(0, "could not reach Zernio")

    def create_profile(self, name):
        self._check()
        self.profiles_made.append(name)
        return "prof_1"

    def instagram_sign_in_url(self, profile_id, redirect_url):
        self._check()
        self.sign_in_requests.append((profile_id, redirect_url))
        return "https://www.instagram.com/oauth/authorize?state=abc"

    def instagram_accounts(self, profile_id):
        self._check()
        assert profile_id == "prof_1"
        return self.accounts

    def disconnect(self, account_id):
        self._check()
        if self.disconnect_status:
            raise zernio.ZernioError(self.disconnect_status, "refused")
        self.disconnected.append(account_id)


@pytest.fixture
def fake_zernio(monkeypatch) -> FakeZernioClient:
    fake = FakeZernioClient()
    for name in ("create_profile", "instagram_sign_in_url", "instagram_accounts", "disconnect"):
        monkeypatch.setattr(zernio, name, getattr(fake, name))
    return fake


@pytest.fixture
def table(monkeypatch) -> dict:
    """A fake channel_connections table: {business_id: row}."""
    rows: dict[str, dict] = {}

    def save(business_id, row):
        rows[business_id] = dict(row)
        return dict(row)

    monkeypatch.setattr(connections, "_load", lambda business_id: rows.get(business_id))
    monkeypatch.setattr(connections, "_save", save)
    return rows


@pytest.fixture
def as_business():
    """Make every request come from this business: as_business(BUSINESS). Undone after."""
    def as_(business_id):
        app_module.app.dependency_overrides[app_module.current_business] = lambda: business_id
    yield as_
    app_module.app.dependency_overrides.clear()


@pytest.fixture
def client(fake_zernio, table, as_business) -> TestClient:
    """The app, logged in as someone whose business is BUSINESS."""
    as_business(BUSINESS)
    return TestClient(app_module.app)


def back_from_instagram(client, **params):
    """Zernio sending the browser back to us, as it does after Instagram's sign-in."""
    return client.get(CALLBACK, params=params, follow_redirects=False)


def linked(client):
    client.post(START)
    back_from_instagram(client, connected="instagram", accountId="acc_1", username="wren.realty")


# --- 1. Link ------------------------------------------------------------------------------

def test_nothing_is_linked_at_first(client):
    assert client.get(STATUS).json() == {"status": "not_linked", "handle": None, "error": None}


def test_linking_instagram_end_to_end(client, fake_zernio, table):
    r = client.post(START)
    assert r.status_code == 200
    assert r.json() == {"sign_in_url": "https://www.instagram.com/oauth/authorize?state=abc"}
    assert fake_zernio.profiles_made == [f"FIGGO {BUSINESS}"]
    assert client.get(STATUS).json()["status"] == "pending"

    back = back_from_instagram(client, connected="instagram", accountId="acc_1",
                               username="wren.realty")
    assert back.status_code == 303
    assert back.headers["location"] == "/settings/connections"
    assert client.get(STATUS).json() == {"status": "connected", "handle": "wren.realty",
                                         "error": None}
    assert table[BUSINESS]["zernio_account_id"] == "acc_1"


def test_zernio_is_told_to_come_back_to_app_url_never_the_requests_address(client, fake_zernio):
    client.post(START, headers={"Host": "evil.example.com"})
    assert fake_zernio.sign_in_requests == [
        ("prof_1", "http://localhost:5173/api/connections/instagram/callback")]


def test_a_business_gets_one_zernio_profile_however_often_it_links(client, fake_zernio):
    client.post(START)
    client.post(START)
    linked(client)
    client.post(DISCONNECT)
    client.post(START)
    assert fake_zernio.profiles_made == [f"FIGGO {BUSINESS}"]


def test_an_account_named_in_the_address_counts_only_if_zernio_has_it(client, fake_zernio):
    # Anyone can type an address. Only what Zernio lists for this business is believed.
    client.post(START)
    back_from_instagram(client, connected="instagram", accountId="acc_someone_else",
                        username="someone.else")
    assert client.get(STATUS).json()["handle"] == "wren.realty"


def test_the_account_named_in_the_address_is_preferred_when_zernio_has_several(client, fake_zernio):
    fake_zernio.accounts = [zernio.Account("acc_1", "wren.realty"),
                            zernio.Account("acc_2", "wren.rentals")]
    client.post(START)
    back_from_instagram(client, connected="instagram", accountId="acc_2")
    assert client.get(STATUS).json()["handle"] == "wren.rentals"


# --- 2. Instagram says no, or it fails: a clear message, and the customer can retry ---------

def test_refusing_permission_on_instagram_says_so(client):
    client.post(START)
    back = back_from_instagram(client, error="oauth_denied", platform="instagram")
    assert back.status_code == 303
    assert client.get(STATUS).json() == {"status": "error", "handle": None,
                                         "error": connections.DENIED}


def test_any_other_failure_gets_the_general_message(client):
    client.post(START)
    back_from_instagram(client, error="connection_failed", platform="instagram")
    assert client.get(STATUS).json()["error"] == connections.FAILED


def test_text_in_the_address_never_reaches_the_page(client):
    client.post(START)
    back = back_from_instagram(client, error="Your account is suspended. Call 0400 000 000")
    assert "0400" not in back.headers["location"]
    assert client.get(STATUS).json()["error"] == connections.FAILED


def test_coming_back_with_nothing_linked_is_not_success(client, fake_zernio):
    # The prototype said "linked" here. Closing Instagram's page, for example.
    fake_zernio.accounts = []
    client.post(START)
    back_from_instagram(client, connected="instagram")
    assert client.get(STATUS).json() == {"status": "error", "handle": None,
                                         "error": connections.NOTHING_LINKED}


def test_trying_again_after_a_failure_clears_the_message_and_can_succeed(client):
    client.post(START)
    back_from_instagram(client, error="oauth_denied")
    assert client.post(START).status_code == 200
    assert client.get(STATUS).json() == {"status": "pending", "handle": None, "error": None}
    back_from_instagram(client, connected="instagram", accountId="acc_1")
    assert client.get(STATUS).json()["status"] == "connected"


def test_zernio_unreachable_when_starting_says_try_again(client, fake_zernio):
    fake_zernio.down = True
    r = client.post(START)
    assert r.status_code == 502
    assert r.json()["detail"] == connections.UNREACHABLE
    assert client.get(STATUS).json() == {"status": "error", "handle": None,
                                         "error": connections.UNREACHABLE}


def test_zernio_unreachable_when_coming_back_says_try_again(client, fake_zernio):
    client.post(START)
    fake_zernio.down = True
    back_from_instagram(client, connected="instagram", accountId="acc_1")
    assert client.get(STATUS).json()["error"] == connections.UNREACHABLE


def test_coming_back_without_having_started_changes_nothing(client, table):
    back = back_from_instagram(client, connected="instagram", accountId="acc_1")
    assert back.status_code == 303
    assert table == {}


def test_a_made_up_return_link_cannot_spoil_a_linked_account(client):
    linked(client)
    back_from_instagram(client, error="oauth_denied")
    assert client.get(STATUS).json() == {"status": "connected", "handle": "wren.realty",
                                         "error": None}


# --- 3. View: covered above (status, handle, error). The Zernio ids stay on the server ------

def test_the_page_never_sees_zernios_ids(client):
    linked(client)
    shown = client.get(STATUS).json()
    assert set(shown) == {"status", "handle", "error"}


# --- 4. Disconnect --------------------------------------------------------------------------

def test_disconnecting_unlinks_at_zernio_and_updates_the_status(client, fake_zernio, table):
    linked(client)
    r = client.post(DISCONNECT)
    assert r.status_code == 200
    assert r.json() == {"status": "disconnected", "handle": "wren.realty", "error": None}
    assert fake_zernio.disconnected == ["acc_1"]
    assert table[BUSINESS]["zernio_account_id"] is None
    assert client.get(STATUS).json()["status"] == "disconnected"


def test_disconnecting_an_account_zernio_already_dropped_still_works(client, fake_zernio):
    linked(client)
    fake_zernio.disconnect_status = 404
    assert client.post(DISCONNECT).json()["status"] == "disconnected"


def test_if_zernio_cant_be_reached_the_account_stays_linked(client, fake_zernio):
    linked(client)
    fake_zernio.down = True
    r = client.post(DISCONNECT)
    assert r.status_code == 502
    assert r.json()["detail"] == connections.UNREACHABLE
    assert client.get(STATUS).json()["status"] == "connected"


def test_disconnecting_when_nothing_is_linked_does_nothing(client, fake_zernio):
    assert client.post(DISCONNECT).json()["status"] == "not_linked"
    assert fake_zernio.disconnected == []


def test_linking_again_after_disconnecting(client):
    linked(client)
    client.post(DISCONNECT)
    linked(client)
    assert client.get(STATUS).json() == {"status": "connected", "handle": "wren.realty",
                                         "error": None}


# --- Who may do this ---------------------------------------------------------------------------

@pytest.mark.parametrize("method, path", [
    ("get", STATUS), ("post", START), ("get", CALLBACK), ("post", DISCONNECT)])
def test_nobody_logged_in_is_refused(fake_zernio, table, method, path):
    # No fake business: the real login check runs, and there is no session cookie.
    r = getattr(TestClient(app_module.app), method)(path, follow_redirects=False)
    assert r.status_code == 401
    assert table == {} and fake_zernio.profiles_made == []


def test_logged_in_without_a_business_is_told_to_set_one_up(fake_zernio, table, monkeypatch):
    person = {"id": "11111111-1111-1111-1111-111111111111", "email": "priya@example.com", "name": "Priya"}
    app_module.app.dependency_overrides[app_module.current_user] = lambda: person
    monkeypatch.setattr(businesses, "for_user", lambda user_id: None)
    try:
        r = TestClient(app_module.app).post(START)
    finally:
        app_module.app.dependency_overrides.clear()
    assert r.status_code == 409
    assert r.json()["detail"] == app_module.NOT_SET_UP
    assert fake_zernio.profiles_made == []


def test_each_business_sees_only_its_own_instagram(client, as_business):
    linked(client)
    as_business(OTHER_BUSINESS)
    assert client.get(STATUS).json()["status"] == "not_linked"


@pytest.mark.parametrize("setting", ["ZERNIO_API_KEY", "DATABASE_URL", "APP_URL"])
def test_without_its_settings_the_server_says_linking_isnt_set_up(client, fake_zernio,
                                                                   monkeypatch, setting):
    monkeypatch.setattr(config, setting, "")
    r = client.post(START)
    assert r.status_code == 503
    assert "isn't set up" in r.json()["detail"]
    assert fake_zernio.profiles_made == []


# --- The page itself ---------------------------------------------------------------------------

def test_the_connections_page_is_served(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<!doctype html><title>FIGGO</title>")
    monkeypatch.setattr(app_module, "FRONTEND", tmp_path)
    r = TestClient(app_module.app).get("/settings/connections")
    assert r.status_code == 200 and "<title>FIGGO</title>" in r.text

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

import hashlib
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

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
    """zernio.py's calls, answered from memory. Set `down` to make every call fail as if
    Zernio couldn't be reached, `refuse_status` to make starting fail with that status (402:
    the plan's limit), or `disconnect_status` to make disconnect fail with that status."""

    def __init__(self):
        self.profiles_made: list[str] = []
        self.sign_in_requests: list[tuple[str, str]] = []       # (profile, return address)
        self.sign_in_platforms: list[str] = []
        self.accounts = [zernio.Account(id="acc_1", username="wren.realty")]
        self.pages = [zernio.Account(id="page_1", username="wrenrealty", display_name="Wren Realty")]
        self.disconnected: list[str] = []
        self.down = False
        self.refuse_status: int | None = None
        self.disconnect_status: int | None = None

    def _check(self):
        if self.down:
            raise zernio.ZernioError(0, "could not reach Zernio")

    def create_profile(self, name, business_id):
        self._check()
        if self.refuse_status:
            raise zernio.ZernioError(self.refuse_status, "refused")
        assert business_id in name                 # the business id makes the name unique
        self.profiles_made.append(name)
        return "prof_1"

    def sign_in_url(self, platform, profile_id, redirect_url):
        self._check()
        if self.refuse_status:
            raise zernio.ZernioError(self.refuse_status, "refused")
        self.sign_in_requests.append((profile_id, redirect_url))
        self.sign_in_platforms.append(platform)
        return f"https://www.{platform}.com/oauth/authorize?state=abc"

    def linked_accounts(self, profile_id, platform):
        self._check()
        assert profile_id == "prof_1"
        return self.accounts if platform == "instagram" else self.pages

    def disconnect(self, account_id):
        self._check()
        if self.disconnect_status:
            raise zernio.ZernioError(self.disconnect_status, "refused")
        self.disconnected.append(account_id)


@pytest.fixture
def fake_zernio(monkeypatch) -> FakeZernioClient:
    fake = FakeZernioClient()
    monkeypatch.setattr(zernio, "create_profile", fake.create_profile)
    monkeypatch.setattr(zernio, "sign_in_url", fake.sign_in_url)
    monkeypatch.setattr(zernio, "accounts", fake.linked_accounts)
    monkeypatch.setattr(zernio, "disconnect", fake.disconnect)
    return fake


class FakeTable(dict):
    """A fake channel_connections table. As a dict it is {business_id: Instagram row}, the
    way the Instagram tests read it; `rows` has every platform's, by (business, platform);
    `profiles` is each business's Zernio profile (businesses.zernio_profile_id)."""

    def __init__(self):
        super().__init__()
        self.rows: dict[tuple[str, str], dict] = {}
        self.profiles: dict[str, str] = {}


@pytest.fixture
def table(monkeypatch) -> FakeTable:
    rows = FakeTable()

    def save(business_id, platform, row):
        rows.rows[(business_id, platform)] = dict(row)
        if platform == "instagram":
            rows[business_id] = dict(row)
        return dict(row)

    def linked_elsewhere(business_id, platform, account_id):
        return any(b != business_id and p == platform and r.get("status") == "connected"
                   and r.get("zernio_account_id") == account_id for (b, p), r in rows.rows.items())

    monkeypatch.setattr(connections, "_load", lambda business_id, platform: rows.rows.get((business_id, platform)))
    monkeypatch.setattr(connections, "_save", save)
    monkeypatch.setattr(connections, "_linked_elsewhere", linked_elsewhere)
    monkeypatch.setattr(connections, "_business_profile", lambda business_id: rows.profiles.get(business_id))
    monkeypatch.setattr(connections, "_set_business_profile",
                        lambda business_id, profile_id: rows.profiles.__setitem__(business_id, profile_id))
    return rows


@pytest.fixture
def as_business():
    """Make every request come from this business: as_business(BUSINESS). Undone after."""
    def as_(business_id):
        app_module.app.dependency_overrides[app_module.current_business] = lambda: business_id
    yield as_
    app_module.app.dependency_overrides.clear()


@pytest.fixture
def client(fake_zernio, table, as_business, monkeypatch) -> TestClient:
    """The app, logged in as someone whose business is BUSINESS, on a server allowed to
    create Zernio profiles (these tests link on purpose; the switch has its own tests)."""
    monkeypatch.setattr(config, "ZERNIO_ALLOW_PROFILE_CREATE", True)
    as_business(BUSINESS)
    client = TestClient(app_module.app)
    client.fake = fake_zernio
    return client


def issued_token(client) -> str | None:
    """The one-time token FIGGO put in the return address of the latest sign-in link."""
    if not client.fake.sign_in_requests:
        return None
    return parse_qs(urlsplit(client.fake.sign_in_requests[-1][1]).query)["state"][0]


def back_from_instagram(client, **params):
    """Zernio sending the browser back to us, as it does after Instagram's sign-in, with the
    token FIGGO gave it. A test can set `state` itself (state=None: no token at all)."""
    if "state" not in params:
        params["state"] = issued_token(client)
    params = {name: value for name, value in params.items() if value is not None}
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
    [(profile, address)] = fake_zernio.sign_in_requests
    assert profile == "prof_1"
    # ...with FIGGO's one-time token added (M3).
    assert address.startswith("http://localhost:5173/api/connections/instagram/callback?state=")
    assert len(issued_token(client)) >= 30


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
    ("get", STATUS), ("post", START), ("post", DISCONNECT)])
def test_nobody_logged_in_is_refused(fake_zernio, table, method, path):
    # No fake business: the real login check runs, and there is no session cookie.
    r = getattr(TestClient(app_module.app), method)(path, follow_redirects=False)
    assert r.status_code == 401


def test_back_from_instagram_logged_out_goes_to_log_in_and_then_back_here(fake_zernio, table):
    # The login ran out while they were at Instagram (M3): log in, then finish linking.
    r = TestClient(app_module.app).get(CALLBACK, params={"state": "tok", "accountId": "acc_1"},
                                       follow_redirects=False)
    assert r.status_code == 303
    target = urlsplit(r.headers["location"])
    assert target.path == "/login"
    assert parse_qs(target.query)["next"] == [f"{CALLBACK}?state=tok&accountId=acc_1"]
    assert table == {}                             # nothing recorded while logged out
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


# --- Safer linking (prototype milestone M3) ------------------------------------------------

def started(client) -> str:
    """Start linking; returns the token FIGGO put in the return address."""
    assert client.post(START).status_code == 200
    return issued_token(client)


def test_only_a_scrambled_copy_of_the_token_is_kept(client, table):
    token = started(client)
    assert table[BUSINESS]["connect_token_hash"] == hashlib.sha256(token.encode()).hexdigest()
    assert token not in str(table[BUSINESS])


@pytest.mark.parametrize("state", [None, "", "not-the-token"])
def test_a_return_without_the_right_token_changes_nothing(client, table, state):
    started(client)
    back_from_instagram(client, state=state, connected="instagram", accountId="acc_1")
    assert client.get(STATUS).json()["status"] == "pending"
    assert table[BUSINESS]["zernio_account_id"] is None


def test_the_token_works_once(client, table):
    token = started(client)
    back_from_instagram(client, connected="instagram", accountId="acc_1")
    assert table[BUSINESS]["connect_token_hash"] is None          # a used token isn't kept
    client.post(DISCONNECT)
    started(client)                                  # a new link, a new token
    back_from_instagram(client, state=token, connected="instagram", accountId="acc_1")
    assert client.get(STATUS).json()["status"] == "pending"     # the old token did nothing


def test_a_link_left_pending_expires_after_30_minutes(client, monkeypatch):
    started(client)
    later = connections._now() + timedelta(minutes=31)
    monkeypatch.setattr(connections, "_now", lambda: later)
    assert client.get(STATUS).json() == {"status": "error", "handle": None, "error": connections.EXPIRED}
    back_from_instagram(client, connected="instagram", accountId="acc_1")
    assert client.get(STATUS).json()["error"] == connections.EXPIRED
    assert client.get(STATUS).json()["status"] == "error"


def test_coming_back_within_30_minutes_still_works(client, monkeypatch):
    started(client)
    later = connections._now() + timedelta(minutes=29)
    monkeypatch.setattr(connections, "_now", lambda: later)
    back_from_instagram(client, connected="instagram", accountId="acc_1")
    assert client.get(STATUS).json()["status"] == "connected"


def test_zernios_code_already_used_is_not_a_failure(client):
    # Zernio's docs: code_already_redeemed means the link went through already.
    started(client)
    back_from_instagram(client, error="code_already_redeemed", platform="instagram")
    assert client.get(STATUS).json() == {"status": "connected", "handle": "wren.realty", "error": None}


def test_an_account_already_linked_to_another_business_is_refused(client, as_business):
    as_business(OTHER_BUSINESS)
    started(client)
    back_from_instagram(client, connected="instagram", accountId="acc_1")
    assert client.get(STATUS).json()["status"] == "connected"
    as_business(BUSINESS)
    started(client)
    back_from_instagram(client, connected="instagram", accountId="acc_1")
    assert client.get(STATUS).json() == {"status": "error", "handle": None, "error": connections.ELSEWHERE}


def test_a_server_not_allowed_to_create_zernio_profiles_says_so(client, fake_zernio, monkeypatch):
    monkeypatch.setattr(config, "ZERNIO_ALLOW_PROFILE_CREATE", False)
    r = client.post(START)
    assert r.status_code == 503 and r.json()["detail"] == app_module.LINKING_OFF
    assert fake_zernio.profiles_made == [] and fake_zernio.sign_in_requests == []


def test_a_business_that_has_its_profile_can_relink_without_the_switch(client, fake_zernio, monkeypatch):
    linked(client)
    client.post(DISCONNECT)
    monkeypatch.setattr(config, "ZERNIO_ALLOW_PROFILE_CREATE", False)
    assert client.post(START).status_code == 200      # no new profile needed
    assert fake_zernio.profiles_made == [f"FIGGO {BUSINESS}"]


def test_an_overlong_address_value_is_refused(client):
    started(client)
    assert back_from_instagram(client, accountId="a" * 101).status_code == 422
    assert client.get(STATUS).json()["status"] == "pending"


# --- Facebook Pages (prototype milestone M4) -----------------------------------------------

FB = "/api/connections/facebook"


def link_facebook(client, **params):
    """Start linking Facebook and come back from Zernio's Page picker with its token."""
    assert client.post(f"{FB}/start").status_code == 200
    token = issued_token(client)
    params = {"state": token, "connected": "facebook", "accountId": "page_1", **params}
    params = {name: value for name, value in params.items() if value is not None}
    return client.get(f"{FB}/callback", params=params, follow_redirects=False)


def test_linking_a_facebook_page_end_to_end(client, fake_zernio):
    assert client.get(FB).json() == {"status": "not_linked", "handle": None, "error": None}
    back = link_facebook(client)
    assert back.status_code == 303 and back.headers["location"] == "/settings/connections"
    assert fake_zernio.sign_in_platforms == ["facebook"]
    # A Page is shown by its name, not its handle.
    assert client.get(FB).json() == {"status": "connected", "handle": "Wren Realty", "error": None}


def test_instagram_and_facebook_share_the_business_s_one_zernio_profile(client, fake_zernio, table):
    linked(client)
    link_facebook(client)
    assert fake_zernio.profiles_made == [f"FIGGO {BUSINESS}"]
    assert table.profiles[BUSINESS] == "prof_1"
    assert [r[0] for r in fake_zernio.sign_in_requests] == ["prof_1", "prof_1"]


def test_a_profile_from_before_kept_on_the_instagram_row_is_used_and_moved(client, fake_zernio, table):
    # Before migrations/007 the profile lived on the Instagram row.
    table.rows[(BUSINESS, "instagram")] = {**connections.NEW, "status": "connected",
                                           "zernio_profile_id": "prof_1", "zernio_account_id": "acc_1"}
    link_facebook(client)
    assert fake_zernio.profiles_made == []                 # no second profile
    assert table.profiles[BUSINESS] == "prof_1"


def test_a_facebook_account_with_no_pages_is_told_what_to_do(client):
    link_facebook(client, error="no_facebook_pages", connected=None, accountId=None)
    assert client.get(FB).json()["error"] == connections.message("no_pages", "facebook")


def test_refusing_permission_on_facebook_names_facebook(client):
    link_facebook(client, error="oauth_denied", connected=None, accountId=None)
    error = client.get(FB).json()["error"]
    assert "Facebook" in error and "Instagram" not in error


def test_unlinking_facebook_leaves_instagram_linked(client, fake_zernio):
    linked(client)
    link_facebook(client)
    assert client.post(f"{FB}/disconnect").json()["status"] == "disconnected"
    assert fake_zernio.disconnected == ["page_1"]
    assert client.get(STATUS).json()["status"] == "connected"


@pytest.mark.parametrize("method, path", [
    ("get", "/api/connections/tiktok"), ("post", "/api/connections/tiktok/start"),
    ("get", "/api/connections/tiktok/callback"), ("post", "/api/connections/tiktok/disconnect")])
def test_a_platform_we_dont_link_is_not_found(client, method, path):
    assert getattr(client, method)(path).status_code == 404


def test_zernios_plan_limit_is_told_plainly_not_as_unreachable(client, fake_zernio, table):
    # 25 Nov: Zernio's free plan allows 2 accounts, then answers 402 "add a payment method".
    fake_zernio.refuse_status = 402
    r = client.post(START)
    assert r.status_code == 503 and r.json()["detail"] == connections.PLAN_LIMIT
    assert client.get(STATUS).json()["error"] == connections.PLAN_LIMIT


def test_back_from_facebook_logged_out_goes_to_log_in_and_then_back_here(fake_zernio, table):
    r = TestClient(app_module.app).get(f"{FB}/callback", params={"state": "tok"}, follow_redirects=False)
    assert r.status_code == 303
    assert parse_qs(urlsplit(r.headers["location"]).query)["next"] == [f"{FB}/callback?state=tok"]


def test_each_business_sees_only_its_own_facebook(client, as_business):
    link_facebook(client)
    as_business(OTHER_BUSINESS)
    assert client.get(FB).json() == {"status": "not_linked", "handle": None, "error": None}


def test_a_page_another_business_has_is_refused(client, as_business):
    as_business(OTHER_BUSINESS)
    link_facebook(client)
    as_business(BUSINESS)
    link_facebook(client)
    assert client.get(FB).json()["error"] == connections.message("elsewhere", "facebook")

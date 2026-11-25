"""The Zernio client (zernio.py), against a FAKE Zernio.

The fake answers in the shapes Zernio's docs show (docs.zernio.com, read 19 Oct 2026). The
real service has not been called by these tests or by hand yet.
"""

from __future__ import annotations

import httpx
import pytest

import config
import zernio

PROFILE = "prof_wren"
SIGN_IN = "https://www.instagram.com/oauth/authorize?state=abc"


def account(id, *, platform="instagram", profile=PROFILE, username="wren.realty", active=True):
    """One account as Zernio lists it. Its profile comes as an object, as in the docs."""
    return {"_id": id, "platform": platform, "profileId": {"_id": profile, "name": "Wren"},
            "username": username, "displayName": "Wren Realty", "isActive": active}


class FakeZernio:
    """Stands in for Zernio. Records every call. Set `status` to make every call fail
    with that status, or `fail` to an exception to simulate the network failing."""

    def __init__(self):
        self.calls: list[tuple[str, str, dict | None, dict | None]] = []
        self.headers: list[dict | None] = []          # extra headers of each call
        self.status = 200
        self.refusal: dict = {"error": "refused"}     # the body sent with `status`
        self.fail: Exception | None = None
        self.accounts = [account("acc_1")]
        # Facebook's headless Page step, as docs.zernio.com shows it (read 25 Nov 2026).
        self.pages = [{"id": "123456789", "name": "Wren Realty", "username": "wrenrealty",
                       "access_token": "EAAG-page-secret", "category": "Real estate agent",
                       "tasks": ["CREATE_CONTENT"]}]

    def __call__(self, method, url, *, params=None, json=None, headers=None):
        self.calls.append((method, url.removeprefix(zernio.BASE_URL), params, json))
        self.headers.append(headers)
        if self.fail:
            raise self.fail
        if self.status >= 400:
            return httpx.Response(self.status, json=self.refusal)
        path = url.removeprefix(zernio.BASE_URL)
        if method == "POST" and path == "/profiles":
            return httpx.Response(201, json={"message": "Profile created successfully",
                                             "profile": {"_id": PROFILE, "name": json["name"]}})
        if method == "GET" and path in ("/connect/instagram", "/connect/facebook"):
            return httpx.Response(200, json={"authUrl": SIGN_IN})
        if method == "GET" and path == "/accounts":
            return httpx.Response(200, json={"accounts": self.accounts})
        if method == "DELETE" and path.startswith("/accounts/"):
            return httpx.Response(200, json={"message": "Account disconnected successfully"})
        if method == "GET" and path == "/connect/facebook/select-page":
            return httpx.Response(200, json={"pages": self.pages, "truncated": False})
        if method == "POST" and path == "/connect/facebook/select-page":
            return httpx.Response(200, json={
                "message": "Facebook page connected successfully",
                "redirect_url": "https://figgo.example/settings/connections?accountId=acc_fb",
                "account": {"accountId": "acc_fb", "platform": "facebook", "username": "wrenrealty",
                            "isActive": True, "selectedPageName": "Wren Realty"}})
        return httpx.Response(404, json={"error": "Not found"})


@pytest.fixture
def fake_zernio(monkeypatch) -> FakeZernio:
    fake = FakeZernio()
    monkeypatch.setattr(zernio, "_send", fake)
    return fake


# --- the four calls ------------------------------------------------------------------------

def test_create_profile_returns_the_new_profiles_id(fake_zernio):
    assert zernio.create_profile("Wren Realty (biz_1)", "biz_1") == PROFILE
    assert fake_zernio.calls == [("POST", "/profiles", None,
                                  {"name": "Wren Realty (biz_1)", "externalId": "biz_1"})]


def test_creating_a_profile_is_safe_to_repeat(fake_zernio):
    # Zernio answers a repeat of the same Idempotency-Key with the first result (M3).
    zernio.create_profile("Wren Realty (biz_1)", "biz_1")
    assert fake_zernio.headers == [{"Idempotency-Key": "figgo-profile-biz_1"}]


def test_a_profile_zernio_already_has_for_this_business_is_used(fake_zernio):
    # Saving the id failed after Zernio made the profile: the next try mustn't get stuck on
    # "that name exists" (409) forever.
    fake_zernio.status = 409
    fake_zernio.refusal = {"error": "Profile name already exists",
                           "details": {"existingProfileId": "prof_existing"}}
    assert zernio.create_profile("Wren Realty (biz_1)", "biz_1") == "prof_existing"


def test_a_409_that_names_no_profile_is_still_an_error(fake_zernio):
    fake_zernio.status = 409
    with pytest.raises(zernio.ZernioError) as caught:
        zernio.create_profile("Wren Realty (biz_1)", "biz_1")
    assert caught.value.status == 409


def test_the_sign_in_link_names_the_profile_and_where_to_come_back(fake_zernio):
    url = zernio.instagram_sign_in_url(PROFILE, "http://localhost:5173/back")
    assert url == SIGN_IN
    assert fake_zernio.calls == [("GET", "/connect/instagram",
                                  {"profileId": PROFILE, "redirect_url": "http://localhost:5173/back"},
                                  None)]


def test_instagram_accounts_lists_this_profiles_linked_instagram(fake_zernio):
    assert zernio.instagram_accounts(PROFILE) == [
        zernio.Account(id="acc_1", username="wren.realty", display_name="Wren Realty")]
    assert fake_zernio.calls[0][2] == {"profileId": PROFILE}


def test_facebook_pages_come_with_their_names(fake_zernio):
    # M4: a Page is known by its name (Zernio's displayName).
    fake_zernio.accounts = [account("acc_1"), account("page_1", platform="facebook", username="wrenrealty")]
    assert zernio.accounts(PROFILE, "facebook") == [
        zernio.Account(id="page_1", username="wrenrealty", display_name="Wren Realty")]


def test_the_facebook_sign_in_link_uses_zernios_facebook_connect(fake_zernio):
    zernio.sign_in_url("facebook", PROFILE, "http://localhost:5173/back")
    assert fake_zernio.calls[0][:2] == ("GET", "/connect/facebook")


def test_an_unknown_platform_is_refused_before_zernio_is_asked(fake_zernio):
    with pytest.raises(ValueError):
        zernio.sign_in_url("tiktok", PROFILE, "http://localhost:5173/back")
    assert fake_zernio.calls == []


def test_instagram_accounts_leaves_out_everything_else(fake_zernio):
    fake_zernio.accounts = [
        account("acc_1"),
        account("acc_other", profile="prof_someone_else", username="not.ours"),
        account("acc_fb", platform="facebook"),
        account("acc_off", active=False),
    ]
    assert [a.id for a in zernio.instagram_accounts(PROFILE)] == ["acc_1"]


def test_a_profile_sent_as_a_plain_id_is_understood_too(fake_zernio):
    fake_zernio.accounts = [{**account("acc_1"), "profileId": PROFILE}]
    assert [a.id for a in zernio.instagram_accounts(PROFILE)] == ["acc_1"]


def test_no_linked_accounts_is_an_empty_list(fake_zernio):
    fake_zernio.accounts = []
    assert zernio.instagram_accounts(PROFILE) == []


def test_disconnect_asks_zernio_to_remove_the_account(fake_zernio):
    zernio.disconnect("acc_1")
    assert fake_zernio.calls == [("DELETE", "/accounts/acc_1", None, None)]


def test_disconnecting_an_account_zernio_no_longer_has_is_a_404(fake_zernio):
    # Zernio's docs: repeating a disconnect answers 404. The caller decides what that means.
    fake_zernio.status = 404
    with pytest.raises(zernio.ZernioError) as caught:
        zernio.disconnect("acc_1")
    assert caught.value.status == 404


def test_an_account_id_cannot_change_which_address_is_called(fake_zernio):
    zernio.disconnect("../profiles/prof_wren")
    assert fake_zernio.calls[0][1] == "/accounts/..%2Fprofiles%2Fprof_wren"


# --- when Zernio says no, or isn't there ------------------------------------------------------

def test_without_a_key_zernio_is_never_called(fake_zernio, monkeypatch):
    monkeypatch.setattr(config, "ZERNIO_API_KEY", "")
    assert zernio.is_configured() is False
    with pytest.raises(zernio.ZernioError) as caught:
        zernio.instagram_accounts(PROFILE)
    assert caught.value.status == 0
    assert fake_zernio.calls == []


@pytest.mark.parametrize("failure", [
    httpx.ConnectError("connection refused"),
    httpx.ReadTimeout("timed out"),
])
def test_zernio_unreachable_is_a_zernio_error(fake_zernio, failure):
    fake_zernio.fail = failure
    with pytest.raises(zernio.ZernioError) as caught:
        zernio.instagram_accounts(PROFILE)
    assert caught.value.status == 0


def test_an_unreadable_answer_is_a_zernio_error(monkeypatch):
    monkeypatch.setattr(zernio, "_send", lambda *a, **k: httpx.Response(200, text="<html>"))
    with pytest.raises(zernio.ZernioError):
        zernio.instagram_accounts(PROFILE)


def test_a_missing_sign_in_link_is_a_zernio_error(monkeypatch):
    monkeypatch.setattr(zernio, "_send", lambda *a, **k: httpx.Response(200, json={}))
    with pytest.raises(zernio.ZernioError):
        zernio.instagram_sign_in_url(PROFILE, "http://localhost:5173/back")


def test_a_missing_profile_id_is_a_zernio_error(monkeypatch):
    monkeypatch.setattr(zernio, "_send", lambda *a, **k: httpx.Response(201, json={"profile": {}}))
    with pytest.raises(zernio.ZernioError):
        zernio.create_profile("Wren Realty (biz_1)", "biz_1")


def test_zernios_own_error_text_goes_to_the_log(fake_zernio, caplog):
    fake_zernio.status = 402
    with pytest.raises(zernio.ZernioError) as caught:
        zernio.instagram_accounts(PROFILE)
    assert "plan" in str(caught.value)
    assert "refused" in caplog.text                    # the fake's own error text


def test_a_401_says_our_api_key_was_rejected(fake_zernio):
    fake_zernio.status = 401                          # what Zernio answers to a wrong key
    with pytest.raises(zernio.ZernioError) as caught:
        zernio.instagram_accounts(PROFILE)
    assert caught.value.status == 401
    assert "API key" in str(caught.value)             # str(...) is the error's message


# --- Facebook's "which Page?" step, shown by FIGGO (headless; 25 Nov 2026) -----------------

def test_facebook_sign_in_can_ask_zernio_not_to_show_its_page_screen(fake_zernio):
    zernio.sign_in_url("facebook", PROFILE, "https://figgo.example/back", headless=True)
    assert fake_zernio.calls[-1][2] == {"profileId": PROFILE, "redirect_url": "https://figgo.example/back",
                                        "headless": "true"}


def test_without_headless_the_sign_in_is_asked_for_as_before(fake_zernio):
    zernio.sign_in_url("instagram", PROFILE, "https://figgo.example/back")
    assert "headless" not in fake_zernio.calls[-1][2]


def test_the_pages_are_listed_without_their_access_tokens(fake_zernio):
    pages = zernio.facebook_pages(PROFILE, "temp-tok", "connect-tok")
    assert pages == [zernio.Page(id="123456789", name="Wren Realty", username="wrenrealty",
                                 category="Real estate agent")]
    assert "EAAG-page-secret" not in repr(pages)
    method, path, params, _ = fake_zernio.calls[-1]
    assert (method, path, params) == ("GET", "/connect/facebook/select-page", {"profileId": PROFILE})
    # The temporary token goes in a header, never the address (addresses get logged).
    assert fake_zernio.headers[-1] == {"X-Temp-Token": "temp-tok", "X-Connect-Token": "connect-tok"}


def test_without_a_connect_token_only_the_temporary_token_is_sent(fake_zernio):
    zernio.facebook_pages(PROFILE, "temp-tok", None)
    assert fake_zernio.headers[-1] == {"X-Temp-Token": "temp-tok"}


def test_a_page_zernio_sends_without_an_id_or_name_is_skipped(fake_zernio):
    fake_zernio.pages = [{"id": "", "name": "No id"}, {"id": "1"}, "junk",
                         {"id": 42, "name": "Wren Realty", "username": None}]
    assert zernio.facebook_pages(PROFILE, "t", None) == [zernio.Page(id="42", name="Wren Realty")]


def test_choosing_a_page_sends_what_zernio_asks_for_and_returns_the_account(fake_zernio):
    profile = {"id": "fb-user-1", "name": "Sam"}
    account_id = zernio.choose_facebook_page(PROFILE, "123456789", "temp-tok", profile, "connect-tok",
                                             "https://figgo.example/settings/connections")
    assert account_id == "acc_fb"
    assert fake_zernio.calls[-1] == ("POST", "/connect/facebook/select-page", None,
                                     {"profileId": PROFILE, "pageId": "123456789", "tempToken": "temp-tok",
                                      "userProfile": profile,
                                      "redirect_url": "https://figgo.example/settings/connections"})
    assert fake_zernio.headers[-1] == {"X-Temp-Token": "temp-tok", "X-Connect-Token": "connect-tok"}


def test_a_page_choice_answer_without_an_account_id_is_a_zernio_error(monkeypatch):
    monkeypatch.setattr(zernio, "_send", lambda *a, **k: httpx.Response(200, json={"message": "ok"}))
    with pytest.raises(zernio.ZernioError):
        zernio.choose_facebook_page(PROFILE, "1", "t", {}, None, "https://figgo.example/x")


def test_zernio_refusing_the_page_is_a_zernio_error_with_its_status(fake_zernio):
    fake_zernio.status = 404
    with pytest.raises(zernio.ZernioError) as refused:
        zernio.choose_facebook_page(PROFILE, "999", "t", {}, None, "https://figgo.example/x")
    assert refused.value.status == 404

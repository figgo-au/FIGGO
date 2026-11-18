"""The demo dashboard's addresses (insights/demo.py, /api/insights): FIGGO's own accounts
from a setting, numbers kept in memory, older numbers shown after a failed fetch.

Zernio is a FAKE here (a mock) answering with the sanitised copies of the real Facebook
replies captured 1 Nov (tests/fixtures/zernio/facebook_*_captured.json).
"""

from __future__ import annotations

import copy
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app as app_module
import config
from insights import demo
from insights import zernio_analytics as z
from insights.summary import UNAVAILABLE_MESSAGES

FIXTURES = Path(__file__).parent / "fixtures" / "zernio"


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


FB_POSTS, FB_PAGE = load("facebook_posts_list_captured"), load("facebook_page_insights_captured")
FB_ACCOUNT = FB_POSTS["posts"][0]["platforms"][0]["accountId"]
T0 = datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc)      # all 3 posts settled by then


class FakeZernio:
    """Stands in for zernio_analytics' read calls. Set `failure` to an InsightsError and
    every call raises it."""

    def __init__(self):
        self.calls: list[str] = []
        self.failure: z.InsightsError | None = None

    def _answer(self, what, body):
        self.calls.append(what)
        if self.failure:
            raise self.failure
        return copy.deepcopy(body)

    def posts(self, platform, account_id, since, until=None, *, page=1, limit=50):
        assert (platform, account_id) == ("facebook", FB_ACCOUNT), "asked for an account not in the setting"
        return self._answer("posts", FB_POSTS)

    def facebook_page(self, account_id, since, until):
        return self._answer("page", FB_PAGE)

    def instagram_account(self, account_id, since, until):
        raise AssertionError("Instagram isn't in the setting, so it must not be asked")


@pytest.fixture
def fake(monkeypatch):
    fake = FakeZernio()
    monkeypatch.setattr(z, "posts", fake.posts)
    monkeypatch.setattr(z, "facebook_page", fake.facebook_page)
    monkeypatch.setattr(z, "instagram_account", fake.instagram_account)
    return fake


@pytest.fixture
def clock(monkeypatch):
    """The routes' clock, starting at T0. Move it with clock.now = ..."""
    class Clock:
        now = T0
    monkeypatch.setattr(app_module, "_now", lambda: Clock.now)
    return Clock


@pytest.fixture
def client() -> TestClient:
    return TestClient(app_module.app)


@pytest.fixture
def facebook_only(monkeypatch):
    monkeypatch.setattr(config, "INSIGHTS_DEMO_ACCOUNTS", f"facebook:{FB_ACCOUNT}")


def facebook(body: dict) -> dict:
    return next(c for c in body["platforms"] if c["platform"] == "facebook")


# --- the setting ----------------------------------------------------------------------------

def test_the_setting_names_accounts_by_platform(monkeypatch):
    monkeypatch.setattr(config, "INSIGHTS_DEMO_ACCOUNTS", " instagram:ig1, facebook:fb1,facebook:fb2 ")
    assert demo.accounts() == {"instagram": {"ig1"}, "facebook": {"fb1", "fb2"}}


def test_a_platform_left_out_of_the_setting_has_no_accounts(monkeypatch):
    monkeypatch.setattr(config, "INSIGHTS_DEMO_ACCOUNTS", "facebook:fb1")
    assert demo.accounts()["instagram"] == set()


@pytest.mark.parametrize("setting", ["", "   "])
def test_an_unset_setting_means_no_insights(monkeypatch, setting):
    monkeypatch.setattr(config, "INSIGHTS_DEMO_ACCOUNTS", setting)
    with pytest.raises(demo.NotSetUp):
        demo.accounts()


@pytest.mark.parametrize("setting", ["tiktok:x", "facebook:", "facebook", "facebook:fb1,,", ":fb1"])
def test_a_setting_written_wrongly_is_refused_not_half_read(monkeypatch, setting):
    monkeypatch.setattr(config, "INSIGHTS_DEMO_ACCOUNTS", setting)
    with pytest.raises(demo.NotSetUp):
        demo.accounts()


# --- the dashboard address ------------------------------------------------------------------

def test_without_the_setting_the_dashboard_says_so_and_asks_zernio_nothing(client, fake, clock):
    r = client.get("/api/insights")
    assert r.status_code == 503
    assert r.json()["detail"] == "Insights aren't connected to any accounts on this server yet."
    assert fake.calls == []


def test_a_wrongly_written_setting_is_not_set_up_either(client, fake, clock, monkeypatch):
    monkeypatch.setattr(config, "INSIGHTS_DEMO_ACCOUNTS", "facebook")
    assert client.get("/api/insights").status_code == 503
    assert fake.calls == []


def test_the_dashboard_shows_the_named_accounts_real_numbers(client, fake, clock, facebook_only):
    r = client.get("/api/insights")
    assert r.status_code == 200
    body = r.json()
    # The last 30 days by default (Kalam, 18 Nov; FIGG-29). T0 is 1 Nov 20:00 in Sydney.
    assert (body["period"]["from"], body["period"]["to"], body["period"]["preset"]) == ("2026-10-03", "2026-11-01", "30d")
    assert [c["platform"] for c in body["platforms"]] == ["instagram", "facebook"]
    assert body["platforms"][0]["state"] == "not_connected"
    card = facebook(body)
    assert card["state"] == "ready"
    assert card["groups"]["all"]["totals"] == {"views": 33, "likes": 7, "comments": 3, "shares": 0, "clicks": 1}
    assert card["account"] == {"scope": "whole_account", "figures": {"views": 33, "engagements": 12},
                               "up_to": "2026-10-30"}
    assert card["fetched_at"] == "2026-11-01T09:00:00Z" and card["stale_since"] is None
    assert body["enquiries"]["state"] == "not_available"


def test_no_linked_account_id_reaches_the_browser(client, fake, clock, facebook_only):
    for path in ("/api/insights", "/api/insights/facebook"):
        assert FB_ACCOUNT not in client.get(path).text


def test_reloads_reuse_the_numbers_until_they_are_15_minutes_old(client, fake, clock, facebook_only):
    first = facebook(client.get("/api/insights").json())
    asked = len(fake.calls)
    clock.now = T0 + demo.FRESH_FOR - timedelta(seconds=1)
    again = facebook(client.get("/api/insights").json())
    assert len(fake.calls) == asked                 # Zernio not asked again
    assert again["fetched_at"] == first["fetched_at"]

    clock.now = T0 + demo.FRESH_FOR
    later = facebook(client.get("/api/insights").json())
    assert len(fake.calls) > asked
    assert later["fetched_at"] == "2026-11-01T09:15:00Z"


def test_a_failed_fetch_shows_the_older_numbers_and_says_why_and_from_when(client, fake, clock, facebook_only):
    client.get("/api/insights")
    fake.failure = z.InsightsError("unavailable", "could not reach Zernio")
    clock.now = T0 + demo.FRESH_FOR
    card = facebook(client.get("/api/insights").json())
    assert card["state"] == "ready"
    assert card["groups"]["all"]["totals"]["views"] == 33
    assert card["fetched_at"] == card["stale_since"] == "2026-11-01T09:00:00Z"
    assert card["stale_reason"] == UNAVAILABLE_MESSAGES["unavailable"]


def test_after_a_failure_zernio_is_asked_again_within_a_minute_not_15(client, fake, clock, facebook_only):
    fake.failure = z.InsightsError("unavailable", "could not reach Zernio")
    assert facebook(client.get("/api/insights").json())["state"] == "unavailable"
    asked = len(fake.calls)

    clock.now = T0 + demo.RETRY_AFTER_FAILURE - timedelta(seconds=1)
    client.get("/api/insights")
    assert len(fake.calls) == asked

    fake.failure = None
    clock.now = T0 + demo.RETRY_AFTER_FAILURE
    card = facebook(client.get("/api/insights").json())
    assert len(fake.calls) > asked
    assert card["state"] == "ready" and card["stale_since"] is None


def test_a_failure_with_nothing_older_says_unavailable_with_no_numbers(client, fake, clock, facebook_only):
    fake.failure = z.InsightsError("rate_limited", "429")
    card = facebook(client.get("/api/insights").json())
    assert card["state"] == "unavailable"
    assert card["message"] == UNAVAILABLE_MESSAGES["rate_limited"]
    assert card["groups"]["all"]["totals"] == {}


def test_a_new_day_fetches_again_even_when_the_numbers_are_minutes_old(client, fake, clock, facebook_only):
    # Fetched at 23:55, reloaded at 00:01 (Sydney): still fresh by age, but for yesterday's
    # 30 days. Sydney is UTC+11 in November.
    clock.now = datetime(2026, 11, 2, 12, 55, tzinfo=timezone.utc)
    client.get("/api/insights")
    asked = len(fake.calls)
    clock.now = datetime(2026, 11, 2, 13, 1, tzinfo=timezone.utc)
    body = client.get("/api/insights").json()
    assert (body["period"]["from"], body["period"]["to"]) == ("2026-10-05", "2026-11-03")
    assert len(fake.calls) > asked
    assert facebook(body)["fetched_at"] == "2026-11-02T13:01:00Z"


# --- one platform's address -----------------------------------------------------------------

def test_one_platform_comes_with_its_posts(client, fake, clock, facebook_only):
    r = client.get("/api/insights/facebook")
    assert r.status_code == 200
    body = r.json()
    assert body["platform"] == "facebook" and body["state"] == "ready"
    assert len(body["posts"]) == 3
    assert {p["origin"] for p in body["posts"]} == {"elsewhere"}
    assert all("account_id" not in p for p in body["posts"])


def test_the_dashboard_and_a_platform_share_one_fetch(client, fake, clock, facebook_only):
    client.get("/api/insights")
    asked = len(fake.calls)
    client.get("/api/insights/facebook")
    assert len(fake.calls) == asked


def test_a_platform_with_no_named_account_says_not_linked(client, fake, clock, facebook_only):
    body = client.get("/api/insights/instagram").json()
    assert body["state"] == "not_connected" and body["posts"] == []


def test_an_unknown_platform_is_a_404(client, fake, clock, facebook_only):
    assert client.get("/api/insights/tiktok").status_code == 404
    assert fake.calls == []


def test_one_platform_without_the_setting_says_not_set_up(client, fake, clock):
    assert client.get("/api/insights/facebook").status_code == 503


# --- the date filter (FIGG-29) --------------------------------------------------------------
# T0 is 1 Nov 2026 20:00 in Sydney. The three Facebook posts were published on 29 Oct (Sydney).

def test_a_ready_made_period_is_used_and_named(client, fake, clock, facebook_only):
    body = client.get("/api/insights?range=7d").json()
    assert (body["period"]["from"], body["period"]["to"], body["period"]["preset"]) == ("2026-10-26", "2026-11-01", "7d")
    assert facebook(body)["groups"]["all"]["posts_ready"] == 3


def test_a_custom_period_is_used_and_posts_outside_it_are_left_out(client, fake, clock, facebook_only):
    body = client.get("/api/insights?from=2026-10-01&to=2026-10-28").json()
    assert (body["period"]["from"], body["period"]["to"], body["period"]["preset"]) == ("2026-10-01", "2026-10-28", None)
    card = facebook(body)
    assert card["state"] == "no_posts" and card["groups"]["all"]["totals"] == {}
    # The account-wide figures are still the platform's own for those days, not 0 for "no posts".
    assert card["account"]["up_to"] == "2026-10-28"


@pytest.mark.parametrize("query, message", [
    ("?from=2026-11-01&to=2026-10-01", "on or before the end date"),
    ("?from=2026-10-01&to=2026-11-02", "can't be after today"),
    ("?from=2026-07-01&to=2026-10-30", "90 days or fewer"),
    ("?from=2025-01-01&to=2025-01-10", "363 days ago"),
    ("?from=2026-10-01", "both a start date and an end date"),
    ("?from=yesterday&to=2026-10-30", "isn't a date we can read"),
    ("?range=1y", "isn't one we offer"),
    ("?range=7d&from=2026-10-01&to=2026-10-02", "not both"),
])
def test_a_period_we_cant_use_is_a_400_with_the_reason_and_asks_zernio_nothing(client, fake, clock, facebook_only, query, message):
    for path in ("/api/insights", "/api/insights/facebook"):
        r = client.get(path + query)
        assert r.status_code == 400 and message in r.json()["detail"]
    assert fake.calls == []


def test_an_overlong_parameter_is_refused(client, fake, clock, facebook_only):
    assert client.get("/api/insights?from=" + "2" * 50 + "&to=2026-10-30").status_code == 422
    assert fake.calls == []


def test_each_period_keeps_its_own_numbers_so_switching_back_asks_zernio_nothing(client, fake, clock, facebook_only):
    client.get("/api/insights?range=7d")
    client.get("/api/insights?range=30d")
    asked = len(fake.calls)
    clock.now = T0 + timedelta(minutes=5)
    client.get("/api/insights?range=7d")
    client.get("/api/insights/facebook?range=30d")
    assert len(fake.calls) == asked


def test_a_failed_fetch_never_shows_another_periods_numbers(client, fake, clock, facebook_only):
    assert facebook(client.get("/api/insights?range=30d").json())["state"] == "ready"
    fake.failure = z.InsightsError("unavailable", "Zernio is down")
    card = facebook(client.get("/api/insights?range=7d").json())
    assert card["state"] == "unavailable" and card["stale_since"] is None
    assert card["groups"]["all"]["totals"] == {}


def test_at_most_8_periods_are_kept_per_platform(client, fake, clock, facebook_only):
    first = "?from=2026-10-01&to=2026-10-01"
    client.get("/api/insights" + first)
    for day in range(2, 10):                                   # 8 more periods
        client.get(f"/api/insights?from=2026-10-{day:02d}&to=2026-10-{day:02d}")
    asked = len(fake.calls)
    client.get("/api/insights" + first)                       # pushed out: asked again
    assert len(fake.calls) > asked


def test_one_platforms_page_carries_its_period(client, fake, clock, facebook_only):
    body = client.get("/api/insights/facebook?range=90d").json()
    assert (body["period"]["from"], body["period"]["to"], body["period"]["preset"]) == ("2026-08-04", "2026-11-01", "90d")
    assert len(body["posts"]) == 3

"""The dashboard's answer format (insights/schema.py): what the screens receive.

Zernio is a FAKE here (a mock), answering with the same test copies as the other insights
tests. No route exists yet: these build the answer directly from snapshots.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import typing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from insights import highlights, period, schema
from insights import snapshot as snap
from insights import zernio_analytics as z
from insights.summary import GROUPS, STATES

FIXTURES = Path(__file__).parent / "fixtures" / "zernio"
SINCE, UNTIL = date(2026, 9, 24), date(2026, 10, 23)
FETCHED = datetime(2026, 10, 23, 20, 0, tzinfo=timezone.utc)
PERIOD = period.Period(SINCE, UNTIL, None)


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


IG_LIST, IG_ACCOUNT_BODY = load("instagram_posts_list"), load("instagram_account_insights")
IG_LIST["pagination"] = {"page": 1, "limit": 5, "total": 5, "pages": 1}
FB_LIST, FB_PAGE_BODY = load("facebook_posts_list"), load("facebook_page_insights")
IG_ACCOUNT = IG_LIST["posts"][0]["platforms"][0]["accountId"]
FB_ACCOUNT = FB_LIST["posts"][0]["platforms"][0]["accountId"]


@pytest.fixture
def zernio(monkeypatch):
    class Fake:
        down = False

        def posts(self, platform, account_id, since, until=None, *, page=1, limit=50):
            if self.down:
                raise z.InsightsError("unavailable", "Zernio internal detail")
            return copy.deepcopy(IG_LIST if platform == "instagram" else FB_LIST)

        def account(self, account_id, since, until):
            return copy.deepcopy(IG_ACCOUNT_BODY if account_id == IG_ACCOUNT else FB_PAGE_BODY)

    fake = Fake()
    monkeypatch.setattr(z, "posts", fake.posts)
    monkeypatch.setattr(z, "instagram_account", fake.account)
    monkeypatch.setattr(z, "facebook_page", fake.account)
    return fake


def shown(platform, fetched_at=FETCHED):
    account = IG_ACCOUNT if platform == "instagram" else FB_ACCOUNT
    return snap.what_to_show(None, snap.take(platform, {account}, SINCE, UNTIL, fetched_at))


def as_browser_gets_it(model) -> dict:
    """The JSON the browser receives (FastAPI sends response models by alias)."""
    return json.loads(model.model_dump_json(by_alias=True))


def dashboard(zernio_fake, **overrides):
    cards = {"instagram": shown("instagram"), "facebook": shown("facebook"), **overrides}
    return as_browser_gets_it(schema.dashboard_out(PERIOD, FETCHED, cards))


# --- the period -----------------------------------------------------------------------------------

def test_the_period_is_labelled_from_and_to_with_the_pickers_limits(zernio):
    # FETCHED is 23 Oct 20:00 UTC: 24 Oct in Sydney, so that is the latest day allowed.
    assert dashboard(zernio)["period"] == {
        "from": "2026-09-24", "to": "2026-10-23", "preset": None, "default_preset": "30d",
        "earliest": "2025-10-26", "latest": "2026-10-24", "max_days": 90,
        "time_zone": "Australia/Sydney"}


def test_a_ready_made_period_is_named():
    assert schema.period_out(period.preset("7d", FETCHED), FETCHED).preset == "7d"


# --- every platform separately, always both, in a fixed order -----------------------------------------

def test_each_platform_has_its_own_card_in_a_fixed_order(zernio):
    assert [c["platform"] for c in dashboard(zernio)["platforms"]] == ["instagram", "facebook"]


def test_a_card_has_the_three_groups_and_the_whole_account_figures(zernio):
    ig = dashboard(zernio)["platforms"][0]
    assert set(ig["groups"]) == {"all", "figgo", "elsewhere"}
    assert ig["groups"]["all"]["totals"]["views"] == 19
    assert ig["account"] == {"scope": "whole_account",
                             "figures": {"reach": 3, "views": 74, "people_engaged": 0, "engagements": 0},
                             "up_to": "2026-10-20"}


def test_a_platform_never_fetched_yet_says_so_and_shows_no_numbers(zernio):
    fb = dashboard(zernio, facebook=None)["platforms"][1]
    assert fb["state"] == "fetching" and fb["message"]
    assert all(g["totals"] == {} for g in fb["groups"].values())
    assert fb["fetched_at"] is None


def test_one_platform_failing_still_shows_the_other(zernio):
    zernio.down = True
    failed_ig = shown("instagram")
    zernio.down = False
    body = dashboard(zernio, instagram=failed_ig)
    ig, fb = body["platforms"]
    assert ig["state"] == "unavailable" and ig["message"] and "internal detail" not in ig["message"]
    assert fb["state"] == "ready"


# --- unknown is never zero; old is never new ------------------------------------------------------------

def test_an_unknown_total_reaches_the_browser_as_null_not_zero(zernio):
    s = shown("instagram")
    s.card.groups["all"].totals["comments"] = None
    ig = dashboard(zernio, instagram=s)["platforms"][0]
    assert ig["groups"]["all"]["totals"]["comments"] is None


def test_older_numbers_say_when_they_were_fetched_and_why_they_are_old(zernio):
    earlier_time = FETCHED - timedelta(hours=6)
    earlier = snap.take("instagram", {IG_ACCOUNT}, SINCE, UNTIL, earlier_time)
    zernio.down = True
    failed = snap.take("instagram", {IG_ACCOUNT}, SINCE, UNTIL, FETCHED)
    ig = dashboard(zernio, instagram=snap.what_to_show(earlier, failed))["platforms"][0]
    assert ig["fetched_at"] == earlier_time.isoformat().replace("+00:00", "Z")
    assert ig["stale_since"] == ig["fetched_at"]
    assert ig["stale_reason"] == failed.card.message


def test_fresh_numbers_are_not_marked_old(zernio):
    ig = dashboard(zernio)["platforms"][0]
    assert ig["stale_since"] is None and ig["stale_reason"] is None
    assert ig["fetched_at"] == "2026-10-23T20:00:00Z"


# --- enquiries: one entry for the dashboard, not on the platform cards (Kalam, 29 Oct) -------------

def test_enquiries_are_shown_as_not_available_yet(zernio):
    body = dashboard(zernio)
    assert body["enquiries"]["state"] == "not_available"
    assert body["enquiries"]["message"]
    assert all("enquiries" not in c for c in body["platforms"])


# --- the detail page ------------------------------------------------------------------------------------

def test_the_summary_card_carries_no_post_list(zernio):
    assert all("posts" not in c for c in dashboard(zernio)["platforms"])


def test_the_detail_page_lists_each_post_with_where_it_was_made(zernio):
    detail = as_browser_gets_it(schema.detail_out("instagram", PERIOD, FETCHED, shown("instagram")))
    assert len(detail["posts"]) == 5
    first = detail["posts"][0]
    assert first["origin"] == "figgo" and first["state"] == "counting" and first["metrics"] == {}
    assert set(first) >= {"published_at", "url", "caption", "media_type", "last_updated", "thumbnail"}
    assert first["thumbnail"] == "https://example.com/media.jpg"     # the test copy's picture


# --- one business's private details never leave the server ---------------------------------------------

def test_no_linked_account_id_reaches_the_browser(zernio):
    text = json.dumps(dashboard(zernio)) + json.dumps(
        as_browser_gets_it(schema.detail_out("instagram", PERIOD, FETCHED, shown("instagram"))))
    assert IG_ACCOUNT not in text and FB_ACCOUNT not in text
    assert "account_id" not in text and "accountId" not in text


# --- the format stays in step with the code ------------------------------------------------------------

def test_every_card_state_is_in_the_format():
    allowed = set(typing.get_args(schema.CardState))
    assert allowed == set(STATES) | {"fetching"}


def test_the_groups_in_the_format_match_the_code():
    assert set(typing.get_args(schema.GroupName)) == set(GROUPS)


def test_the_format_can_be_documented():
    # FastAPI publishes these at /docs; building the schema must work.
    for model in (schema.DashboardOut, schema.PlatformDetailOut):
        assert model.model_json_schema()["title"]


# --- "What's working" under each card (Kalam, 9 Nov) ---------------------------------------------------

def test_a_card_carries_its_whats_working_facts(zernio):
    ig = dashboard(zernio)["platforms"][0]
    # The Instagram test copy: 4 settled posts (one still counting), so best vs usual needs 1 more.
    assert [f["kind"] for f in ig["highlights"]] == ["best_post", "post_types"]
    best = ig["highlights"][0]
    assert best["enough"] is False and best["needed"] == 1 and best["post"] is None


def test_the_best_post_reaches_the_browser_whole_so_the_page_can_name_it(zernio):
    s = shown("instagram")
    first = s.card.posts[0]
    s.card.posts = [dataclasses.replace(first, post_id=f"p{i}", state="ready", metrics={"views": v})
                    for i, v in enumerate((4, 6, 40, 6, 8))]
    best = dashboard(zernio, instagram=s)["platforms"][0]["highlights"][0]
    assert (best["enough"], best["best"], best["usual"], best["times"]) == (True, 40, 6, 6.7)
    assert best["post"]["post_id"] == "p2"
    assert set(best["post"]) >= {"published_at", "url", "caption", "media_type"}


@pytest.mark.parametrize("platform_state", ["fetching", "unavailable"])
def test_no_facts_when_there_are_no_numbers(zernio, platform_state):
    if platform_state == "fetching":
        ig = dashboard(zernio, instagram=None)["platforms"][0]
    else:
        zernio.down = True
        failed = shown("instagram")
        zernio.down = False
        ig = dashboard(zernio, instagram=failed)["platforms"][0]
    assert ig["state"] == platform_state and ig["highlights"] == []


def test_the_fact_kinds_in_the_format_match_the_code():
    assert set(typing.get_args(schema.HighlightKind)) == set(highlights.KINDS)

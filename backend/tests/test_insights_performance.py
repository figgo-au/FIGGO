"""One post's numbers, made honest (insights/performance.py).

Uses sanitised copies of real Zernio replies (tests/fixtures/zernio/, captured 24 Oct) and,
for Facebook, replies shaped like Zernio's docs (marked NOT CAPTURED in the file).
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import pytest

from insights.performance import METRICS, REPORTING_DELAY, from_zernio

FIXTURES = Path(__file__).parent / "fixtures" / "zernio"


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


SINGLE = load("instagram_post_single")             # published 2026-10-21 23:02 UTC, all zeros
IG_ACCOUNT = SINGLE["platformAnalytics"][0]["accountId"]
LIST = load("instagram_posts_list")


def at(text: str) -> datetime:
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


# --- unknown is not zero --------------------------------------------------------------------

def test_a_post_inside_the_reporting_delay_is_counting_with_no_numbers():
    # 45 hours after publishing: Zernio says all zeros, but Instagram may not have reported yet.
    [perf] = from_zernio(SINGLE, "instagram", {IG_ACCOUNT}, now=at("2026-10-23T20:00:00"))
    assert perf.state == "counting"
    assert perf.metrics == {}


def test_after_the_delay_a_zero_is_a_real_zero():
    [perf] = from_zernio(SINGLE, "instagram", {IG_ACCOUNT}, now=at("2026-10-24T00:30:00"))
    assert perf.state == "ready"
    assert perf.metrics["views"] == 0 and perf.metrics["likes"] == 0
    assert perf.last_updated == at("2026-10-23T19:32:45")


def test_the_delay_is_48_hours_on_instagram_and_24_on_facebook():
    assert REPORTING_DELAY["instagram"].total_seconds() == 48 * 3600
    assert REPORTING_DELAY["facebook"].total_seconds() == 24 * 3600


def test_a_post_with_real_numbers_keeps_them():
    item = LIST["posts"][1]                         # 2026-10-09: views 6, reach 2
    account = item["platforms"][0]["accountId"]
    [perf] = from_zernio(item, "instagram", {account}, now=at("2026-10-24T00:00:00"))
    assert perf.metrics["views"] == 6 and perf.metrics["reach"] == 2


# --- only numbers that apply ---------------------------------------------------------------

def test_instagram_keeps_only_its_own_numbers():
    [perf] = from_zernio(SINGLE, "instagram", {IG_ACCOUNT}, now=at("2026-10-24T00:30:00"))
    assert tuple(perf.metrics) == METRICS["instagram"]
    assert "impressions" not in perf.metrics        # a copy of views on Instagram
    assert "clicks" not in perf.metrics             # Instagram posts have no link clicks
    assert "igReelsAvgWatchTime" not in perf.metrics


def test_facebook_has_clicks_but_no_saves():
    item = load("facebook_posts_list")["posts"][1]
    account = item["platforms"][0]["accountId"]
    [perf] = from_zernio(item, "facebook", {account}, now=at("2026-10-24T00:00:00"))
    assert perf.metrics["clicks"] == 3
    assert "saves" not in perf.metrics


@pytest.mark.parametrize("bad", ["12", True, False, -3, 2.5, None, {"x": 1}])
def test_a_value_that_isnt_a_count_is_unknown_not_zero(bad):
    item = json.loads(json.dumps(SINGLE))
    item["platformAnalytics"][0]["analytics"]["likes"] = bad
    [perf] = from_zernio(item, "instagram", {IG_ACCOUNT}, now=at("2026-10-24T00:30:00"))
    assert perf.metrics["likes"] is None


def test_a_missing_number_is_unknown():
    item = json.loads(json.dumps(SINGLE))
    del item["platformAnalytics"][0]["analytics"]["shares"]
    [perf] = from_zernio(item, "instagram", {IG_ACCOUNT}, now=at("2026-10-24T00:30:00"))
    assert perf.metrics["shares"] is None


# --- only this business's accounts ------------------------------------------------------------

def test_numbers_from_another_account_are_dropped():
    assert from_zernio(SINGLE, "instagram", {"someone-elses-account"}, now=at("2026-10-24T00:30:00")) == []


def test_no_accounts_means_nothing_is_shown():
    assert from_zernio(SINGLE, "instagram", set(), now=at("2026-10-24T00:30:00")) == []


def test_another_platforms_entry_is_ignored():
    assert from_zernio(SINGLE, "facebook", {IG_ACCOUNT}, now=at("2026-10-24T00:30:00")) == []


def test_an_entry_that_failed_to_publish_is_ignored():
    item = json.loads(json.dumps(SINGLE))
    item["platformAnalytics"][0]["status"] = "failed"
    assert from_zernio(item, "instagram", {IG_ACCOUNT}, now=at("2026-10-24T00:30:00")) == []


# --- odd shapes --------------------------------------------------------------------------------

def test_without_a_publish_time_the_numbers_are_shown_as_given():
    item = json.loads(json.dumps(SINGLE))
    del item["publishedAt"]
    [perf] = from_zernio(item, "instagram", {IG_ACCOUNT}, now=at("2026-10-23T20:00:00"))
    assert perf.state == "ready" and perf.published_at is None


def test_an_unknown_platform_is_a_programming_error():
    with pytest.raises(ValueError):
        from_zernio(SINGLE, "myspace", {IG_ACCOUNT}, now=at("2026-10-24T00:30:00"))

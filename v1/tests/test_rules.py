"""The checks save_campaign runs. These are what stop a bad campaign from ever existing."""

from __future__ import annotations

from datetime import datetime

from campaigns import rules
from tests.conftest import BRIEF, NOW, SYDNEY, make_campaign, make_post


def check(campaign, source=BRIEF, now=NOW):
    return rules.validate_campaign(campaign, now_local=now, source_text=source)


def test_a_well_formed_campaign_passes():
    assert check(make_campaign()) == []


# --- Platform limits ---------------------------------------------------------------------

def test_instagram_caption_over_2200_is_rejected():
    c = make_campaign()
    c["posts"][0]["instagram_caption"] = "word " * 500
    assert any("2200" in e for e in check(c))


def test_the_limit_counts_hashtags_too():
    c = make_campaign()
    c["posts"][0]["instagram_caption"] = "x" * 2190
    assert any("2200" in e for e in check(c))


def test_too_few_and_too_many_hashtags():
    c = make_campaign()
    c["posts"][0]["hashtags"] = ["#One", "#Two"]
    c["posts"][1]["hashtags"] = ["#A", "#B", "#C", "#D", "#E", "#F"]
    errors = check(c)
    assert any("Day 1" in e and "hashtags" in e for e in errors)
    assert any("Day 2" in e and "hashtags" in e for e in errors)


def test_malformed_hashtags_are_rejected():
    c = make_campaign()
    c["posts"][0]["hashtags"] = ["#Balmain Real Estate", "InnerWest", "#JustListed"]
    assert any("'#Word'" in e for e in check(c))


def test_google_business_post_limit():
    c = make_campaign()
    c["posts"][0]["platforms"] = ["instagram", "google_business"]
    c["posts"][0]["google_business_post"] = "a" * 1600
    assert any("1500" in e for e in check(c))


def test_selected_platform_needs_its_copy():
    c = make_campaign()
    c["posts"][0]["platforms"] = ["instagram", "facebook"]
    assert any("facebook_post is empty" in e for e in check(c))


# --- Compliance --------------------------------------------------------------------------

def test_guarantees_are_rejected():
    c = make_campaign()
    c["posts"][2]["instagram_caption"] += " A guaranteed winner."
    assert any("guaranteed" in e for e in check(c))


def test_banned_words_match_whole_words_only():
    """'guaranteed' is banned; an unrelated word containing it is not."""
    c = make_campaign()
    c["posts"][2]["instagram_caption"] += " Unguaranteedly ordinary."
    assert not any("guarantee" in e for e in check(c))


def test_invented_percentage_is_rejected():
    source = "The market is down 10%. Create a 7-day campaign."
    c = make_campaign()
    c["posts"][0]["instagram_caption"] = "Balmain prices fell 12.4% this year."
    errors = check(c, source=source)
    assert any("12.4%" in e for e in errors)


def test_a_percentage_the_customer_gave_is_fine():
    source = "The market is down 10%. Create a 7-day campaign."
    c = make_campaign()
    for p in c["posts"]:
        p["instagram_caption"] = p["instagram_caption"].replace("guide $2.1m to $2.3m", "")
    c["posts"][0]["instagram_caption"] = "The market has come off about 10% from its peak."
    assert check(c, source=source) == []


def test_invented_price_is_rejected():
    c = make_campaign()
    c["posts"][0]["instagram_caption"] = "Priced to sell at $1.95m."
    assert any("$1.95m" in e for e in check(c))


def test_price_written_differently_but_equal_is_fine():
    """The customer wrote '2.1m to 2.3m'; '$2,100,000' is the same figure."""
    c = make_campaign()
    c["posts"][0]["instagram_caption"] = "Guide from $2,100,000."
    assert check(c) == []


def test_source_numbers_apply_a_range_multiplier_to_both_ends():
    found = rules.source_numbers("guide 2.1-2.3m")
    assert 2_100_000 in found and 2_300_000 in found


# --- Schedule ----------------------------------------------------------------------------

def test_must_start_today():
    tomorrow = NOW.date().replace(day=24)
    c = make_campaign()
    c["posts"] = [make_post(d, start=tomorrow) for d in range(1, 8)]
    assert any("must start today" in e for e in check(c))


def test_dates_must_be_consecutive():
    c = make_campaign()
    c["posts"][3]["date"] = "2026-10-15"
    assert any("consecutive" in e for e in check(c))


def test_a_time_already_past_today_is_rejected():
    c = make_campaign()
    c["posts"][0]["time"] = "07:00"      # it's 08:00
    assert any("in the past" in e for e in check(c))


def test_days_must_be_numbered_one_to_n():
    c = make_campaign()
    c["posts"][1]["day"] = 5
    assert any("Days must be" in e for e in check(c))


def test_late_at_night_the_campaign_may_start_tomorrow():
    late = datetime(2026, 9, 23, 23, 0, tzinfo=SYDNEY)
    c = make_campaign()
    c["posts"] = [make_post(d, start=late.date().replace(day=24)) for d in range(1, 8)]
    assert check(c, now=late) == []


def test_bad_time_format_is_rejected():
    c = make_campaign()
    c["posts"][0]["time"] = "6:30pm"
    assert any("HH:MM" in e for e in check(c))


# --- Variety -----------------------------------------------------------------------------

def test_two_captions_opening_the_same_way_are_rejected():
    c = make_campaign()
    c["posts"][1]["instagram_caption"] = c["posts"][0]["instagram_caption"]
    assert any("opens the same way" in e for e in check(c))


def test_instagram_text_puts_hashtags_after_a_blank_line():
    post = make_post(1)
    assert rules.instagram_text(post).endswith("\n\n#BalmainRealEstate #InnerWestSydney #JustListed")


# --- Cross-campaign scheduling: no platform gets two posts on the same day ----------------

def test_a_fixed_slot_on_the_same_day_and_platform_is_a_conflict():
    posts = [make_post(1, start=NOW.date())]
    taken = {(NOW.date(), "instagram"): True}
    errors = rules.schedule_conflicts(posts, taken)
    assert len(errors) == 1 and "instagram" in errors[0] and str(NOW.date()) in errors[0]


def test_a_flexible_slot_is_not_a_conflict():
    # Callers never pass flexible slots as conflicts -- they relocate the flexible post
    # instead and only report what's genuinely fixed.
    posts = [make_post(1, start=NOW.date())]
    taken = {(NOW.date(), "instagram"): False}
    assert rules.schedule_conflicts(posts, taken) == []


def test_no_entry_for_a_day_platform_is_not_a_conflict():
    posts = [make_post(1, start=NOW.date())]
    assert rules.schedule_conflicts(posts, {}) == []


def test_a_conflict_on_one_platform_does_not_flag_a_post_s_other_platforms():
    posts = [make_post(1, start=NOW.date(), platforms=["instagram", "facebook"])]
    taken = {(NOW.date(), "instagram"): True}
    errors = rules.schedule_conflicts(posts, taken)
    assert len(errors) == 1 and "instagram" in errors[0] and "facebook" not in errors[0]

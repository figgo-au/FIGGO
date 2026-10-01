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

# Cross-campaign scheduling (one post per platform per day) lives in campaigns/slots.py now,
# not here -- see tests/test_slots.py. It used to be a rules.py function; superseded by
# Kalam's more complete version (DST-safe, covers publishing/published, partial-platform
# drops) rather than kept alongside it as a second, competing implementation.


# --- The words on the image, and the prompt behind it ---------------------------------------

def test_a_headline_too_long_to_read_at_a_glance_is_rejected():
    c = make_campaign()
    c["posts"][0]["image_headline"] = "This is a very long headline that keeps on going here"
    assert any("Day 1" in e and "image_headline" in e and "too long" in e for e in check(c))


def test_an_empty_headline_is_rejected():
    c = make_campaign()
    c["posts"][0]["image_headline"] = "  "
    assert any("Day 1" in e and "image_headline is empty" in e for e in check(c))


def test_a_long_micro_label_and_too_many_points_are_rejected():
    c = make_campaign()
    c["posts"][0]["micro_label"] = "A label that is far too long to sit small"
    c["posts"][1]["key_points"] = ["One", "Two", "Three", "Four"]
    errors = check(c)
    assert any("Day 1" in e and "micro_label" in e for e in errors)
    assert any("Day 2" in e and "at most 3" in e for e in errors)


def test_an_invented_figure_on_the_image_is_caught_like_one_in_a_caption():
    c = make_campaign()
    c["posts"][0]["key_points"] = ["Homes here sold 12% above guide"]
    c["posts"][1]["micro_label"] = "Save $50k"
    errors = check(c)
    assert any("Day 1" in e and "12%" in e for e in errors)
    assert any("Day 2" in e and "$50k" in e for e in errors)


def test_an_image_prompt_must_not_name_a_real_place_business_or_person():
    from business.profile import DEMO_BUSINESS
    c = make_campaign()
    c["posts"][0]["image_prompt"] = "A leafy street in Balmain at dusk"
    c["posts"][1]["image_prompt"] = "Sophie Wren smiling at her desk"
    errors = rules.validate_campaign(c, now_local=NOW, source_text=BRIEF, profile=DEMO_BUSINESS)
    assert any("Day 1" in e and "image_prompt names Balmain" in e for e in errors)
    assert any("Day 2" in e and "Sophie Wren" in e for e in errors)
    # A word that merely contains a place name isn't a match.
    from campaigns import creative
    assert creative.named_in_prompt("A rozelleish street", DEMO_BUSINESS) == []

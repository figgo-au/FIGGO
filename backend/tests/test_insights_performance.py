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


def facebook_entry(**analytics) -> tuple[dict, str]:
    item = json.loads(json.dumps(load("facebook_posts_list")["posts"][1]))
    item["platforms"][0]["analytics"].update(analytics)
    return item, item["platforms"][0]["accountId"]


def test_facebook_views_come_from_zernios_impressions():
    # Real settled Facebook posts (1 Nov): "views" is 0 on every post, while "impressions"
    # (16, 10, 7) adds up to exactly the Page's own views (33). Reading "views" showed a false 0.
    item, account = facebook_entry(views=0, impressions=16)
    [perf] = from_zernio(item, "facebook", {account}, now=at("2026-10-24T00:00:00"))
    assert perf.metrics["views"] == 16
    assert "impressions" not in perf.metrics        # shown once, as views


def test_facebook_views_are_unknown_when_impressions_are_missing():
    item, account = facebook_entry(views=5)
    del item["platforms"][0]["analytics"]["impressions"]
    [perf] = from_zernio(item, "facebook", {account}, now=at("2026-10-24T00:00:00"))
    assert perf.metrics["views"] is None            # never Zernio's empty "views" field instead


def test_instagram_views_still_come_from_views():
    item = json.loads(json.dumps(SINGLE))
    item["platformAnalytics"][0]["analytics"].update(views=9, impressions=4)
    [perf] = from_zernio(item, "instagram", {IG_ACCOUNT}, now=at("2026-10-24T00:30:00"))
    assert perf.metrics["views"] == 9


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


# --- where the post was made (Kalam, 29 Oct) ------------------------------------------------------
# Checked against the real Zernio 29 Oct: "isExternal" is true on every post, so it can't tell
# them apart. "latePostId" can: all 15 posts the live app published have one that opens the
# same post; the 2 posts made by hand on the FIGGO Facebook Page have none.

NOW_SETTLED = at("2026-10-24T00:30:00")


def test_a_post_made_through_zernio_is_made_through_figgo():
    [perf] = from_zernio(SINGLE, "instagram", {IG_ACCOUNT}, now=NOW_SETTLED)
    assert SINGLE["isExternal"] is True              # the flag that does NOT tell them apart
    assert perf.origin == "figgo"


def test_every_post_in_a_list_reply_gets_its_origin():
    post = LIST["posts"][0]
    account = post["platforms"][0]["accountId"]
    [perf] = from_zernio(post, "instagram", {account}, now=NOW_SETTLED)
    assert perf.origin == "figgo"


@pytest.mark.parametrize("late_post_id", ["<removed>", None, ""])
def test_a_post_without_a_zernio_post_is_made_elsewhere(late_post_id):
    item = json.loads(json.dumps(SINGLE))
    if late_post_id == "<removed>":
        del item["latePostId"]
    else:
        item["latePostId"] = late_post_id
    [perf] = from_zernio(item, "instagram", {IG_ACCOUNT}, now=NOW_SETTLED)
    assert perf.origin == "elsewhere"


def test_origin_does_not_change_the_numbers():
    item = json.loads(json.dumps(SINGLE))
    del item["latePostId"]
    [figgo] = from_zernio(SINGLE, "instagram", {IG_ACCOUNT}, now=NOW_SETTLED)
    [elsewhere] = from_zernio(item, "instagram", {IG_ACCOUNT}, now=NOW_SETTLED)
    assert figgo.metrics == elsewhere.metrics and figgo.state == elsewhere.state


# --- a short caption, so the owner can tell posts apart (detail page, scenario 6) ----------------

def with_content(content) -> dict:
    item = json.loads(json.dumps(SINGLE))
    item["content"] = content
    return item


def test_a_long_caption_is_cut_to_100_characters():
    [perf] = from_zernio(with_content("Spring sale " * 20), "instagram", {IG_ACCOUNT}, now=NOW_SETTLED)
    assert len(perf.caption) == 100 and perf.caption.endswith("…")
    assert perf.caption.startswith("Spring sale Spring sale")


def test_line_breaks_and_extra_spaces_are_collapsed():
    [perf] = from_zernio(with_content("  New stock\n\n in today  "), "instagram", {IG_ACCOUNT}, now=NOW_SETTLED)
    assert perf.caption == "New stock in today"


def test_a_short_caption_is_kept_whole():
    [perf] = from_zernio(with_content("x" * 100), "instagram", {IG_ACCOUNT}, now=NOW_SETTLED)
    assert perf.caption == "x" * 100


@pytest.mark.parametrize("content", [None, "", "   ", 42, ["not", "text"]])
def test_no_readable_caption_is_none(content):
    [perf] = from_zernio(with_content(content), "instagram", {IG_ACCOUNT}, now=NOW_SETTLED)
    assert perf.caption is None


# --- real Facebook replies (captured 1 Nov: the FIGGO Page's 3 posts, made by hand on 28 Oct) ----

FB_SINGLE = load("facebook_post_single_captured")   # the third post: a caption, Kalam's "haha"
FB_REAL = load("facebook_posts_list_captured")
FB_REAL_ACCOUNT = FB_SINGLE["platformAnalytics"][0]["accountId"]
FB_SETTLED = at("2026-11-01T09:00:00")


def test_a_real_facebook_post_shows_its_real_numbers():
    [perf] = from_zernio(FB_SINGLE, "facebook", {FB_REAL_ACCOUNT}, now=FB_SETTLED)
    assert perf.state == "ready"
    assert perf.metrics == {"views": 7, "reach": 3, "likes": 2, "comments": 0, "shares": 0, "clicks": 0}


def test_on_facebook_likes_count_every_reaction():
    # Kalam, 1 Nov: on Facebook this post has 1 like and 1 "haha"; Zernio's "likes" is 2.
    [perf] = from_zernio(FB_SINGLE, "facebook", {FB_REAL_ACCOUNT}, now=FB_SETTLED)
    assert perf.metrics["likes"] == 2


def test_real_facebook_posts_made_by_hand_are_made_elsewhere_and_keep_no_caption():
    perfs = [p for item in FB_REAL["posts"]
             for p in from_zernio(item, "facebook", {FB_REAL_ACCOUNT}, now=FB_SETTLED)]
    assert [p.origin for p in perfs] == ["elsewhere"] * 3          # latePostId is null on all three
    assert [p.caption is None for p in perfs] == [False, True, True]   # two were posted without text


def test_a_real_facebook_post_on_its_first_day_is_counting():
    [perf] = from_zernio(FB_SINGLE, "facebook", {FB_REAL_ACCOUNT}, now=at("2026-10-29T21:00:00"))
    assert perf.state == "counting" and perf.metrics == {}         # 23 h 41 min after publishing


# --- odd shapes --------------------------------------------------------------------------------

def test_without_a_publish_time_the_numbers_are_shown_as_given():
    item = json.loads(json.dumps(SINGLE))
    del item["publishedAt"]
    [perf] = from_zernio(item, "instagram", {IG_ACCOUNT}, now=at("2026-10-23T20:00:00"))
    assert perf.state == "ready" and perf.published_at is None


def test_an_unknown_platform_is_a_programming_error():
    with pytest.raises(ValueError):
        from_zernio(SINGLE, "myspace", {IG_ACCOUNT}, now=at("2026-10-24T00:30:00"))


# --- the post's picture, so the owner can see which post it is (Kalam, 9 Nov) -----------------------
# Zernio gives "thumbnailUrl" and "mediaItems" (each with "url", "thumbnail", "type"). Seen 9 Nov:
# older posts point at Zernio's own copy (media.zernio.com); newer Instagram posts and Facebook
# posts point at the platform's servers, and those links expire after 2-3 days. The address is
# not trusted: only an https address is kept.

def picture_of(**fields):
    item = {**LIST["posts"][1], **fields}
    account = item["platforms"][0]["accountId"]
    [perf] = from_zernio(item, "instagram", {account}, now=at("2026-10-24T00:00:00"))
    return perf.thumbnail


def test_the_picture_is_zernios_thumbnail():
    assert picture_of(thumbnailUrl="https://media.zernio.com/a.jpg") == "https://media.zernio.com/a.jpg"


def test_without_a_thumbnail_the_first_media_items_thumbnail_then_its_picture():
    assert picture_of(thumbnailUrl=None, mediaItems=[{"type": "image", "url": "https://x.test/full.jpg",
                                                      "thumbnail": "https://x.test/small.jpg"}]) == "https://x.test/small.jpg"
    assert picture_of(thumbnailUrl=None, mediaItems=[{"type": "image", "url": "https://x.test/full.jpg"}]) \
        == "https://x.test/full.jpg"


def test_a_videos_own_address_is_never_used_as_a_picture():
    assert picture_of(thumbnailUrl=None, mediaItems=[{"type": "video", "url": "https://x.test/clip.mp4"}]) is None


@pytest.mark.parametrize("address", ["http://x.test/a.jpg", "javascript:alert(1)", "data:image/png;base64,AAAA",
                                     "//x.test/a.jpg", "", 42, None])
def test_only_an_https_address_is_kept(address):
    assert picture_of(thumbnailUrl=address, mediaItems=[]) is None


def test_no_picture_at_all_is_none():
    assert picture_of(thumbnailUrl=None, mediaItems=None) is None

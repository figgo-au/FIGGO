"""One card per platform (insights/summary.py): honest totals, and a failing platform never
hides another.

Zernio is a FAKE here (a mock) answering with sanitised copies of real Instagram replies
(captured 24 Oct) and Facebook replies shaped like Zernio's docs (marked NOT CAPTURED).
"""

from __future__ import annotations

import copy
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

import config
from insights import summary as s
from insights import zernio_analytics as z

FIXTURES = Path(__file__).parent / "fixtures" / "zernio"
SINCE, UNTIL = date(2026, 9, 24), date(2026, 10, 24)


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


IG_LIST, IG_ACCOUNT_BODY = load("instagram_posts_list"), load("instagram_account_insights")
# The real captured reply (24 Oct): reach 3, views 74, and 0 people engaged / 0 engagements.
IG_WHOLE_ACCOUNT = {"reach": 3, "views": 74, "people_engaged": 0, "engagements": 0}
# The captured reply is page 1 of 3 (15 posts). Most tests want "these are all the posts",
# so they use a copy that says it is the only page; paging has its own tests below.
IG_LIST["pagination"] = {"page": 1, "limit": 5, "total": 5, "pages": 1}
FB_LIST, FB_PAGE_BODY = load("facebook_posts_list"), load("facebook_page_insights")
IG_ACCOUNT = IG_LIST["posts"][0]["platforms"][0]["accountId"]
FB_ACCOUNT = FB_LIST["posts"][0]["platforms"][0]["accountId"]
NOW = datetime(2026, 10, 23, 20, 0, tzinfo=timezone.utc)   # the newest IG post is 45 h old


class FakeZernio:
    """Stands in for zernio_analytics' read calls. Set `posts_reply`/`account_reply` to a
    body, a list of bodies (one per page) or an InsightsError to raise."""

    def __init__(self, posts_reply, account_reply):
        self.posts_reply, self.account_reply = posts_reply, account_reply
        self.calls: list[tuple] = []
        self.post_dates: list[tuple] = []          # (fromDate, toDate) of each post-list call

    def _answer(self, reply, page=1):
        if isinstance(reply, z.InsightsError):
            raise reply
        if isinstance(reply, list):
            return copy.deepcopy(reply[page - 1])
        return copy.deepcopy(reply)

    def posts(self, platform, account_id, since, until=None, *, page=1, limit=50):
        self.calls.append(("posts", platform, account_id, page))
        self.post_dates.append((since, until))
        return self._answer(self.posts_reply, page)

    def account(self, account_id, since, until):
        self.calls.append(("account", account_id, since, until))
        return self._answer(self.account_reply)


@pytest.fixture
def use(monkeypatch):
    def install(posts_reply, account_reply):
        fake = FakeZernio(posts_reply, account_reply)
        monkeypatch.setattr(z, "posts", fake.posts)
        monkeypatch.setattr(z, "instagram_account", fake.account)
        monkeypatch.setattr(z, "facebook_page", fake.account)
        return fake
    return install


# --- a normal card -------------------------------------------------------------------------------

def test_instagram_card_adds_up_only_settled_posts(use):
    use(IG_LIST, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.state == "ready"
    assert (card.groups["all"].posts_ready, card.groups["all"].posts_counting) == (4, 1)
    assert card.groups["all"].totals["views"] == 6 + 7 + 4 + 2         # the 45-hour-old post is left out
    assert card.groups["all"].totals["likes"] == 0                     # settled zeros are real zeros


def test_reach_is_never_added_up_across_posts(use):
    use(IG_LIST, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert "reach" not in card.groups["all"].totals
    assert card.account == IG_WHOLE_ACCOUNT               # the account's own figure


def test_the_card_says_how_fresh_it_is_and_that_it_may_be_delayed(use):
    use(IG_LIST, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.last_updated == datetime(2026, 10, 23, 7, 48, 18, tzinfo=timezone.utc)  # oldest shown
    assert card.delayed is True                          # a post still counting, and Zernio says stale


def test_a_total_is_unknown_if_any_settled_post_is_unknown(use):
    reply = copy.deepcopy(IG_LIST)
    reply["posts"][2]["platforms"][0]["analytics"]["comments"] = None
    use(reply, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.groups["all"].totals["comments"] is None               # "—", not a smaller number
    assert card.groups["all"].totals["views"] == 19                    # the others are unaffected


def test_facebook_card_from_docs_shaped_replies(use):
    use(FB_LIST, FB_PAGE_BODY)
    card = s.summarise("facebook", {FB_ACCOUNT}, SINCE, UNTIL, NOW)
    assert (card.groups["all"].posts_ready, card.groups["all"].posts_counting) == (1, 1)   # 11-hour-old post still counting
    assert card.groups["all"].totals == {"views": 40, "likes": 5, "comments": 2, "shares": 1, "clicks": 3}
    assert card.account == {"views": 120, "engagements": 11}


FB_REAL, FB_REAL_PAGE = load("facebook_posts_list_captured"), load("facebook_page_insights_captured")
FB_REAL_ACCOUNT = FB_REAL["posts"][0]["platforms"][0]["accountId"]


def test_facebook_card_from_real_replies(use):
    # Captured 1 Nov from the FIGGO Page: 3 posts made by hand on 28 Oct, all settled.
    use(FB_REAL, FB_REAL_PAGE)
    card = s.summarise("facebook", {FB_REAL_ACCOUNT}, date(2026, 10, 3), date(2026, 11, 1),
                       datetime(2026, 11, 1, 9, 0, tzinfo=timezone.utc))
    every = card.groups["all"]
    assert card.state == "ready" and (every.posts_ready, every.posts_counting) == (3, 0)
    assert every.totals == {"views": 33, "likes": 7, "comments": 3, "shares": 0, "clicks": 1}
    assert card.groups["elsewhere"] == every and card.groups["figgo"].totals == {}
    assert card.account == {"views": 33, "engagements": 12}
    # The posts' views add up to exactly the Page's own views: the check that impressions are
    # Facebook's real per-post views (the Page had no other posts in the period).
    assert every.totals["views"] == card.account["views"]


# --- states other than "ready" ---------------------------------------------------------------------

def test_no_linked_account_is_not_connected_and_asks_nothing(use):
    fake = use(IG_LIST, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", set(), SINCE, UNTIL, NOW)
    assert card.state == "not_connected"
    assert fake.calls == []


def test_connected_with_nothing_published_is_no_posts(use):
    empty = {"posts": [], "pagination": {"page": 1, "pages": 1}}
    use(empty, IG_ACCOUNT_BODY)
    assert s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW).state == "no_posts"


def test_only_new_posts_is_counting_with_no_totals(use):
    reply = copy.deepcopy(IG_LIST)
    reply["posts"] = reply["posts"][:1]                  # just the 45-hour-old post
    use(reply, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.state == "counting" and card.groups["all"].totals == {}


def test_without_a_key_the_card_says_not_set_up(monkeypatch):
    # The real read calls run here; with no key they stop before sending anything.
    monkeypatch.setattr(config, "ZERNIO_API_KEY", "")
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.state == "unavailable"
    assert card.message == s.UNAVAILABLE_MESSAGES["not_configured"]


# --- one failing source never hides another -----------------------------------------------------------

@pytest.mark.parametrize("kind", ["unavailable", "rate_limited", "unauthorized", "not_included", "bad_reply"])
def test_a_failing_platform_gets_a_plain_message_and_no_numbers(use, kind):
    use(z.InsightsError(kind, "Zernio said: internal detail xyz"), IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.state == "unavailable"
    assert card.groups["all"].totals == {} and card.posts == []
    assert card.message == s.UNAVAILABLE_MESSAGES[kind]
    assert "xyz" not in card.message                     # Zernio's wording stays in the logs


def test_instagram_down_does_not_hide_facebook(monkeypatch):
    def posts(platform, account_id, since, until=None, *, page=1, limit=50):
        if platform == "instagram":
            raise z.InsightsError("unavailable", "down")
        return copy.deepcopy(FB_LIST)

    monkeypatch.setattr(z, "posts", posts)
    monkeypatch.setattr(z, "facebook_page", lambda *a: copy.deepcopy(FB_PAGE_BODY))
    ig = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    fb = s.summarise("facebook", {FB_ACCOUNT}, SINCE, UNTIL, NOW)
    assert ig.state == "unavailable"
    assert fb.state == "ready" and fb.groups["all"].totals["views"] == 40


def test_account_figures_failing_still_shows_the_posts(use):
    use(IG_LIST, z.InsightsError("unavailable", "down"))
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.state == "ready" and card.groups["all"].totals["views"] == 19
    assert card.account == {"reach": None, "views": None, "people_engaged": None, "engagements": None}
    assert any("Account-wide" in n for n in card.notes)


# --- made through FIGGO / made elsewhere (Kalam, 29 Oct) -----------------------------------------------
# Each platform keeps its own card; inside it, per-post numbers come in three groups. In the
# Instagram test copy, post 0 is still counting and posts 1-4 have views 6, 7, 4 and 2.

def made_elsewhere(reply: dict, *indexes: int) -> dict:
    """A copy of `reply` in which the given posts were made by hand (no Zernio post)."""
    out = copy.deepcopy(reply)
    for i in indexes:
        out["posts"][i].pop("latePostId", None)
    return out


def test_a_card_has_the_three_groups(use):
    use(IG_LIST, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert list(card.groups) == ["all", "figgo", "elsewhere"]


def test_all_posts_made_through_figgo_leave_elsewhere_empty(use):
    use(IG_LIST, IG_ACCOUNT_BODY)                        # every live-app post has a Zernio post
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.groups["figgo"] == card.groups["all"]
    elsewhere = card.groups["elsewhere"]
    assert (elsewhere.posts_ready, elsewhere.posts_counting, elsewhere.totals) == (0, 0, {})


def test_mixed_posts_are_counted_in_their_own_group_and_add_up(use):
    use(made_elsewhere(IG_LIST, 3, 4), IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    figgo, elsewhere, every = (card.groups[g] for g in ("figgo", "elsewhere", "all"))
    assert (figgo.posts_ready, figgo.posts_counting) == (2, 1)
    assert (elsewhere.posts_ready, elsewhere.posts_counting) == (2, 0)
    assert figgo.totals["views"] == 6 + 7
    assert elsewhere.totals["views"] == 4 + 2
    for name, total in every.totals.items():
        assert figgo.totals[name] + elsewhere.totals[name] == total


def test_a_counting_post_made_elsewhere_has_no_numbers_in_its_group(use):
    use(made_elsewhere(IG_LIST, 0), IG_ACCOUNT_BODY)     # post 0 is the 45-hour-old one
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    elsewhere = card.groups["elsewhere"]
    assert (elsewhere.posts_ready, elsewhere.posts_counting, elsewhere.totals) == (0, 1, {})
    assert card.groups["figgo"].totals["views"] == 19


def test_an_unknown_number_makes_only_its_own_groups_total_unknown(use):
    reply = made_elsewhere(IG_LIST, 3, 4)
    reply["posts"][2]["platforms"][0]["analytics"]["comments"] = None   # a FIGGO post
    use(reply, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.groups["figgo"].totals["comments"] is None
    assert card.groups["all"].totals["comments"] is None
    assert card.groups["elsewhere"].totals["comments"] == 0


def test_reach_is_not_added_up_in_any_group(use):
    use(made_elsewhere(IG_LIST, 3, 4), IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert all("reach" not in group.totals for group in card.groups.values())
    assert card.account == IG_WHOLE_ACCOUNT               # the whole account, shown once


# --- Instagram's whole-account engagement (9 Nov: for the "Engaged" stage) ------------------------------
# Zernio's Instagram account reply also carries accounts_engaged (people) and total_interactions
# (likes, comments, saves, shares...), seen filled in a real reply on 9 Nov. Named like
# Facebook's figure for the same kind of count: "engagements".

def test_instagram_whole_account_has_people_engaged_and_engagements(use):
    body = copy.deepcopy(IG_ACCOUNT_BODY)
    body["metrics"]["accounts_engaged"]["total"] = 1
    body["metrics"]["total_interactions"]["total"] = 4
    use(IG_LIST, body)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.account == {"reach": 3, "views": 74, "people_engaged": 1, "engagements": 4}


def test_a_missing_or_unreadable_engagement_figure_is_unknown_not_zero(use):
    body = copy.deepcopy(IG_ACCOUNT_BODY)
    del body["metrics"]["accounts_engaged"]
    body["metrics"]["total_interactions"]["total"] = "4"
    use(IG_LIST, body)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.account == {"reach": 3, "views": 74, "people_engaged": None, "engagements": None}


def test_only_posts_made_elsewhere_still_make_a_ready_card(use):
    use(made_elsewhere(IG_LIST, 0, 1, 2, 3, 4), IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.state == "ready"
    assert card.groups["figgo"].totals == {} and card.groups["elsewhere"].totals["views"] == 19


# --- account-wide figures: settled days only (Kalam, 29 Oct: option A) -------------------------------------
# Real Page insights on 29 Oct said 0 views and 0 engagements while the posts already had
# 2 likes and 2 comments: a day still being counted reads as 0. So account-wide figures are
# asked for only up to the last whole day the platform has finished counting.

@pytest.mark.parametrize("platform, posts, body, account, last_settled", [
    # NOW is 23 Oct 20:00 UTC. Instagram: 48 h back is 21 Oct 20:00, so 20 Oct is the last whole day.
    ("instagram", IG_LIST, IG_ACCOUNT_BODY, IG_ACCOUNT, date(2026, 10, 20)),
    # Facebook: 24 h back is 22 Oct 20:00, so 21 Oct is the last whole day.
    ("facebook", FB_LIST, FB_PAGE_BODY, FB_ACCOUNT, date(2026, 10, 21)),
])
def test_account_figures_stop_at_the_last_day_the_platform_has_finished(use, platform, posts, body,
                                                                         account, last_settled):
    fake = use(posts, body)
    card = s.summarise(platform, {account}, SINCE, UNTIL, NOW)
    assert [c for c in fake.calls if c[0] == "account"] == [("account", account, SINCE, last_settled)]
    assert card.account_until == last_settled          # so the card can say "up to 21 Oct"


def test_an_earlier_end_than_the_settled_day_is_kept(use):
    fake = use(IG_LIST, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, date(2026, 10, 10), NOW)
    assert [c[3] for c in fake.calls if c[0] == "account"] == [date(2026, 10, 10)]
    assert card.account_until == date(2026, 10, 10)


def test_a_period_with_no_settled_day_asks_nothing_and_shows_no_account_figures(use):
    # A period that starts yesterday: no day in it is settled on Facebook yet.
    fake = use(FB_LIST, FB_PAGE_BODY)
    card = s.summarise("facebook", {FB_ACCOUNT}, date(2026, 10, 22), UNTIL, NOW)
    assert not [c for c in fake.calls if c[0] == "account"]
    assert card.account == {"views": None, "engagements": None}   # "—", never 0
    assert card.account_until is None
    assert any("still being counted" in n for n in card.notes)
    # The posts still show without the account figures: the one published in the period
    # (23 Oct) is there, still counting. (Until FIGG-29 this said 40 views: those were the
    # 15 Oct post's, outside this period; the fake Zernio doesn't filter by date, and the
    # code used to rely on Zernio for that.)
    assert card.state == "counting"
    assert (card.groups["all"].posts_counting, card.groups["all"].posts_ready) == (1, 0)


def test_zernios_standing_delay_notice_alone_does_not_mark_the_card_delayed(use):
    # Every account reply says "may be delayed up to 48 hours", but we only asked for settled
    # days. With every post settled and nothing stale, the card is not delayed.
    reply = copy.deepcopy(IG_LIST)
    reply["posts"] = reply["posts"][1:]                # drop the 45-hour-old post
    reply["overview"]["dataStaleness"]["staleAccountCount"] = 0
    use(reply, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.groups["all"].posts_counting == 0
    assert card.delayed is False


# --- only this business's accounts -----------------------------------------------------------------------

def test_posts_from_another_account_in_the_reply_are_not_counted(use):
    # Zernio answers with posts belonging to an account this business doesn't own.
    use(IG_LIST, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {"this-business-account"}, SINCE, UNTIL, NOW)
    assert card.posts == []
    assert card.state == "no_posts"


# --- bounded work ---------------------------------------------------------------------------------------

def test_every_page_is_read(use):
    page1 = copy.deepcopy(IG_LIST)
    page1["posts"] = page1["posts"][:3]
    page1["pagination"] = {"page": 1, "limit": 3, "total": 5, "pages": 2}
    page2 = copy.deepcopy(IG_LIST)
    page2["posts"] = page2["posts"][3:]
    page2["pagination"] = {"page": 2, "limit": 3, "total": 5, "pages": 2}
    use([page1, page2], IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.groups["all"].posts_ready + card.groups["all"].posts_counting == 5
    assert card.groups["all"].totals["views"] == 19


def test_a_post_that_shifts_onto_the_next_page_is_counted_once(use):
    # A new post published mid-way pushes page 1's last post onto page 2 as well.
    page1 = copy.deepcopy(IG_LIST)
    page1["posts"] = page1["posts"][:3]
    page1["pagination"] = {"page": 1, "limit": 3, "total": 5, "pages": 2}
    page2 = copy.deepcopy(IG_LIST)
    page2["posts"] = page2["posts"][2:]                 # repeats the third post
    page2["pagination"] = {"page": 2, "limit": 3, "total": 6, "pages": 2}
    use([page1, page2], IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.groups["all"].posts_ready + card.groups["all"].posts_counting == 5
    assert card.groups["all"].totals["views"] == 19


def test_a_busy_account_stops_after_four_pages_and_says_so(use):
    page = copy.deepcopy(IG_LIST)
    page["pagination"] = {"page": 1, "limit": 50, "total": 600, "pages": 12}
    fake = use([page] * 12, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert [c[3] for c in fake.calls if c[0] == "posts"] == [1, 2, 3, 4]
    assert card.truncated is True
    assert any("latest 200 posts" in n for n in card.notes)


# --- the period (FIGG-29) ------------------------------------------------------------------------
# NOW is 23 Oct 20:00 UTC, which is 24 Oct 07:00 in Sydney. The Instagram posts were published
# 8 Oct 22:01-22:03 UTC (9 Oct in Sydney), 9 Oct 23:00 UTC (10 Oct) and 21 Oct 23:02 UTC (22 Oct).

def test_only_posts_published_on_the_periods_sydney_days_count(use):
    fake = use(IG_LIST, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, date(2026, 10, 9), date(2026, 10, 10), NOW)
    assert sorted(p.published_at.isoformat()[:16] for p in card.posts) == [
        "2026-10-08T22:01", "2026-10-08T22:02", "2026-10-08T22:03", "2026-10-09T23:00"]
    # Zernio is asked for a day more on each side (its days are UTC days).
    assert fake.post_dates == [(date(2026, 10, 8), date(2026, 10, 11))]


def test_a_post_published_on_the_21st_in_utc_counts_on_the_22nd_in_sydney(use):
    use(IG_LIST, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, date(2026, 10, 22), date(2026, 10, 22), NOW)
    assert [p.published_at.isoformat()[:16] for p in card.posts] == ["2026-10-21T23:02"]
    card = s.summarise("instagram", {IG_ACCOUNT}, date(2026, 10, 21), date(2026, 10, 21), NOW)
    assert card.posts == [] and card.state == "no_posts"


def test_a_period_ending_today_asks_zernio_for_no_end_date(use):
    fake = use(IG_LIST, IG_ACCOUNT_BODY)
    s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)            # UNTIL is today in Sydney
    assert fake.post_dates == [(date(2026, 9, 23), None)]


def test_a_post_with_no_publish_time_is_left_out(use):
    listing = copy.deepcopy(IG_LIST)
    listing["posts"][0]["publishedAt"] = None
    use(listing, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert len(card.posts) == 4


def test_facebook_figures_for_90_days_come_in_two_parts_added_up(use):
    fake = use(FB_LIST, FB_PAGE_BODY)                          # 120 views, 11 engagements a part
    card = s.summarise("facebook", {FB_ACCOUNT}, date(2026, 7, 1), date(2026, 9, 28), NOW)
    assert [c[2:] for c in fake.calls if c[0] == "account"] == [
        (date(2026, 7, 1), date(2026, 9, 27)), (date(2026, 9, 28), date(2026, 9, 28))]   # 89 days + 1
    assert card.account == {"views": 240, "engagements": 22}
    assert card.account_until == date(2026, 9, 28)


def test_a_figure_unknown_in_either_part_is_unknown_not_half_counted(use, monkeypatch):
    use(FB_LIST, FB_PAGE_BODY)
    unknown = copy.deepcopy(FB_PAGE_BODY)
    del unknown["metrics"]["page_media_view"]
    replies = iter([FB_PAGE_BODY, unknown])
    monkeypatch.setattr(z, "facebook_page", lambda account_id, since, until: copy.deepcopy(next(replies)))
    card = s.summarise("facebook", {FB_ACCOUNT}, date(2026, 7, 1), date(2026, 9, 28), NOW)
    assert card.account == {"views": None, "engagements": 22}


def test_instagram_figures_for_90_days_are_one_request_and_never_split(use):
    fake = use(IG_LIST, IG_ACCOUNT_BODY)
    s.summarise("instagram", {IG_ACCOUNT}, date(2026, 7, 1), date(2026, 9, 28), NOW)
    assert [c[2:] for c in fake.calls if c[0] == "account"] == [(date(2026, 7, 1), date(2026, 9, 28))]
    # Reach counts different people, so it can't be added up: longer is refused, not split.
    with pytest.raises(ValueError, match="can't be added up"):
        s.summarise("instagram", {IG_ACCOUNT}, date(2026, 7, 1), date(2026, 9, 29), NOW)

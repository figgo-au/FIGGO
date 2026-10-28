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

    def _answer(self, reply, page=1):
        if isinstance(reply, z.InsightsError):
            raise reply
        if isinstance(reply, list):
            return copy.deepcopy(reply[page - 1])
        return copy.deepcopy(reply)

    def posts(self, platform, account_id, since, *, page=1, limit=50):
        self.calls.append(("posts", platform, account_id, page))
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
    assert (card.posts_ready, card.posts_counting) == (4, 1)
    assert card.totals["views"] == 6 + 7 + 4 + 2         # the 45-hour-old post is left out
    assert card.totals["likes"] == 0                     # settled zeros are real zeros


def test_reach_is_never_added_up_across_posts(use):
    use(IG_LIST, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert "reach" not in card.totals
    assert card.account == {"reach": 3, "views": 74}     # the account's own figure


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
    assert card.totals["comments"] is None               # "—", not a smaller number
    assert card.totals["views"] == 19                    # the others are unaffected


def test_facebook_card_from_docs_shaped_replies(use):
    use(FB_LIST, FB_PAGE_BODY)
    card = s.summarise("facebook", {FB_ACCOUNT}, SINCE, UNTIL, NOW)
    assert (card.posts_ready, card.posts_counting) == (1, 1)   # 11-hour-old post still counting
    assert card.totals == {"views": 40, "likes": 5, "comments": 2, "shares": 1, "clicks": 3}
    assert card.account == {"views": 120, "engagements": 11}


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
    assert card.state == "counting" and card.totals == {}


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
    assert card.totals == {} and card.posts == []
    assert card.message == s.UNAVAILABLE_MESSAGES[kind]
    assert "xyz" not in card.message                     # Zernio's wording stays in the logs


def test_instagram_down_does_not_hide_facebook(monkeypatch):
    def posts(platform, account_id, since, *, page=1, limit=50):
        if platform == "instagram":
            raise z.InsightsError("unavailable", "down")
        return copy.deepcopy(FB_LIST)

    monkeypatch.setattr(z, "posts", posts)
    monkeypatch.setattr(z, "facebook_page", lambda *a: copy.deepcopy(FB_PAGE_BODY))
    ig = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    fb = s.summarise("facebook", {FB_ACCOUNT}, SINCE, UNTIL, NOW)
    assert ig.state == "unavailable"
    assert fb.state == "ready" and fb.totals["views"] == 40


def test_account_figures_failing_still_shows_the_posts(use):
    use(IG_LIST, z.InsightsError("unavailable", "down"))
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.state == "ready" and card.totals["views"] == 19
    assert card.account == {"reach": None, "views": None}
    assert any("Account-wide" in n for n in card.notes)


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
    assert card.totals["views"] == 40                  # the settled posts still show


def test_zernios_standing_delay_notice_alone_does_not_mark_the_card_delayed(use):
    # Every account reply says "may be delayed up to 48 hours", but we only asked for settled
    # days. With every post settled and nothing stale, the card is not delayed.
    reply = copy.deepcopy(IG_LIST)
    reply["posts"] = reply["posts"][1:]                # drop the 45-hour-old post
    reply["overview"]["dataStaleness"]["staleAccountCount"] = 0
    use(reply, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert card.posts_counting == 0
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
    assert card.posts_ready + card.posts_counting == 5
    assert card.totals["views"] == 19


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
    assert card.posts_ready + card.posts_counting == 5
    assert card.totals["views"] == 19


def test_a_busy_account_stops_after_four_pages_and_says_so(use):
    page = copy.deepcopy(IG_LIST)
    page["pagination"] = {"page": 1, "limit": 50, "total": 600, "pages": 12}
    fake = use([page] * 12, IG_ACCOUNT_BODY)
    card = s.summarise("instagram", {IG_ACCOUNT}, SINCE, UNTIL, NOW)
    assert [c[3] for c in fake.calls if c[0] == "posts"] == [1, 2, 3, 4]
    assert card.truncated is True
    assert any("latest 200 posts" in n for n in card.notes)

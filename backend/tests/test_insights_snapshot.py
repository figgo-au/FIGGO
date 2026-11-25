"""What is saved on each fetch, and what the dashboard shows from it (insights/snapshot.py).

Zernio is a FAKE here (a mock), answering with the same test copies as test_insights_summary.py
(Instagram: sanitised real replies; Facebook: shaped like Zernio's docs, NOT CAPTURED).
"""

from __future__ import annotations

import copy
import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from insights import snapshot as snap
from insights import zernio_analytics as z

FIXTURES = Path(__file__).parent / "fixtures" / "zernio"
SINCE, UNTIL = date(2026, 9, 24), date(2026, 10, 24)
FETCHED = datetime(2026, 10, 23, 20, 0, tzinfo=timezone.utc)   # the newest IG post is 45 h old


def load(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


IG_LIST, IG_ACCOUNT_BODY = load("instagram_posts_list"), load("instagram_account_insights")
IG_LIST["pagination"] = {"page": 1, "limit": 5, "total": 5, "pages": 1}
FB_LIST, FB_PAGE_BODY = load("facebook_posts_list"), load("facebook_page_insights")
IG_ACCOUNT = IG_LIST["posts"][0]["platforms"][0]["accountId"]
FB_ACCOUNT = FB_LIST["posts"][0]["platforms"][0]["accountId"]


@pytest.fixture
def zernio(monkeypatch):
    """Answers like Zernio; set `.down = True` to make every read fail."""
    class Fake:
        down = False

        def posts(self, platform, account_id, since, until=None, *, page=1, limit=50):
            if self.down:
                raise z.InsightsError("unavailable", "Zernio internal detail")
            return copy.deepcopy(IG_LIST if platform == "instagram" else FB_LIST)

        def account(self, account_id, since, until):
            if self.down:
                raise z.InsightsError("unavailable", "Zernio internal detail")
            return copy.deepcopy(IG_ACCOUNT_BODY if account_id == IG_ACCOUNT else FB_PAGE_BODY)

    fake = Fake()
    monkeypatch.setattr(z, "posts", fake.posts)
    monkeypatch.setattr(z, "instagram_account", fake.account)
    monkeypatch.setattr(z, "facebook_page", fake.account)
    return fake


def take(platform="instagram", fetched_at=FETCHED):
    account = IG_ACCOUNT if platform == "instagram" else FB_ACCOUNT
    return snap.take(platform, {account}, SINCE, UNTIL, fetched_at)


# --- the fetch time is the "now" -------------------------------------------------------------------

def test_still_counting_is_decided_at_the_fetch_time(zernio):
    s = take()
    assert s.fetched_at == FETCHED
    assert s.card.groups["all"].posts_counting == 1       # 45 h old when fetched


def test_a_saved_counting_post_stays_counting_when_read_back_later(zernio):
    # Read back a week later: the post is long settled by then, but these numbers were fetched
    # while it was still being counted, so they must not turn into final ones.
    saved = json.loads(json.dumps(snap.to_json(take())))
    shown = snap.what_to_show(last_good=None, newest=snap.from_json(saved))
    counting = [p for p in shown.card.posts if p.state == "counting"]
    assert len(counting) == 1 and counting[0].metrics == {}
    assert shown.fetched_at == FETCHED


def test_a_fetch_time_without_a_time_zone_is_refused(zernio):
    with pytest.raises(ValueError):
        take(fetched_at=datetime(2026, 10, 23, 20, 0))


# --- saved as plain JSON and read back unchanged ------------------------------------------------------

@pytest.mark.parametrize("platform", ["instagram", "facebook"])
def test_a_card_reads_back_exactly_as_it_was_saved(zernio, platform):
    s = take(platform)
    text = json.dumps(snap.to_json(s))                    # plain JSON, fit for a database column
    assert snap.from_json(json.loads(text)) == s


def test_a_failed_fetch_reads_back_too(zernio):
    zernio.down = True
    s = take()
    assert s.card.state == "unavailable"
    assert snap.from_json(json.loads(json.dumps(snap.to_json(s)))) == s


def test_the_saved_form_carries_a_version(zernio):
    assert snap.to_json(take())["version"] == snap.VERSION


def test_unknown_numbers_stay_unknown_when_saved(zernio):
    s = take()
    s.card.groups["all"].totals["comments"] = None        # "—"
    back = snap.from_json(json.loads(json.dumps(snap.to_json(s))))
    assert back.card.groups["all"].totals["comments"] is None


@pytest.mark.parametrize("damage", [
    lambda d: d.update(version=99),                        # a format we don't know
    lambda d: d.pop("card"),                               # a part missing
    lambda d: d.update(fetched_at="yesterday"),            # an unreadable time
    lambda d: d.update(fetched_at="2026-10-23T20:00:00"),  # a time with no time zone
    lambda d: d["card"].update(state="great"),             # a state that doesn't exist
    lambda d: d["card"]["groups"].pop("figgo"),            # a group missing
    lambda d: d["card"]["posts"][0].update(origin="moon"), # an origin that doesn't exist
    lambda d: d["card"]["posts"][0]["metrics"].update(views=-3),   # not a count
    lambda d: d["card"]["posts"][0]["metrics"].update(views=True), # not a count either
])
def test_a_damaged_saved_card_is_refused_not_guessed(zernio, damage):
    saved = json.loads(json.dumps(snap.to_json(take())))
    damage(saved)
    with pytest.raises(ValueError):
        snap.from_json(saved)


def test_something_that_isnt_a_saved_card_is_refused():
    for not_a_card in (None, [], "card", 3):
        with pytest.raises(ValueError):
            snap.from_json(not_a_card)


# --- what the dashboard shows: the newest good numbers, or the last good ones marked old -------------

def test_a_good_new_fetch_is_shown_as_it_is(zernio):
    earlier = take(fetched_at=FETCHED - timedelta(hours=6))
    newest = take()
    shown = snap.what_to_show(last_good=earlier, newest=newest)
    assert shown.card == newest.card and shown.fetched_at == FETCHED
    assert shown.stale_since is None and shown.stale_reason is None


def test_a_failed_fetch_shows_the_last_good_numbers_marked_old(zernio):
    earlier_time = FETCHED - timedelta(hours=6)
    earlier = take(fetched_at=earlier_time)
    zernio.down = True
    failed = take()
    shown = snap.what_to_show(last_good=earlier, newest=failed)
    assert shown.card == earlier.card                     # the numbers we had
    assert shown.fetched_at == earlier_time               # never passed off as new
    assert shown.stale_since == earlier_time
    assert shown.stale_reason == failed.card.message      # plain words, not Zernio's
    assert "internal detail" not in shown.stale_reason


def test_a_failed_fetch_with_nothing_earlier_shows_the_failure(zernio):
    zernio.down = True
    failed = take()
    shown = snap.what_to_show(last_good=None, newest=failed)
    assert shown.card.state == "unavailable" and shown.card.message
    assert shown.stale_since is None


def test_nothing_fetched_yet_shows_nothing():
    assert snap.what_to_show(last_good=None, newest=None) is None


def test_a_failed_snapshot_is_never_counted_as_good(zernio):
    assert snap.is_good(take())
    zernio.down = True
    assert not snap.is_good(take())


# --- the post's picture (9 Nov) --------------------------------------------------------------------------

def test_a_posts_picture_is_saved_and_read_back(zernio):
    s = take("instagram")
    assert any(p.thumbnail for p in s.card.posts)
    assert snap.from_json(json.loads(json.dumps(snap.to_json(s)))) == s


def test_a_card_saved_before_pictures_existed_reads_back_with_none(zernio):
    saved = json.loads(json.dumps(snap.to_json(take("instagram"))))
    for p in saved["card"]["posts"]:
        del p["thumbnail"]
    assert all(p.thumbnail is None for p in snap.from_json(saved).card.posts)


def test_a_damaged_picture_address_is_refused(zernio):
    saved = json.loads(json.dumps(snap.to_json(take("instagram"))))
    saved["card"]["posts"][0]["thumbnail"] = 7
    with pytest.raises(ValueError):
        snap.from_json(saved)

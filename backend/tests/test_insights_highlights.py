""""What's working": the facts under each platform's card (Kalam, 9 Nov 2026).

The rules being tested:
- Compared by views. Only settled posts with known views count; "counting" posts and posts
  whose views are unknown are left out, and don't count towards the minimums.
- "Usual" is the median (the middle post), so one post that takes off doesn't move it.
- Minimums: 5 posts for best vs usual; 3 posts on each side of a comparison.
- A winner, or "N times", only when the higher is at least 1.5 times the lower AND at least
  10 more. Otherwise both numbers are given and no winner is named.
- "Made through FIGGO vs elsewhere" never asks for more posts: it appears only when both
  sides have enough, so FIGGO never nudges an owner to post outside FIGGO.
"""

from __future__ import annotations

import dataclasses
from datetime import datetime, timedelta, timezone

import pytest

from insights import highlights as h
from insights.performance import PostPerformance

NOW = datetime(2026, 11, 9, 12, 0, tzinfo=timezone.utc)


def post(views, *, n=0, kind="image", origin="figgo", state="ready", days_ago=None, pid=None):
    """A settled post with `views`; newer posts have a smaller days_ago."""
    return PostPerformance(
        post_id=pid or f"p{n}", platform="instagram", account_id="acct",
        published_at=None if days_ago is False else NOW - timedelta(days=3 + (n if days_ago is None else days_ago)),
        url=None, media_type=kind, state=state, origin=origin,
        metrics={} if state == "counting" else {"views": views, "likes": 0},
    )


def posts(*views, **kw):
    return [post(v, n=i, **kw) for i, v in enumerate(views)]


def kind_of(facts, kind):
    found = [f for f in facts if f.kind == kind]
    assert len(found) <= 1
    return found[0] if found else None


# --- the difference rule ---------------------------------------------------------------------------

@pytest.mark.parametrize("high, low, clear", [
    (30, 20, True),     # exactly 1.5 times and exactly 10 more: both limits are included
    (29, 20, False),    # 1.45 times
    (25, 15, True),     # 1.67 times, 10 more
    (24, 15, False),    # 1.6 times but only 9 more
    (17, 4, True),      # 4.25 times, 13 more (the real 90-day Instagram numbers)
    (12, 5, False),     # 2.4 times but only 7 more: too few views to call
    (5, 3.5, False),    # photos vs carousels on real data: noise
    (10, 0, True),      # nothing on the other side, 10 more
    (9, 0, False),
    (0, 0, False),
])
def test_is_clear(high, low, clear):
    assert h.is_clear(high, low) is clear


def test_usual_is_the_middle_post_not_the_average():
    # The real Instagram views (90 days): the average is pulled up by the one 17.
    assert h.usual([4, 6, 17, 6, 8, 2, 3]) == 6
    assert h.usual([2, 3, 4, 5]) == 3.5          # even count: halfway between the middle two


# --- best post vs usual ----------------------------------------------------------------------------

def test_best_post_needs_five_settled_posts():
    fact = kind_of(h.facts(posts(5, 6, 7, 40)), "best_post")
    assert fact.enough is False and fact.needed == 1
    assert fact.post_id is None and fact.best is None and fact.times is None


def test_best_post_with_enough_posts_names_the_post_and_how_far_ahead_it_is():
    fact = kind_of(h.facts(posts(4, 6, 40, 6, 8)), "best_post")
    assert fact.enough is True and fact.needed == 0
    assert (fact.post_id, fact.best, fact.usual) == ("p2", 40, 6)
    assert fact.times == 6.7                     # 40 / 6, one decimal place


def test_best_post_without_a_clear_lead_gives_no_times():
    fact = kind_of(h.facts(posts(5, 5, 12, 4, 6)), "best_post")
    assert (fact.best, fact.usual, fact.times) == (12, 5, None)   # 7 more: not called


def test_best_post_when_the_usual_post_has_no_views_gives_no_times():
    fact = kind_of(h.facts(posts(0, 0, 0, 0, 25)), "best_post")
    assert (fact.best, fact.usual, fact.times) == (25, 0, None)   # can't say "N times" 0


def test_counting_posts_and_unknown_views_are_left_out_and_not_counted():
    mixed = posts(4, 6, 6, 8) + [post(None, n=10), post(None, n=11, state="counting"),
                                 post(500, n=12, state="counting")]
    fact = kind_of(h.facts(mixed), "best_post")
    assert fact.enough is False and fact.needed == 1


def test_a_counting_post_is_left_out_even_if_numbers_came_with_it():
    # Inside the reporting delay a number may still be a false 0 or half-counted.
    early = dataclasses.replace(post(None, n=12, state="counting"), metrics={"views": 900})
    fact = kind_of(h.facts(posts(4, 6, 6, 8) + [early]), "best_post")
    assert fact.enough is False and fact.needed == 1


def test_a_true_or_false_is_not_a_number_of_views():
    odd = dataclasses.replace(post(None, n=12), metrics={"views": True})
    fact = kind_of(h.facts(posts(4, 6, 6, 8) + [odd]), "best_post")
    assert fact.enough is False and fact.needed == 1


def test_a_tie_for_best_goes_to_the_newer_post():
    tied = [post(30, n=0, pid="older", days_ago=5), post(30, n=1, pid="newer", days_ago=1),
            *[post(v, n=i + 2) for i, v in enumerate((4, 5, 6))]]
    assert kind_of(h.facts(tied), "best_post").post_id == "newer"


def test_a_post_with_no_date_loses_a_tie():
    tied = [post(30, n=0, pid="undated", days_ago=False), post(30, n=1, pid="dated", days_ago=9),
            *[post(v, n=i + 2) for i, v in enumerate((4, 5, 6))]]
    assert kind_of(h.facts(tied), "best_post").post_id == "dated"


def test_no_posts_at_all_asks_for_five():
    fact = kind_of(h.facts([]), "best_post")
    assert fact.enough is False and fact.needed == 5


# --- kinds of post ---------------------------------------------------------------------------------

def test_kinds_need_two_kinds_with_three_posts_each():
    few = posts(5, 6, 7, 8, 9, kind="image") + posts(3, 4, kind="carousel")
    fact = kind_of(h.facts(few), "post_types")
    assert fact.enough is False and fact.needed == 1
    assert fact.winner is None


def test_only_one_kind_asks_for_three_of_another():
    fact = kind_of(h.facts(posts(5, 6, 7, 8, kind="image")), "post_types")
    assert fact.enough is False and fact.needed == 3
    assert [(s.name, s.posts) for s in fact.sides] == [("image", 4)]


def test_kinds_compared_with_a_clear_winner():
    both = posts(30, 40, 35, kind="carousel") + [post(v, n=10 + i, kind="image") for i, v in enumerate((5, 8, 6))]
    fact = kind_of(h.facts(both), "post_types")
    assert fact.enough is True and fact.needed == 0
    assert fact.winner == "carousel"
    assert [(s.name, s.posts, s.usual) for s in fact.sides] == [("carousel", 3, 35), ("image", 3, 6)]


def test_kinds_without_a_clear_difference_name_no_winner():
    # The real 90-day Instagram numbers: photos usually 5, carousels 3.5.
    both = posts(4, 6, 17, 6, 8, 3, 3, 7, 1, 1, kind="image") + \
        [post(v, n=20 + i, kind="carousel") for i, v in enumerate((2, 3, 4, 2, 4, 8))]
    fact = kind_of(h.facts(both), "post_types")
    assert fact.enough is True and fact.winner is None
    assert [(s.name, s.usual) for s in fact.sides] == [("image", 5), ("carousel", 3.5)]


def test_with_three_kinds_the_winner_must_be_clear_of_the_runner_up():
    three = (posts(40, 41, 42, kind="video") + [post(v, n=10 + i, kind="carousel") for i, v in enumerate((35, 36, 37))]
             + [post(v, n=20 + i, kind="image") for i, v in enumerate((2, 3, 4))])
    fact = kind_of(h.facts(three), "post_types")
    assert fact.winner is None                   # video 41 vs carousel 36: not clear


def test_a_kind_with_fewer_than_three_posts_is_listed_but_has_no_usual():
    mix = (posts(30, 40, 35, kind="carousel") + [post(v, n=10 + i, kind="image") for i, v in enumerate((5, 8, 6))]
           + [post(90, n=30, kind="video")])
    fact = kind_of(h.facts(mix), "post_types")
    assert [(s.name, s.posts, s.usual) for s in fact.sides] == [("carousel", 3, 35), ("image", 3, 6), ("video", 1, None)]
    assert fact.winner == "carousel"             # one 90-view video can't win


def test_posts_of_unknown_kind_are_left_out_of_kinds():
    mix = posts(5, 6, 7, kind="image") + [post(v, n=10 + i, kind=None) for i, v in enumerate((50, 60, 70))]
    fact = kind_of(h.facts(mix), "post_types")
    assert [s.name for s in fact.sides] == ["image"]


# --- made through FIGGO vs made elsewhere ----------------------------------------------------------

def test_figgo_vs_elsewhere_with_enough_on_both_sides():
    both = posts(30, 35, 40, origin="figgo") + [post(v, n=10 + i, origin="elsewhere") for i, v in enumerate((5, 6, 7))]
    fact = kind_of(h.facts(both), "origins")
    assert fact.enough is True and fact.winner == "figgo"
    assert [(s.name, s.posts, s.usual) for s in fact.sides] == [("figgo", 3, 35), ("elsewhere", 3, 6)]


def test_figgo_vs_elsewhere_names_elsewhere_when_that_is_the_truth():
    both = posts(5, 6, 7, origin="figgo") + [post(v, n=10 + i, origin="elsewhere") for i, v in enumerate((30, 35, 40))]
    assert kind_of(h.facts(both), "origins").winner == "elsewhere"


@pytest.mark.parametrize("elsewhere", [0, 2])
def test_figgo_vs_elsewhere_is_left_out_rather_than_asking_for_posts_elsewhere(elsewhere):
    mix = posts(30, 35, 40, 41, 42, origin="figgo") + \
        [post(6, n=10 + i, origin="elsewhere") for i in range(elsewhere)]
    assert kind_of(h.facts(mix), "origins") is None


def test_facts_come_in_a_fixed_order():
    both = (posts(30, 40, 35, kind="carousel", origin="figgo")
            + [post(v, n=10 + i, kind="image", origin="elsewhere") for i, v in enumerate((5, 8, 6))])
    assert [f.kind for f in h.facts(both)] == ["best_post", "post_types", "origins"]

"""Pure-logic tests for campaigns/slots.py. No database: safe to run while the demo server is up."""
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from campaigns.slots import (
    BASELINE, PostView, apply_plan_to_views, move_error, plan_baseline_bumps,
    reschedule_to_day, scheduling_context_lines, slot_error, summarize_bumps,
)

TODAY = date(2026, 9, 30)


def post(pid, day, platforms, *, campaign="c1", source="customer",
         status="awaiting_approval", name=""):
    return PostView(pid, campaign, source, status, day, tuple(platforms), name)


def baseline_fortnight(start=TODAY):
    pattern = [("instagram",), ("facebook", "google_business"), ("instagram", "facebook")]
    return [post(f"b{i}", start + timedelta(days=i), pattern[i % 3],
                 campaign="base", source=BASELINE) for i in range(14)]


def assert_one_per_platform_day(views):
    seen = set()
    for v in views:
        if not v.occupies:
            continue
        for p in v.platforms:
            key = (p, v.local_day)
            assert key not in seen, f"two posts on {key}"
            seen.add(key)


def test_customer_campaign_beats_baseline_without_deleting_it():
    base = baseline_fortnight()
    camp = [post(f"n{i}", TODAY + timedelta(days=i), ("instagram",)) for i in range(7)]

    assert slot_error(camp, base, new_source="customer") is None
    plan = plan_baseline_bumps(camp, base)
    after = apply_plan_to_views(base, plan) + camp

    assert_one_per_platform_day(after)
    assert {v.id for v in base} <= {v.id for v in after}          # nothing deleted
    end = TODAY + timedelta(days=6)
    assert plan.moves and all(m.to_day > end for m in plan.moves)
    assert {d.post_id for d in plan.drops} == {"b2", "b5"}        # had Facebook too, so they stay
    assert "moved 3 of your written-for-you posts to after 6 Oct" in summarize_bumps(plan)


def test_moved_posts_fill_gaps_after_campaign_end():
    base = baseline_fortnight()
    camp = [post(f"n{i}", TODAY + timedelta(days=i), ("instagram",)) for i in range(7)]
    plan = plan_baseline_bumps(camp, base)
    # Days 7, 10 and 13 have no baseline Instagram post, so the three moved posts go there
    assert [m.to_day for m in plan.moves] == [TODAY + timedelta(days=d) for d in (7, 10, 13)]


def test_approved_baseline_post_is_fixed_and_named():
    base = [post("b0", TODAY, ("instagram",), campaign="base", source=BASELINE, status="scheduled")]
    camp = [post("n0", TODAY, ("instagram",))]
    err = slot_error(camp, base, new_source="customer")
    assert err and "Instagram on Wed 30 Sep" in err and "approved written-for-you" in err
    assert plan_baseline_bumps(camp, base).empty          # approved posts are never moved or trimmed


def test_customer_vs_customer_is_refused_with_free_platforms():
    other = [post("o0", TODAY, ("instagram", "facebook"), campaign="c0", name="Open home")]
    camp = [post("n0", TODAY, ("instagram",), campaign="c1")]
    err = slot_error(camp, other, new_source="customer")
    assert "Instagram on Wed 30 Sep" in err
    assert "'Open home'" in err
    assert "Free that day: Google Business" in err


def test_two_posts_in_same_campaign_same_platform_day():
    camp = [post("n0", TODAY, ("instagram",)), post("n1", TODAY, ("instagram",))]
    err = slot_error(camp, [], new_source="customer")
    assert "another post in this campaign" in err


def test_resaving_a_campaign_ignores_its_own_old_posts():
    old = [post("n0", TODAY, ("instagram",), campaign="c1")]
    new = [post("n0b", TODAY, ("instagram",), campaign="c1")]
    assert slot_error(new, old, new_source="customer", ignore_campaign_id="c1") is None


def test_baseline_generation_respects_existing_customer_campaigns():
    camp = [post("n0", TODAY + timedelta(days=1), ("facebook",), campaign="c1", name="Launch")]
    base = [post("b1", TODAY + timedelta(days=1), ("facebook",), campaign="base", source=BASELINE)]
    err = slot_error(base, camp, new_source=BASELINE)
    assert err and "'Launch'" in err


def test_expired_posts_free_the_slot():
    old = [post("x", TODAY, ("instagram",), campaign="c0", status="expired")]
    assert slot_error([post("n0", TODAY, ("instagram",))], old, new_source="customer") is None


def test_drag_to_a_taken_day_is_refused():
    existing = [post("a", TODAY, ("instagram",), campaign="c0"),
                post("b", TODAY + timedelta(days=1), ("instagram", "facebook"), campaign="c1")]
    assert "Instagram already has a post on Wed 30 Sep" in move_error(existing[1], TODAY, existing)
    assert move_error(existing[1], TODAY + timedelta(days=2), existing) is None


def test_scheduling_context_marks_flexible_and_fixed():
    existing = [post("b0", TODAY, ("instagram",), campaign="base", source=BASELINE),
                post("n0", TODAY, ("facebook",), campaign="c0", name="Open home")]
    ctx = scheduling_context_lines(existing, today=TODAY, for_source="customer")
    assert "Instagram (written-for-you, flexible — will move)" in ctx
    assert "Facebook (campaign 'Open home', fixed)" in ctx
    ctx_base = scheduling_context_lines(existing, today=TODAY, for_source=BASELINE)
    assert "flexible" not in ctx_base


def test_reschedule_keeps_local_clock_time_across_dst():
    tz = ZoneInfo("Australia/Sydney")                     # DST starts Sun 4 Oct 2026
    sat = datetime(2026, 10, 3, 9, 0, tzinfo=tz)
    moved = reschedule_to_day(sat.isoformat(), date(2026, 10, 5), tz)
    assert moved.astimezone(tz).hour == 9
    assert moved - sat.astimezone(timezone.utc) == timedelta(days=2, hours=-1)

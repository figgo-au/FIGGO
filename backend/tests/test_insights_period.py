"""The reporting period (FIGG-29): ready-made and custom periods, their checks, Sydney days."""

from datetime import date, datetime, timezone

import pytest

from insights import period
from insights.period import Period, PeriodError, resolve

# 18 Nov 2026, 01:00 in Sydney (daylight saving, UTC+11), but still 17 Nov in UTC.
NOW = datetime(2026, 11, 17, 14, 0, tzinfo=timezone.utc)


def test_today_is_the_sydney_date_not_the_utc_one():
    assert period.today(NOW) == date(2026, 11, 18)
    assert period.today(datetime(2026, 11, 17, 12, 59, tzinfo=timezone.utc)) == date(2026, 11, 17)


def test_nothing_asked_for_gives_the_last_30_days_today_included():
    p = resolve(None, None, None, NOW)
    assert p == Period(date(2026, 10, 20), date(2026, 11, 18), "30d") and p.days == 30


@pytest.mark.parametrize("name, days", [("7d", 7), ("30d", 30), ("90d", 90)])
def test_ready_made_periods_end_today_and_are_as_long_as_they_say(name, days):
    p = resolve(name, None, None, NOW)
    assert p.until == date(2026, 11, 18) and p.days == days and p.preset == name


def test_a_custom_period_is_taken_as_given():
    p = resolve(None, "2026-10-01", "2026-10-31", NOW)
    assert p == Period(date(2026, 10, 1), date(2026, 10, 31), None) and p.days == 31


def test_a_single_day_is_a_period():
    assert resolve("custom", "2026-11-18", "2026-11-18", NOW).days == 1


def test_90_days_is_allowed_91_is_not():
    assert resolve(None, "2026-08-21", "2026-11-18", NOW).days == 90
    with pytest.raises(PeriodError, match="90 days or fewer"):
        resolve(None, "2026-08-20", "2026-11-18", NOW)


def test_the_start_can_be_363_days_back_not_364():
    assert resolve(None, "2025-11-20", "2025-11-30", NOW).since == date(2025, 11, 20)
    with pytest.raises(PeriodError, match="363 days ago"):
        resolve(None, "2025-11-19", "2025-11-30", NOW)


@pytest.mark.parametrize("args, message", [
    ((None, "2026-11-10", "2026-11-01"), "on or before the end date"),
    ((None, "2026-11-10", "2026-11-19"), "can't be after today"),       # tomorrow in Sydney
    ((None, "2026-11-10", None), "both a start date and an end date"),
    ((None, None, "2026-11-10"), "both a start date and an end date"),
    ((None, "", "2026-11-10"), "both a start date and an end date"),
    ((None, "10/11/2026", "2026-11-12"), "start date isn't a date"),
    ((None, "2026-11-01", "2026-02-30"), "end date isn't a date"),
    (("30d", "2026-11-01", "2026-11-10"), "not both"),
    (("365d", None, None), "isn't one we offer"),
    (("custom", None, None), "isn't one we offer"),
])
def test_unusable_periods_are_refused_with_a_reason(args, message):
    with pytest.raises(PeriodError, match=message):
        resolve(*args, NOW)


def test_a_post_counts_on_its_sydney_day():
    p = Period(date(2026, 11, 1), date(2026, 11, 7), None)
    # 31 Oct 13:30 UTC is 1 Nov 00:30 in Sydney: in. 12:59 UTC is 31 Oct 23:59: out.
    assert period.contains(p, datetime(2026, 10, 31, 13, 30, tzinfo=timezone.utc))
    assert not period.contains(p, datetime(2026, 10, 31, 12, 59, tzinfo=timezone.utc))
    # 7 Nov 12:59 UTC is 7 Nov 23:59 in Sydney: in. 13:00 UTC is 8 Nov: out.
    assert period.contains(p, datetime(2026, 11, 7, 12, 59, tzinfo=timezone.utc))
    assert not period.contains(p, datetime(2026, 11, 7, 13, 0, tzinfo=timezone.utc))


def test_sydney_winter_time_is_used_in_winter():
    p = Period(date(2026, 7, 1), date(2026, 7, 31), None)
    # UTC+10 in July: 30 Jun 14:00 UTC is 1 Jul 00:00 in Sydney.
    assert period.contains(p, datetime(2026, 6, 30, 14, 0, tzinfo=timezone.utc))
    assert not period.contains(p, datetime(2026, 6, 30, 13, 59, tzinfo=timezone.utc))


def test_a_ready_made_period_keeps_its_name_as_the_days_move_on():
    tomorrow = datetime(2026, 11, 18, 14, 0, tzinfo=timezone.utc)
    assert resolve("7d", None, None, NOW).key == resolve("7d", None, None, tomorrow).key == "7d"
    assert resolve(None, "2026-11-01", "2026-11-07", NOW).key == "2026-11-01..2026-11-07"

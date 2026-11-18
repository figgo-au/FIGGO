"""The reporting period the analytics cover (FIGG-29, the date filter).

The browser asks for a ready-made period ("7d", "30d", "90d") or its own start and end
dates. This turns either into a checked Period, or a PeriodError whose message people can
read. Everything after this only ever sees a checked period.

Rules (Kalam, 18 Nov 2026):
- Days are Sydney days (Australia/Sydney, with daylight saving), the same for every business
  until businesses have their own time zone (that would come with business set-up). A
  period from 1 to 7 Nov covers 1 Nov 00:00 to 7 Nov 23:59 in Sydney.
- Default: the last 30 days, today included. Ready-made: 7, 30 and 90 days.
- Custom: start on or before end, neither after today, at most 90 days long, and starting
  no earlier than EARLIEST_DAYS_BACK days ago. Why those limits: Zernio gives posts from up
  to one year back and account-wide figures for at most 90 days per request (Instagram; 89
  on Facebook, which summary.py splits). Checked with read-only calls, 18 Nov 2026.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

REPORTING_TZ = ZoneInfo("Australia/Sydney")
PRESETS = {"7d": 7, "30d": 30, "90d": 90}
DEFAULT_PRESET = "30d"
MAX_DAYS = 90
# Zernio refuses a post list that starts more than a year back, and summary.py asks it for
# one day before the start (Sydney's day starts on the previous UTC day). 363 keeps that
# request inside the year with a day to spare.
EARLIEST_DAYS_BACK = 363


class PeriodError(ValueError):
    """The period asked for can't be used. The message says why, in plain words."""


@dataclass(frozen=True)
class Period:
    since: date                   # first day included (Sydney)
    until: date                   # last day included (Sydney)
    preset: str | None            # "7d", "30d", "90d", or None for a custom period

    @property
    def days(self) -> int:
        return (self.until - self.since).days + 1

    @property
    def key(self) -> str:
        """What stays the same for "this period" as days go by: a ready-made period keeps its
        name as it moves on at midnight; a custom one is its own dates."""
        return self.preset or f"{self.since.isoformat()}..{self.until.isoformat()}"


def today(now: datetime) -> date:
    """Today's date in Sydney."""
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(REPORTING_TZ).date()


def earliest(now: datetime) -> date:
    return today(now) - timedelta(days=EARLIEST_DAYS_BACK)


def preset(name: str, now: datetime) -> Period:
    days = PRESETS[name]
    end = today(now)
    return Period(end - timedelta(days=days - 1), end, name)


def default(now: datetime) -> Period:
    return preset(DEFAULT_PRESET, now)


def _day(value: str, which: str) -> date:
    try:
        return date.fromisoformat(value.strip())
    except (ValueError, AttributeError):
        raise PeriodError(f"The {which} date isn't a date we can read. Use the calendar to pick one.") from None


def resolve(range_: str | None, from_: str | None, to: str | None, now: datetime) -> Period:
    """The period asked for: `range_` names a ready-made one, or `from_` and `to` give a
    custom one (both, as YYYY-MM-DD). Nothing at all gives the default."""
    custom = from_ is not None or to is not None
    if range_ is not None and range_ not in PRESETS and not (range_ == "custom" and custom):
        raise PeriodError("That reporting period isn't one we offer. Choose 7, 30 or 90 days, or your own dates.")
    if range_ in PRESETS and custom:
        raise PeriodError("Choose either a ready-made period or your own dates, not both.")
    if not custom:
        return preset(range_, now) if range_ in PRESETS else default(now)

    if not from_ or not to:
        raise PeriodError("Choose both a start date and an end date.")
    since, until = _day(from_, "start"), _day(to, "end")
    end = today(now)
    if since > until:
        raise PeriodError("The start date must be on or before the end date.")
    if until > end:
        raise PeriodError("The end date can't be after today.")
    if since < earliest(now):
        raise PeriodError(f"The start date can't be more than {EARLIEST_DAYS_BACK} days ago.")
    if (until - since).days + 1 > MAX_DAYS:
        raise PeriodError(f"Choose a period of {MAX_DAYS} days or fewer.")
    return Period(since, until, None)


def contains(period: Period, moment: datetime) -> bool:
    """Whether a moment (e.g. when a post was published) falls on one of the period's days."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return period.since <= moment.astimezone(REPORTING_TZ).date() <= period.until


__all__ = ["DEFAULT_PRESET", "EARLIEST_DAYS_BACK", "MAX_DAYS", "PRESETS", "REPORTING_TZ", "Period",
           "PeriodError", "contains", "default", "earliest", "preset", "resolve", "today"]

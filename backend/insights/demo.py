"""The dashboard's numbers for the demo: FIGGO's own accounts, kept in memory (FIGG-25).

DEMO ONLY, until business set-up is on main. Two things here stand in for what the real
dashboard will have, and nothing else is different:

- Which accounts: named in the INSIGHTS_DEMO_ACCOUNTS setting, not taken from the signed-in
  person's business. Unset, there are no insights at all. It never falls back to "every
  account in Zernio": the moment a customer links an account, that would show their numbers.
- Where fetched cards are kept: in this process's memory, not a database table. A restart
  forgets them, and the next page load fetches again.

Everything else is the real path: snapshot.take fetches with the fetch time as "now", and
snapshot.what_to_show decides what is shown, including older numbers after a failed fetch.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass
from datetime import datetime, timedelta

import config
from insights import snapshot
from insights.performance import PLATFORMS
from insights.period import Period

# How long fetched numbers are reused before asking Zernio again: page reloads during a demo
# don't call Zernio each time. A failed fetch is tried again sooner.
FRESH_FOR = timedelta(minutes=15)
RETRY_AFTER_FAILURE = timedelta(minutes=1)
# Numbers are kept per reporting period (FIGG-29), so switching between periods doesn't ask
# Zernio again. At most this many periods per platform; the one used longest ago goes first,
# so custom periods can't fill the server's memory.
MAX_KEPT_PERIODS = 8


class NotSetUp(Exception):
    """INSIGHTS_DEMO_ACCOUNTS is unset or written wrongly. The message says which."""


def accounts() -> dict[str, set[str]]:
    """The accounts named in INSIGHTS_DEMO_ACCOUNTS, e.g. "instagram:abc,facebook:def",
    by platform. A platform not named has no accounts (its card says "not linked")."""
    setting = config.INSIGHTS_DEMO_ACCOUNTS.strip()
    if not setting:
        raise NotSetUp("INSIGHTS_DEMO_ACCOUNTS is not set")
    found: dict[str, set[str]] = {p: set() for p in PLATFORMS}
    for entry in setting.split(","):
        platform, _, account_id = entry.strip().partition(":")
        if platform not in found or not account_id.strip():
            raise NotSetUp(f"INSIGHTS_DEMO_ACCOUNTS has an entry we can't read: {entry.strip()!r}")
        found[platform].add(account_id.strip())
    return found


@dataclass
class _Kept:
    period: Period
    newest: snapshot.Snapshot | None = None
    last_good: snapshot.Snapshot | None = None


# Per platform, per period (Period.key: "30d", or a custom period's dates).
_kept: dict[str, OrderedDict[str, _Kept]] = {p: OrderedDict() for p in PLATFORMS}
# One lock per platform: a slow Instagram fetch doesn't hold up Facebook, and two page loads
# at once don't both call Zernio for the same platform.
_locks = {p: threading.Lock() for p in PLATFORMS}


def shown(platform: str, account_ids: set[str], period: Period, now: datetime) -> snapshot.Shown | None:
    """What the dashboard shows for one platform and period, fetching only when the kept
    numbers are too old (or the period has moved on: "last 30 days" moves at Sydney midnight)."""
    with _locks[platform]:
        kept_by_period = _kept[platform]
        kept = kept_by_period.get(period.key)
        if kept is None or kept.period != period:
            # A ready-made period that moved on at midnight starts afresh, but its last good
            # card is still worth showing (marked with its fetch time) if the first fetch of
            # the new days fails. Never another period's card: those are different numbers.
            kept = kept_by_period[period.key] = _Kept(period, last_good=kept.last_good if kept else None)
        kept_by_period.move_to_end(period.key)
        while len(kept_by_period) > MAX_KEPT_PERIODS:
            kept_by_period.popitem(last=False)
        if _due(kept.newest, now):
            kept.newest = snapshot.take(platform, account_ids, period.since, period.until, now)
            if snapshot.is_good(kept.newest):
                kept.last_good = kept.newest
        return snapshot.what_to_show(kept.last_good, kept.newest)


def _due(newest: snapshot.Snapshot | None, now: datetime) -> bool:
    if newest is None:
        return True
    wait = FRESH_FOR if snapshot.is_good(newest) else RETRY_AFTER_FAILURE
    return now - newest.fetched_at >= wait


def forget() -> None:
    """Drop every kept card (tests start from nothing)."""
    for kept_by_period in _kept.values():
        kept_by_period.clear()


__all__ = ["FRESH_FOR", "MAX_KEPT_PERIODS", "RETRY_AFTER_FAILURE", "NotSetUp", "accounts", "shown", "forget"]

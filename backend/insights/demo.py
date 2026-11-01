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
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import config
from insights import schema, snapshot
from insights.performance import PLATFORMS

# How long fetched numbers are reused before asking Zernio again: page reloads during a demo
# don't call Zernio each time. A failed fetch is tried again sooner.
FRESH_FOR = timedelta(minutes=15)
RETRY_AFTER_FAILURE = timedelta(minutes=1)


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
    period: tuple[date, date]
    newest: snapshot.Snapshot | None = None
    last_good: snapshot.Snapshot | None = None


_kept: dict[str, _Kept] = {}
# One lock per platform: a slow Instagram fetch doesn't hold up Facebook, and two page loads
# at once don't both call Zernio for the same platform.
_locks = {p: threading.Lock() for p in PLATFORMS}


def shown(platform: str, account_ids: set[str], now: datetime) -> snapshot.Shown | None:
    """What the dashboard shows for one platform, fetching only when the kept numbers are
    too old (or for another period: the 30 days move on at midnight UTC)."""
    period = schema.default_period(now.date())
    with _locks[platform]:
        kept = _kept.get(platform)
        if kept is None or kept.period != period:
            # A new period starts afresh, but the last good card is still worth showing
            # (marked with its fetch time) if the first fetch of the new period fails.
            kept = _kept[platform] = _Kept(period, last_good=kept.last_good if kept else None)
        if _due(kept.newest, now):
            kept.newest = snapshot.take(platform, account_ids, *period, now)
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
    _kept.clear()


__all__ = ["FRESH_FOR", "RETRY_AFTER_FAILURE", "NotSetUp", "accounts", "shown", "forget"]

"""The dashboard's fetched numbers, kept in memory per business (FIGG-25; per business since
prototype M8, 28 Nov).

Each business sees only its own linked accounts (app.py reads them from
connections.accounts_for). What is kept here is kept apart the same way: by business, by
platform, and by the exact accounts and period it was fetched for. So re-linking a different
account starts afresh, and one account's numbers can never be shown for another.

Kept in this process's memory, not a database table: a restart forgets them, and the next
page load fetches again. snapshot.take fetches with the fetch time as "now", and
snapshot.what_to_show decides what is shown, including older numbers after a failed fetch.
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from insights import snapshot
from insights.performance import PLATFORMS
from insights.period import Period

# How long fetched numbers are reused before asking Zernio again: page reloads don't call
# Zernio each time. A failed fetch is tried again sooner.
FRESH_FOR = timedelta(minutes=15)
RETRY_AFTER_FAILURE = timedelta(minutes=1)
# Numbers are kept per reporting period (FIGG-29), so switching between periods doesn't ask
# Zernio again. At most this many periods per platform of one business; the one used
# longest ago goes first, so custom periods can't fill the server's memory.
MAX_KEPT_PERIODS = 8
# And at most this many businesses: the one that looked longest ago is forgotten first (its
# next page load simply fetches again).
MAX_KEPT_BUSINESSES = 500


@dataclass
class _Kept:
    period: Period
    newest: snapshot.Snapshot | None = None
    last_good: snapshot.Snapshot | None = None


@dataclass
class _Platform:
    # One lock per business and platform: a slow Instagram fetch doesn't hold up Facebook or
    # another business, and two page loads at once don't both call Zernio for the same one.
    lock: threading.Lock = field(default_factory=threading.Lock)
    kept: OrderedDict[str, _Kept] = field(default_factory=OrderedDict)


_businesses: OrderedDict[str, dict[str, _Platform]] = OrderedDict()
_businesses_lock = threading.Lock()


def _slot(business_id: str, platform: str) -> _Platform:
    with _businesses_lock:
        found = _businesses.get(business_id)
        if found is None:
            found = _businesses[business_id] = {p: _Platform() for p in PLATFORMS}
        _businesses.move_to_end(business_id)
        while len(_businesses) > MAX_KEPT_BUSINESSES:
            _businesses.popitem(last=False)
        return found[platform]


def shown(business_id: str, platform: str, account_ids: set[str], period: Period,
          now: datetime) -> snapshot.Shown | None:
    """What the dashboard shows for one business, platform and period, fetching only when the
    kept numbers are too old (or the period has moved on: "last 30 days" moves at Sydney
    midnight)."""
    slot = _slot(business_id, platform)
    # The accounts are part of the key: numbers fetched for one account are never shown for
    # another, even after a failed fetch.
    key = f"{period.key}|{','.join(sorted(account_ids))}"
    with slot.lock:
        kept = slot.kept.get(key)
        if kept is None or kept.period != period:
            # A ready-made period that moved on at midnight starts afresh, but its last good
            # card is still worth showing (marked with its fetch time) if the first fetch of
            # the new days fails. Never another period's card: those are different numbers.
            kept = slot.kept[key] = _Kept(period, last_good=kept.last_good if kept else None)
        slot.kept.move_to_end(key)
        while len(slot.kept) > MAX_KEPT_PERIODS:
            slot.kept.popitem(last=False)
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
    with _businesses_lock:
        _businesses.clear()


__all__ = ["FRESH_FOR", "MAX_KEPT_BUSINESSES", "MAX_KEPT_PERIODS", "RETRY_AFTER_FAILURE", "forget", "shown"]

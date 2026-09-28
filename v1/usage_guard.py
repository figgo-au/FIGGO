"""A per-business spend cap and a concurrency guard, checked before every agent turn.

Two separate things a customer could otherwise do for free: run up real cost by holding
down a button (each turn is ~$0.25 and ~90-100s), or run two turns for the same business at
once (two browser tabs, or a client bug) and get two campaigns written over each other or
two conversations quietly diverging.

**The spend cap can only stop what happens next, not the turn already running** -- cost is
only known once Claude has answered, so `check_and_enter` looks at *today's already-spent*
total, and `record_and_exit` adds this turn's cost afterwards. **The concurrency guard is
the one that actually stops an overlapping turn**, by refusing to start a second one for a
business that already has one in flight.

Same pattern as `session_store.py`: a no-op without a database, and `set_enabled_for_tests`
lets the ordinary test loop skip it even with a real `DATABASE_URL` configured, since most
tests call `campaigns.agent.handle_message` directly and never create the business row
`usage_ledger`'s foreign key needs.
"""

from __future__ import annotations

import logging

import config
import db

log = logging.getLogger(__name__)

_disabled_for_tests = False


def set_enabled_for_tests(enabled: bool) -> None:
    """Tests only. See the module docstring, and session_store.set_enabled_for_tests."""
    global _disabled_for_tests
    _disabled_for_tests = not enabled


def _active() -> bool:
    return db.is_enabled() and not _disabled_for_tests


class UsageLimitError(Exception):
    """Raised instead of starting a turn. The message is shown to the customer as-is."""


def check_and_enter(business_id: str) -> None:
    """Claim this business's one concurrency slot, after confirming today's spend is under
    the cap. Raises UsageLimitError and claims nothing if either check fails.

    Always pair with record_and_exit in a try/finally -- a claimed slot that's never
    released blocks that business until USAGE_STALE_S passes, same as a crashed turn would.
    """
    if not _active():
        return
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO usage_ledger (business_id) VALUES (%s) "
                    "ON CONFLICT (business_id) DO NOTHING", (business_id,))
        cur.execute(
            "UPDATE usage_ledger SET"
            " day = CASE WHEN day < CURRENT_DATE THEN CURRENT_DATE ELSE day END,"
            " cost_usd_today = CASE WHEN day < CURRENT_DATE THEN 0 ELSE cost_usd_today END,"
            " requests_today = CASE WHEN day < CURRENT_DATE THEN 1 ELSE requests_today + 1 END,"
            " in_flight_since = now()"
            " WHERE business_id = %s"
            "   AND (day < CURRENT_DATE OR cost_usd_today < %s)"
            "   AND (in_flight_since IS NULL OR in_flight_since < now() - make_interval(secs => %s))"
            " RETURNING cost_usd_today",
            (business_id, config.DAILY_SPEND_CAP_USD, config.USAGE_STALE_S),
        )
        claimed = cur.fetchone() is not None
        if claimed:
            return
        # Didn't claim it -- find out which reason so the message actually helps. The
        # day comparison stays server-side (`>= CURRENT_DATE`, not a value pulled back and
        # compared against Python's date.today()) on purpose: this process's local system
        # timezone has nothing to do with which day it is for Postgres or for the
        # business, and comparing across the two found real bugs here during testing.
        cur.execute("SELECT (day >= CURRENT_DATE) AS is_today, cost_usd_today"
                    " FROM usage_ledger WHERE business_id = %s", (business_id,))
        is_today, cost_today = cur.fetchone()

    if is_today and float(cost_today) >= config.DAILY_SPEND_CAP_USD:
        raise UsageLimitError(
            f"Today's campaign budget (${config.DAILY_SPEND_CAP_USD:.2f}) has been reached "
            "for this business. It resets at midnight.")
    raise UsageLimitError(
        "Still working on your last request for this business -- please wait for it to "
        "finish before sending another.")


def record_and_exit(business_id: str, cost_usd: float) -> None:
    """Add this turn's real cost and release the concurrency slot. Best-effort: called
    from a finally block, so a database hiccup here is logged, never raised -- the customer
    already has their reply, and this only records what it cost.
    """
    if not _active():
        return
    try:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE usage_ledger SET cost_usd_today = cost_usd_today + %s,"
                " in_flight_since = NULL WHERE business_id = %s",
                (cost_usd, business_id),
            )
    except Exception:
        log.exception("could not record usage for %s -- its concurrency slot may stay "
                      "claimed until USAGE_STALE_S passes", business_id)


def today(business_id: str) -> dict:
    """What the dashboard shows: today's spend and cap, so the number is real or absent,
    never a guess."""
    if not db.is_enabled():
        return {"spend_usd": None, "cap_usd": None, "requests": None}
    with db.connect() as conn, conn.cursor() as cur:
        # Same reason as in check_and_enter: whether the stored day is "today" is decided
        # by Postgres, never by this process's own local system clock.
        cur.execute("SELECT (day >= CURRENT_DATE) AS is_today, cost_usd_today, requests_today"
                    " FROM usage_ledger WHERE business_id = %s", (business_id,))
        row = cur.fetchone()
    if row is None or not row[0]:
        return {"spend_usd": 0.0, "cap_usd": config.DAILY_SPEND_CAP_USD, "requests": 0}
    return {"spend_usd": round(float(row[1]), 4), "cap_usd": config.DAILY_SPEND_CAP_USD,
            "requests": row[2]}

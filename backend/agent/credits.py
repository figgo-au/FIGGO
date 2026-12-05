"""Each business's monthly credits for making pictures and reels: figgo.agent_credit_use
(migrations/013). The only code that reads or writes that table.

    MONTHLY_PICTURES pictures and MONTHLY_REEL_SECONDS seconds of reel a month, per business
    (config.py), starting again on the 1st, Sydney time.

A piece uses its credits when the owner presses "Make" (making.make), and gets them back if
it fails. The credits are what bound the spending: a picture costs about US$0.06 and a
second of reel about US$0.15, so a business's month costs at most about US$7.30.

Tests replace use(), refund() and used() with an in-memory table
(tests/agent/agent_fakes.CreditsTable).
"""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

import config
import db

SYDNEY = ZoneInfo("Australia/Sydney")
IMAGE, VIDEO = "image", "video"


class NotEnoughCredits(Exception):
    """The month's credits don't cover what was asked. The message is safe to show the owner."""


def this_month(now: datetime | None = None) -> date:
    now = (now or datetime.now(SYDNEY)).astimezone(SYDNEY)
    return now.date().replace(day=1)


def next_month(month: date) -> date:
    return month.replace(year=month.year + 1, month=1) if month.month == 12 else month.replace(month=month.month + 1)


def limits() -> dict[str, int]:
    return {IMAGE: config.MONTHLY_PICTURES, VIDEO: config.MONTHLY_REEL_SECONDS}


def units_of(kind: str, seconds: int | None) -> int:
    """What one piece uses: 1 picture, or the reel's seconds."""
    return int(seconds or 0) if kind == VIDEO else 1


def needed(pieces: list[tuple[str, int | None]]) -> dict[str, int]:
    """What some pieces ([(kind, seconds)]) use, by kind."""
    total = {IMAGE: 0, VIDEO: 0}
    for kind, seconds in pieces:
        total[kind] += units_of(kind, seconds)
    return total


def used(business_id: str, month: date | None = None) -> dict[str, int]:
    """What the business has used this month, by kind (refunds left out)."""
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT kind, coalesce(sum(units), 0)::int AS units FROM figgo.agent_credit_use"
            " WHERE business_id = %s AND month = %s AND NOT refunded GROUP BY kind",
            (business_id, month or this_month())).fetchall()
    found = {IMAGE: 0, VIDEO: 0}
    found.update({r["kind"]: r["units"] for r in rows})
    return found


def summary(business_id: str) -> dict:
    """The month's credits as the page shows them."""
    month = this_month()
    spent, limit = used(business_id, month), limits()
    return {
        "month": month.isoformat(), "resets_on": next_month(month).isoformat(),
        "pictures": {"used": spent[IMAGE], "limit": limit[IMAGE], "left": max(0, limit[IMAGE] - spent[IMAGE])},
        "reel_seconds": {"used": spent[VIDEO], "limit": limit[VIDEO], "left": max(0, limit[VIDEO] - spent[VIDEO])},
    }


def shortfall(want: dict[str, int], spent: dict[str, int]) -> str | None:
    """Why `want` doesn't fit in what's left this month, in words, or None if it fits."""
    limit = limits()
    left = {k: max(0, limit[k] - spent.get(k, 0)) for k in limit}
    problems = []
    if want.get(IMAGE, 0) > left[IMAGE]:
        problems.append(f"{want[IMAGE]} picture{'s' if want[IMAGE] != 1 else ''}, and you have "
                        f"{left[IMAGE]} of your {limit[IMAGE]} left")
    if want.get(VIDEO, 0) > left[VIDEO]:
        problems.append(f"{want[VIDEO]} seconds of reel, and you have {left[VIDEO]} of your "
                        f"{limit[VIDEO]} seconds left")
    if not problems:
        return None
    return ("That needs " + "; and ".join(problems) + " this month. Choose fewer, or a "
            "shorter reel. Your credits start again on the 1st.")


def use(business_id: str, pieces: list[dict]) -> None:
    """Spend credits on pieces ([{output_id, kind, units}]), all or none. Raises
    NotEnoughCredits if they don't fit in what's left this month. Two "Make" presses at once
    can't both squeeze in: the business's rows are locked while they are counted."""
    month = this_month()
    want = {IMAGE: 0, VIDEO: 0}
    for p in pieces:
        want[p["kind"]] += p["units"]
    with db.connection() as conn, conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"credits:{business_id}",))
        rows = conn.execute(
            "SELECT kind, coalesce(sum(units), 0)::int AS units FROM figgo.agent_credit_use"
            " WHERE business_id = %s AND month = %s AND NOT refunded GROUP BY kind",
            (business_id, month)).fetchall()
        problem = shortfall(want, {r["kind"]: r["units"] for r in rows})
        if problem:
            raise NotEnoughCredits(problem)
        for p in pieces:
            conn.execute(
                "INSERT INTO figgo.agent_credit_use (output_id, business_id, kind, units, month)"
                " VALUES (%s, %s, %s, %s, %s) ON CONFLICT (output_id) DO NOTHING",
                (p["output_id"], business_id, p["kind"], p["units"], month))


def refund(business_id: str, output_id: str) -> None:
    """Give a failed piece's credits back."""
    with db.connection() as conn:
        conn.execute("UPDATE figgo.agent_credit_use SET refunded = true"
                     " WHERE business_id = %s AND output_id = %s", (business_id, output_id))

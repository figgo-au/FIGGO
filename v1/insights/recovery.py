"""Missed-lead revenue recovery: the enquiries the AI caught that a person wasn't there for,
and what came of them.

Caught means the AI answered first: a call the AI picked up, or a message thread whose first
reply came from the AI rather than the team. Each person counts once, at the first time they
were caught in the period, split into after hours (outside the opening hours in Settings)
and in hours (before anyone on the team replied).

Then, for those people only:
  confirmed  = the won value staff entered on each one marked won (never estimated)
  estimated  = booked and still open x average job value x close rate, both the owner's
               own figures from Settings; either missing and there is no estimate ("—")

Sample rows count only for the demo agency, so a real account that loaded sample data never
reports made-up money.
"""

from __future__ import annotations

from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from business.profile import DEMO_BUSINESS
from core import clock
from crm import settings
from crm.repo import Repo
from crm.tables import BOOKINGS, CALLS, CONTACTS, CONVERSATIONS, MESSAGES
from voice.session import is_after_hours

ANSWERED_CALL = ("completed", "in_progress")
MAX_ROWS = 50


def _money(value) -> float | None:
    if value is None:
        return None
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def _first_ai_reply(repo: Repo, conv: dict) -> str | None:
    """When the AI answered the customer's first message, if the AI (not the team) did."""
    msgs = repo.list(MESSAGES, {"conversation_id": conv["id"]}, order="at", limit=200)
    first_in = next((m for m in msgs if m["direction"] == "in"), None)
    if first_in is None:
        return None
    reply = next((m for m in msgs if m["direction"] == "out" and m["author"] in ("ai", "staff")
                  and clock.parse(m["at"]) >= clock.parse(first_in["at"])), None)
    return first_in["at"] if reply and reply["author"] == "ai" else None


def caught(repo: Repo, days: int) -> list[dict]:
    """One row per person the AI caught in the period: when, how, and whether after hours."""
    since = clock.iso(clock.now_utc() - timedelta(days=days))
    samples = repo.business_id == DEMO_BUSINESS["id"]
    conf = settings.get(repo)
    events: list[dict] = []
    for call in repo.list(CALLS, {"started_at__gte": since, "is_test": False}, limit=5000):
        if call["status"] in ANSWERED_CALL and (samples or not call.get("is_sample")):
            events.append({"contact_id": call.get("contact_id"), "at": call["started_at"], "channel": "phone",
                           "after_hours": bool(call.get("after_hours")), "ref": call["id"]})
    for conv in repo.list(CONVERSATIONS, {"created_at__gte": since, "is_test": False}, limit=5000):
        if not samples and conv.get("is_sample"):
            continue
        at = _first_ai_reply(repo, conv)
        if at:
            events.append({"contact_id": conv.get("contact_id"), "at": at, "channel": conv["channel"],
                           "after_hours": is_after_hours(repo, conf, clock.parse(at)), "ref": conv["id"]})
    first: dict[str, dict] = {}
    for e in sorted(events, key=lambda e: clock.parse(e["at"])):
        first.setdefault(e["contact_id"] or e["ref"], e)
    return list(first.values())


def recovery(repo: Repo, days: int = 30) -> dict:
    days = max(1, min(days, 365))
    rec = settings.get(repo)["recovery"]
    job, rate = rec.get("avg_job_value"), rec.get("close_rate")
    rows = []
    for e in caught(repo, days):
        contact = repo.get(CONTACTS, e["contact_id"]) if e["contact_id"] else None
        booked = bool(contact) and any(
            b["status"] != "cancelled" and clock.parse(b["created_at"]) >= clock.parse(e["at"])
            for b in repo.list(BOOKINGS, {"contact_id": contact["id"]}, limit=200))
        stage = contact["stage"] if contact else None
        rows.append({**e, "name": contact.get("name") if contact else None, "stage": stage, "booked": booked,
                     "won_value": _money(contact.get("won_value")) if stage == "won" else None})
    won = [r for r in rows if r["stage"] == "won"]
    valued = [r["won_value"] for r in won if r["won_value"] is not None]
    open_booked = sum(1 for r in rows if r["booked"] and r["stage"] not in ("won", "lost"))
    missing = [label for label, v in (("average job value", job), ("close rate", rate)) if v is None]
    estimate = None if missing else _money(Decimal(open_booked) * Decimal(str(job)) * Decimal(str(rate)))
    channels: dict[str, int] = {}
    for r in rows:
        channels[r["channel"]] = channels.get(r["channel"], 0) + 1
    return {
        "days": days,
        "inputs": {"avg_job_value": job, "close_rate": rate},
        "caught": {"total": len(rows), "after_hours": sum(1 for r in rows if r["after_hours"]),
                   "in_hours": sum(1 for r in rows if not r["after_hours"]),
                   "by_channel": [{"channel": k, "count": n} for k, n in sorted(channels.items(), key=lambda kv: -kv[1])]},
        "booked": sum(1 for r in rows if r["booked"]),
        "won": {"count": len(won), "value": _money(sum(Decimal(str(v)) for v in valued)) if valued else None,
                "without_value": len(won) - len(valued)},
        "lost": sum(1 for r in rows if r["stage"] == "lost"),
        "open_booked": open_booked,
        "estimate": {"value": estimate, "missing": missing},
        "rows": sorted(rows, key=lambda r: clock.parse(r["at"]), reverse=True)[:MAX_ROWS],
    }

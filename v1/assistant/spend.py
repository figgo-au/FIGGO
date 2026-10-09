"""What the AI front desk may spend today.

Two caps, both daily: one per business (a busy salon can't run up a surprise bill) and one
across every business (a bug or an abusive visitor can't drain the account). Over a cap, the
front desk doesn't go silent: the customer gets a polite holding reply and a person is told.

Deliberately separate from usage_guard, which serialises campaign writing per business: a
customer's DM must never wait behind the owner writing a 90-second campaign.
"""

from __future__ import annotations


import config
from core import clock
from crm import routing
from crm.repo import Conflict, Repo
from crm.tables import ASSISTANT_USAGE


def _today() -> str:
    return clock.now_utc().date().isoformat()


def _row_id(business_id: str, day: str) -> str:
    return f"{business_id}:{day}"


def spent_today(repo: Repo) -> float:
    row = repo.get(ASSISTANT_USAGE, _row_id(repo.business_id, _today()))
    return float(row["cost_usd"]) if row else 0.0


def global_spent_today() -> float:
    rows = routing.find(ASSISTANT_USAGE, {"day": _today()}, limit=5000)
    return sum(float(r["cost_usd"] or 0) for r in rows)


def allowed(repo: Repo) -> tuple[bool, str]:
    if spent_today(repo) >= config.ASSISTANT_DAILY_CAP_USD:
        return False, "the AI front desk's daily limit for this business"
    if global_spent_today() >= config.ASSISTANT_GLOBAL_DAILY_CAP_USD:
        return False, "the AI front desk's overall daily limit"
    return True, ""


def record(repo: Repo, cost_usd: float) -> None:
    day = _today()
    rid = _row_id(repo.business_id, day)
    with repo.tx(lock="assistant-usage") as r:
        row = r.get(ASSISTANT_USAGE, rid)
        if row is None:
            try:
                r.insert(ASSISTANT_USAGE, {"id": rid, "day": day, "cost_usd": round(cost_usd, 4), "turns": 1})
                return
            except Conflict:
                row = r.get(ASSISTANT_USAGE, rid)
        r.update(ASSISTANT_USAGE, rid, cost_usd=round(float(row["cost_usd"]) + cost_usd, 4),
                 turns=int(row["turns"]) + 1)



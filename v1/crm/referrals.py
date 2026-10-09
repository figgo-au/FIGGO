"""Referrals: a rental client who mentions selling, handed from the property manager to a
sales agent, and the share of the sale commission the referrer earns when it sells.

The money is worked out, never guessed:

    commission  = the amount entered, or else sale price x commission rate
    referral    = commission x share %

Anything not entered stays empty (shown as "—"), so a referral that hasn't sold, or one
where nobody has typed the commission yet, never shows a made-up dollar figure. Amounts are
as entered (the agency decides whether they include GST) and rounded to the cent.
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from core import clock
from crm import activity
from crm.repo import Repo
from crm.tables import CONTACTS, LISTINGS, REFERRALS, TEAM

KINDS = {"rental_to_sales": "Rental → sales", "sales_to_rental": "Sales → rentals", "other": "Other"}
STATUSES = {"new": "New", "contacted": "Contacted", "appraisal": "Appraisal booked", "listed": "Listed",
            "won": "Sold", "lost": "Didn't go ahead"}
OPEN = ("new", "contacted", "appraisal", "listed")
CLOSED = ("won", "lost")

_CENT = Decimal("0.01")


def _dec(value) -> Decimal | None:
    if value in (None, ""):
        return None
    return Decimal(str(value))


def _cents(value: Decimal | None) -> float | None:
    return float(value.quantize(_CENT, rounding=ROUND_HALF_UP)) if value is not None else None


def amounts(row: dict) -> dict:
    """The commission and the referrer's share, from whatever has been entered."""
    commission = _dec(row.get("commission_amount"))
    method = "entered" if commission is not None else None
    price, rate = _dec(row.get("sale_price")), _dec(row.get("commission_rate_pct"))
    if commission is None and price is not None and rate is not None:
        commission = price * rate / 100
        method = "rate"
    share = _dec(row.get("share_pct"))
    referral = commission * share / 100 if commission is not None and share is not None else None
    return {"commission": _cents(commission), "commission_method": method, "referral_amount": _cents(referral)}


def _check(fields: dict) -> dict:
    out = {}
    if "kind" in fields:
        if fields["kind"] not in KINDS:
            raise ValueError(f"unknown referral kind {fields['kind']!r}")
        out["kind"] = fields["kind"]
    if "status" in fields:
        if fields["status"] not in STATUSES:
            raise ValueError(f"unknown status {fields['status']!r}")
        out["status"] = fields["status"]
    for col, lo, hi in (("share_pct", 0, 100), ("commission_rate_pct", 0, 20)):
        if col in fields:
            v = _dec(fields[col])
            if v is not None and not lo <= v <= hi:
                raise ValueError(f"{col.replace('_pct', '').replace('_', ' ')} must be between {lo}% and {hi}%")
            out[col] = float(v) if v is not None else None
    for col in ("sale_price", "commission_amount"):
        if col in fields:
            v = _dec(fields[col])
            if v is not None and v < 0:
                raise ValueError(f"{col.replace('_', ' ')} can't be negative")
            out[col] = float(v) if v is not None else None
    for col, limit in (("property_address", 200), ("notes", 2000)):
        if col in fields:
            out[col] = " ".join(str(fields[col] or "").split())[:limit] or None
    for col in ("from_member_id", "to_member_id", "listing_id"):
        if col in fields:
            out[col] = fields[col] or None
    return out


def _check_refs(repo: Repo, values: dict) -> None:
    for col in ("from_member_id", "to_member_id"):
        if values.get(col) and repo.get(TEAM, values[col]) is None:
            raise ValueError("unknown team member")
    if values.get("listing_id") and repo.get(LISTINGS, values["listing_id"]) is None:
        raise ValueError("unknown listing")


def create(repo: Repo, *, contact_id: str, fields: dict, actor: str = "staff", is_sample: bool = False) -> dict:
    contact = repo.get(CONTACTS, contact_id)
    if contact is None:
        raise ValueError("unknown contact")
    values = _check(fields)
    _check_refs(repo, values)
    row = repo.insert(REFERRALS, {**values, "contact_id": contact_id, "is_sample": is_sample})
    to = repo.get(TEAM, row["to_member_id"]) if row.get("to_member_id") else None
    activity.log(repo, kind="referral", contact_id=contact_id, actor=actor, ref_type="referral", ref_id=row["id"],
                 summary=f"Referred: {KINDS[row['kind']].lower()}" + (f" to {to['name']}" if to else ""),
                 is_sample=is_sample)
    if to and not is_sample:
        activity.notify(repo, kind="referral", title=f"New referral for {to['name']}",
                        body=f"{contact.get('name') or 'A client'}: {row.get('notes') or KINDS[row['kind']]}",
                        contact_id=contact_id, ref_type="referral", ref_id=row["id"])
    return row


def update(repo: Repo, referral_id: str, fields: dict, *, actor: str = "staff") -> dict:
    current = repo.get(REFERRALS, referral_id)
    if current is None:
        raise KeyError(referral_id)
    values = _check(fields)
    _check_refs(repo, values)
    status = values.get("status")
    if status and status != current["status"]:
        values["closed_at"] = clock.iso(clock.now_utc()) if status in CLOSED else None
    row = repo.update(REFERRALS, referral_id, **values) if values else current
    if status and status != current["status"]:
        money = amounts(row)
        extra = f" (referral share ${money['referral_amount']:,.2f})" if status == "won" and money["referral_amount"] else ""
        activity.log(repo, kind="referral", contact_id=row["contact_id"], actor=actor, ref_type="referral",
                     ref_id=row["id"], summary=f"Referral: {STATUSES[status].lower()}{extra}")
    return row


def summary(rows: list[dict]) -> dict:
    """Totals for the referrals page: how many are open, how many sold, and the money."""
    won = [r for r in rows if r["status"] == "won"]
    money = [amounts(r) for r in won]
    referral_total = [m["referral_amount"] for m in money if m["referral_amount"] is not None]
    commission_total = [m["commission"] for m in money if m["commission"] is not None]
    return {
        "open": sum(1 for r in rows if r["status"] in OPEN),
        "won": len(won),
        "lost": sum(1 for r in rows if r["status"] == "lost"),
        "commission_total": round(sum(commission_total), 2) if commission_total else None,
        "referral_total": round(sum(referral_total), 2) if referral_total else None,
        "won_without_amounts": sum(1 for m in money if m["referral_amount"] is None),
    }

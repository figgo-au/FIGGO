"""Real estate: the listing book, alerts to people looking for a place like it, and
rental-to-sales referrals with their commission share. Signed-in routes only; every handler
works through `crm.repo.current()`, bound to the signed-in agency."""

from __future__ import annotations

from fastapi import APIRouter, Query
from pydantic import BaseModel, Field

from core import clock
from crm import alerts, contacts, listings, referrals, scheduling
from crm.phone import display
from crm.repo import current
from crm.tables import BOOKINGS, CONTACTS, LISTING_ALERTS, LISTINGS, REFERRALS, TEAM
from routers.crm import errors

router = APIRouter()


def _brief(c: dict | None) -> dict | None:
    if not c:
        return None
    return {"id": c["id"], "name": c.get("name"), "phone_display": display(c.get("phone_e164")),
            "email": c.get("email"), "stage": c.get("stage"), "is_sample": c.get("is_sample", False)}


@router.get("/api/listings/meta")
def listings_meta() -> dict:
    return {
        "types": [{"id": k, "label": v} for k, v in listings.TYPES.items()],
        "statuses": [{"id": k, "label": v} for k, v in listings.STATUSES.items()],
        "property_kinds": [{"id": k, "label": v} for k, v in listings.PROPERTY_KINDS.items()],
        "alert_statuses": [{"id": k, "label": v} for k, v in alerts.STATUSES.items()],
        "referral_kinds": [{"id": k, "label": v} for k, v in referrals.KINDS.items()],
        "referral_statuses": [{"id": k, "label": v} for k, v in referrals.STATUSES.items()],
    }


# --- listings ---------------------------------------------------------------------------------

class ListingIn(BaseModel):
    type: str
    status: str = "available"
    ref: str | None = Field(default=None, max_length=40)
    address: str = Field(max_length=200)
    suburb: str = Field(max_length=80)
    postcode: str | None = Field(default=None, max_length=10)
    property_kind: str | None = None
    beds: int = Field(default=0, ge=0, le=20)
    baths: int = Field(default=0, ge=0, le=20)
    parking: int = Field(default=0, ge=0, le=20)
    headline: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    features: list[str] = Field(default_factory=list, max_length=20)
    price_text: str | None = Field(default=None, max_length=80)
    price_min: int | None = Field(default=None, ge=0)
    price_max: int | None = Field(default=None, ge=0)
    rent_pw: int | None = Field(default=None, ge=0)
    available_from: str | None = Field(default=None, max_length=60)
    open_home: str | None = Field(default=None, max_length=160)
    agent_member_id: str | None = None


class ListingPatch(BaseModel):
    type: str | None = None
    status: str | None = None
    ref: str | None = Field(default=None, max_length=40)
    address: str | None = Field(default=None, max_length=200)
    suburb: str | None = Field(default=None, max_length=80)
    postcode: str | None = Field(default=None, max_length=10)
    property_kind: str | None = None
    beds: int | None = Field(default=None, ge=0, le=20)
    baths: int | None = Field(default=None, ge=0, le=20)
    parking: int | None = Field(default=None, ge=0, le=20)
    headline: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    features: list[str] | None = Field(default=None, max_length=20)
    price_text: str | None = Field(default=None, max_length=80)
    price_min: int | None = Field(default=None, ge=0)
    price_max: int | None = Field(default=None, ge=0)
    rent_pw: int | None = Field(default=None, ge=0)
    available_from: str | None = Field(default=None, max_length=60)
    open_home: str | None = Field(default=None, max_length=160)
    agent_member_id: str | None = None


def _decorate_listings(repo, rows: list[dict]) -> list[dict]:
    """Listings with the agent's name, how many people are looking for one like it, and what
    the alerts and inspections came to."""
    members = listings.agent_names(repo)
    alert_rows = repo.list(LISTING_ALERTS, limit=10000)
    now = clock.iso(clock.now_utc())
    upcoming = repo.list(BOOKINGS, {"listing_id__isnull": False, "status": "confirmed", "ends_at__gt": now},
                         limit=2000)
    out = []
    for r in rows:
        found = alerts.matches(repo, r)
        mine = [a for a in alert_rows if a["listing_id"] == r["id"]]
        out.append({
            **r,
            "agent_name": members.get(r.get("agent_member_id") or ""),
            "matches": {"total": len(found), "can_alert": sum(1 for m in found if not m["problem"])},
            "alerts": {s: sum(1 for a in mine if a["status"] == s) for s in alerts.STATUSES},
            "inspections": sum(1 for b in upcoming if b.get("listing_id") == r["id"]),
        })
    return out


@router.get("/api/listings")
def list_listings(type: str | None = None, status: str | None = None, q: str = "",
                  limit: int = Query(200, ge=1, le=500)) -> dict:
    repo = current()
    where: dict = {}
    if type in listings.TYPES:
        where["type"] = type
    rows = repo.list(LISTINGS, where or None, order="-created_at", limit=1000)
    counts = {s: sum(1 for r in rows if r["status"] == s) for s in listings.STATUSES}
    if status == "active":
        rows = [r for r in rows if r["status"] in listings.OFFERABLE]
    elif status in listings.STATUSES:
        rows = [r for r in rows if r["status"] == status]
    if q.strip():
        needle = q.strip().lower()
        rows = [r for r in rows if needle in " ".join(str(r.get(k) or "") for k in
                                                      ("address", "suburb", "ref", "headline")).lower()]
    # Active first, then the rest; newest first within each.
    rank = {"available": 0, "under_offer": 1, "draft": 2, "sold": 3, "leased": 3, "withdrawn": 4}
    rows.sort(key=lambda r: rank.get(r["status"], 5))
    return {"listings": _decorate_listings(repo, rows[:limit]), "counts": counts, "total": len(rows)}


@router.post("/api/listings")
def create_listing(body: ListingIn) -> dict:
    repo = current()
    with errors():
        row = listings.create(repo, body.model_dump())
        sent = alerts.run(repo, row["id"], trigger="new_listing") if row["status"] == "available" else None
    return {"listing": _decorate_listings(repo, [row])[0], "alerts": sent}


@router.get("/api/listings/{listing_id}")
def get_listing(listing_id: str) -> dict:
    repo = current()
    row = repo.get(LISTINGS, listing_id)
    with errors():
        if row is None:
            raise KeyError(listing_id)
    by_contact = {a["contact_id"]: a for a in repo.list(LISTING_ALERTS, {"listing_id": listing_id}, limit=2000)}
    found = alerts.matches(repo, row)
    matched_ids = {m["contact"]["id"] for m in found}
    people = [{"contact": _brief(m["contact"]), "problem": m["problem"], "alert": by_contact.get(m["contact"]["id"])}
              for m in found]
    # Alerts already sent to someone whose interest has since changed still belong in the history.
    for cid, alert in by_contact.items():
        if cid not in matched_ids:
            people.append({"contact": _brief(repo.get(CONTACTS, cid)), "problem": None, "alert": alert})
    tz = scheduling.tz_of(repo)
    bookings = [{**b, "label": scheduling.label(clock.parse(b["starts_at"]), tz),
                 "contact": _brief(repo.get(CONTACTS, b["contact_id"]))}
                for b in repo.list(BOOKINGS, {"listing_id": listing_id}, order="-starts_at", limit=50)]
    return {"listing": _decorate_listings(repo, [row])[0], "people": people, "bookings": bookings}


@router.patch("/api/listings/{listing_id}")
def update_listing(listing_id: str, body: ListingPatch) -> dict:
    repo = current()
    with errors():
        row, previous = listings.update(repo, listing_id, body.model_dump(exclude_unset=True))
        sent = None
        trigger = alerts.trigger_for(previous) if previous is not None else None
        if row["status"] == "available" and trigger:
            sent = alerts.run(repo, listing_id, trigger=trigger)
    return {"listing": _decorate_listings(repo, [row])[0], "alerts": sent}


@router.delete("/api/listings/{listing_id}")
def delete_listing(listing_id: str) -> dict:
    repo = current()
    with errors():
        if repo.get(LISTINGS, listing_id) is None:
            raise KeyError(listing_id)
        # The JSON backend has no cascades: take the listing's alerts with it, and unlink
        # bookings and referrals (Postgres does both itself, see migration 014).
        repo.delete_where(LISTING_ALERTS, {"listing_id": listing_id})
        for b in repo.list(BOOKINGS, {"listing_id": listing_id}, limit=2000):
            repo.update(BOOKINGS, b["id"], listing_id=None)
        for r in repo.list(REFERRALS, {"listing_id": listing_id}, limit=2000):
            repo.update(REFERRALS, r["id"], listing_id=None)
        repo.delete(LISTINGS, listing_id)
    return {"deleted": True}


@router.post("/api/listings/{listing_id}/alerts")
def notify_matches(listing_id: str) -> dict:
    repo = current()
    with errors():
        row = repo.get(LISTINGS, listing_id)
        if row is None:
            raise KeyError(listing_id)
        if row["status"] != "available":
            raise ValueError("Only an available listing can be sent to people. Set it to Available first.")
        return {"alerts": alerts.run(repo, listing_id, trigger="manual")}


class AlertPatch(BaseModel):
    status: str


@router.patch("/api/listing-alerts/{alert_id}")
def update_alert(alert_id: str, body: AlertPatch) -> dict:
    repo = current()
    with errors():
        return alerts.mark(repo, alert_id, body.status)


# --- referrals --------------------------------------------------------------------------------

class ReferralIn(BaseModel):
    contact_id: str
    kind: str = "rental_to_sales"
    status: str = "new"
    from_member_id: str | None = None
    to_member_id: str | None = None
    listing_id: str | None = None
    property_address: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    share_pct: float | None = Field(default=None, ge=0, le=100)


class ReferralPatch(BaseModel):
    kind: str | None = None
    status: str | None = None
    from_member_id: str | None = None
    to_member_id: str | None = None
    listing_id: str | None = None
    property_address: str | None = Field(default=None, max_length=200)
    notes: str | None = Field(default=None, max_length=2000)
    share_pct: float | None = Field(default=None, ge=0, le=100)
    sale_price: float | None = Field(default=None, ge=0)
    commission_rate_pct: float | None = Field(default=None, ge=0, le=20)
    commission_amount: float | None = Field(default=None, ge=0)


def _decorate_referrals(repo, rows: list[dict]) -> list[dict]:
    members = {m["id"]: m for m in repo.list(TEAM, limit=200)}
    out = []
    for r in rows:
        listing = repo.get(LISTINGS, r["listing_id"]) if r.get("listing_id") else None
        out.append({**r, **referrals.amounts(r), "contact": _brief(repo.get(CONTACTS, r["contact_id"])),
                    "from_member": members.get(r.get("from_member_id") or ""),
                    "to_member": members.get(r.get("to_member_id") or ""),
                    "listing": {"id": listing["id"], "address": listing["address"]} if listing else None})
    return out


@router.get("/api/referrals")
def list_referrals(status: str | None = None, contact_id: str | None = None) -> dict:
    repo = current()
    where: dict = {}
    if contact_id:
        where["contact_id"] = contact_id
    rows = repo.list(REFERRALS, where or None, order="-created_at", limit=1000)
    summary = referrals.summary(rows)
    if status == "open":
        rows = [r for r in rows if r["status"] in referrals.OPEN]
    elif status in referrals.STATUSES:
        rows = [r for r in rows if r["status"] == status]
    return {"referrals": _decorate_referrals(repo, rows), "summary": summary}


@router.post("/api/referrals")
def create_referral(body: ReferralIn) -> dict:
    repo = current()
    with errors():
        fields = body.model_dump(exclude={"contact_id"})
        row = referrals.create(repo, contact_id=body.contact_id, fields=fields)
        contact = repo.get(CONTACTS, body.contact_id)
        if body.kind == "rental_to_sales" and contact and contact.get("stage") in ("new", "contacted"):
            contacts.advance(repo, body.contact_id, "qualified", actor="staff")
    return _decorate_referrals(repo, [row])[0]


@router.patch("/api/referrals/{referral_id}")
def update_referral(referral_id: str, body: ReferralPatch) -> dict:
    repo = current()
    with errors():
        row = referrals.update(repo, referral_id, body.model_dump(exclude_unset=True))
    return _decorate_referrals(repo, [row])[0]

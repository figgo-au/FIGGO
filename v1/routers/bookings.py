"""Bookings and availability: the shared scheduling primitive's API (crm/scheduling.py)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from core import clock
from crm import contacts, scheduling, settings
from crm.phone import display
from crm.repo import current
from crm.tables import BOOKINGS, CONTACTS, TEAM
from routers.crm import errors

router = APIRouter()


def _when(body_start: str | None, body_date: str | None, body_time: str | None, tz) -> datetime:
    """A booking time from either an ISO instant with offset, or a local date + HH:MM."""
    if body_start:
        return clock.parse(body_start)
    if body_date and body_time:
        try:
            return datetime.combine(date.fromisoformat(body_date), time.fromisoformat(body_time), tz)
        except ValueError as exc:
            raise ValueError("date must be YYYY-MM-DD and time HH:MM") from exc
    raise ValueError("give a start time, or a date and a time")


def _decorate(repo, rows: list[dict]) -> list[dict]:
    """Bookings with the contact's name and number and the team member's name, for display."""
    tz = scheduling.tz_of(repo)
    conf = settings.get(repo)
    kinds = {k["id"]: k["label"] for k in conf["booking"]["kinds"]}
    people = {}
    members = {m["id"]: m for m in repo.list(TEAM, limit=200)}
    out = []
    for b in rows:
        cid = b["contact_id"]
        if cid not in people:
            people[cid] = repo.get(CONTACTS, cid)
        c = people[cid] or {}
        out.append({**b, "kind_label": kinds.get(b["kind"], b["kind"].replace("_", " ").title()),
                    "label": scheduling.label(clock.parse(b["starts_at"]), tz),
                    "contact": {"id": cid, "name": c.get("name"), "phone_display": display(c.get("phone_e164")),
                                "email": c.get("email")},
                    "member": members.get(b.get("member_id") or "")})
    return out


@router.get("/api/availability")
def availability(kind: str, start: str | None = None, days: int = Query(7, ge=1, le=31),
                 member_id: str | None = None, part_of_day: str | None = None) -> dict:
    repo = current()
    with errors():
        first = date.fromisoformat(start) if start else None
        slots = scheduling.free_slots(repo, kind, start_day=first, days=days, member_id=member_id,
                                      part_of_day=part_of_day)
    tz = scheduling.tz_of(repo)
    return {"slots": [s.as_dict(tz) for s in slots], "timezone": str(tz)}


@router.get("/api/bookings")
def list_bookings(start: str | None = None, end: str | None = None, status: str | None = None,
                  contact_id: str | None = None, limit: int = Query(300, ge=1, le=1000)) -> dict:
    """Bookings overlapping [start, end) (local dates, YYYY-MM-DD; end exclusive)."""
    repo = current()
    tz = scheduling.tz_of(repo)
    where: dict = {}
    with errors():
        if start:
            where["ends_at__gt"] = clock.iso(datetime.combine(date.fromisoformat(start), time(0), tz))
        if end:
            where["starts_at__lt"] = clock.iso(datetime.combine(date.fromisoformat(end), time(0), tz))
    if status:
        where["status"] = status
    if contact_id:
        where["contact_id"] = contact_id
    rows = repo.list(BOOKINGS, where, order="starts_at", limit=limit)
    return {"bookings": _decorate(repo, rows), "timezone": str(tz)}


class NewContact(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)


class BookingIn(BaseModel):
    kind: str
    contact_id: str | None = None
    new_contact: NewContact | None = None
    start: str | None = None          # ISO with offset, or ...
    date: str | None = None           # ... local date + time
    time: str | None = None
    member_id: str | None = None
    notes: str | None = Field(default=None, max_length=2000)
    listing_id: str | None = None
    location: str | None = Field(default=None, max_length=300)


@router.post("/api/bookings")
def create_booking(body: BookingIn) -> dict:
    repo = current()
    tz = scheduling.tz_of(repo)
    with errors():
        start = _when(body.start, body.date, body.time, tz)
        if body.contact_id:
            contact_id = body.contact_id
            if repo.get(CONTACTS, contact_id) is None:
                raise ValueError("unknown contact")
        elif body.new_contact:
            from business.profile import get_profile
            c, _ = contacts.find_or_create(repo, name=body.new_contact.name, phone=body.new_contact.phone,
                                           email=body.new_contact.email, source="manual", actor="staff",
                                           vertical=get_profile(repo.business_id).get("industry"))
            contact_id = c["id"]
        else:
            raise ValueError("choose who the booking is for")
        try:
            row = scheduling.book(repo, contact_id=contact_id, kind_id=body.kind, start=start,
                                  member_id=body.member_id, notes=body.notes, created_via="staff",
                                  listing_id=body.listing_id, location=body.location, staff_override=True)
        except scheduling.SlotTaken as exc:
            raise HTTPException(409, str(exc)) from exc
    return _decorate(repo, [row])[0]


class BookingPatch(BaseModel):
    start: str | None = None
    date: str | None = None
    time: str | None = None
    member_id: str | None = None
    status: str | None = None
    notes: str | None = Field(default=None, max_length=2000)


@router.patch("/api/bookings/{booking_id}")
def patch_booking(booking_id: str, body: BookingPatch) -> dict:
    repo = current()
    tz = scheduling.tz_of(repo)
    fields = body.model_dump(exclude_unset=True)
    with errors():
        if repo.get(BOOKINGS, booking_id) is None:
            raise KeyError(booking_id)
        if "notes" in fields:
            repo.update(BOOKINGS, booking_id, notes=(fields["notes"] or "").strip() or None)
        if any(k in fields for k in ("start", "date", "time")) or "member_id" in fields:
            current_row = repo.get(BOOKINGS, booking_id)
            start = (_when(fields.get("start"), fields.get("date"), fields.get("time"), tz)
                     if any(k in fields for k in ("start", "date", "time")) else clock.parse(current_row["starts_at"]))
            try:
                scheduling.reschedule(repo, booking_id, start, member_id=fields.get("member_id"))
            except scheduling.SlotTaken as exc:
                raise HTTPException(409, str(exc)) from exc
        if fields.get("status"):
            scheduling.set_status(repo, booking_id, fields["status"])
    return _decorate(repo, [repo.get(BOOKINGS, booking_id)])[0]


@router.post("/api/bookings/{booking_id}/cancel")
def cancel_booking(booking_id: str) -> dict:
    repo = current()
    with errors():
        row = scheduling.set_status(repo, booking_id, "cancelled")
    return _decorate(repo, [row])[0]


@router.get("/api/bookings/today")
def today() -> dict:
    """Today's and the next few days' bookings, for the dashboard."""
    repo = current()
    now = clock.now_utc()
    rows = repo.list(BOOKINGS, {"status": "confirmed", "ends_at__gt": clock.iso(now),
                                "starts_at__lt": clock.iso(now + timedelta(days=3))}, order="starts_at", limit=20)
    return {"bookings": _decorate(repo, rows)}


@router.get("/api/bookings/kinds")
def kinds() -> dict:
    return {"kinds": settings.get(current())["booking"]["kinds"]}


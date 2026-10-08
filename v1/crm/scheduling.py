"""The shared scheduling primitive: free slots, and booking one without double-booking.

Staff booking in the app, the AI booking from a DM, the AI booking on a phone call -- all go
through `free_slots` and `book`, so the rules (opening hours, how long each kind of booking
takes, the buffer between them, how soon and how far ahead) live in one place.

Times: everything stored is UTC. Opening hours are business-local wall-clock times, turned
into instants per day with zoneinfo, so a 9am opening stays 9am across the daylight-saving
change (Sydney moved to AEDT on Sun 4 Oct 2026).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from business.profile import get_profile
from core import clock
from crm import activity, contacts, settings
from crm.repo import Repo
from crm.tables import BOOKINGS, CONTACTS, TEAM

ACTIVE = ("confirmed",)
DAY_KEYS = settings.DAYS          # mon..sun, matching date.weekday()


class SlotTaken(Exception):
    """The slot was free when offered but someone else got it first (or it's now closed)."""


@dataclass
class Slot:
    kind: str
    start: datetime      # aware, UTC
    end: datetime
    member_id: str | None

    @property
    def token(self) -> str:
        """What a slot is called in a conversation: kind and start, nothing to forge."""
        return f"{self.kind}@{self.start.strftime('%Y%m%dT%H%MZ')}"

    def as_dict(self, tz: ZoneInfo) -> dict:
        return {"token": self.token, "kind": self.kind, "start": clock.iso(self.start),
                "end": clock.iso(self.end), "member_id": self.member_id, "label": label(self.start, tz)}


def parse_token(token: str) -> tuple[str, datetime]:
    try:
        kind, stamp = token.split("@", 1)
        start = datetime.strptime(stamp, "%Y%m%dT%H%MZ").replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ValueError(f"not a slot reference: {token!r}") from exc
    return kind, start


def label(instant: datetime, tz: ZoneInfo) -> str:
    """'Sat 24 Oct, 10:30am' in the business's own time."""
    local = instant.astimezone(tz)
    hour = local.strftime("%I:%M%p").lstrip("0").lower().replace(":00", "")
    return f"{local.strftime('%a')} {local.day} {local.strftime('%b')}, {hour}"


def tz_of(repo: Repo) -> ZoneInfo:
    return ZoneInfo(get_profile(repo.business_id).get("timezone") or "Australia/Sydney")


def kind_of(conf: dict, kind_id: str) -> dict:
    for k in conf["booking"]["kinds"]:
        if k["id"] == kind_id:
            return k
    raise ValueError(f"unknown booking type {kind_id!r}")


def _overlaps(a_start, a_end, b_start, b_end) -> bool:
    return a_start < b_end and b_start < a_end


def _busy(repo: Repo, start: datetime, end: datetime) -> list[dict]:
    return repo.list(BOOKINGS, {"status__in": list(ACTIVE), "starts_at__lt": clock.iso(end),
                                "ends_at__gt": clock.iso(start)}, order="starts_at", limit=500)


def _clashes(slot_start: datetime, slot_end: datetime, member_id: str | None, busy: list[dict],
             buffer: timedelta, ignore_id: str | None = None) -> bool:
    """A booking blocks a slot if they overlap (counting the buffer after each) and they
    are for the same person -- or either has no person, in which case the business's one
    calendar is what's being booked."""
    for b in busy:
        if b["id"] == ignore_id:
            continue
        if member_id and b.get("member_id") and b["member_id"] != member_id:
            continue
        bs, be = clock.parse(b["starts_at"]), clock.parse(b["ends_at"])
        if _overlaps(slot_start, slot_end + buffer, bs, be + buffer):
            return True
    return False


def _member_for(repo: Repo, kind: dict, member_id: str | None) -> str | None:
    if member_id:
        m = repo.get(TEAM, member_id)
        if m is None or not m["active"]:
            raise ValueError("unknown team member")
    return member_id


def free_slots(repo: Repo, kind_id: str, *, start_day: date | None = None, days: int = 7,
               member_id: str | None = None, limit: int = 200, part_of_day: str | None = None,
               conf: dict | None = None) -> list[Slot]:
    """Bookable starts for `kind_id`, in order, honouring hours, lead time, horizon and buffers.

    part_of_day narrows to morning (<12), afternoon (12-17) or evening (>=17), local time."""
    conf = conf or settings.get(repo)
    kind = kind_of(conf, kind_id)
    member_id = _member_for(repo, kind, member_id)
    b = conf["booking"]
    tz = tz_of(repo)
    now = clock.now_utc()
    earliest = now + timedelta(minutes=int(b["lead_minutes"]))
    horizon_end = now + timedelta(days=int(b["horizon_days"]))
    length = timedelta(minutes=int(kind["minutes"]))
    step = timedelta(minutes=int(b["slot_step_minutes"]))
    buffer = timedelta(minutes=int(b["buffer_minutes"]))
    first = start_day or now.astimezone(tz).date()
    last = first + timedelta(days=max(1, min(days, 60)) - 1)
    window_start = datetime.combine(first, time(0), tz).astimezone(timezone.utc)
    window_end = datetime.combine(last + timedelta(days=1), time(0), tz).astimezone(timezone.utc)
    busy = _busy(repo, window_start - timedelta(hours=12), window_end + timedelta(hours=12))

    out: list[Slot] = []
    day = first
    while day <= last and len(out) < limit:
        for open_s, close_s in conf["hours"].get(DAY_KEYS[day.weekday()], []):
            o = datetime.combine(day, time.fromisoformat(open_s), tz)
            c = datetime.combine(day, time.fromisoformat(close_s), tz)
            t = o
            while t + length <= c and len(out) < limit:
                start_utc, end_utc = t.astimezone(timezone.utc), (t + length).astimezone(timezone.utc)
                ok = earliest <= start_utc and end_utc <= horizon_end
                if ok and part_of_day:
                    h = t.hour
                    ok = {"morning": h < 12, "afternoon": 12 <= h < 17, "evening": h >= 17}.get(part_of_day, True)
                if ok and not _clashes(start_utc, end_utc, member_id, busy, buffer):
                    out.append(Slot(kind_id, start_utc, end_utc, member_id))
                t += step
        day += timedelta(days=1)
    return out


def is_free(repo: Repo, kind_id: str, start: datetime, *, member_id: str | None = None,
            ignore_id: str | None = None, conf: dict | None = None, check_hours: bool = True) -> bool:
    conf = conf or settings.get(repo)
    kind = kind_of(conf, kind_id)
    b = conf["booking"]
    length = timedelta(minutes=int(kind["minutes"]))
    end = start + length
    if check_hours:
        tz = tz_of(repo)
        local = start.astimezone(tz)
        spans = conf["hours"].get(DAY_KEYS[local.weekday()], [])
        inside = any(datetime.combine(local.date(), time.fromisoformat(o), tz) <= local
                     and local + length <= datetime.combine(local.date(), time.fromisoformat(c), tz)
                     for o, c in spans)
        if not inside:
            return False
        if start < clock.now_utc() + timedelta(minutes=int(b["lead_minutes"])):
            return False
        if start > clock.now_utc() + timedelta(days=int(b["horizon_days"])):
            return False
    busy = _busy(repo, start - timedelta(hours=12), end + timedelta(hours=12))
    return not _clashes(start, end, member_id, busy, timedelta(minutes=int(b["buffer_minutes"])), ignore_id)


VIA_LABEL = {"staff": "by the team", "ai_chat": "by the AI in a chat", "ai_voice": "by the AI on a call",
             "customer": "by the customer"}


def book(repo: Repo, *, contact_id: str, kind_id: str, start: datetime, member_id: str | None = None,
         notes: str | None = None, created_via: str = "staff", conversation_id: str | None = None,
         call_id: str | None = None, listing_id: str | None = None, location: str | None = None,
         staff_override: bool = False, is_sample: bool = False) -> dict:
    """Book `kind_id` at `start` for a contact, or raise SlotTaken.

    The check and the insert happen together under a per-business lock, so two customers
    can't both get the last Saturday slot. Staff may book outside opening hours
    (staff_override); the AI never can."""
    if start.tzinfo is None:
        raise ValueError("booking time must include a timezone")
    contact = repo.get(CONTACTS, contact_id)
    if contact is None:
        raise ValueError("unknown contact")
    conf = settings.get(repo)
    kind = kind_of(conf, kind_id)
    if created_via != "staff" and not kind.get("self_book", True):
        raise ValueError(f"{kind['label']} needs a person to arrange it")
    member_id = _member_for(repo, kind, member_id)
    start = start.astimezone(timezone.utc).replace(second=0, microsecond=0)
    end = start + timedelta(minutes=int(kind["minutes"]))
    tz = tz_of(repo)
    with repo.tx(lock="booking") as r:
        if not is_free(r, kind_id, start, member_id=member_id, conf=conf, check_hours=not staff_override):
            raise SlotTaken(f"{label(start, tz)} is no longer available")
        title = f"{kind['label']} with {contact.get('name') or contacts_label(contact)}"
        row = r.insert(BOOKINGS, {
            "contact_id": contact_id, "member_id": member_id, "listing_id": listing_id, "kind": kind_id,
            "title": title[:200], "starts_at": clock.iso(start), "ends_at": clock.iso(end),
            "notes": (notes or "").strip()[:2000] or None, "created_via": created_via,
            "conversation_id": conversation_id, "call_id": call_id, "location": location, "is_sample": is_sample,
        })
    when = label(start, tz)
    activity.log(repo, kind="booking_created", contact_id=contact_id,
                 actor="ai" if created_via.startswith("ai") else ("customer" if created_via == "customer" else "staff"),
                 summary=f"{kind['label']} booked for {when} {VIA_LABEL.get(created_via, '')}".strip(),
                 ref_type="booking", ref_id=row["id"], is_sample=is_sample,
                 payload={"kind": kind_id, "starts_at": row["starts_at"]})
    contacts.advance(repo, contact_id, "booked", actor="ai" if created_via.startswith("ai") else "staff")
    if created_via != "staff":
        activity.notify(repo, kind="booking_created", title=f"New booking: {title}",
                        body=f"{when}. Booked {VIA_LABEL.get(created_via, '')}.", ref_type="booking",
                        ref_id=row["id"], contact_id=contact_id, is_sample=is_sample)
    return row


def contacts_label(contact: dict) -> str:
    from crm.phone import display
    return display(contact.get("phone_e164")) or contact.get("email") or "a customer"


def reschedule(repo: Repo, booking_id: str, start: datetime, *, member_id: str | None = None,
               staff_override: bool = True, actor: str = "staff") -> dict:
    b = repo.get(BOOKINGS, booking_id)
    if b is None:
        raise KeyError(booking_id)
    if b["status"] != "confirmed":
        raise ValueError("only a confirmed booking can be moved")
    conf = settings.get(repo)
    kind = kind_of(conf, b["kind"])
    start = start.astimezone(timezone.utc).replace(second=0, microsecond=0)
    member = member_id if member_id is not None else b.get("member_id")
    tz = tz_of(repo)
    with repo.tx(lock="booking") as r:
        if not is_free(r, b["kind"], start, member_id=member, ignore_id=booking_id, conf=conf,
                       check_hours=not staff_override):
            raise SlotTaken(f"{label(start, tz)} clashes with another booking")
        row = r.update(BOOKINGS, booking_id, starts_at=clock.iso(start),
                       ends_at=clock.iso(start + timedelta(minutes=int(kind["minutes"]))), member_id=member)
    activity.log(repo, kind="booking_changed", contact_id=b["contact_id"], actor=actor,
                 summary=f"{kind['label']} moved to {label(start, tz)}", ref_type="booking", ref_id=booking_id)
    return row


def set_status(repo: Repo, booking_id: str, status: str, *, actor: str = "staff", reason: str = "") -> dict:
    if status not in ("confirmed", "cancelled", "completed", "no_show"):
        raise ValueError(f"unknown status {status!r}")
    b = repo.get(BOOKINGS, booking_id)
    if b is None:
        raise KeyError(booking_id)
    row = repo.update(BOOKINGS, booking_id, status=status)
    words = {"cancelled": "cancelled", "completed": "marked done", "no_show": "marked as a no-show",
             "confirmed": "reinstated"}[status]
    tz = tz_of(repo)
    activity.log(repo, kind="booking_changed", contact_id=b["contact_id"], actor=actor,
                 summary=f"{label(clock.parse(b['starts_at']), tz)} booking {words}" + (f": {reason}" if reason else ""),
                 ref_type="booking", ref_id=booking_id)
    return row


def upcoming_for(repo: Repo, contact_id: str) -> list[dict]:
    return repo.list(BOOKINGS, {"contact_id": contact_id, "status": "confirmed",
                                "ends_at__gt": clock.iso(clock.now_utc())}, order="starts_at", limit=20)

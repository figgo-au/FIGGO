"""The shared scheduling primitive: slots, buffers, daylight saving, no double-booking.

The frozen clock is Wed 23 Sep 2026, 08:00 in Sydney (AEST, UTC+10). Sydney moves to AEDT
(UTC+11) on Sun 4 Oct 2026. The demo agency (real estate) opens 9-5 weekdays and 9-1 on
Saturday; an inspection is 30 minutes, slots step every 15, with a 15 minute buffer after
each booking and nothing bookable sooner than 2 hours from now.
"""

from __future__ import annotations

import os
import threading
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient

import config  # noqa: F401
import db
from crm import activity, contacts, scheduling, settings, team
from crm.repo import JsonRepo, PgRepo
from crm.tables import BOOKINGS, CONTACTS, NOTIFICATIONS

SYD = ZoneInfo("Australia/Sydney")
_REAL_DATABASE_URL = os.environ.get("DATABASE_URL", "")


def at(d: str, hhmm: str) -> datetime:
    return datetime.combine(date.fromisoformat(d), time.fromisoformat(hhmm), SYD)


@pytest.fixture
def repo():
    return JsonRepo("biz-sched")


@pytest.fixture
def person(repo):
    return contacts.create(repo, name="Sam Lee", phone="0491 570 006")


def starts(slots, tz=SYD):
    return [s.start.astimezone(tz).strftime("%a %H:%M") for s in slots]


def test_first_slot_respects_lead_time_and_opening_hours(repo):
    slots = scheduling.free_slots(repo, "inspection", days=1)
    assert starts(slots)[0] == "Wed 10:00"            # 08:00 now + 2h lead
    assert starts(slots)[-1] == "Wed 16:30"           # last 30 min that ends by 17:00
    assert all(s.end - s.start == timedelta(minutes=30) for s in slots)


def test_weekend_hours_and_closed_days(repo):
    sat = scheduling.free_slots(repo, "inspection", start_day=date(2026, 9, 26), days=1)
    assert starts(sat)[0] == "Sat 09:00" and starts(sat)[-1] == "Sat 12:30"
    assert scheduling.free_slots(repo, "inspection", start_day=date(2026, 9, 27), days=1) == []


def test_local_hours_hold_across_the_daylight_saving_change(repo):
    fri = scheduling.free_slots(repo, "inspection", start_day=date(2026, 10, 2), days=1)
    mon = scheduling.free_slots(repo, "inspection", start_day=date(2026, 10, 5), days=1)
    assert fri[0].start == datetime(2026, 10, 1, 23, 0, tzinfo=timezone.utc)    # 9am AEST
    assert mon[0].start == datetime(2026, 10, 4, 22, 0, tzinfo=timezone.utc)    # 9am AEDT
    assert starts(fri)[0] == starts(mon)[0].replace("Mon", "Fri") == "Fri 09:00"


def test_a_booking_blocks_its_slot_plus_the_buffer(repo, person):
    scheduling.book(repo, contact_id=person["id"], kind_id="inspection", start=at("2026-09-24", "10:00"))
    thu = starts(scheduling.free_slots(repo, "inspection", start_day=date(2026, 9, 24), days=1))
    assert "Thu 10:00" not in thu and "Thu 10:30" not in thu      # 10:30 is inside the buffer
    assert "Thu 09:15" in thu and "Thu 09:30" not in thu          # 09:30-10:00 + 15 buffer runs into it
    assert "Thu 10:45" in thu


def test_double_booking_is_refused_but_a_cancelled_slot_frees_up(repo, person):
    b = scheduling.book(repo, contact_id=person["id"], kind_id="inspection", start=at("2026-09-24", "11:00"))
    other = contacts.create(repo, name="Other", phone="0491 570 110")
    with pytest.raises(scheduling.SlotTaken):
        scheduling.book(repo, contact_id=other["id"], kind_id="inspection", start=at("2026-09-24", "11:15"))
    scheduling.set_status(repo, b["id"], "cancelled")
    scheduling.book(repo, contact_id=other["id"], kind_id="inspection", start=at("2026-09-24", "11:15"))


def test_each_team_member_has_their_own_calendar(repo, person):
    a = team.add(repo, name="Agent A", role="sales_agent")
    b = team.add(repo, name="Agent B", role="sales_agent")
    scheduling.book(repo, contact_id=person["id"], kind_id="inspection", start=at("2026-09-24", "14:00"), member_id=a["id"])
    other = contacts.create(repo, name="Other", phone="0491 570 111")
    scheduling.book(repo, contact_id=other["id"], kind_id="inspection", start=at("2026-09-24", "14:00"), member_id=b["id"])
    third = contacts.create(repo, name="Third", phone="0491 570 112")
    with pytest.raises(scheduling.SlotTaken):     # no member named: the whole business is the calendar
        scheduling.book(repo, contact_id=third["id"], kind_id="inspection", start=at("2026-09-24", "14:00"))


def test_the_ai_books_only_inside_the_rules(repo, person):
    with pytest.raises(scheduling.SlotTaken):     # Sunday: closed
        scheduling.book(repo, contact_id=person["id"], kind_id="inspection", start=at("2026-09-27", "10:00"), created_via="ai_chat")
    with pytest.raises(scheduling.SlotTaken):     # sooner than the lead time
        scheduling.book(repo, contact_id=person["id"], kind_id="inspection", start=at("2026-09-23", "09:00"), created_via="ai_chat")
    staff = scheduling.book(repo, contact_id=person["id"], kind_id="inspection", start=at("2026-09-27", "10:00"),
                            created_via="staff", staff_override=True)
    assert staff["status"] == "confirmed"
    settings.update(repo, {"booking": {"kinds": [{"id": "appraisal", "label": "Appraisal", "minutes": 60, "self_book": False}]}})
    with pytest.raises(ValueError):
        scheduling.book(repo, contact_id=person["id"], kind_id="appraisal", start=at("2026-09-25", "10:00"), created_via="ai_voice")


def test_booking_moves_the_lead_on_and_tells_the_owner(repo, person):
    b = scheduling.book(repo, contact_id=person["id"], kind_id="inspection", start=at("2026-09-25", "15:00"),
                        created_via="ai_chat")
    assert contacts.get(repo, person["id"])["stage"] == "booked"
    tl = activity.timeline(repo, person["id"])
    assert [a["kind"] for a in tl[:2]] == ["stage_changed", "booking_created"]
    assert "Fri 25 Sep, 3pm" in tl[1]["summary"] and "by the AI in a chat" in tl[1]["summary"]
    assert repo.count(NOTIFICATIONS) == 1
    moved = scheduling.reschedule(repo, b["id"], at("2026-09-25", "16:00"))
    assert clock_local(moved["starts_at"]) == "Fri 16:00"
    assert "moved to Fri 25 Sep, 4pm" in activity.timeline(repo, person["id"])[0]["summary"]


def clock_local(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(SYD).strftime("%a %H:%M")


def test_slot_tokens_round_trip():
    s = scheduling.Slot("inspection", datetime(2026, 9, 24, 0, 0, tzinfo=timezone.utc),
                        datetime(2026, 9, 24, 0, 30, tzinfo=timezone.utc), None)
    assert s.token == "inspection@20260924T0000Z"
    assert scheduling.parse_token(s.token) == ("inspection", s.start)
    with pytest.raises(ValueError):
        scheduling.parse_token("tomorrow at ten")


def test_part_of_day_filter(repo):
    after = starts(scheduling.free_slots(repo, "inspection", start_day=date(2026, 9, 24), days=1, part_of_day="afternoon"))
    assert after[0] == "Thu 12:00" and after[-1] == "Thu 16:30"


# --- the API ---------------------------------------------------------------------------------

@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


def test_bookings_api(client):
    slots = client.get("/api/availability", params={"kind": "inspection", "start": "2026-09-24", "days": 2}).json()["slots"]
    assert slots[0]["label"] == "Thu 24 Sep, 9am"
    r = client.post("/api/bookings", json={"kind": "inspection", "start": slots[0]["start"],
                                           "new_contact": {"name": "Walk-in", "phone": "0491 570 120"}})
    assert r.status_code == 200, r.text
    bk = r.json()
    assert bk["contact"]["name"] == "Walk-in" and bk["kind_label"] == "Private inspection"
    clash = client.post("/api/bookings", json={"kind": "inspection", "date": "2026-09-24", "time": "09:15",
                                               "contact_id": bk["contact_id"]})
    assert clash.status_code == 409
    listing = client.get("/api/bookings", params={"start": "2026-09-24", "end": "2026-09-25"}).json()["bookings"]
    assert [b["id"] for b in listing] == [bk["id"]]
    moved = client.patch(f"/api/bookings/{bk['id']}", json={"date": "2026-09-24", "time": "13:00"}).json()
    assert moved["label"] == "Thu 24 Sep, 1pm"
    assert client.post(f"/api/bookings/{bk['id']}/cancel").json()["status"] == "cancelled"
    assert client.post("/api/bookings", json={"kind": "nap", "date": "2026-09-24", "time": "10:00",
                                              "contact_id": bk["contact_id"]}).status_code == 400
    assert client.get("/api/bookings/kinds").json()["kinds"][0]["id"] == "inspection"


# --- Postgres: the race ------------------------------------------------------------------------

@pytest.mark.skipif(not _REAL_DATABASE_URL, reason="needs DATABASE_URL")
def test_two_people_racing_for_one_slot_on_postgres(monkeypatch):
    import uuid
    from pg_store import ensure_business
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)
    db.apply_migrations()
    bid = f"ct-overnight-test-{uuid.uuid4().hex[:8]}"
    ensure_business({"id": bid, "name": f"Race {bid}", "industry": "beauty", "suburb": "Newtown", "state": "NSW"})
    try:
        r = PgRepo(bid)
        people = [contacts.create(r, name=f"P{i}", phone=f"0491 570 13{i}") for i in range(4)]
        wins, losses = [], []

        def go(p):
            try:
                wins.append(scheduling.book(PgRepo(bid), contact_id=p["id"], kind_id="appointment",
                                            start=at("2026-09-24", "11:00"), created_via="ai_chat"))
            except scheduling.SlotTaken:
                losses.append(p)

        threads = [threading.Thread(target=go, args=(p,)) for p in people]
        [t.start() for t in threads]
        [t.join() for t in threads]
        assert len(wins) == 1 and len(losses) == 3
        assert r.count(BOOKINGS) == 1 and r.count(CONTACTS, {"stage": "booked"}) == 1
    finally:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM businesses WHERE id = %s", (bid,))

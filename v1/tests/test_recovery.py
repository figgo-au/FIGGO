"""Missed-lead revenue recovery: what the AI caught, what it became, and money only from
figures someone entered."""

from __future__ import annotations

from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

import auth
from business.profile import DEMO_BUSINESS
from core import clock
from crm import contacts, settings
from crm.repo import JsonRepo
from crm.tables import BOOKINGS, CALLS, CONVERSATIONS, MESSAGES
from insights import recovery
from tests.conftest import SYDNEY

TUE_10AM = datetime(2026, 9, 22, 10, 0, tzinfo=SYDNEY)    # in hours (9-5 weekdays)
TUE_9PM = datetime(2026, 9, 22, 21, 0, tzinfo=SYDNEY)     # after hours


@pytest.fixture
def repo():
    return JsonRepo(DEMO_BUSINESS["id"])


def person(repo, name, phone):
    return contacts.create(repo, name=name, phone=phone, source="instagram_dm")


def thread(repo, contact, at, *, reply_by="ai", channel="instagram_dm", **flags):
    conv = repo.insert(CONVERSATIONS, {"contact_id": contact["id"], "channel": channel, "created_at": clock.iso(at), **flags})
    repo.insert(MESSAGES, {"conversation_id": conv["id"], "direction": "in", "author": "customer", "body": "Hi", "at": clock.iso(at)})
    if reply_by:
        repo.insert(MESSAGES, {"conversation_id": conv["id"], "direction": "out", "author": reply_by, "body": "Hello",
                               "at": clock.iso(at + timedelta(minutes=1))})
    return conv


def call(repo, contact, at, *, status="completed", after_hours=False, **flags):
    return repo.insert(CALLS, {"contact_id": contact["id"], "provider": "twilio", "status": status, "started_at": clock.iso(at),
                               "after_hours": after_hours, **flags})


def book(repo, contact, at):
    return repo.insert(BOOKINGS, {"contact_id": contact["id"], "kind": "inspection", "starts_at": clock.iso(at + timedelta(days=2)),
                                  "ends_at": clock.iso(at + timedelta(days=2, minutes=30)), "created_at": clock.iso(at + timedelta(minutes=5))})


def test_nothing_caught_shows_dashes_not_zeros(repo):
    r = recovery.recovery(repo, 30)
    assert r["caught"]["total"] == 0 and r["booked"] == 0
    assert r["won"]["value"] is None
    assert r["estimate"] == {"value": None, "missing": ["average job value", "close rate"]}


def test_only_what_the_ai_answered_first_counts(repo):
    a, b, c, d = (person(repo, n, f"0491 570 1{i}0") for i, n in enumerate("ABCD"))
    thread(repo, a, TUE_9PM)                           # AI replied first, after hours
    thread(repo, b, TUE_10AM, reply_by="staff")        # the team got there first: not caught
    thread(repo, c, TUE_10AM, reply_by=None)           # nobody replied: not caught by the AI
    thread(repo, d, TUE_10AM, is_test=True)            # the owner trying it out
    r = recovery.recovery(repo, 30)
    assert r["caught"]["total"] == 1 and r["caught"]["after_hours"] == 1
    assert r["rows"][0]["name"] == "A" and r["rows"][0]["channel"] == "instagram_dm"


def test_in_hours_messages_and_answered_calls(repo):
    a, b, c, d = (person(repo, n, f"0491 570 2{i}0") for i, n in enumerate("ABCD"))
    thread(repo, a, TUE_10AM)
    call(repo, b, TUE_9PM, after_hours=True)
    call(repo, c, TUE_10AM, status="missed")           # hung up before speaking
    call(repo, d, TUE_10AM, is_test=True)
    r = recovery.recovery(repo, 30)
    assert r["caught"]["total"] == 2
    assert (r["caught"]["after_hours"], r["caught"]["in_hours"]) == (1, 1)
    assert {x["channel"]: x["count"] for x in r["caught"]["by_channel"]} == {"instagram_dm": 1, "phone": 1}


def test_a_person_counts_once_at_their_first_catch(repo):
    a = person(repo, "A", "0491 570 301")
    call(repo, a, TUE_10AM)
    thread(repo, a, TUE_9PM)
    r = recovery.recovery(repo, 30)
    assert r["caught"]["total"] == 1 and r["rows"][0]["channel"] == "phone"


def test_outside_the_period_is_left_out(repo):
    a = person(repo, "A", "0491 570 401")
    thread(repo, a, TUE_10AM - timedelta(days=20))
    assert recovery.recovery(repo, 7)["caught"]["total"] == 0
    assert recovery.recovery(repo, 30)["caught"]["total"] == 1


def test_confirmed_is_entered_money_and_the_estimate_shows_its_inputs(repo):
    won, won_blank, open1, open2, lost, cold = (person(repo, n, f"0491 570 5{i}0") for i, n in enumerate("ABCDEF"))
    for p in (won, won_blank, open1, open2, lost, cold):
        thread(repo, p, TUE_9PM)
    for p in (won, won_blank, open1, open2, lost):
        book(repo, p, TUE_9PM)
    contacts.update(repo, won["id"], {"stage": "won", "won_value": 1234.5})
    contacts.update(repo, won_blank["id"], {"stage": "won"})
    contacts.update(repo, lost["id"], {"stage": "lost"})
    r = recovery.recovery(repo, 30)
    assert r["booked"] == 5 and r["open_booked"] == 2 and r["lost"] == 1
    assert r["won"] == {"count": 2, "value": 1234.5, "without_value": 1}
    assert r["estimate"]["value"] is None                 # no job value or close rate yet

    settings.update(repo, {"recovery": {"avg_job_value": 450.5, "close_rate": 0.3}})
    r = recovery.recovery(repo, 30)
    assert r["estimate"] == {"value": 270.3, "missing": []}   # 2 open x $450.50 x 30%
    assert r["inputs"] == {"avg_job_value": 450.5, "close_rate": 0.3}


def test_a_booking_made_before_the_ai_answered_is_not_credited_to_it(repo):
    a = person(repo, "A", "0491 570 601")
    book(repo, a, TUE_10AM - timedelta(days=3))
    thread(repo, a, TUE_9PM)
    assert recovery.recovery(repo, 30)["booked"] == 0


def test_sample_rows_count_only_in_the_demo():
    for bid, expected in ((DEMO_BUSINESS["id"], 1), ("another-business", 0)):
        r = JsonRepo(bid)
        a = person(r, "A", "0491 570 701")
        thread(r, a, TUE_9PM, is_sample=True)
        assert recovery.recovery(r, 30)["caught"]["total"] == expected


def test_the_api_and_the_public_calculator_page():
    import app as app_module
    client = TestClient(app_module.app)
    body = client.get("/api/insights/recovery", params={"days": 7}).json()
    assert body["days"] == 7 and body["caught"]["total"] == 0
    assert auth.is_public("/loss-calculator")
    assert not auth.is_public("/api/insights/recovery")

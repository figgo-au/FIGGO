"""The AI on the phone: the browser test call and a real line through Twilio's webhooks.

Frozen clock: Wed 23 Sep 2026, 08:00 Sydney -- before the demo agency opens at 9, so calls
are after hours. Thursday 24 Sep 10:00 local is 00:00 UTC that day.
"""

from __future__ import annotations

import json
from urllib.parse import urlencode

import pytest
from fastapi.testclient import TestClient

import config
from business.profile import DEMO_BUSINESS
from core import claude
from crm import activity
from crm.repo import JsonRepo
from crm.tables import BOOKINGS, CALLS, CONTACTS, NOTIFICATIONS
from integrations import twilio_voice
from tests.conftest import FakeClaude, response, text, tool_use
from voice import session

REPORT = {"summary": "Caller booked an inspection for Thursday 10am.", "reason_for_contact": "inspection", "intent": "buying",
          "key_details": [], "classification": "highly_probable", "classification_reason": "Booked",
          "recommended_next_action": "Confirm", "language": "en", "customer_name": "Raj Kumar", "customer_phone": ""}


def test_signature_matches_twilios_published_vector():
    params = {"CallSid": "CA1234567890ABCDE", "Caller": "+12349013030", "Digits": "1234", "From": "+12349013030",
              "To": "+18005551212"}
    assert twilio_voice.signature("12345", "https://mycompany.com/myapp.php?foo=1&bar=2", params) == "0/KCTR6DLpKmkAf8muzZqo1nDgQ="
    assert twilio_voice.is_valid("https://mycompany.com/myapp.php?foo=1&bar=2", params, "0/KCTR6DLpKmkAf8muzZqo1nDgQ=", "12345")
    assert not twilio_voice.is_valid("https://mycompany.com/myapp.php?foo=1&bar=2", {**params, "Digits": "9"},
                                     "0/KCTR6DLpKmkAf8muzZqo1nDgQ=", "12345")


def test_twiml_escapes_what_the_ai_says():
    xml = twilio_voice.gather("Smith & Sons <now>", action="https://x/turn?call=1&silence=1", language="en-AU",
                              voice="Polly.Olivia-Neural", silence_redirect="https://x/turn?call=1&silence=1")
    assert "Smith &amp; Sons &lt;now&gt;" in xml and 'action="https://x/turn?call=1&amp;silence=1"' in xml


@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


def test_a_browser_test_call_books_and_is_classified(client):
    claude.set_client(FakeClaude(
        response(tool_use("book_appointment", {"slot": "inspection@20260924T0000Z", "name": "Raj Kumar", "phone": "0491 570 166"}),
                 stop="tool_use"),
        response(text("You're booked for Thursday at ten. See you then.")),
        response(text(json.dumps(REPORT))),
    ))
    start = client.post("/api/voice/sessions", json={"language": "en-AU"}).json()
    assert "AI assistant" in start["greeting"] and start["voice"]["verified"]
    turn = client.post(f"/api/voice/sessions/{start['call_id']}/turn", json={"text": "Can I see the Balmain house Thursday at ten? Raj Kumar, 0491 570 166"}).json()
    assert turn["reply"].startswith("You're booked") and turn["events"][-1]["type"] == "booked"
    done = client.post(f"/api/voice/sessions/{start['call_id']}/end").json()
    assert done["status"] == "completed" and done["classification"] == "highly_probable" and done["after_hours"]
    assert done["booking"]["kind"] == "inspection" and [t["who"] for t in done["transcript"]] == ["ai", "caller", "ai"]
    repo = JsonRepo(DEMO_BUSINESS["id"])
    contact = repo.get(CONTACTS, done["contact"]["id"])
    assert contact["stage"] == "booked" and contact["phone_e164"] == "+61491570166"
    assert repo.list(BOOKINGS)[0]["created_via"] == "ai_voice"
    kinds = [a["kind"] for a in activity.timeline(repo, contact["id"])]
    assert "call" in kinds and "booking_created" in kinds
    # The engine was asked to speak, not to write.
    assert "read aloud" in claude.client().requests[0]["system"]


# --- a real line through Twilio ---------------------------------------------------------------

TOKEN, BASE, NUMBER = "tw-test-token", "https://app.example.com", "+61255500000"


@pytest.fixture
def line(client, monkeypatch):
    monkeypatch.setattr(config, "TWILIO_AUTH_TOKEN", TOKEN)
    monkeypatch.setattr(config, "APP_URL", BASE)
    r = client.post("/api/phone-numbers", json={"number": "(02) 5550 0000"})
    assert r.status_code == 200, r.text
    return client


def post_signed(client, path: str, form: dict, query: str = ""):
    url = f"{BASE}{path}" + (f"?{query}" if query else "")
    sig = twilio_voice.signature(TOKEN, url, form)
    return client.post(path + (f"?{query}" if query else ""), content=urlencode(form),
                       headers={"Content-Type": "application/x-www-form-urlencoded", "X-Twilio-Signature": sig})


def test_a_real_call_through_twilio(line):
    claude.set_client(FakeClaude(response(text("We're open from nine. Would you like a call back then?")),
                                 response(text(json.dumps({**REPORT, "classification": "needs_follow_up",
                                                           "summary": "Asked about opening hours."})))))
    form = {"CallSid": "CA100", "From": "+61491570177", "To": NUMBER, "CallStatus": "ringing"}
    r = post_signed(line, "/hooks/twilio/voice", form)
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/xml")
    assert "<Gather input=\"speech\"" in r.text and "AI assistant" in r.text and "Polly.Olivia-Neural" in r.text
    repo = JsonRepo(DEMO_BUSINESS["id"])
    call = repo.list(CALLS)[0]
    assert call["provider"] == "twilio" and call["from_e164"] == "+61491570177" and call["after_hours"]
    turn = post_signed(line, "/hooks/twilio/voice/turn", {**form, "SpeechResult": "When do you open?"}, f"call={call['id']}")
    assert "We&apos;re open from nine" in turn.text or "We're open from nine" in turn.text
    post_signed(line, "/hooks/twilio/voice/status", {**form, "CallStatus": "completed", "CallDuration": "47"})
    call = repo.get(CALLS, call["id"])
    assert call["status"] == "completed" and call["duration_s"] == 47 and call["classification"] == "needs_follow_up"
    assert repo.get(CONTACTS, call["contact_id"])["source"] == "voice_call"


def test_twilio_requests_must_be_signed_and_for_a_known_number(line):
    form = {"CallSid": "CA200", "From": "+61491570178", "To": NUMBER}
    bad = line.post("/hooks/twilio/voice", content=urlencode(form),
                    headers={"Content-Type": "application/x-www-form-urlencoded", "X-Twilio-Signature": "nope"})
    assert bad.status_code == 403
    unknown = post_signed(line, "/hooks/twilio/voice", {**form, "To": "+61255509999"})
    assert "<Hangup/>" in unknown.text and "isn't set up" in unknown.text


def test_silence_then_goodbye_and_a_missed_call(line):
    claude.set_client(FakeClaude())             # the AI is never needed: nobody speaks
    form = {"CallSid": "CA300", "From": "+61491570179", "To": NUMBER}
    post_signed(line, "/hooks/twilio/voice", form)
    repo = JsonRepo(DEMO_BUSINESS["id"])
    cid = repo.list(CALLS)[0]["id"]
    first = post_signed(line, "/hooks/twilio/voice/turn", form, f"call={cid}&silence=1")
    assert "Are you still there" in first.text
    second = post_signed(line, "/hooks/twilio/voice/turn", form, f"call={cid}&silence=1")
    assert "<Hangup/>" in second.text
    assert repo.get(CALLS, cid)["status"] == "missed"
    assert repo.list(NOTIFICATIONS)[0]["title"].startswith("Missed call from")


def test_a_number_rings_through_to_one_business_only(line):
    assert line.post("/api/phone-numbers", json={"number": "+61 2 5550 0000"}).status_code == 409
    assert line.post("/api/phone-numbers", json={"number": "12"}).status_code == 400
    info = line.get("/api/phone-numbers").json()
    assert info["twilio_configured"] and info["webhook_url"] == f"{BASE}/hooks/twilio/voice"


def test_business_hours_decide_after_hours(monkeypatch):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from core import clock
    repo = JsonRepo(DEMO_BUSINESS["id"])
    assert session.is_after_hours(repo)                                   # Wed 8am: not open yet
    monkeypatch.setattr(clock, "_frozen", datetime(2026, 9, 23, 11, 0, tzinfo=ZoneInfo("Australia/Sydney")))
    assert not session.is_after_hours(repo)


def test_call_log_api(client):
    claude.set_client(FakeClaude())
    cid = client.post("/api/voice/sessions", json={}).json()["call_id"]
    client.post(f"/api/voice/sessions/{cid}/end")
    calls = client.get("/api/calls").json()["calls"]
    assert calls[0]["id"] == cid and calls[0]["status"] == "missed"
    assert client.get(f"/api/calls/{cid}").json()["id"] == cid
    assert client.get("/api/voice/languages").json()["languages"][0]["code"] == "en-AU"

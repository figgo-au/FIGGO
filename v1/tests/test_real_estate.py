"""Real estate: the listing book and its search, the AI's listing tools, alerts to people
looking for a place like a new listing, and rental-to-sales referrals with their commission.

The legal line runs through all of it: the only price ever said is the text the agency
published, and only people who agreed to hear about new listings are told about them.
"""

from __future__ import annotations

import json
import os
import uuid

import pytest
from fastapi.testclient import TestClient

import db
from assistant import engine, listing_tools
from assistant.tools import AssistantContext, dispatch, tools_for
from business.profile import DEMO_BUSINESS
from channels import ingest
from core import claude
from crm import alerts, contacts, conversations, knowledge, listings, referrals, scheduling, seed, settings
from crm.listings import Filters
from crm.repo import Conflict, Invalid, JsonRepo, PgRepo
from crm.tables import (ACTIVITIES, BOOKINGS, CONTACTS, CONVERSATIONS, LISTING_ALERTS, LISTINGS, MESSAGES,
                        NOTIFICATIONS, REFERRALS, TEAM)
from tests.conftest import FakeClaude, response, text, tool_use

_REAL_DATABASE_URL = os.environ.get("DATABASE_URL", "")
_HAVE_PG = bool(_REAL_DATABASE_URL)


@pytest.fixture
def repo():
    return JsonRepo(DEMO_BUSINESS["id"])


@pytest.fixture
def other():
    """A real agency (not the demo): sample data must stay out of what customers hear."""
    return JsonRepo("agency-real")


def sale(repo, address="14 Cameron Street, Balmain", suburb="Balmain", beds=3, price="$2.1m - $2.3m", **kw):
    return listings.create(repo, {"type": "for_sale", "address": address, "suburb": suburb, "beds": beds,
                                  "baths": 1, "price_text": price, **kw}, is_sample=kw.pop("is_sample", False))


def rental(repo, address="8/22 Nicholson Street, Balmain", suburb="Balmain", beds=2, rent="$780 per week", **kw):
    return listings.create(repo, {"type": "for_rent", "address": address, "suburb": suburb, "beds": beds,
                                  "price_text": rent, **kw})


def buyer(repo, name="Priya Raman", *, consent=True, interest=None, **kw):
    return repo.insert(CONTACTS, {"name": name, "marketing_consent": consent,
                                  "interest": interest or {"listing_type": "for_sale", "suburbs": ["Balmain"],
                                                           "beds_min": 3, "budget_max": 2_500_000}, **kw})


def dm_thread(repo, contact, *, open_window=True, channel="instagram_dm"):
    conv = conversations.start(repo, contact_id=contact["id"], channel=channel, external_id=f"ig-{contact['id']}")
    if open_window:
        conversations.add_inbound(repo, conv, "Let me know if anything comes up in Balmain")
    return repo.get(CONVERSATIONS, conv["id"])


# --- prices: the words are the price ----------------------------------------------------------

@pytest.mark.parametrize("raw,want", [
    ("$2.1m - $2.3m", [2_100_000, 2_300_000]), ("$980k - $1.05m", [980_000, 1_050_000]),
    ("$1,250 per week", [1250]), ("$780/week", [780]), ("Offers over $1.2 million", [1_200_000]),
    ("Auction", []), ("Contact agent", []), ("", []),
])
def test_numbers_are_read_from_the_published_guide(raw, want):
    assert listings.numbers_from_text(raw) == want


def test_a_guide_is_written_from_the_agencys_own_numbers_only_when_there_is_no_text(repo):
    typed = listings.create(repo, {"type": "for_sale", "address": "1 A St", "suburb": "Balmain",
                                   "price_min": 1_600_000, "price_max": 1_750_000})
    assert typed["price_text"] == "$1.6m - $1.75m"
    words = sale(repo, address="2 B St", price="$2.1m - $2.3m")
    assert (words["price_min"], words["price_max"]) == (2_100_000, 2_300_000)
    auction = sale(repo, address="3 C St", price="Auction")
    assert auction["price_text"] == "Auction" and auction["price_min"] is None
    rent = rental(repo, rent=None, rent_pw=650)
    assert rent["price_text"] == "$650 per week" and rent["price_min"] is None


def test_new_words_replace_the_old_numbers(repo):
    row = sale(repo, price="$2.1m - $2.3m")
    row, _ = listings.update(repo, row["id"], {"price_text": "$2.4m - $2.6m"})
    assert (row["price_min"], row["price_max"]) == (2_400_000, 2_600_000)
    row, _ = listings.update(repo, row["id"], {"price_text": "Auction"})
    assert row["price_min"] is None and row["price_max"] is None      # no stale figure left behind


def test_listing_validation(repo):
    with pytest.raises(ValueError, match="for_sale or for_rent"):
        listings.create(repo, {"type": "lease", "address": "1 A St", "suburb": "X"})
    with pytest.raises(ValueError, match="address"):
        listings.create(repo, {"type": "for_sale", "address": " ", "suburb": "X"})
    with pytest.raises(ValueError, match="lowest price"):
        listings.create(repo, {"type": "for_sale", "address": "1 A St", "suburb": "X",
                               "price_min": 3_000_000, "price_max": 2_000_000})
    with pytest.raises(ValueError, match="team member"):
        listings.create(repo, {"type": "for_sale", "address": "1 A St", "suburb": "X", "agent_member_id": "mem_nope"})
    one = sale(repo, ref="cameron-st")
    with pytest.raises(Conflict):
        sale(repo, address="Another", ref="CAMERON-ST")
    assert one["listed_at"] and one["status"] == "available"


# --- search: v0's filter-then-rank ------------------------------------------------------------

def test_budget_admits_a_guide_whose_bottom_is_within_reach(repo):
    sale(repo, address="12 Darvall Street, Balmain", price="$2.4m - $2.6m")
    sale(repo, address="61 Beattie Street, Balmain", price="$3.4m - $3.6m")
    found = listings.search(repo, Filters(listing_type="for_sale", max_price=2_500_000))
    assert [r["address"] for r in found.rows] == ["12 Darvall Street, Balmain"]
    assert listings.search(repo, Filters(listing_type="for_sale", min_price=3_500_000)).rows[0]["address"].startswith("61")


def test_filters_are_exact_and_ranking_only_reorders(repo):
    sale(repo, address="88 Mullens Street, Balmain", beds=2, price="$1.6m - $1.75m",
         headline="Workers cottage, sunny north-facing rear garden")
    sale(repo, address="14 Cameron Street, Balmain", beds=3, price="$2.1m - $2.3m",
         headline="Victorian terrace, renovated kitchen, courtyard")
    sale(repo, address="5 Hearn Street, Leichhardt", suburb="Leichhardt", beds=3, price="$1.85m - $2.0m",
         headline="Open-plan living, low-maintenance yard")
    rental(repo)
    sale(repo, address="22 Thompson Street, Drummoyne", status="sold")
    plain = listings.search(repo, Filters(listing_type="for_sale"))
    assert [r["address"][:2] for r in plain.rows] == ["88", "5 ", "14"]         # cheapest first
    worded = listings.search(repo, Filters(listing_type="for_sale"), query="renovated kitchen and a courtyard")
    assert worded.rows[0]["address"].startswith("14") and worded.total == plain.total == 3
    balmain = listings.search(repo, Filters(listing_type="for_sale", suburbs=["balmain"], min_beds=3))
    assert [r["address"][:2] for r in balmain.rows] == ["14"]
    assert listings.search(repo, Filters(listing_type="for_rent", max_price=800)).total == 1
    assert listings.search(repo, Filters(listing_type="for_rent", max_price=700)).total == 0
    # Sold and draft listings are never suggested; sold ones can still be looked up by name.
    sale(repo, address="9 Draft Lane, Balmain", status="draft")
    assert all(r["status"] in listings.OFFERABLE for r in listings.search(repo, Filters(), limit=10).rows)
    assert listings.find(repo, "22 Thompson Street")["status"] == "sold"
    assert listings.find(repo, "9 Draft Lane") is None


def test_unpriced_listings_never_slip_through_a_budget(repo):
    sale(repo, address="1 Auction Ave, Balmain", price="Auction")
    found = listings.search(repo, Filters(listing_type="for_sale", max_price=2_000_000))
    assert found.total == 0 and found.unpriced == 1
    assert listings.search(repo, Filters(listing_type="for_sale")).total == 1


# --- the AI's tools -----------------------------------------------------------------------------

def ctx_for(repo, contact, *, samples=True, channel="instagram_dm"):
    return AssistantContext(repo=repo, contact_id=contact["id"], channel=channel, conf=settings.get(repo),
                            profile=DEMO_BUSINESS, include_samples=samples)


def test_real_estate_gets_listing_tools_and_a_listing_on_the_booking_tool():
    names = [t["name"] for t in tools_for(DEMO_BUSINESS)]
    assert names[-2:] == ["search_listings", "lookup_listing"]
    book = next(t for t in tools_for(DEMO_BUSINESS) if t["name"] == "book_appointment")
    assert "listing_id" in book["input_schema"]["properties"]
    plain = tools_for({"industry": "beauty"})
    assert "search_listings" not in [t["name"] for t in plain]
    assert "listing_id" not in next(t for t in plain if t["name"] == "book_appointment")["input_schema"]["properties"]


def test_the_search_tool_quotes_the_published_price_word_for_word(repo):
    sale(repo, address="14 Cameron Street, Balmain", price="$2.1m - $2.3m", open_home="Saturday 10:00am")
    sale(repo, address="7 Hidden Way, Balmain", price="Contact agent", price_min=None)
    c = buyer(repo)
    reply = dispatch(ctx_for(repo, c), "search_listings", {"listing_type": "for_sale", "suburbs": ["Balmain"],
                                                           "max_price": 2_500_000})
    assert not reply.is_error
    assert "Price: $2.1m - $2.3m (say exactly this" in reply.content
    assert "Open/inspection: Saturday 10:00am" in reply.content
    assert "7 Hidden Way" not in reply.content
    assert "1 other listing(s) fit everything except the budget" in reply.content
    none = dispatch(ctx_for(repo, c), "search_listings", {"listing_type": "for_rent"})
    assert "No current for rent listings match" in none.content and "register_interest" in none.content
    bad = dispatch(ctx_for(repo, c), "search_listings", {"listing_type": "buy"})
    assert bad.is_error


def test_a_listing_with_no_published_price_has_no_price_for_the_ai(repo):
    row = sale(repo, address="1 Auction Ave, Balmain", price="Auction")
    row, _ = listings.update(repo, row["id"], {"price_text": None})
    detail = dispatch(ctx_for(repo, buyer(repo)), "lookup_listing", {"listing": "1 Auction Ave"})
    assert "Price: not published. Don't give, estimate or hint at one" in detail.content


def test_lookup_of_a_sold_listing_says_it_is_gone(repo):
    sale(repo, address="22 Thompson Street, Drummoyne", status="sold", description="Renovated semi near the ferry.")
    reply = dispatch(ctx_for(repo, buyer(repo)), "lookup_listing", {"listing": "22 thompson street"})
    assert "[SOLD]" in reply.content and "no longer available" in reply.content
    assert "Renovated semi near the ferry." in reply.content
    assert dispatch(ctx_for(repo, buyer(repo, "B")), "lookup_listing", {"listing": "99 Nowhere St"}).is_error


def test_sample_listings_are_never_offered_to_a_real_customer(other):
    listings.create(other, {"type": "for_sale", "address": "14 Cameron Street, Balmain", "suburb": "Balmain",
                            "beds": 3, "price_text": "$2.1m - $2.3m"}, is_sample=True)
    c = buyer(other)
    real = dispatch(ctx_for(other, c, samples=False), "search_listings", {"listing_type": "for_sale"})
    assert "Cameron" not in real.content
    assert dispatch(ctx_for(other, c, samples=False), "lookup_listing", {"listing": "14 Cameron Street"}).is_error
    trial = dispatch(ctx_for(other, c, samples=True), "search_listings", {"listing_type": "for_sale"})
    assert "Cameron" in trial.content


def test_samples_are_only_for_the_demo_and_test_threads(repo, other):
    c = buyer(other)
    real = conversations.start(other, contact_id=c["id"], channel="instagram_dm", external_id="t-real")
    trial = conversations.start(other, contact_id=c["id"], channel="web_chat", is_test=True)
    assert engine.samples_allowed(repo) is True                   # the open-mode demo agency
    assert engine.samples_allowed(other, real["id"]) is False
    assert engine.samples_allowed(other, trial["id"]) is True
    knowledge.add(other, title="Office", body="Darling Street, Balmain.", source="sample", is_sample=True)
    knowledge.add(other, title="Hours", body="Open six days.")
    assert "Darling Street" not in knowledge.as_text(other, include_samples=False)
    assert "Open six days" in knowledge.as_text(other, include_samples=False)


def test_the_ai_books_an_inspection_of_a_particular_listing(repo):
    house = sale(repo, address="14 Cameron Street, Balmain")
    gone = sale(repo, address="22 Thompson Street, Drummoyne", status="sold")
    c = buyer(repo, phone_e164="+61491570006")
    ctx = ctx_for(repo, c)
    slot = "inspection@20260926T0000Z"
    refused = dispatch(ctx, "book_appointment", {"slot": slot, "listing_id": gone["id"]})
    assert refused.is_error and "no longer available" in refused.content
    assert dispatch(ctx, "book_appointment", {"slot": slot, "listing_id": "lst_forged"}).is_error
    done = dispatch(ctx, "book_appointment", {"slot": slot, "listing_id": house["id"]})
    assert not done.is_error and "at 14 Cameron Street, Balmain" in done.content
    booking = repo.list(BOOKINGS)[0]
    assert booking["listing_id"] == house["id"] and booking["location"] == "14 Cameron Street, Balmain"


def test_a_conversation_about_listings_end_to_end(repo):
    """Scripted Claude: the customer asks, the AI searches, and the tool result it sees is the
    filtered book with the price as published."""
    sale(repo, address="12 Darvall Street, Balmain", price="$2.4m - $2.6m")
    sale(repo, address="61 Beattie Street, Balmain", price="$3.4m - $3.6m")
    fake = FakeClaude(
        response(tool_use("search_listings", {"listing_type": "for_sale", "suburbs": ["Balmain"],
                                              "max_price": 2_500_000}), stop="tool_use"),
        response(text("12 Darvall Street is a brick semi, price guide $2.4m - $2.6m. Want to see it?")),
    )
    claude.set_client(fake)
    contact, _ = contacts.find_or_create(repo, channel="instagram_dm", external_id="ig-1", display_name="sam",
                                         source="instagram_dm")
    conv = conversations.start(repo, contact_id=contact["id"], channel="instagram_dm", is_test=True)
    result = ingest.handle_inbound(repo, channel="instagram_dm", text="Anything in Balmain under 2.5?", conversation=conv)
    assert "Darvall" in result.reply["body"]
    assert "search_listings" in [t["name"] for t in fake.requests[0]["tools"]]
    seen = fake.requests[1]["messages"][-1]["content"][0]["content"]
    assert "12 Darvall Street" in seen and "Beattie" not in seen
    assert "say a price only as the tool's price text" in fake.requests[0]["system"]


# --- alerts ---------------------------------------------------------------------------------------

def test_matching_needs_interest_and_consent(other):
    house = sale(other)
    yes = buyer(other, "Yes Consent")
    buyer(other, "No Consent", consent=False)
    buyer(other, "Opted Out", opted_out_at="2026-09-01T00:00:00Z")
    buyer(other, "Already Bought", stage="won")
    buyer(other, "Renter", interest={"listing_type": "for_rent", "suburbs": ["Balmain"]})
    buyer(other, "Wrong Suburb", interest={"listing_type": "for_sale", "suburbs": ["Drummoyne"]})
    buyer(other, "Too Small Budget", interest={"listing_type": "for_sale", "budget_max": 1_500_000})
    buyer(other, "Sample Person", is_sample=True)
    found = {m["contact"]["name"]: m["problem"] for m in alerts.matches(other, house)}
    assert found == {"Yes Consent": None, "No Consent": "Hasn't agreed to hear about new listings",
                     "Opted Out": "Asked not to be messaged", "Already Bought": "No longer looking"}
    assert yes["id"] in {m["contact"]["id"] for m in alerts.matches(other, house)}


def test_an_alert_goes_by_dm_inside_the_window_and_becomes_a_call_task_outside_it(other, isolated):
    open_ = buyer(other, "Priya Raman", phone_e164="+61491570006")
    closed = buyer(other, "Kenji Watanabe", phone_e164="+61491571640")
    dm_thread(other, open_)
    dm_thread(other, closed, open_window=False)
    house = sale(other, open_home="Saturday 10:00am")
    counts = alerts.run(other, house["id"], trigger="new_listing")
    assert counts["sent"] == 1 and counts["tasks"] == 1 and counts["matched"] == 2
    sent = isolated.messenger.sent
    assert len(sent) == 1 and sent[0]["text"].startswith("Hi Priya, a new listing for sale")
    assert "Price guide: $2.1m - $2.3m." in sent[0]["text"] and "Reply STOP" in sent[0]["text"]
    by = {a["contact_id"]: a for a in other.list(LISTING_ALERTS)}
    assert by[open_["id"]]["status"] == "sent" and by[open_["id"]]["channel"] == "instagram_dm"
    assert by[closed["id"]]["status"] == "task" and by[closed["id"]]["channel"] == "phone"
    msg = [m for m in other.list(MESSAGES) if m["direction"] == "out"][0]
    assert msg["meta"] == {"kind": "listing_alert", "listing_id": house["id"]} and msg["delivery"] == "dryrun"
    bell = other.list(NOTIFICATIONS)
    assert len(bell) == 1 and "2 interested people" in bell[0]["title"] and "Kenji Watanabe" in bell[0]["body"]
    timeline = [a["summary"] for a in other.list(ACTIVITIES, {"kind": "alert"})]
    assert any(s.startswith("Told about 14 Cameron") for s in timeline)
    assert any(s.startswith("To do: let them know") for s in timeline)


def test_alerts_are_idempotent(other, isolated):
    dm_thread(other, buyer(other))
    house = sale(other)
    alerts.run(other, house["id"], trigger="new_listing")
    again = alerts.run(other, house["id"], trigger="manual")
    assert again["already"] == 1 and again["sent"] == 0
    assert len(isolated.messenger.sent) == 1 and other.count(LISTING_ALERTS) == 1
    with pytest.raises(Conflict):
        other.insert(LISTING_ALERTS, {"listing_id": house["id"], "contact_id": other.list(CONTACTS)[0]["id"],
                                      "trigger": "manual"})


def test_only_available_listings_alert_and_the_owner_can_switch_them_off(other, isolated):
    dm_thread(other, buyer(other))
    draft = sale(other, status="draft")
    assert alerts.run(other, draft["id"])["matched"] == 0
    settings.update(other, {"alerts": {"listing_matches": False}})
    live = sale(other, address="2 Other St, Balmain")
    assert alerts.run(other, live["id"])["disabled"] is True and not isolated.messenger.sent


def test_a_sample_listing_never_reaches_a_real_person(other, isolated):
    dm_thread(other, buyer(other))
    fake = sale(other, is_sample=True)
    assert alerts.run(other, fake["id"])["matched"] == 0 and not isolated.messenger.sent


def test_the_ai_knows_what_the_alert_said_when_they_reply(repo, isolated):
    c = buyer(repo, "Priya Raman")
    conv = dm_thread(repo, c)
    house = sale(repo)
    alerts.run(repo, house["id"], trigger="new_listing")
    fake = FakeClaude(response(text("Great! Saturday at 10 is the open home. Shall I book you in?")))
    claude.set_client(fake)
    ingest.handle_inbound(repo, channel="instagram_dm", text="Yes please!", conversation=conv,
                          connection={"id": None, "auto_reply": True})
    turn = fake.requests[0]["messages"][-1]["content"][0]["text"]
    assert "Sent to them since your last reply" in turn
    assert "(an automatic alert) Hi Priya, a new listing for sale that matches what you're after: 14 Cameron" in turn


def test_status_changes_that_are_news_trigger_alerts():
    assert alerts.trigger_for(None) == "new_listing"
    assert alerts.trigger_for("draft") == "new_listing"
    assert alerts.trigger_for("under_offer") == "back_on_market"
    assert alerts.trigger_for("available") is None


# --- referrals and commission ---------------------------------------------------------------------

@pytest.mark.parametrize("row,commission,method,share", [
    ({"share_pct": 20, "sale_price": 1_950_000, "commission_rate_pct": 2.0}, 39_000.0, "rate", 7_800.0),
    ({"share_pct": 25, "commission_amount": 41_250, "sale_price": 2_000_000, "commission_rate_pct": 1.5},
     41_250.0, "entered", 10_312.5),
    ({"share_pct": 15, "sale_price": 1_234_567, "commission_rate_pct": 1.85}, 22_839.49, "rate", 3_425.92),
    ({"share_pct": 20}, None, None, None),
    ({"sale_price": 1_000_000, "commission_rate_pct": 2}, 20_000.0, "rate", None),
])
def test_commission_maths(row, commission, method, share):
    got = referrals.amounts(row)
    assert got == {"commission": commission, "commission_method": method, "referral_amount": share}


def test_referral_lifecycle(other):
    pm = other.insert(TEAM, {"name": "Maggie O'Brien", "role": "property_manager"})
    agent = other.insert(TEAM, {"name": "Sophie Wren", "role": "sales_agent"})
    landlord = other.insert(CONTACTS, {"name": "Daniel Okafor"})
    r = referrals.create(other, contact_id=landlord["id"], fields={
        "from_member_id": pm["id"], "to_member_id": agent["id"], "share_pct": 20,
        "property_address": "7 Grove Street, Lilyfield", "notes": "Tenant leaving, thinking of selling"})
    assert r["status"] == "new" and r["kind"] == "rental_to_sales"
    assert other.list(NOTIFICATIONS)[0]["title"] == "New referral for Sophie Wren"
    r = referrals.update(other, r["id"], {"status": "won", "sale_price": 1_950_000, "commission_rate_pct": 2})
    assert r["closed_at"] and referrals.amounts(r)["referral_amount"] == 7_800.0
    assert any("sold (referral share $7,800.00)" in a["summary"] for a in other.list(ACTIVITIES))
    s = referrals.summary(other.list(REFERRALS))
    assert s == {"open": 0, "won": 1, "lost": 0, "commission_total": 39_000.0, "referral_total": 7_800.0,
                 "won_without_amounts": 0}
    with pytest.raises(ValueError, match="between 0% and 100%"):
        referrals.update(other, r["id"], {"share_pct": 120})
    with pytest.raises(ValueError, match="team member"):
        referrals.update(other, r["id"], {"to_member_id": "mem_elsewhere"})
    with pytest.raises(ValueError, match="unknown contact"):
        referrals.create(other, contact_id="con_elsewhere", fields={})


def test_an_unsold_referral_shows_no_money():
    assert referrals.summary([{"status": "new", "share_pct": 20}]) == {
        "open": 1, "won": 0, "lost": 0, "commission_total": None, "referral_total": None, "won_without_amounts": 0}


# --- the API --------------------------------------------------------------------------------------

@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


def test_listings_api_end_to_end(client, repo, isolated):
    meta = client.get("/api/listings/meta").json()
    assert {s["id"] for s in meta["statuses"]} >= {"draft", "available", "under_offer", "sold", "leased"}
    priya = buyer(repo, "Priya Raman")
    dm_thread(repo, priya)
    r = client.post("/api/listings", json={"type": "for_sale", "status": "draft", "address": "22 Gilchrist Place, Balmain",
                                           "suburb": "Balmain", "beds": 3, "baths": 2, "price_text": "$2.2m - $2.35m"})
    assert r.status_code == 200 and r.json()["alerts"] is None
    lid = r.json()["listing"]["id"]
    assert r.json()["listing"]["matches"] == {"total": 1, "can_alert": 1}
    assert client.post(f"/api/listings/{lid}/alerts").status_code == 400     # a draft can't be sent yet
    live = client.patch(f"/api/listings/{lid}", json={"status": "available"}).json()
    assert live["alerts"]["sent"] == 1 and live["listing"]["alerts"]["sent"] == 1
    # Under offer and back again is news only once per person: the unique key holds.
    client.patch(f"/api/listings/{lid}", json={"status": "under_offer"})
    back = client.patch(f"/api/listings/{lid}", json={"status": "available"}).json()
    assert back["alerts"]["already"] == 1 and len(isolated.messenger.sent) == 1
    detail = client.get(f"/api/listings/{lid}").json()
    assert detail["people"][0]["contact"]["name"] == "Priya Raman" and detail["people"][0]["alert"]["status"] == "sent"
    listed = client.get("/api/listings", params={"type": "for_sale", "q": "gilchrist"}).json()
    assert listed["total"] == 1 and listed["counts"]["available"] == 1
    bad = client.post("/api/listings", json={"type": "for_sale", "address": "1 A St", "suburb": "B",
                                             "price_min": 3, "price_max": 2})
    assert bad.status_code == 400
    assert client.get("/api/listings/lst_nope").status_code == 404
    assert client.delete(f"/api/listings/{lid}").json() == {"deleted": True}
    assert repo.count(LISTING_ALERTS) == 0


def test_alert_tasks_can_be_closed(client, repo):
    kenji = buyer(repo, "Kenji Watanabe", phone_e164="+61491571640")
    lid = client.post("/api/listings", json={"type": "for_sale", "address": "19 Justin Street, Lilyfield",
                                             "suburb": "Balmain", "beds": 4, "price_text": "$2.3m"}).json()["listing"]["id"]
    alert = repo.list(LISTING_ALERTS)[0]
    assert alert["status"] == "task" and alert["contact_id"] == kenji["id"]
    assert client.patch(f"/api/listing-alerts/{alert['id']}", json={"status": "done"}).json()["status"] == "done"
    assert client.patch(f"/api/listing-alerts/{alert['id']}", json={"status": "sent"}).status_code == 400
    assert lid


def test_referrals_api(client, repo):
    pm = repo.insert(TEAM, {"name": "Maggie O'Brien", "role": "property_manager"})
    agent = repo.insert(TEAM, {"name": "Sophie Wren", "role": "sales_agent"})
    landlord = repo.insert(CONTACTS, {"name": "Amelia Clarke"})
    made = client.post("/api/referrals", json={"contact_id": landlord["id"], "from_member_id": pm["id"],
                                               "to_member_id": agent["id"], "share_pct": 20})
    assert made.status_code == 200 and made.json()["to_member"]["name"] == "Sophie Wren"
    assert made.json()["referral_amount"] is None
    assert repo.get(CONTACTS, landlord["id"])["stage"] == "qualified"
    won = client.patch(f"/api/referrals/{made.json()['id']}",
                       json={"status": "won", "commission_amount": 36_000}).json()
    assert won["commission"] == 36_000.0 and won["referral_amount"] == 7_200.0 and won["commission_method"] == "entered"
    page = client.get("/api/referrals").json()
    assert page["summary"]["referral_total"] == 7_200.0 and len(page["referrals"]) == 1
    assert client.get("/api/referrals", params={"status": "open"}).json()["referrals"] == []
    assert client.post("/api/referrals", json={"contact_id": "con_nope"}).status_code == 400
    assert client.patch("/api/referrals/ref_nope", json={"status": "won"}).status_code == 404
    assert client.patch(f"/api/referrals/{made.json()['id']}", json={"share_pct": 101}).status_code == 422


# --- sample data -----------------------------------------------------------------------------------

def test_the_demo_agency_gets_the_v0_listing_book(repo):
    seed.load(repo, "real_estate")
    assert repo.count(LISTINGS) == 27
    assert repo.count(LISTINGS, {"status": "draft"}) == 1
    assert repo.count(REFERRALS) == 2 and repo.count(LISTING_ALERTS) == 2
    priya = repo.list(CONTACTS, {"name": "Priya Raman"})[0]
    inspection = repo.list(BOOKINGS, {"contact_id": priya["id"]})[0]
    assert repo.get(LISTINGS, inspection["listing_id"])["ref"] == "cameron-st"
    # v0's acceptance case: a three-bedroom in Balmain with $2.5m.
    found = listings.search(repo, Filters(listing_type="for_sale", suburbs=["Balmain"], min_beds=3, max_price=2_500_000))
    assert [r["ref"] for r in found.rows] == ["cameron-st", "darvall-st"]
    won = next(r for r in repo.list(REFERRALS) if r["status"] == "won")
    assert referrals.amounts(won)["referral_amount"] == 7_800.0
    # Making the draft live tells the sample buyer it suits.
    draft = repo.list(LISTINGS, {"status": "draft"})[0]
    _, previous = listings.update(repo, draft["id"], {"status": "available"})
    counts = alerts.run(repo, draft["id"], trigger=alerts.trigger_for(previous))
    assert counts["matched"] >= 1 and counts["sent"] + counts["tasks"] >= 1
    seed.clear(repo)
    assert repo.count(LISTINGS) == repo.count(REFERRALS) == repo.count(LISTING_ALERTS) == 0


# --- Postgres: the same rules hold in the real database ----------------------------------------------

def _pg_agency() -> str:
    from pg_store import ensure_business
    db.apply_migrations()
    bid = f"ct-overnight-test-{uuid.uuid4().hex[:8]}"
    ensure_business({**DEMO_BUSINESS, "id": bid, "name": f"RE test {bid[-8:]}", "is_demo": False})
    return bid


def _drop(ids: list[str]) -> None:
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM businesses WHERE id = ANY(%s)", (ids,))


@pytest.mark.skipif(not _HAVE_PG, reason="needs DATABASE_URL")
def test_postgres_real_estate_tables(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)
    a_id, b_id = _pg_agency(), _pg_agency()
    try:
        a, b = PgRepo(a_id), PgRepo(b_id)
        assert seed.load(a, "real_estate")["loaded"]
        assert a.count(LISTINGS) == 27 and b.count(LISTINGS) == 0
        theirs = b.insert(CONTACTS, {"name": "Theirs"})
        mine = a.list(LISTINGS, limit=1)[0]
        with pytest.raises(Invalid):                       # composite key: no cross-tenant alert
            a.insert(LISTING_ALERTS, {"listing_id": mine["id"], "contact_id": theirs["id"], "trigger": "manual"})
        with pytest.raises(Invalid):
            b.insert(REFERRALS, {"contact_id": theirs["id"], "listing_id": mine["id"]})
        alert = a.list(LISTING_ALERTS, limit=1)[0]
        with pytest.raises(Conflict):
            a.insert(LISTING_ALERTS, {"listing_id": alert["listing_id"], "contact_id": alert["contact_id"],
                                      "trigger": "manual"})
        won = a.list(REFERRALS, {"status": "won"})[0]
        assert referrals.amounts(won)["referral_amount"] == 7_800.0      # numeric round trip
        found = listings.search(a, Filters(listing_type="for_sale", suburbs=["Balmain"], min_beds=3, max_price=2_500_000))
        assert [r["ref"] for r in found.rows] == ["cameron-st", "darvall-st"]
        booking = a.list(BOOKINGS, {"listing_id__isnull": False})[0]
        assert booking["location"]
        seed.clear(a)
        assert a.count(LISTINGS) == 0 and a.count(REFERRALS) == 0
        assert json.dumps(scheduling.tz_of(a).key)
    finally:
        _drop([a_id, b_id])

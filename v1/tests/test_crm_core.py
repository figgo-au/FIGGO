"""The CRM foundation: the repo contract on both backends, tenant isolation, contacts.

Repo tests run twice: on the JSON file backend (always) and on the real Postgres (only when
DATABASE_URL is configured, against two throwaway businesses deleted afterwards). Anything
that passes on one and fails on the other is a bug in the repo, not in the caller.
"""

from __future__ import annotations

import os
import uuid

import pytest
from fastapi.testclient import TestClient

import config  # noqa: F401  -- loads .env before db reads it
import db
from crm import activity, contacts, repo as repo_mod, settings, team
from crm.phone import display, to_e164
from crm.repo import Conflict, Invalid, JsonRepo, PgRepo
from crm.tables import ACTIVITIES, CONTACTS, HANDLES, TEAM

_REAL_DATABASE_URL = os.environ.get("DATABASE_URL", "")
_HAVE_PG = bool(_REAL_DATABASE_URL)


def _pg_businesses(n: int = 2) -> list[str]:
    from pg_store import ensure_business
    db.apply_migrations()
    tag = uuid.uuid4().hex[:8]
    ids = []
    for i in range(n):
        bid = f"ct-overnight-test-{tag}-{i}"
        ensure_business({"id": bid, "name": f"CRM test {tag} {i}", "industry": "beauty",
                         "suburb": "Newtown", "state": "NSW"})
        ids.append(bid)
    return ids


def _drop(ids: list[str]) -> None:
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM businesses WHERE id = ANY(%s)", (ids,))


@pytest.fixture(params=["json", pytest.param("pg", marks=pytest.mark.skipif(
    not _HAVE_PG, reason="needs DATABASE_URL"))])
def two(request, monkeypatch):
    """Two repos for two different businesses, on the backend under test."""
    if request.param == "json":
        yield JsonRepo("biz-a"), JsonRepo("biz-b")
        return
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)
    ids = _pg_businesses(2)
    try:
        yield PgRepo(ids[0]), PgRepo(ids[1])
    finally:
        _drop(ids)


# --- the repo contract ----------------------------------------------------------------------

def test_insert_fills_defaults_and_stamps_times(two):
    a, _ = two
    row = a.insert(CONTACTS, {"name": "Priya"})
    assert row["id"].startswith("con_")
    assert row["stage"] == "new" and row["classification"] == "unclassified"
    assert row["tags"] == [] and row["interest"] == {} and row["marketing_consent"] is False
    assert row["created_at"].startswith("2026-09-22T22:00:00")       # frozen NOW, in UTC
    assert a.get(CONTACTS, row["id"]) == row


def test_update_list_count_delete(two):
    a, _ = two
    one = a.insert(CONTACTS, {"name": "Ann", "tags": ["vip"], "value_estimate": 120.5})
    a.insert(CONTACTS, {"name": "Bob", "stage": "qualified"})
    updated = a.update(CONTACTS, one["id"], stage="booked", notes="likes mornings")
    assert updated["stage"] == "booked" and updated["value_estimate"] == 120.5
    assert a.count(CONTACTS) == 2
    assert [r["name"] for r in a.list(CONTACTS, {"stage__in": ["booked", "qualified"]}, order="name")] == ["Ann", "Bob"]
    assert [r["name"] for r in a.list(CONTACTS, {"tags__contains": "vip"})] == ["Ann"]
    assert [r["name"] for r in a.list(CONTACTS, search=(("name", "notes"), "MORNING"))] == ["Ann"]
    assert a.list(CONTACTS, order="name", limit=1, offset=1)[0]["name"] == "Bob"
    assert a.delete(CONTACTS, one["id"]) is True
    assert a.get(CONTACTS, one["id"]) is None and a.count(CONTACTS) == 1


def test_time_filters_and_nulls_last(two):
    a, _ = two
    a.insert(CONTACTS, {"name": "early", "consent_at": "2026-09-01T00:00:00+00:00"})
    a.insert(CONTACTS, {"name": "late", "consent_at": "2026-09-20T00:00:00+10:00"})
    a.insert(CONTACTS, {"name": "never"})
    got = a.list(CONTACTS, {"consent_at__gt": "2026-09-10T00:00:00+00:00"})
    assert [r["name"] for r in got] == ["late"]
    assert [r["name"] for r in a.list(CONTACTS, order="-consent_at")] == ["late", "early", "never"]
    assert [r["name"] for r in a.list(CONTACTS, order="consent_at")] == ["early", "late", "never"]
    assert [r["name"] for r in a.list(CONTACTS, {"consent_at__isnull": True})] == ["never"]


def test_unknown_columns_are_refused_before_sql(two):
    a, _ = two
    with pytest.raises(ValueError):
        a.insert(CONTACTS, {"name": "x", "evil; DROP TABLE": 1})
    with pytest.raises(ValueError):
        a.list(CONTACTS, {"nope": 1})
    with pytest.raises(ValueError):
        a.list(CONTACTS, order="name; DROP TABLE contacts")


def test_one_business_never_sees_anothers_rows(two):
    a, b = two
    mine = a.insert(CONTACTS, {"name": "Mine", "phone_e164": "+61412000001"})
    assert b.get(CONTACTS, mine["id"]) is None
    assert b.list(CONTACTS) == [] and b.count(CONTACTS) == 0
    with pytest.raises(KeyError):
        b.update(CONTACTS, mine["id"], name="stolen")
    assert b.delete(CONTACTS, mine["id"]) is False
    assert a.get(CONTACTS, mine["id"])["name"] == "Mine"
    # The same number is fine in another business: uniqueness is per tenant.
    b.insert(CONTACTS, {"name": "Theirs", "phone_e164": "+61412000001"})


def test_uniqueness_inside_a_business(two):
    a, _ = two
    a.insert(CONTACTS, {"name": "One", "phone_e164": "+61412000002", "email": "Sam@Example.com"})
    with pytest.raises(Conflict):
        a.insert(CONTACTS, {"name": "Two", "phone_e164": "+61412000002"})
    with pytest.raises(Conflict):
        a.insert(CONTACTS, {"name": "Three", "email": "sam@example.COM"})


@pytest.mark.skipif(not _HAVE_PG, reason="needs DATABASE_URL")
def test_postgres_refuses_a_child_pointing_at_another_tenant(monkeypatch):
    """The composite foreign keys: even a forged contact id from another business is refused."""
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)
    ids = _pg_businesses(2)
    try:
        a, b = PgRepo(ids[0]), PgRepo(ids[1])
        theirs = b.insert(CONTACTS, {"name": "Theirs"})
        with pytest.raises(Invalid):
            a.insert(HANDLES, {"contact_id": theirs["id"], "channel": "web_chat", "external_id": "v1"})
        with pytest.raises(Invalid):
            a.insert(ACTIVITIES, {"contact_id": theirs["id"], "kind": "note", "summary": "x"})
        member = b.insert(TEAM, {"name": "Their agent"})
        with pytest.raises(Invalid):
            a.insert(CONTACTS, {"name": "Mine", "owner_member_id": member["id"]})
    finally:
        _drop(ids)


@pytest.mark.skipif(not _HAVE_PG, reason="needs DATABASE_URL")
def test_transaction_rolls_back_together(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)
    ids = _pg_businesses(1)
    try:
        a = PgRepo(ids[0])
        with pytest.raises(RuntimeError):
            with a.tx(lock="test") as t:
                t.insert(CONTACTS, {"name": "half"})
                raise RuntimeError("boom")
        assert a.count(CONTACTS) == 0
    finally:
        _drop(ids)


# --- phone numbers ----------------------------------------------------------------------------

@pytest.mark.parametrize("raw,want", [
    ("0412 345 678", "+61412345678"), ("+61 412 345 678", "+61412345678"),
    ("61412345678", "+61412345678"), ("(02) 9555 8100", "+61295558100"),
    ("412345678", "+61412345678"), ("0061 412 345 678", "+61412345678"),
    ("+91 98765 43210", "+919876543210"), ("12", None), ("", None), ("call me", None),
    ("0412 345", None),
])
def test_phone_normalisation(raw, want):
    assert to_e164(raw) == want


def test_phone_display():
    assert display("+61412345678") == "0412 345 678"
    assert display("+61295558100") == "(02) 9555 8100"
    assert display("+919876543210") == "+919876543210"


# --- contacts service --------------------------------------------------------------------------

@pytest.fixture
def repo():
    return JsonRepo("biz-svc")


def test_create_validates_and_logs(repo):
    with pytest.raises(ValueError):
        contacts.create(repo)
    with pytest.raises(ValueError):
        contacts.create(repo, name="x", phone="not a phone")
    row = contacts.create(repo, name="  Mia   Chen ", phone="0412 111 222", source="manual")
    assert row["name"] == "Mia Chen" and row["phone_e164"] == "+61412111222"
    kinds = [a["kind"] for a in activity.timeline(repo, row["id"])]
    assert kinds == ["created"]


def test_find_or_create_files_one_person_once(repo):
    first, created = contacts.find_or_create(repo, channel="instagram_dm", external_id="ig_42",
                                             display_name="mia.c", source="instagram_dm")
    assert created and first["name"] == "mia.c"
    again, created = contacts.find_or_create(repo, channel="instagram_dm", external_id="ig_42")
    assert not created and again["id"] == first["id"]
    # Later she gives her number on a call: same person, number filled in.
    by_call, created = contacts.find_or_create(repo, channel="voice", external_id="+61412111333",
                                               phone="0412 111 333", source="voice_call")
    assert created            # a different channel identity and no shared detail yet: new contact
    contacts.fill_gaps(repo, first, phone="0499 000 111", name="Mia Chen")
    merged = contacts.get(repo, first["id"])
    assert merged["phone_e164"] == "+61499000111"
    assert merged["name"] == "Mia Chen"  # her Instagram handle was only a placeholder...


def test_fill_gaps_replaces_only_placeholders_and_never_steals_a_number(repo):
    anon, _ = contacts.find_or_create(repo, channel="web_chat", external_id="v-1", source="web_chat")
    assert anon["name"] == "Unknown visitor"
    named = contacts.fill_gaps(repo, anon, name="Tom Reid")
    assert named["name"] == "Tom Reid"                       # ...as is "Unknown visitor"
    assert contacts.fill_gaps(repo, named, name="Thomas")["name"] == "Tom Reid"   # a real name stays
    other = contacts.create(repo, name="Owner of the number", phone="0412 999 999")
    kept = contacts.fill_gaps(repo, named, phone="0412 999 999")
    assert kept["phone_e164"] is None                       # someone else's number: not merged
    assert contacts.get(repo, other["id"])["phone_e164"] == "+61412999999"


def test_stage_history_and_ai_only_moves_forward(repo):
    c = contacts.create(repo, name="Ava")
    contacts.advance(repo, c["id"], "qualified")
    contacts.advance(repo, c["id"], "contacted")          # backwards: ignored
    contacts.advance(repo, c["id"], "won")                # the AI never closes a deal
    assert contacts.get(repo, c["id"])["stage"] == "qualified"
    contacts.update(repo, c["id"], {"stage": "won", "won_value": 900}, actor="staff")
    stages = [a["payload"] for a in activity.timeline(repo, c["id"]) if a["kind"] == "stage_changed"]
    assert stages == [{"from": "qualified", "to": "won"}, {"from": "new", "to": "qualified"}]
    with pytest.raises(ValueError):
        contacts.update(repo, c["id"], {"stage": "teleported"})


def test_consent_is_recorded_with_time_and_source(repo):
    c = contacts.create(repo, name="Kai")
    after = contacts.update(repo, c["id"], {"marketing_consent": True})
    assert after["consent_at"] and after["consent_source"] == "staff"
    out = contacts.update(repo, c["id"], {"marketing_consent": False})
    assert out["opted_out_at"]
    assert [a["kind"] for a in activity.timeline(repo, c["id"])].count("consent") == 2


def test_search_by_any_spelling_of_a_number(repo):
    contacts.create(repo, name="Lena", phone="0412 555 666")
    contacts.create(repo, name="Omar", email="omar@example.com")
    rows, total = contacts.search(repo, q="+61 412 555 666")
    assert total == 1 and rows[0]["name"] == "Lena"
    rows, _ = contacts.search(repo, q="omar@")
    assert [r["name"] for r in rows] == ["Omar"]


# --- settings and team -------------------------------------------------------------------------

def test_settings_defaults_follow_the_industry_and_validate(repo):
    s = settings.get(repo)               # no DB: the demo agency (real estate)
    assert [k["id"] for k in s["booking"]["kinds"]] == ["inspection", "appraisal", "callback"]
    assert s["hours"]["sun"] == [] and s["public_slug"] == "wren-co-property"
    s = settings.update(repo, {"hours": {"sat": []}, "recovery": {"avg_job_value": 450}})
    assert s["hours"]["sat"] == [] and s["hours"]["mon"] == [["09:00", "17:00"]]
    assert s["recovery"]["avg_job_value"] == 450
    for bad in ({"hours": {"mon": [["17:00", "09:00"]]}}, {"nope": 1},
                {"languages": {"content": ["fr"]}}, {"recovery": {"close_rate": 3}}):
        with pytest.raises(ValueError):
            settings.update(repo, bad)


def test_public_slugs_are_unique_across_businesses():
    one = settings.get(JsonRepo("biz-one"))["public_slug"]
    two = settings.get(JsonRepo("biz-two"))["public_slug"]    # same demo profile name
    assert one == "wren-co-property" and two.startswith("wren-co-property-") and one != two


def test_team_is_seeded_from_the_onboarding_profile(repo):
    from business.profile import DEMO_BUSINESS
    members = team.seed_from_profile(repo, DEMO_BUSINESS)
    roles = {m["name"]: m["role"] for m in members}
    assert roles == {"Sophie Wren": "owner", "Daniel Nguyen": "sales_agent",
                     "Maggie O'Brien": "property_manager"}
    assert len(team.seed_from_profile(repo, DEMO_BUSINESS)) == 3     # only once


# --- the HTTP API (open mode: no accounts, the demo business) ----------------------------------

@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


def test_contacts_api_end_to_end(client):
    r = client.post("/api/contacts", json={"name": "Grace Park", "phone": "0412 777 888",
                                           "email": "grace@example.com", "tags": ["vip", " "]})
    assert r.status_code == 200, r.text
    cid = r.json()["id"]
    assert r.json()["phone_display"] == "0412 777 888" and r.json()["tags"] == ["vip"]
    assert client.post("/api/contacts", json={"name": "Dup", "phone": "+61412777888"}).status_code == 409
    assert client.post("/api/contacts", json={"name": "Bad", "phone": "12"}).status_code == 400
    r = client.patch(f"/api/contacts/{cid}", json={"stage": "qualified", "classification": "highly_probable"})
    assert r.status_code == 200 and r.json()["stage"] == "qualified"
    assert client.post(f"/api/contacts/{cid}/notes", json={"text": "Wants a Saturday"}).status_code == 200
    kinds = [a["kind"] for a in client.get(f"/api/contacts/{cid}/timeline").json()["activities"]]
    assert kinds[:3] == ["note", "classified", "stage_changed"] and kinds[-1] == "created"
    listing = client.get("/api/contacts", params={"q": "grace"}).json()
    assert listing["total"] == 1 and listing["by_stage"]["qualified"] == 1
    assert client.get("/api/contacts/con_missing").status_code == 404
    csv_text = client.get("/api/contacts/export.csv").text
    assert "Grace Park,+61412777888,grace@example.com,qualified" in csv_text


def test_team_settings_and_notifications_api(client):
    members = client.get("/api/team").json()["members"]
    assert len(members) == 3
    r = client.post("/api/team", json={"name": "Lee", "role": "sales_agent", "phone": "0400 000 000"})
    assert r.status_code == 200 and r.json()["phone_e164"] == "+61400000000"
    assert client.post("/api/team", json={"name": "Lee", "role": "wizard"}).status_code == 400
    s = client.put("/api/crm/settings", json={"assistant": {"name": "Wren"}}).json()
    assert s["assistant"]["name"] == "Wren" and s["assistant"]["enabled"] is True
    assert client.put("/api/crm/settings", json={"hours": {"mon": [["9", "5"]]}}).status_code == 400
    activity.notify(repo_mod.current(), kind="escalated", title="Grace wants to talk")
    n = client.get("/api/notifications").json()
    assert n["unread"] == 1 and n["notifications"][0]["title"] == "Grace wants to talk"
    assert client.post("/api/notifications/read-all").json()["marked"] == 1
    assert client.get("/api/notifications").json()["unread"] == 0
    meta = client.get("/api/crm/meta").json()
    assert [s["id"] for s in meta["stages"]][:2] == ["new", "contacted"]


def test_a_team_members_details_can_be_edited_and_are_checked(client):
    lee = client.post("/api/team", json={"name": "Lee", "email": "  "}).json()
    assert lee["email"] is None                                   # blank is no email
    r = client.patch(f"/api/team/{lee['id']}", json={"name": " Lee  Tran ", "email": " lee@wren.example ", "phone": "0400 111 222"})
    assert r.status_code == 200
    assert (r.json()["name"], r.json()["email"], r.json()["phone_e164"]) == ("Lee Tran", "lee@wren.example", "+61400111222")
    for bad in ({"email": "not an email"}, {"phone": "12"}, {"name": "  "}):
        assert client.patch(f"/api/team/{lee['id']}", json=bad).status_code == 400, bad
    assert client.post("/api/team", json={"name": "Sam", "email": "sam@"}).status_code == 400
    cleared = client.patch(f"/api/team/{lee['id']}", json={"email": "", "phone": ""}).json()
    assert cleared["email"] is None and cleared["phone_e164"] is None


# --- sample data -----------------------------------------------------------------------------

def test_sample_data_loads_once_and_clears_only_itself(client):
    mine = client.post("/api/contacts", json={"name": "A real customer"}).json()
    r = client.post("/api/sample-data").json()
    assert r["loaded"] is True and r["contacts"] >= 8
    assert client.post("/api/sample-data").json() == {"loaded": False}
    listing = client.get("/api/contacts", params={"limit": 200}).json()
    assert listing["total"] == r["contacts"] + 1
    assert listing["by_stage"]["won"] >= 1 and listing["by_stage"]["booked"] >= 1
    sample = next(c for c in listing["contacts"] if c["is_sample"])
    assert client.get(f"/api/contacts/{sample['id']}/timeline").json()["activities"]
    client.delete("/api/sample-data")
    left = client.get("/api/contacts").json()
    assert left["total"] == 1 and left["contacts"][0]["id"] == mine["id"]
    assert client.get("/api/sample-data").json() == {"loaded": False}


@pytest.mark.skipif(not _HAVE_PG, reason="needs DATABASE_URL")
def test_sample_data_on_postgres(monkeypatch):
    from crm import seed
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)
    ids = _pg_businesses(1)
    try:
        r = PgRepo(ids[0])
        assert seed.load(r, "beauty")["loaded"]
        assert r.count(CONTACTS) >= 8
        seed.clear(r)
        assert r.count(CONTACTS) == 0 and r.count(ACTIVITIES) == 0
    finally:
        _drop(ids)

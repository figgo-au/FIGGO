"""Campaigns: the planner's checks, its question cards, its instructions per kind of business,
and the /api/campaigns routes.

The model is SCRIPTED (agent_fakes.ScriptedModel), and the database is FAKED: campaigns,
listings, photos, the About section and credits live in memory. Nothing real is called.
"""

from __future__ import annotations

import copy
import json
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import app as app_module
import business_profile
import businesses
import photos
import products
from agent import credits, loop
from agent.campaign import chat, store, tools
from agent.campaign.tools import CampaignContext, check_plan
from agent.tools import ToolRefused
from agent_fakes import CreditsTable, ScriptedModel, say, use

BIZ = {"id": "8c1d6f3e-1a2b-4c3d-9e8f-000000000001", "name": "Little Fig Café", "category": "cafes_restaurants"}
OTHER = {"id": "5e2a9b7c-1a2b-4c3d-9e8f-000000000002", "name": "Other", "category": "real_estate"}
OWNER = "3b9e4c2a-7d1f-4e8a-9c6b-000000000003"
CAKE = "11111111-2222-4333-8444-555555555555"
COFFEE = "66666666-7777-4888-9999-aaaaaaaaaaaa"
LISTINGS = [
    {"id": CAKE, "name": "Fig and honey cake", "category": "Cakes", "description": "Our signature cake.",
     "price_text": "$9.50 a slice", "features": ["Baked daily"], "availability": "in_stock",
     "custom_fields": [], "ai_tagline": None},
    {"id": COFFEE, "name": "House blend coffee", "category": "Coffee", "description": "Roasted in Marrickville.",
     "price_text": "$5", "features": [], "availability": "in_stock", "custom_fields": [], "ai_tagline": None},
]
TODAY = date(2026, 12, 11)


class CampaignsTable:
    """figgo.campaigns in memory, with the same rules as the SQL: every call names the
    business, and one turn at a time."""

    def __init__(self, monkeypatch):
        self.rows: dict[str, dict] = {}
        for name in ("create", "get", "list_for", "set_choices", "save_plan", "add_photo", "delete",
                     "begin_turn", "end_turn"):
            monkeypatch.setattr(store, name, getattr(self, name))

    def _shown(self, row):
        shown = copy.deepcopy(row)
        shown.pop("business_id")
        return shown

    def _row(self, business_id, campaign_id):
        row = self.rows.get(campaign_id)
        return row if row and row["business_id"] == business_id else None

    def create(self, business_id, user_id, platforms, product_ids):
        cid = str(uuid.uuid4())
        now = datetime.now(timezone.utc)
        self.rows[cid] = {"id": cid, "business_id": business_id, "started_by": user_id, "title": "",
                          "status": store.PLANNING, "platforms": list(platforms),
                          "product_ids": product_ids, "plan": None, "photos": [], "messages": [],
                          "usage": {}, "model": None, "turn_started_at": None,
                          "created_at": now, "updated_at": now}
        return self._shown(self.rows[cid])

    def get(self, business_id, campaign_id):
        row = self._row(business_id, campaign_id)
        return self._shown(row) if row else None

    def list_for(self, business_id):
        return [{"id": r["id"], "title": r["title"], "status": r["status"]}
                for r in self.rows.values() if r["business_id"] == business_id]

    def set_choices(self, business_id, campaign_id, platforms, product_ids):
        row = self._row(business_id, campaign_id)
        if row is None:
            return None
        row.update(platforms=list(platforms), product_ids=product_ids)
        return self._shown(row)

    def save_plan(self, business_id, campaign_id, plan):
        row = self._row(business_id, campaign_id)
        row.update(plan=copy.deepcopy(plan), title=plan["title"], status=store.PLANNED)

    def add_photo(self, business_id, campaign_id, photo):
        row = self._row(business_id, campaign_id)
        if row is None:
            return False
        row["photos"].append(photo)
        return True

    def delete(self, business_id, campaign_id):
        row = self._row(business_id, campaign_id)
        return {"photos": self.rows.pop(campaign_id)["photos"]} if row else None

    def begin_turn(self, business_id, campaign_id):
        row = self._row(business_id, campaign_id)
        if row is None or row["turn_started_at"] is not None:
            return None
        row["turn_started_at"] = datetime.now(timezone.utc)
        return self._shown(row)

    def end_turn(self, business_id, campaign_id, messages=None, usage=None, model=None):
        row = self._row(business_id, campaign_id)
        row["turn_started_at"] = None
        if messages is not None:
            row.update(messages=copy.deepcopy(messages), usage=usage or {}, model=model)


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setattr(products, "list_for", lambda b: copy.deepcopy(LISTINGS) if b == BIZ["id"] else [])
    monkeypatch.setattr(photos, "list_for", lambda b, ids: {CAKE: [{"id": "ph1"}]})
    monkeypatch.setattr(business_profile, "get", lambda b: {**business_profile.EMPTY,
                                                            "address": "12 King St, Newtown"})
    monkeypatch.setattr(businesses, "for_user", lambda user_id: dict(BIZ))
    monkeypatch.setattr(tools, "now_sydney", lambda: datetime(2026, 12, 11, 9, 0, tzinfo=credits.SYDNEY))
    monkeypatch.setattr(chat, "now_sydney", lambda: datetime(2026, 12, 11, 9, 0, tzinfo=credits.SYDNEY))
    CreditsTable(monkeypatch)
    overrides = app_module.app.dependency_overrides
    overrides[app_module.current_business] = lambda: BIZ["id"]
    overrides[app_module.current_user] = lambda: {"id": OWNER, "email": "owner@example.com"}
    yield {"campaigns": CampaignsTable(monkeypatch), "client": TestClient(app_module.app)}
    overrides.clear()


def ctx(owner_words="It's our first birthday! 20% off all cakes all week.", platforms=("instagram", "facebook")):
    listings = {p["id"]: {"id": p["id"], "name": p["name"]} for p in LISTINGS}
    return CampaignContext(business=BIZ, product_id="", session_id="c1", user_id=OWNER,
                           owner_words=owner_words, platforms=platforms, listings=listings,
                           photo_ids=("photo-1",), today=TODAY,
                           facts="Fig and honey cake $9.50 a slice House blend coffee $5")


def post(**changes) -> dict:
    base = {"day": 1, "time": "08:30", "format": "picture", "platforms": ["instagram"],
            "listing_ids": [CAKE], "photo_ids": [], "aspect_ratio": "4:5", "purpose": "Tease",
            "headline": "Our first birthday", "caption": "One year of cake. Something sweet is coming.",
            "hashtags": ["newtowncafe", "#birthday"], "call_to_action": "Save the date",
            "visual": "The fig and honey cake on a linen cloth, soft window light, warm gold accents.",
            "reel": None}
    return {**base, **changes}


def reel(**changes) -> dict:
    base = {"seconds": 8, "sound": "Warm acoustic, upbeat",
            "beats": [{"start": 0, "end": 2, "shows": "A knife slices the cake, close up", "on_screen_text": "1 year!"},
                      {"start": 2, "end": 8, "shows": "The café at golden hour", "on_screen_text": "20% off cakes"}]}
    return {**base, **changes}


def plan(**changes) -> dict:
    base = {"title": "First birthday week", "goal": "Thank regulars and bring in new locals",
            "occasion": "First anniversary",
            "look": {"style": "Aesthetic and warm: cream, gold, soft light", "colours": ["cream", "gold"], "mood": ["warm"]},
            "start_date": "2026-12-14", "days": 5, "why": "A week-long birthday with a tease and a peak.",
            "offer": {"text": "20% off all cakes", "ends": "2026-12-18", "owner_confirmed_real": True},
            "posts": [post(day=3, time="11:00", format="reel", aspect_ratio="9:16", reel=reel(),
                           caption="Happy birthday to us! 20% off all cakes this week."),
                      post()]}
    return {**base, **changes}


# --- The checks ---------------------------------------------------------------------------

def test_a_good_plan_is_tidied_numbered_and_dated():
    checked = check_plan(plan(), ctx())
    assert [p["id"] for p in checked["posts"]] == ["p1", "p2"]
    assert [(p["day"], p["date"], p["format"]) for p in checked["posts"]] == [
        (1, "2026-12-14", "picture"), (3, "2026-12-16", "reel")]
    assert checked["posts"][0]["hashtags"] == ["#newtowncafe", "#birthday"]
    assert checked["offer"] == {"text": "20% off all cakes", "ends": "2026-12-18"}
    assert tools.summary(checked) == {"title": "First birthday week", "days": 5, "start_date": "2026-12-14",
                                      "end_date": "2026-12-18", "posts": 2, "pictures": 1, "reels": 1,
                                      "reel_seconds": 8, "platforms": ["instagram"]}


@pytest.mark.parametrize("changes, refusal", [
    ({"posts": [post(platforms=["tiktok"])]}, "didn't choose tiktok"),
    ({"posts": [post(listing_ids=["not-theirs"])]}, "isn't one of the listings"),
    ({"posts": [post(photo_ids=["someone-elses"])]}, "photos the owner added"),
    ({"start_date": "2026-12-01"}, "in the past"),
    ({"days": 40}, "1 to 21 days"),
    ({"posts": [post(day=9)]}, "day must be 1 to 5"),
    ({"posts": [post(time="6pm")]}, "like 18:30"),
    ({"posts": [post(hashtags=["a", "b", "c", "d", "e", "f"])]}, "at most 5 hashtags"),
    ({"posts": [post(format="reel", reel=None)]}, "give its reel"),
    ({"posts": [post(format="reel", reel=reel(seconds=90))]}, "5 to 60 seconds"),
    ({"posts": [post(format="reel", reel=reel(beats=[{"start": 0, "end": 12, "shows": "x", "on_screen_text": ""},
                                                     {"start": 1, "end": 2, "shows": "y", "on_screen_text": ""}]))]},
     "run in order"),
    ({"posts": [post(caption="30% off everything!")]}, "aren't the owner's (30%)"),
    ({"posts": [post(caption="Cakes now $7.50")]}, "aren't the owner's ($7.50)"),
    ({"posts": [post(caption="The best cake in Australia")]}, "can't check"),
    ({"offer": {"text": "20% off all cakes", "ends": None, "owner_confirmed_real": False}}, "confirm the offer is real"),
])
def test_the_checks_refuse_what_the_owner_didnt_choose_or_say(changes, refusal):
    with pytest.raises(ToolRefused, match=refusal.replace("(", r"\(").replace(")", r"\)").replace("$", r"\$")):
        check_plan(plan(**changes), ctx())


def test_the_owners_own_prices_and_discounts_are_fine():
    checked = check_plan(plan(posts=[post(caption="20% off, so a slice is less than $9.50. Coffee $5.")]), ctx())
    assert checked["posts"][0]["caption"].startswith("20% off")


def test_nothing_can_be_planned_without_a_place_to_post():
    with pytest.raises(ToolRefused, match="hasn't chosen anywhere"):
        check_plan(plan(), ctx(platforms=()))


@pytest.mark.parametrize("questions, refusal", [
    ([], "1 to 4 questions"),
    ([{"id": "a", "question": "Q?", "kind": "choice", "options": [{"label": "Only", "detail": ""}],
       "allow_other": True, "placeholder": ""}], "2 to 6 options"),
    ([{"id": "a", "question": "Q?", "kind": "poll", "options": [], "allow_other": True, "placeholder": ""}], "kind is"),
    ([{"id": "a", "question": "Q?", "kind": "text", "options": [], "allow_other": True, "placeholder": ""}] * 2,
     "two questions have the id"),
])
def test_a_question_card_is_checked(questions, refusal):
    with pytest.raises(ToolRefused, match=refusal):
        tools.check_questions({"intro": "", "questions": questions})


# --- Instructions ---------------------------------------------------------------------------

@pytest.mark.parametrize("category, heading", [
    ("real_estate", "# Playbook: real estate agencies"),
    ("cafes_restaurants", "# Playbook: cafés and restaurants"),
    ("electronics_gadgets", "# Playbook: electronics and gadget shops"),
    ("beauty_wellness", "# Playbook: any other business"),
])
def test_the_planner_reads_the_playbook_for_its_kind_of_business(category, heading):
    text = chat.playbook_for(category)
    assert "# Playbook: Instagram and Facebook" in text and heading in text


def test_the_instructions_hold_what_the_owner_chose_and_nothing_else(world):
    campaign = world["campaigns"].create(BIZ["id"], OWNER, ["instagram"], [CAKE])
    context, instructions = chat.context_for(BIZ, campaign)
    known = json.loads(instructions.split("# What you know\n\n", 1)[1])
    assert known["places_chosen_for_this_campaign"] == ["instagram"]
    assert [x["name"] for x in known["listings_chosen_for_this_campaign"]] == ["Fig and honey cake"]
    assert known["business"]["address"] == "12 King St, Newtown"
    assert known["today"].startswith("Friday 2026-12-11")
    assert list(context.listings) == [CAKE] and context.platforms == ("instagram",)


# --- Conversations ------------------------------------------------------------------------

QUESTIONS = {"intro": "Happy birthday! Two quick things:", "questions": [
    {"id": "start", "question": "When does the birthday week start?", "kind": "date", "options": [],
     "allow_other": False, "placeholder": ""},
    {"id": "real", "question": "Is the 20% off real, for the whole week?", "kind": "choice",
     "options": [{"label": "Yes, all week", "detail": ""}, {"label": "Only on the day", "detail": ""}],
     "allow_other": True, "placeholder": ""}]}


def test_a_question_card_ends_the_turn_and_shows_until_answered(world, monkeypatch):
    model = ScriptedModel(monkeypatch, use(("ask_owner", QUESTIONS)))
    campaign = world["campaigns"].create(BIZ["id"], OWNER, ["instagram"], None)
    result = chat.send(BIZ, campaign["id"], "First birthday next week, 20% off cakes", user_id=OWNER)
    assert len(model.requests) == 1 and result.tool_calls == ["ask_owner"]
    shown = chat.view(BIZ["id"], campaign["id"])["messages"]
    assert [m["role"] for m in shown] == ["user", "questions"]
    assert shown[1]["intro"] == "Happy birthday! Two quick things:" and shown[1]["answered"] is False

    ScriptedModel(monkeypatch, say("Thanks! Planning now."))
    chat.send(BIZ, campaign["id"], "Start: Monday 14 Dec. Real: Yes, all week", user_id=OWNER)
    shown = chat.view(BIZ["id"], campaign["id"])["messages"]
    assert [m["role"] for m in shown] == ["user", "questions", "user", "assistant"]
    assert shown[1]["answered"] is True


def test_the_planner_saves_a_plan_and_the_owner_sees_a_card(world, monkeypatch):
    ScriptedModel(monkeypatch, use(("save_campaign", plan(posts=[post()]))),
                  say("Five days from Monday: one picture to start."))
    campaign = world["campaigns"].create(BIZ["id"], OWNER, ["instagram", "facebook"], None)
    chat.send(BIZ, campaign["id"], "First birthday next week. 20% off all cakes, it's real.", user_id=OWNER)
    view = chat.view(BIZ["id"], campaign["id"])
    assert view["campaign"]["status"] == "planned" and view["campaign"]["title"] == "First birthday week"
    assert [m["role"] for m in view["messages"]] == ["user", "plan", "assistant"]
    assert view["messages"][1]["summary"]["posts"] == 1


def test_a_refused_plan_goes_back_to_the_model_not_the_owner(world, monkeypatch):
    model = ScriptedModel(monkeypatch, use(("save_campaign", plan(posts=[post(caption="50% off!")]))),
                          say("What's the discount, exactly?"))
    campaign = world["campaigns"].create(BIZ["id"], OWNER, ["instagram"], None)
    chat.send(BIZ, campaign["id"], "Birthday sale", user_id=OWNER)
    assert "aren't the owner's" in model.requests[1]["messages"][-1]["content"]
    assert world["campaigns"].rows[campaign["id"]]["plan"] is None


def test_change_post_replaces_one_post_only(world, monkeypatch):
    campaign = world["campaigns"].create(BIZ["id"], OWNER, ["instagram"], None)
    ScriptedModel(monkeypatch, use(("save_campaign", plan())), say("Saved."),
                  use(("change_post", {"number": 1, "post": post(headline="One year!")})), say("Changed."))
    chat.send(BIZ, campaign["id"], "Birthday, 20% off all cakes, real.", user_id=OWNER)
    chat.send(BIZ, campaign["id"], "Make the first headline shorter", user_id=OWNER)
    posts = world["campaigns"].rows[campaign["id"]]["plan"]["posts"]
    assert [p["headline"] for p in posts] == ["One year!", "Our first birthday"]


# --- Routes -----------------------------------------------------------------------------

def _events(response) -> list[dict]:
    return [json.loads(line) for line in response.text.splitlines() if line.strip()]


def test_start_talk_and_read_a_campaign(world, monkeypatch):
    client = world["client"]
    started = client.post("/api/campaigns", json={"platforms": ["instagram", "facebook"], "product_ids": None})
    assert started.status_code == 201
    cid = started.json()["campaign"]["id"]
    ScriptedModel(monkeypatch, use(("ask_owner", QUESTIONS)))
    events = _events(client.post(f"/api/campaigns/{cid}/messages", json={"text": "Birthday week"}))
    assert events[0] == {"type": "status", "text": "Preparing a few questions…"}
    assert events[-1]["type"] == "done" and events[-1]["messages"][-1]["role"] == "questions"
    assert client.get(f"/api/campaigns/{cid}").json()["messages"][0]["text"] == "Birthday week"
    assert client.get("/api/campaigns").json()["campaigns"][0]["id"] == cid


def test_the_places_and_listings_chosen_are_kept(world):
    client = world["client"]
    cid = client.post("/api/campaigns", json={"platforms": ["instagram"], "product_ids": None}).json()["campaign"]["id"]
    changed = client.patch(f"/api/campaigns/{cid}", json={"platforms": ["facebook"], "product_ids": [COFFEE]}).json()
    assert changed["campaign"]["platforms"] == ["facebook"] and changed["campaign"]["product_ids"] == [COFFEE]
    assert client.patch(f"/api/campaigns/{cid}", json={"platforms": ["tiktok"]}).status_code == 422


def test_another_business_cant_see_or_talk_to_a_campaign(world):
    other = world["campaigns"].create(OTHER["id"], "someone", ["instagram"], None)
    client = world["client"]
    assert client.get(f"/api/campaigns/{other['id']}").status_code == 404
    assert client.post(f"/api/campaigns/{other['id']}/messages", json={"text": "hi"}).status_code == 404
    assert client.patch(f"/api/campaigns/{other['id']}", json={"platforms": []}).status_code == 404
    assert client.delete(f"/api/campaigns/{other['id']}").status_code == 404


def test_a_busy_campaign_says_so_in_the_stream(world, monkeypatch):
    client = world["client"]
    cid = client.post("/api/campaigns", json={"platforms": ["instagram"], "product_ids": None}).json()["campaign"]["id"]
    world["campaigns"].rows[cid]["turn_started_at"] = datetime.now(timezone.utc)
    events = _events(client.post(f"/api/campaigns/{cid}/messages", json={"text": "Hello"}))
    assert events == [{"type": "error", "kind": "busy", "message": "FIGGO is still answering your last message."}]


def test_the_campaign_pages_open_from_a_link():
    assert "/campaigns/{campaign_id}" in {r.path for r in app_module.app.routes}
    assert loop.ENDED_BY_TOOL


@pytest.mark.parametrize("tool", tools.TOOLS, ids=lambda t: t.name)
def test_the_campaign_tools_follow_openais_strict_rules(tool):
    from test_agent_tools import _strict_problems
    assert _strict_problems(tool.parameters, tool.name) == []

"""save_request and rules.py: the agent drafts the product's listing request, checked in code.

The database is FAKED (agent_fakes.RequestsTable stands in for listing_requests.save and
list_for). Nothing is made or charged: saving a plan never calls an image or video tool.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

import photos
import products
from agent import conversation, rules, tools
from agent.tools import ToolContext
from agent.tools import request as request_tool
from agent_fakes import CreditsTable, RequestsTable, ScriptedModel, SessionsTable, say, use

BUSINESS = {"id": "biz-1", "name": "Coastal Candle Co.", "category": "home_living"}
PRODUCT = {"id": "prod-1", "name": "Salt & Driftwood candle", "category": "Candles",
           "description": "Soy wax, 40 hours.", "price_text": "$34.95", "target_audience": None,
           "features": [], "availability": "in_stock", "custom_fields": [], "ai_enhanced_at": None}
OWNER = "I'm doing 20% off all candles this weekend, it's a real sale."
CTX = ToolContext(business=BUSINESS, product_id="prod-1", session_id="ses-1", user_id="user-1",
                  owner_words=OWNER)
TEMPLATES_TS = Path(__file__).resolve().parents[3] / "frontend" / "src" / "lib" / "templates.ts"


@pytest.fixture
def table(monkeypatch):
    monkeypatch.setattr(products, "get",
                        lambda b, p: dict(PRODUCT) if (b, p) == ("biz-1", "prod-1") else None)
    monkeypatch.setattr(photos, "list_for", lambda b, ids: {})
    CreditsTable(monkeypatch)
    return RequestsTable(monkeypatch)


def picture(place, styles=(), note="", logo=False, same=False):
    return {"place": place, "styles": list(styles), "same_as_instagram": same, "note": note, "logo": logo}


def plan(pictures=(), offer=None, reel=None) -> str:
    return json.dumps({"pictures": list(pictures), "offer": offer, "reel": reel})


def save(arguments: str, ctx: ToolContext = CTX) -> dict:
    return tools.call(ctx, "save_request", arguments)


# --- rules.py ---------------------------------------------------------------------------

@pytest.mark.parametrize("text, given, missing", [
    ("20% off", "twenty, I mean 20% off", []),
    ("20% off, was $45", "20% off", ["45"]),
    ("Now $1,000", "it's 1000 dollars", []),
    ("Buy 2 get 1 free", "buy two get one free", ["2", "1"]),
    ("Half price", "", []),
])
def test_an_offers_figures_must_be_the_owners(text, given, missing):
    assert rules.figures_not_given(text, given) == missing


@pytest.mark.parametrize("text, found", [
    ("Guaranteed to last", ["a guarantee"]),
    ("The best candle in Australia", ['a "best in..." claim']),
    ("#1 seller", ['a "number one" claim']),
    ("Clinically tested serum", ["a medical or scientific claim"]),
    ("Warm light on a timber table", []),
    ("Best seller this winter", []),                     # "best" alone isn't a ranking claim
])
def test_unchecked_claims_are_found(text, found):
    assert rules.claims_in(text) == found


# --- save_request -----------------------------------------------------------------------

def test_a_plan_is_saved_as_the_products_waiting_request(table):
    result = save(plan([picture("profile", ["clean_studio"]),
                        picture("instagram", ["hero_poster", "lifestyle"], note="warm, summery", logo=True)],
                       reel={"style": "slow_push_in", "note": "", "logo": False}))
    assert result["saved"] is True
    assert [p["id"] for p in result["pieces"]] == ["profile", "instagram-1", "instagram-2", "reel"]
    assert result["pieces"][1] == {"id": "instagram-1", "kind": "picture", "for": ["instagram"],
                                   "shape": "portrait (4:5)", "style": "Hero poster",
                                   "note": "warm, summery", "logo": True}
    assert result["pieces"][3]["kind"] == "reel" and result["pieces"][3]["seconds"] == 6
    assert result["credits_needed"] == {"pictures": 3, "reel_seconds": 6}
    assert result["credits_left_this_month"] == {"pictures": 20, "reel_seconds": 40}
    [row] = table.rows
    assert (row["business_id"], row["product_id"], row["requested_by"]) == ("biz-1", "prod-1", "user-1")
    # Exactly what the page would have saved for the same choices.
    assert row["choices"] == {
        "pictures": [
            {"platform": "profile", "same_as_instagram": False, "templates": ["clean_studio"], "note": "", "logo": False},
            {"platform": "instagram", "same_as_instagram": False, "templates": ["hero_poster", "lifestyle"],
             "note": "warm, summery", "logo": True}],
        "offer": None,
        "reel": {"templates": ["slow_push_in"], "note": "", "logo": False, "seconds": 6,
                 "aspect_ratio": "9:16"}}


def test_the_reel_can_be_longer_and_wide(table):
    result = save(plan([], reel={"style": None, "note": "", "logo": False, "seconds": 10,
                                 "aspect_ratio": "16:9"}))
    assert result["pieces"][0]["seconds"] == 10 and result["pieces"][0]["shape"] == "wide (16:9)"
    assert result["credits_needed"] == {"pictures": 0, "reel_seconds": 10}


def test_saving_again_replaces_the_plan(table):
    save(plan([picture("instagram")], reel={"style": None, "note": "", "logo": False}))
    result = save(plan([picture("instagram")]))                    # "drop the reel"
    assert [p["id"] for p in result["pieces"]] == ["instagram-1"]
    assert len(table.rows) == 1 and table.rows[0]["choices"]["reel"] is None


def test_facebook_reusing_instagram_makes_nothing_extra(table):
    result = save(plan([picture("instagram", ["lifestyle"]), picture("facebook", same=True)]))
    assert result["pieces"] == [{"id": "instagram-1", "kind": "picture", "for": ["instagram", "facebook"],
                                 "shape": "portrait (4:5)", "style": "Lifestyle", "note": "", "logo": False}]


def test_a_sale_post_saves_the_owners_confirmed_offer(table):
    result = save(plan([picture("instagram", ["sale_post"])],
                       offer={"text": "20% off this weekend", "owner_confirmed_real": True}))
    assert result["pieces"][0]["offer"] == "20% off this weekend"
    assert table.rows[0]["choices"]["offer"] == {"text": "20% off this weekend", "confirmed": True}


def test_a_figure_from_the_products_own_price_is_the_owners(table):
    result = save(plan([picture("instagram", ["sale_post"])],
                       offer={"text": "Was $34.95, now 20% off", "owner_confirmed_real": True}))
    assert result["saved"] is True


@pytest.mark.parametrize("offer, says", [
    (None, "a sale post shows the owner's offer"),
    ({"text": "  ", "owner_confirmed_real": True}, "a sale post shows the owner's offer"),
    ({"text": "20% off", "owner_confirmed_real": False}, "ask the owner to confirm the offer is real"),
    ({"text": "30% off", "owner_confirmed_real": True}, "figures the owner didn't give (30)"),
    ({"text": "20% off, guaranteed lowest prices", "owner_confirmed_real": True}, "can't make claims"),
])
def test_a_sale_post_without_a_real_offer_of_the_owners_is_refused(table, offer, says):
    result = save(plan([picture("instagram", ["sale_post"])], offer=offer))
    assert says in result["error"]
    assert table.rows == []                                         # nothing saved


def test_an_offer_without_a_sale_post_is_dropped_as_the_page_does(table):
    save(plan([picture("instagram", ["lifestyle"])], offer={"text": "99% off", "owner_confirmed_real": False}))
    assert table.rows[0]["choices"]["offer"] is None


def test_a_claim_in_a_note_is_refused(table):
    result = save(plan([picture("profile", note="show it's the best candle in Australia")]))
    assert "best in..." in result["error"] and table.rows == []


@pytest.mark.parametrize("pictures, says", [
    ([picture("profile", ["hero_poster"])], "hero_poster isn't a style for profile"),
    ([picture("instagram", ["clean_studio"])], "clean_studio isn't a style for instagram"),
    ([picture("profile", ["clean_studio", "flat_lay"])], "profile takes at most 1"),
    ([picture("instagram"), picture("instagram")], "Each place can only be chosen once"),
    ([picture("facebook", same=True)], "Only Facebook can reuse Instagram's pictures"),
    ([], "Choose at least one picture or a reel"),
])
def test_a_plan_the_page_would_refuse_is_refused_in_plain_words(table, pictures, says):
    result = save(plan(pictures))
    assert says in result["error"] and table.rows == []


def test_it_saves_only_for_the_conversations_own_business_and_product(table):
    # Whatever the model sends, the business and product come from the server's context.
    args = json.loads(plan([picture("profile")]))
    args["business_id"], args["product_id"] = "biz-2", "prod-9"
    save(json.dumps(args))
    assert (table.rows[0]["business_id"], table.rows[0]["product_id"]) == ("biz-1", "prod-1")


def test_without_a_signed_in_person_nothing_is_saved(table):
    ctx = ToolContext(business=BUSINESS, product_id="prod-1", session_id="ses-1")
    assert "no signed-in person" in save(plan([picture("profile")]), ctx)["error"]
    assert table.rows == []


def test_saving_never_starts_a_paid_tool(table, monkeypatch):
    # conftest refuses the real tools' network calls; a maker's start must not even be asked.
    from agent import makers
    monkeypatch.setattr(makers, "get_makers", lambda: pytest.fail("save_request started a tool"))
    assert save(plan([picture("profile")], reel={"style": None, "note": "", "logo": False}))["saved"]


def test_get_context_shows_the_saved_plan(table):
    assert tools.call(CTX, "get_context", "{}")["saved_plan"] is None
    save(plan([picture("profile", ["flat_lay"])]))
    saved = tools.call(CTX, "get_context", "{}")["saved_plan"]
    assert saved["pictures"][0]["templates"] == ["flat_lay"]


def test_the_pages_built_in_templates_are_in_the_catalogue():
    # The page shows a few built-in templates if /api/templates can't load (lib/templates.ts).
    # Each must be in agent/templates.json for the same place, or saving it would be refused.
    from agent import templates
    ts = TEMPLATES_TS.read_text(encoding="utf-8")
    built_in = re.findall(r"built\('([a-z0-9_]+)', '(profile|post|reel)'", ts)
    assert len(built_in) >= 10
    for template_id, use in built_in:
        assert (templates.get(template_id) or {}).get("use") == use, template_id
    styles = {**request_tool.PROFILE_STYLES, **request_tool.POST_STYLES, **request_tool.REEL_STYLES}
    assert {t for t, _ in built_in} <= set(styles)


# --- In a conversation --------------------------------------------------------------------

def test_a_conversation_saves_a_plan_with_the_owners_offer(monkeypatch, table):
    sessions = SessionsTable(monkeypatch)
    session = conversation.start(BUSINESS, "prod-1", "user-1")
    ScriptedModel(monkeypatch,
                  use(("save_request", plan([picture("instagram", ["sale_post"])],
                                            offer={"text": "20% off all candles",
                                                   "owner_confirmed_real": True}))),
                  say("Saved: one sale post for Instagram, about $0.06. Approve it to make it."))
    result = conversation.send(BUSINESS, session["id"], OWNER, user_id="user-2")
    assert result.reply.startswith("Saved") and result.tool_calls == ["save_request"]
    # The figure was checked against what the owner typed, and the plan is the sender's.
    assert table.rows[0]["choices"]["offer"]["text"] == "20% off all candles"
    assert table.rows[0]["requested_by"] == "user-2"
    assert sessions.rows[session["id"]]["messages"][0] == {"role": "user", "content": OWNER}


def test_a_figure_the_owner_never_typed_is_refused_in_a_conversation(monkeypatch, table):
    SessionsTable(monkeypatch)
    session = conversation.start(BUSINESS, "prod-1", "user-1")
    model = ScriptedModel(monkeypatch,
                          use(("save_request", plan([picture("instagram", ["sale_post"])],
                                                    offer={"text": "50% off", "owner_confirmed_real": True}))),
                          say("What's the offer, exactly?"))
    conversation.send(BUSINESS, session["id"], "Make me a sale post, it's a real sale.")
    assert table.rows == []
    tool_answer = model.requests[-1]["messages"][-1]
    assert tool_answer["role"] == "tool" and "(50)" in tool_answer["content"]

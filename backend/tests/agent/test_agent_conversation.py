"""agent/conversation.py: turns saved per business, one at a time, nothing saved on failure."""

from __future__ import annotations

import pytest

import config
import photos
import products
from agent import conversation, llm
from agent.conversation import ConversationError
from agent_fakes import CreditsTable, RequestsTable, ScriptedModel, SessionsTable, say, use

BIZ = {"id": "biz-1", "name": "Coastal Candle Co.", "category": "home_living"}
OTHER = {"id": "biz-2", "name": "Someone Else", "category": "cafes_restaurants"}


@pytest.fixture
def table(monkeypatch):
    return SessionsTable(monkeypatch)


@pytest.fixture
def catalogue(monkeypatch):
    product = {"id": "prod-1", "name": "Candle", "category": "Candles", "description": None,
               "price_text": "$34.95", "target_audience": None, "features": [],
               "availability": "in_stock", "custom_fields": [], "ai_enhanced_at": None}
    monkeypatch.setattr(products, "get",
                        lambda b, p: product if (b, p) == ("biz-1", "prod-1") else None)
    monkeypatch.setattr(photos, "list_for", lambda b, ids: {})
    RequestsTable(monkeypatch)
    CreditsTable(monkeypatch)


def test_a_turn_is_saved_with_its_usage_and_model(monkeypatch, table, catalogue):
    session = conversation.start(BIZ, "prod-1", "user-1")
    ScriptedModel(monkeypatch, use(("get_context", {})), say("A Christmas campaign?"))
    result = conversation.send(BIZ, session["id"], "Promote my candle")

    saved = table.rows[session["id"]]
    assert saved["messages"] == result.messages and len(saved["messages"]) == 4
    assert saved["usage"] == {"input_tokens": 200, "output_tokens": 40, "calls": 2}
    assert saved["model"] == "test-model" and saved["turn_started_at"] is None


def test_the_next_turn_carries_on_from_the_saved_conversation(monkeypatch, table, catalogue):
    session = conversation.start(BIZ, "prod-1", "user-1")
    model = ScriptedModel(monkeypatch, say("What's it for?"), say("Great, Christmas it is."))
    conversation.send(BIZ, session["id"], "Hi")
    conversation.send(BIZ, session["id"], "Christmas")
    second = [m for m in model.requests[1]["messages"] if m["role"] != "system"]
    assert [m["content"] for m in second] == ["Hi", "What's it for?", "Christmas"]
    assert table.rows[session["id"]]["usage"]["calls"] == 2


def test_another_business_cannot_continue_or_read_the_conversation(monkeypatch, table):
    session = conversation.start(BIZ, "prod-1", "user-1")
    ScriptedModel(monkeypatch)                      # the model must never be asked
    with pytest.raises(ConversationError) as caught:
        conversation.send(OTHER, session["id"], "Hi")
    assert caught.value.kind == "not_found"
    with pytest.raises(ConversationError):
        conversation.history(OTHER, session["id"])


def test_one_turn_at_a_time(monkeypatch, table):
    session = conversation.start(BIZ, "prod-1", "user-1")
    table.rows[session["id"]]["turn_started_at"] = "running"
    ScriptedModel(monkeypatch)
    with pytest.raises(ConversationError) as caught:
        conversation.send(BIZ, session["id"], "Hi again")
    assert caught.value.kind == "busy"


def test_a_failed_turn_saves_nothing_and_frees_the_conversation(monkeypatch, table):
    session = conversation.start(BIZ, "prod-1", "user-1")

    def down(request):
        raise llm.LLMError("unavailable", "rate limited")

    monkeypatch.setattr(llm, "_send", down)
    with pytest.raises(ConversationError) as caught:
        conversation.send(BIZ, session["id"], "Hi")
    assert caught.value.kind == "unavailable"
    row = table.rows[session["id"]]
    assert row["messages"] == [] and row["turn_started_at"] is None


def test_an_unexpected_crash_still_frees_the_conversation(monkeypatch, table):
    session = conversation.start(BIZ, "prod-1", "user-1")

    def crash(request):
        raise RuntimeError("boom")

    monkeypatch.setattr(llm, "_send", crash)
    with pytest.raises(RuntimeError):
        conversation.send(BIZ, session["id"], "Hi")
    assert table.rows[session["id"]]["turn_started_at"] is None


def test_not_set_up_says_so_before_touching_the_conversation(monkeypatch, table):
    session = conversation.start(BIZ, "prod-1", "user-1")
    monkeypatch.setattr(config, "AGENT_LLM_MODEL", "")
    with pytest.raises(ConversationError) as caught:
        conversation.send(BIZ, session["id"], "Hi")
    assert caught.value.kind == "not_configured"
    assert table.rows[session["id"]]["turn_started_at"] is None


def test_history_shows_only_the_owners_messages_and_the_replies(monkeypatch, table, catalogue):
    session = conversation.start(BIZ, "prod-1", "user-1")
    ScriptedModel(monkeypatch, use(("get_context", {})), say("Lovely candle!"))
    conversation.send(BIZ, session["id"], "Look at my candle")
    assert conversation.history(BIZ, session["id"]) == [
        {"role": "user", "text": "Look at my candle"},
        {"role": "assistant", "text": "Lovely candle!"}]


def test_the_history_shows_a_card_when_the_plan_was_saved(monkeypatch, table, catalogue):
    session = conversation.start(BIZ, "prod-1", "user-1")
    plan = {"pictures": [{"place": "instagram", "styles": ["hero_poster"], "same_as_instagram": False,
                          "note": "", "logo": False}], "offer": None, "reel": None}
    ScriptedModel(monkeypatch, use(("get_context", {})), use(("save_request", plan)), say("Saved."))
    conversation.send(BIZ, session["id"], "One Instagram poster please", user_id="user-1")
    shown = conversation.history(BIZ, session["id"])
    assert [m["role"] for m in shown] == ["user", "plan", "assistant"]
    assert [p["id"] for p in shown[1]["pieces"]] == ["instagram-1"]
    assert shown[1]["credits_needed"] == {"pictures": 1, "reel_seconds": 0}

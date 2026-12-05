"""The agent's chat routes (/api/products/{id}/agent): a conversation per product, its own
business only, and the page told when the plan changed.

The model is SCRIPTED (agent_fakes.ScriptedModel) and the database FAKED (sessions and
listing requests in memory). The logged-in person and business are faked through FastAPI's
dependency_overrides.
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import app as app_module
import businesses
import photos
import products
from agent_fakes import CreditsTable, RequestsTable, ScriptedModel, SessionsTable, say, use

BIZ = {"id": "8c1d6f3e-1a2b-4c3d-9e8f-000000000001", "name": "Coastal Candle Co.", "category": "home_living"}
OTHER = {"id": "5e2a9b7c-1a2b-4c3d-9e8f-000000000002", "name": "Other", "category": "cafes_restaurants"}
OWNER = "3b9e4c2a-7d1f-4e8a-9c6b-000000000003"
PRODUCT_ID = "11111111-2222-4333-8444-555555555555"
OTHER_PRODUCT = "66666666-7777-4888-9999-aaaaaaaaaaaa"
PRODUCT = {"id": PRODUCT_ID, "name": "Salt & Driftwood candle", "category": "Candles",
           "description": None, "price_text": "$34.95", "target_audience": None, "features": [],
           "availability": "in_stock", "custom_fields": [], "ai_enhanced_at": None}
CHAT = f"/api/products/{PRODUCT_ID}/agent"


@pytest.fixture
def world(monkeypatch):
    who = {"business": BIZ}
    owned = {PRODUCT_ID: BIZ["id"], OTHER_PRODUCT: OTHER["id"]}
    monkeypatch.setattr(products, "get",
                        lambda b, p: {**PRODUCT, "id": p} if owned.get(p) == b else None)
    monkeypatch.setattr(photos, "list_for", lambda b, ids: {})
    monkeypatch.setattr(businesses, "for_user", lambda user_id: dict(who["business"]))
    overrides = app_module.app.dependency_overrides
    overrides[app_module.current_business] = lambda: who["business"]["id"]
    overrides[app_module.current_user] = lambda: {"id": OWNER, "email": "owner@example.com"}
    CreditsTable(monkeypatch)
    yield {"who": who, "sessions": SessionsTable(monkeypatch), "requests": RequestsTable(monkeypatch),
           "client": TestClient(app_module.app)}
    overrides.clear()


def test_a_product_with_no_conversation_yet(world):
    assert world["client"].get(CHAT).json() == {"session_id": None, "messages": [], "configured": True}


def test_the_first_message_starts_a_conversation_and_the_next_carries_on(world, monkeypatch):
    client = world["client"]
    ScriptedModel(monkeypatch, say("Hi! What's the candle for?"), say("Lovely, Christmas it is."))
    first = client.post(f"{CHAT}/messages", json={"text": "Hello"}).json()
    assert first["reply"] == "Hi! What's the candle for?" and first["plan_changed"] is False
    second = client.post(f"{CHAT}/messages", json={"text": "Christmas", "session_id": first["session_id"]}).json()
    assert second["session_id"] == first["session_id"]
    shown = client.get(CHAT).json()
    assert shown["session_id"] == first["session_id"]
    assert [m["text"] for m in shown["messages"]] == ["Hello", "Hi! What's the candle for?",
                                                       "Christmas", "Lovely, Christmas it is."]


def test_the_page_is_told_when_the_agent_saved_a_plan(world, monkeypatch):
    plan = json.dumps({"pictures": [{"place": "profile", "styles": [], "same_as_instagram": False,
                                     "note": "", "logo": False}], "offer": None, "reel": None})
    ScriptedModel(monkeypatch, use(("save_request", plan)), say("Saved: one profile picture."))
    r = world["client"].post(f"{CHAT}/messages", json={"text": "Just a profile picture please"}).json()
    assert r["plan_changed"] is True
    assert world["requests"].rows[0]["requested_by"] == OWNER


def test_another_businesss_conversation_or_product_is_not_found(world, monkeypatch):
    ScriptedModel(monkeypatch, say("Hi!"))
    session_id = world["client"].post(f"{CHAT}/messages", json={"text": "Hello"}).json()["session_id"]
    world["who"]["business"] = OTHER
    r = world["client"].post(f"{CHAT}/messages", json={"text": "Hi", "session_id": session_id})
    assert r.status_code == 404
    assert world["client"].get(CHAT).status_code == 404          # not their product


def test_a_conversation_about_another_product_is_not_continued_here(world, monkeypatch):
    ScriptedModel(monkeypatch, say("Hi!"))
    session_id = world["client"].post(f"{CHAT}/messages", json={"text": "Hello"}).json()["session_id"]
    world["sessions"].rows[session_id]["product_id"] = "another-product"
    r = world["client"].post(f"{CHAT}/messages", json={"text": "Hi", "session_id": session_id})
    assert r.status_code == 404


def test_an_empty_message_is_refused(world):
    assert world["client"].post(f"{CHAT}/messages", json={"text": "   "}).status_code == 422


def test_when_the_model_is_down_the_owner_is_told_to_try_again(world, monkeypatch):
    from agent import llm

    def down(request):
        raise llm.LLMError("unavailable", "503")
    monkeypatch.setattr(llm, "_send", down)
    r = world["client"].post(f"{CHAT}/messages", json={"text": "Hello"})
    assert r.status_code == 502 and "try again" in r.json()["detail"]

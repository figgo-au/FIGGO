"""agent/tools: the schemas, running a call, and get_context."""

from __future__ import annotations

import pytest

import photos
import products
from agent import tools
from agent.tools import Tool, ToolContext, ToolRefused
from agent_fakes import RequestsTable

BUSINESS = {"id": "biz-1", "name": "Coastal Candle Co.", "category": "home_living"}
CTX = ToolContext(business=BUSINESS, product_id="prod-1", session_id="ses-1")


def _strict_problems(schema: dict, where: str) -> list[str]:
    """Where a schema breaks OpenAI's strict rules (so it would fail once we switch)."""
    problems = []
    if schema.get("type") == "object" or "properties" in schema:
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is not False:
            problems.append(f"{where}: additionalProperties must be false")
        if sorted(schema.get("required", [])) != sorted(props):
            problems.append(f"{where}: every property must be in required")
        for name, sub in props.items():
            problems += _strict_problems(sub, f"{where}.{name}")
    if "items" in schema:
        problems += _strict_problems(schema["items"], f"{where}[]")
    return problems


@pytest.mark.parametrize("tool", tools.TOOLS, ids=lambda t: t.name)
def test_every_tool_schema_follows_openais_strict_rules(tool):
    assert tool.parameters["type"] == "object"
    assert _strict_problems(tool.parameters, tool.name) == []


def test_the_strict_check_catches_a_loose_schema():
    loose = {"type": "object", "properties": {"a": {"type": "string"}}, "required": []}
    assert len(_strict_problems(loose, "x")) == 2


def test_tool_names_are_unique():
    assert len({t.name for t in tools.TOOLS}) == len(tools.TOOLS)


def _tool(run) -> dict[str, Tool]:
    return {"t": Tool(name="t", description="d", parameters=tools.NO_INPUT, run=run, status="s")}


def test_an_unknown_tool_is_an_error_for_the_model():
    assert tools.call(CTX, "publish_now", "{}") == {"error": "there is no tool called 'publish_now'"}


def test_bad_json_is_an_error_for_the_model_and_the_tool_never_runs():
    def run(ctx, args):
        raise AssertionError("must not run")
    assert "not valid JSON" in tools.call(CTX, "t", "{nope", tools=_tool(run))["error"]


def test_a_refusal_goes_back_to_the_model_word_for_word():
    def run(ctx, args):
        raise ToolRefused("no such photo")
    assert tools.call(CTX, "t", "{}", tools=_tool(run)) == {"error": "no such photo"}


def test_a_fault_is_logged_and_the_model_only_hears_it_failed(caplog):
    def run(ctx, args):
        raise RuntimeError("database password is hunter2")
    result = tools.call(CTX, "t", "{}", tools=_tool(run))
    assert "failed on our side" in result["error"] and "hunter2" not in result["error"]
    assert "tool t failed" in caplog.text


# --- get_context ------------------------------------------------------------------------

PRODUCT = {"id": "prod-1", "name": "Salt & Driftwood candle", "category": "Candles",
           "description": "Hand-poured soy.", "price_text": "$34.95",
           "target_audience": "Beach-house decorators", "features": ["40-hour burn"],
           "availability": "in_stock", "custom_fields": [], "ai_tagline": None,
           "ai_description": None, "ai_highlights": None, "ai_enhanced_at": None}


@pytest.fixture
def catalogue(monkeypatch):
    asked = []

    def get(business_id, product_id):
        asked.append((business_id, product_id))
        return dict(PRODUCT) if (business_id, product_id) == ("biz-1", "prod-1") else None

    def list_photos(business_id, product_ids):
        asked.append((business_id, tuple(product_ids)))
        return {"prod-1": [{"id": "ph-1", "width": 1600, "height": 1200}]}

    monkeypatch.setattr(products, "get", get)
    monkeypatch.setattr(photos, "list_for", list_photos)
    RequestsTable(monkeypatch)
    return asked


def test_get_context_returns_the_facts_photos_and_business(catalogue):
    result = tools.call(CTX, "get_context", "{}")
    assert result["business"] == {"name": "Coastal Candle Co.", "category": "home_living"}
    assert result["product"]["name"] == "Salt & Driftwood candle"
    assert result["product"]["price"] == "$34.95"
    assert result["product"]["listing"] is None           # not enhanced yet
    assert result["photos"] == [{"id": "ph-1", "width": 1600, "height": 1200}]


def test_get_context_reads_only_the_conversations_own_business_and_product(catalogue):
    # Whatever the model sends, the business and product come from the server's context.
    tools.call(CTX, "get_context", '{"business_id": "biz-2", "product_id": "prod-9"}')
    assert catalogue == [("biz-1", "prod-1"), ("biz-1", ("prod-1",))]


def test_get_context_includes_the_ai_listing_once_written(catalogue, monkeypatch):
    enhanced = {**PRODUCT, "ai_tagline": "Bring the coast home", "ai_description": "…",
                "ai_highlights": ["Soy wax"], "ai_enhanced_at": "2026-12-01"}
    monkeypatch.setattr(products, "get", lambda b, p: enhanced)
    listing = tools.call(CTX, "get_context", "{}")["product"]["listing"]
    assert listing["tagline"] == "Bring the coast home" and listing["highlights"] == ["Soy wax"]


def test_get_context_on_a_deleted_product_says_so(catalogue):
    ctx = ToolContext(business=BUSINESS, product_id="gone", session_id="ses-1")
    assert tools.call(ctx, "get_context", "{}") == {
        "error": "the product this conversation is about no longer exists"}

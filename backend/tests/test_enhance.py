"""AI listing copy (FIGG-11, scenarios 2 to 5): enhance.py and its endpoints, against a
FAKE the AI (enhance._send). The real the AI is not called by these tests. The product,
business, photos and storage are faked too.
"""

from __future__ import annotations

import io
import json

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import app as app_module
import businesses
import config
import enhance
import photos
import products
import storage
import text_ai
from fake_text_ai import FakeModel, connection_error, server_error

WREN = "8c1d6f3e-1a2b-4c3d-9e8f-000000000001"
OTHER = "5e2a9b7c-1a2b-4c3d-9e8f-000000000002"
PRODUCT_ID = "3388d67b-c71b-43a2-ae63-9c35f1d7bfdb"
PERSON = {"id": "11111111-1111-1111-1111-111111111111", "email": "priya@example.com", "name": "Priya"}
BUSINESS = {"id": WREN, "name": "Bean There CafÃƒÂ©", "category": "cafes_restaurants"}
PRODUCT = {
    "id": PRODUCT_ID, "name": "House Blend Coffee", "category": "Coffee beans",
    "description": "Our everyday blend, roasted in Marrickville each week.",
    "price_text": "From $18 / 250 g", "target_audience": "Home brewers",
    "features": ["Roasted weekly", "Notes of cocoa and caramel"], "availability": "in_stock",
    "custom_fields": [{"label": "Ingredients", "value": "100% Arabica beans"}],
}
GOOD = {
    "enough_information": True, "missing": [],
    "tagline": "A smooth, chocolatey everyday blend",
    "description": "Roasted in Marrickville every week, our House Blend brings notes of cocoa and caramel to your morning cup.",
    "highlights": ["Roasted weekly", "Notes of cocoa and caramel", "100% Arabica beans"],
}
ENHANCE = f"/api/products/{PRODUCT_ID}/enhance"
LISTING = f"/api/products/{PRODUCT_ID}/listing"


def jpeg(size=(1600, 1200)) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (120, 72, 40)).save(out, "JPEG")
    return out.getvalue()


@pytest.fixture
def ai(monkeypatch) -> FakeModel:
    fake = FakeModel(GOOD)
    monkeypatch.setattr(text_ai, "_send", fake)
    return fake


@pytest.fixture
def world(monkeypatch) -> dict:
    """WREN's product and business, no photos unless a test adds some, and a record of
    what was saved."""
    state = {"photos": [], "saved": []}
    monkeypatch.setattr(products, "get", lambda b, pid: dict(PRODUCT) if (b, pid) == (WREN, PRODUCT_ID) else None)
    monkeypatch.setattr(businesses, "for_user", lambda user_id: dict(BUSINESS))
    monkeypatch.setattr(photos, "list_for", lambda b, ids: {PRODUCT_ID: [{"id": f"ph{n}", "width": 1, "height": 1}
                                                                       for n in range(len(state["photos"]))]})
    monkeypatch.setattr(photos, "get", lambda b, pid, phid: {"id": phid, "storage_path": phid})
    monkeypatch.setattr(storage, "download", lambda path: state["photos"][int(path[2:])])

    def save(business_id, product_id, listing):
        if (business_id, product_id) != (WREN, PRODUCT_ID):
            return None
        state["saved"].append(listing)
        return {**PRODUCT, **{f"ai_{k}": v for k, v in listing.items()}}

    monkeypatch.setattr(products, "save_listing", save)
    return state


@pytest.fixture
def as_business():
    def as_(business_id):
        app_module.app.dependency_overrides[app_module.current_business] = lambda: business_id
        app_module.app.dependency_overrides[app_module.current_user] = lambda: PERSON
    yield as_
    app_module.app.dependency_overrides.clear()


@pytest.fixture
def client(world, as_business) -> TestClient:
    as_business(WREN)
    return TestClient(app_module.app)


# --- Scenario 2: AI enhancement ---------------------------------------------------------------

def test_a_draft_comes_back_and_nothing_is_saved_yet(client, ai, world):
    r = client.post(ENHANCE, json={})
    assert r.status_code == 200
    assert r.json() == {"enough": True, "missing": [], "draft": {
        "tagline": GOOD["tagline"], "description": GOOD["description"], "highlights": GOOD["highlights"]}}
    assert world["saved"] == []


def test_what_is_asked_of_ai(client, ai):
    client.post(ENHANCE, json={})
    request = ai.requests[0]
    assert request["model"] == config.AGENT_LLM_MODEL            # the agent's chat model
    assert request["response_format"] == {"type": "json_schema", "json_schema": {
        "name": "listing", "schema": enhance.SCHEMA, "strict": True}}
    assert "Australian Consumer Law" in ai.system() and "only from them" in ai.system()
    sent = ai.text_sent()
    assert "House Blend Coffee" in sent and "Bean There CafÃƒÂ©" in sent and "100% Arabica beans" in sent


def test_the_price_is_never_given_to_the_ai(client, ai):
    # It is shown exactly as the owner typed it, beside the listing; the AI has no reason to touch it.
    client.post(ENHANCE, json={})
    assert "$18" not in ai.text_sent()


def test_the_products_photos_are_sent_small(client, ai, world, monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
    world["photos"] = [jpeg(), jpeg(), jpeg(), jpeg()]
    client.post(ENHANCE, json={})
    images = ai.images_sent()
    assert len(images) == enhance.MAX_PHOTOS_SENT
    import base64
    uri = images[0]["image_url"]["url"]
    assert uri.startswith("data:image/jpeg;base64,")
    sent = Image.open(io.BytesIO(base64.b64decode(uri.split(",", 1)[1])))
    assert max(sent.size) <= enhance.PHOTO_SIDE


def test_a_storage_problem_never_blocks_a_listing(client, ai, world, monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
    world["photos"] = [jpeg()]

    def broken(path):
        raise storage.StorageError(500, "down")
    monkeypatch.setattr(storage, "download", broken)
    assert client.post(ENHANCE, json={}).status_code == 200
    assert ai.images_sent() == []


# --- Scenario 3: accuracy -----------------------------------------------------------------------

def test_a_draft_with_an_invented_number_is_retried_with_the_problem_named(client, ai):
    ai.answers = [{**GOOD, "description": "Now just $15 a bag."}, GOOD]
    r = client.post(ENHANCE, json={})
    assert r.status_code == 200 and r.json()["draft"]["description"] == GOOD["description"]
    assert len(ai.requests) == 2
    assert "15" in ai.text_sent(1) and "leaving those out" in ai.text_sent(1)


def test_a_banned_claim_is_retried_too(client, ai):
    ai.answers = [{**GOOD, "tagline": "The best in Australia"}, GOOD]
    assert client.post(ENHANCE, json={}).json()["draft"]["tagline"] == GOOD["tagline"]


def test_two_bad_drafts_are_never_shown(client, ai):
    ai.answers = [{**GOOD, "highlights": ["Guaranteed fresh"]}]
    r = client.post(ENHANCE, json={})
    assert r.status_code == 422
    assert r.json()["detail"] == app_module.ENHANCE_FAILED["unsafe"][1]
    assert "Guaranteed" not in r.text                     # the bad draft never reaches the owner


def test_numbers_the_owner_gave_are_allowed(client, ai):
    ai.answers = [{**GOOD, "description": "Made from 100% Arabica beans, from $18."}]
    assert client.post(ENHANCE, json={}).status_code == 200
    assert len(ai.requests) == 1


# --- Scenario 4: not enough information ---------------------------------------------------------

THIN = {**GOOD, "enough_information": False, "missing": [
    {"field": "custom_fields", "question": "What size is the bag?"},
    {"field": "target_audience", "question": "Who is it for?"}]}


def test_when_details_are_missing_the_owner_is_told_what_and_gets_no_draft(client, ai):
    r = client.post(ENHANCE, json={})
    assert r.status_code == 200
    ai.answers = [THIN]
    r = client.post(ENHANCE, json={})
    assert r.json() == {"enough": False, "missing": THIN["missing"], "draft": None}


def test_write_it_anyway_gives_a_draft_from_what_there_is(client, ai):
    ai.answers = [THIN]
    r = client.post(ENHANCE, json={"go_ahead": True})
    assert r.json()["draft"]["tagline"] == GOOD["tagline"]
    assert r.json()["missing"] == THIN["missing"]
    assert enhance.GO_AHEAD in ai.text_sent()


def test_only_known_fields_and_at_most_four_missing_items(client, ai):
    ai.answers = [{**THIN, "missing": [{"field": "price", "question": "How much?"}]
                       + [{"field": "features", "question": f"Q{n}?"} for n in range(6)]}]
    missing = client.post(ENHANCE, json={}).json()["missing"]
    assert len(missing) == enhance.MAX_MISSING and all(m["field"] == "features" for m in missing)


# --- When the AI says no, or isn't there ----------------------------------------------------------

def test_a_refusal_says_the_ai_declined(client, ai):
    ai.refusal = "I can't help with that."
    r = client.post(ENHANCE, json={})
    assert r.status_code == 422 and "declined" in r.json()["detail"]


@pytest.mark.parametrize("failure", [
    connection_error(),
    server_error(503),
])
def test_ai_unreachable_or_failing_says_try_again(client, ai, failure):
    ai.answers = [failure]
    r = client.post(ENHANCE, json={})
    assert r.status_code == 502 and "try again" in r.json()["detail"]


def test_a_cut_off_answer_is_not_used(client, ai):
    ai.finish_reason = "length"
    assert client.post(ENHANCE, json={}).status_code == 502


def test_without_an_api_key_ai_is_never_called(client, ai, monkeypatch):
    monkeypatch.setattr(config, "AGENT_LLM_API_KEY", "")
    r = client.post(ENHANCE, json={})
    assert r.status_code == 503 and ai.requests == []


# --- Who may do this -----------------------------------------------------------------------------------

def test_another_businesss_product_is_not_found_and_ai_is_not_called(client, ai, as_business):
    as_business(OTHER)
    assert client.post(ENHANCE, json={}).status_code == 404
    assert client.put(LISTING, json={"tagline": "x", "description": "y", "highlights": []}).status_code == 404
    assert ai.requests == []


def test_nobody_logged_in_is_refused(world, ai):
    assert TestClient(app_module.app).post(ENHANCE, json={}).status_code == 401
    assert ai.requests == []


# --- Scenario 5: the owner edits and saves --------------------------------------------------------------

def test_the_owners_edited_listing_is_saved(client, world):
    r = client.put(LISTING, json={"tagline": "  My own tagline  ", "description": "My words.",
                                  "highlights": ["One", "  ", "Two"]})
    assert r.status_code == 200
    assert world["saved"] == [{"tagline": "My own tagline", "description": "My words.", "highlights": ["One", "Two"]}]
    assert r.json()["ai_tagline"] == "My own tagline"


@pytest.mark.parametrize("change", [{"tagline": "x" * 121}, {"description": "x" * 3001},
                                    {"highlights": ["x"] * 9}, {"highlights": ["x" * 201]}])
def test_an_overlong_listing_is_refused(client, world, change):
    body = {"tagline": "t", "description": "d", "highlights": [], **change}
    assert client.put(LISTING, json=body).status_code == 422
    assert world["saved"] == []


ASKS_THE_OWNER = {**GOOD, "description": "If you can share what the product is, who it is for, and any key "
                  "details, I can turn it into a clear catalogue listing that will be more helpful to shoppers."}


def test_a_draft_that_asks_the_owner_for_details_is_written_again(client, ai):
    ai.answers = [ASKS_THE_OWNER, GOOD]
    r = client.post(ENHANCE, json={"go_ahead": True})
    assert r.status_code == 200 and r.json()["draft"]["description"] == GOOD["description"]
    assert "words to the owner" in ai.text_sent(1)


def test_a_draft_that_keeps_asking_is_never_shown_the_owner_is_asked_instead(client, ai):
    ai.answers = [ASKS_THE_OWNER, ASKS_THE_OWNER]
    r = client.post(ENHANCE, json={"go_ahead": True})
    assert r.status_code == 200
    body = r.json()
    assert body["draft"] is None and body["enough"] is False
    assert body["missing"] and body["missing"][0]["field"] == "description"


@pytest.mark.parametrize("copy", [
    "Please share more details about the product.", "Let me know the size and I'll add it.",
    "A lovely [colour] candle.", "I can write a better listing with more information.",
    "The listing is based on the product name only, so the style is not specified here.",
    "It can be presented in your catalogue as a versatile scarf.", "With only the product name to go on, it stays simple.",
    "With no extra details provided, this scarf is presented as a classic accessory.",
])
def test_words_to_the_owner_are_found(copy):
    import copy_rules
    assert copy_rules.talks_to_the_owner(copy)


@pytest.mark.parametrize("copy", [
    GOOD["description"], "Looking for a gift? This hand-poured candle fills the room with sea salt.",
    "Share it with friends over a long lunch.", "Based on the classic trench, cut in a lighter cotton.", "Includes all the details you love: brass buttons and a linen lining.",
])
def test_ordinary_shopper_copy_passes(copy):
    import copy_rules
    assert copy_rules.talks_to_the_owner(copy) == []

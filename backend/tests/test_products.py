"""Products (FIGG-11, step 1): add, list, view and edit, through /api/products.

The database is FAKED: `table` stands in for products.py's four functions, so the SQL in
products.py and migrations/003 is NOT run by these tests (it is checked by hand against the
database). The logged-in business is faked too, through FastAPI's dependency_overrides
(test_business.py tests the real current_business).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import app as app_module
import businesses
import config
import photos
import products

WREN = "8c1d6f3e-1a2b-4c3d-9e8f-000000000001"           # a business id
OTHER = "5e2a9b7c-1a2b-4c3d-9e8f-000000000002"
MINIMAL = {"name": "House Blend Coffee", "category": "Coffee beans"}
FULL = {
    "name": "House Blend Coffee",
    "category": "Coffee beans",
    "description": "Our everyday blend, roasted in Marrickville each week.",
    "price_text": "From $18 / 250 g",
    "target_audience": "Home brewers who like a smooth, chocolatey cup",
    "features": ["Roasted weekly", "Notes of cocoa and caramel"],
    "availability": "in_stock",
    "custom_fields": [{"label": "Origin", "value": "Brazil and Colombia"},
                      {"label": "Grind", "value": "Whole bean or ground to order"}],
}


@pytest.fixture
def table(monkeypatch) -> dict:
    """A fake figgo.products: {product_id: row}. Like the real SQL, every lookup is
    filtered by the business."""
    rows: dict[str, dict] = {}

    def create(business_id, fields):
        now = datetime.now(timezone.utc)
        row = {"id": str(uuid.uuid4()), **fields, "created_at": now, "updated_at": now,
               "_business": business_id}
        rows[row["id"]] = row
        return _shown(row)

    def get(business_id, product_id):
        row = rows.get(product_id)
        return _shown(row) if row and row["_business"] == business_id else None

    def update(business_id, product_id, fields):
        row = rows.get(product_id)
        if not row or row["_business"] != business_id:
            return None
        row.update(fields, updated_at=datetime.now(timezone.utc))
        return _shown(row)

    def list_for(business_id):
        mine = [r for r in rows.values() if r["_business"] == business_id]
        return [_shown(r) for r in sorted(mine, key=lambda r: r["created_at"], reverse=True)]

    for name, fake in (("create", create), ("get", get), ("update", update), ("list_for", list_for)):
        monkeypatch.setattr(products, name, fake)
    # No photos here: test_photos.py tests them.
    monkeypatch.setattr(photos, "list_for", lambda business_id, product_ids: {})
    return rows


def _shown(row: dict) -> dict:
    return {k: v for k, v in row.items() if not k.startswith("_")}


@pytest.fixture
def as_business():
    def as_(business_id):
        app_module.app.dependency_overrides[app_module.current_business] = lambda: business_id
    yield as_
    app_module.app.dependency_overrides.clear()


@pytest.fixture
def client(table, as_business) -> TestClient:
    as_business(WREN)
    return TestClient(app_module.app)


def add(client, **change):
    r = client.post("/api/products", json={**FULL, **change})
    assert r.status_code == 201, r.text
    return r.json()


# --- Scenario 1: create a product listing ----------------------------------------------------

def test_no_products_at_first(client):
    assert client.get("/api/products").json() == {"products": []}


def test_a_product_needs_only_a_name_and_a_kind(client):
    r = client.post("/api/products", json=MINIMAL)
    assert r.status_code == 201
    made = r.json()
    assert made["name"] == "House Blend Coffee" and made["category"] == "Coffee beans"
    assert made["features"] == [] and made["custom_fields"] == []
    assert made["description"] is None and made["price_text"] is None
    assert made["availability"] is None


def test_every_detail_is_kept(client):
    made = add(client)
    shown = client.get(f"/api/products/{made['id']}").json()
    for key, value in FULL.items():
        assert shown[key] == value, key


def test_the_price_is_kept_exactly_as_typed(client):
    for price in ("$12", "From $45", "$30/kg", "Auction", "Contact agent"):
        assert add(client, price_text=price)["price_text"] == price


def test_spaces_are_trimmed_and_empty_boxes_mean_not_given(client):
    made = add(client, name="  House Blend  ", description="   ", price_text="",
               target_audience="", availability="")
    assert made["name"] == "House Blend"
    assert made["description"] is None and made["price_text"] is None
    assert made["target_audience"] is None and made["availability"] is None


def test_blank_features_and_unfilled_suggested_fields_are_dropped(client):
    made = add(client, features=["Roasted weekly", "  ", ""],
               custom_fields=[{"label": "Origin", "value": "Brazil"},
                              {"label": "Dietary (vegan, gluten-free)", "value": ""}])
    assert made["features"] == ["Roasted weekly"]
    assert made["custom_fields"] == [{"label": "Origin", "value": "Brazil"}]


@pytest.mark.parametrize("change", [
    {"name": ""}, {"name": "   "}, {"name": "x" * 201},
    {"category": ""}, {"category": "x" * 101},
    {"description": "x" * 2001}, {"price_text": "x" * 61},
    {"availability": "sold_out"},
    {"features": ["x" * 201]}, {"features": ["a fact"] * 16},
    {"custom_fields": [{"label": "", "value": "x"}]},
    {"custom_fields": [{"label": "Size", "value": "x" * 301}]},
    {"custom_fields": [{"label": f"F{n}", "value": "x"} for n in range(21)]},
])
def test_bad_details_are_refused(client, table, change):
    assert client.post("/api/products", json={**FULL, **change}).status_code == 422
    assert table == {}


@pytest.mark.parametrize("missing", ["name", "category"])
def test_name_and_kind_are_required(client, missing):
    body = {k: v for k, v in MINIMAL.items() if k != missing}
    assert client.post("/api/products", json=body).status_code == 422


# --- Listing, viewing, editing ------------------------------------------------------------------

def test_the_list_shows_the_newest_first(client):
    first = add(client, name="First")
    second = add(client, name="Second")
    assert [p["id"] for p in client.get("/api/products").json()["products"]] == [second["id"], first["id"]]


def test_editing_replaces_the_details(client):
    made = add(client)
    r = client.put(f"/api/products/{made['id']}", json={**FULL, "price_text": "$20", "features": []})
    assert r.status_code == 200
    assert r.json()["price_text"] == "$20" and r.json()["features"] == []
    assert client.get(f"/api/products/{made['id']}").json()["price_text"] == "$20"


def test_an_unknown_product_is_not_found(client):
    missing = str(uuid.uuid4())
    assert client.get(f"/api/products/{missing}").status_code == 404
    assert client.put(f"/api/products/{missing}", json=FULL).status_code == 404


def test_an_address_that_is_not_a_product_id_is_refused(client):
    assert client.get("/api/products/not-an-id").status_code == 422


# --- Who sees what -------------------------------------------------------------------------------

def test_a_business_never_sees_or_changes_another_businesss_products(client, as_business):
    made = add(client)
    as_business(OTHER)
    assert client.get("/api/products").json() == {"products": []}
    assert client.get(f"/api/products/{made['id']}").status_code == 404
    assert client.put(f"/api/products/{made['id']}", json=MINIMAL).status_code == 404
    as_business(WREN)
    assert client.get(f"/api/products/{made['id']}").json()["name"] == FULL["name"]


def test_nobody_logged_in_is_refused(table):
    client = TestClient(app_module.app)          # the real login check, and no cookie
    assert client.get("/api/products").status_code == 401
    assert client.post("/api/products", json=FULL).status_code == 401
    assert table == {}


def test_logged_in_without_a_business_is_told_to_set_one_up(table, monkeypatch):
    person = {"id": "11111111-1111-1111-1111-111111111111", "email": "priya@example.com", "name": "Priya"}
    app_module.app.dependency_overrides[app_module.current_user] = lambda: person
    monkeypatch.setattr(businesses, "for_user", lambda user_id: None)
    try:
        r = TestClient(app_module.app).post("/api/products", json=FULL)
    finally:
        app_module.app.dependency_overrides.clear()
    assert r.status_code == 409
    assert table == {}


def test_without_a_database_the_server_says_so(table, monkeypatch):
    person = {"id": "11111111-1111-1111-1111-111111111111", "email": "priya@example.com", "name": "Priya"}
    app_module.app.dependency_overrides[app_module.current_user] = lambda: person
    monkeypatch.setattr(config, "DATABASE_URL", "")
    try:
        r = TestClient(app_module.app).get("/api/products")
    finally:
        app_module.app.dependency_overrides.clear()
    assert r.status_code == 503

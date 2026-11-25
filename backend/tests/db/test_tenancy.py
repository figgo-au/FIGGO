"""One business can never reach another's data: proven against a REAL database, sign-in and
file storage (a separate, disposable Supabase project; see conftest.py). Prototype
milestone M2b.

Business A has a product, a photo and a linked Instagram account. Business B tries to read,
change, delete, add to and guess its way into them, and A checks nothing moved. Each attempt
must look exactly like asking for something that doesn't exist (404), so B can't even learn
that A's things are there.
"""

from __future__ import annotations

import uuid

import httpx
import pytest
from fastapi.testclient import TestClient

import app as app_module
import db

pytestmark = pytest.mark.db


def a_product(world, client=None):
    client = client or world.a.client
    return client.get(f"/api/products/{world.a.product_id}")


# --- The tables and the businesses -------------------------------------------------------

def test_every_migration_has_run_on_the_test_project(world):
    with db.connection() as conn:
        done = {r["name"] for r in conn.execute("SELECT name FROM figgo.schema_migrations")}
    assert {p.name for p in db.MIGRATIONS.glob("*.sql")} <= done


def test_each_person_sees_only_their_own_business(world):
    assert world.a.client.get("/api/business").json()["id"] == world.a.id
    assert world.b.client.get("/api/business").json()["id"] == world.b.id
    assert world.a.id != world.b.id


def test_the_database_allows_one_business_per_person(world):
    r = world.a.client.post("/api/business", json={"name": "A second one", "category": "other"})
    assert r.status_code == 409
    assert world.a.client.get("/api/business").json()["id"] == world.a.id


def test_nobody_logged_in_gets_nothing(world):
    stranger = TestClient(app_module.app)
    assert stranger.get("/api/products").status_code == 401
    assert stranger.get(f"/api/products/{world.a.product_id}").status_code == 401


# --- Products ----------------------------------------------------------------------------

def test_a_businesss_product_list_has_only_its_own(world):
    a_ids = {p["id"] for p in world.a.client.get("/api/products").json()["products"]}
    b_ids = {p["id"] for p in world.b.client.get("/api/products").json()["products"]}
    assert world.a.product_id in a_ids
    assert world.a.product_id not in b_ids


def test_another_business_cant_read_a_product(world):
    r = a_product(world, world.b.client)
    assert r.status_code == 404
    assert "Flat white" not in r.text


def test_another_business_cant_change_a_product(world):
    r = world.b.client.put(f"/api/products/{world.a.product_id}",
                           json={"name": "Hijacked", "category": "Coffee"})
    assert r.status_code == 404
    assert a_product(world).json()["name"] == "Flat white"


def test_another_business_cant_save_a_products_listing(world):
    r = world.b.client.put(f"/api/products/{world.a.product_id}/listing",
                           json={"tagline": "Hijacked", "description": "Not ours", "highlights": []})
    assert r.status_code == 404
    assert "Hijacked" not in a_product(world).text


def test_another_business_cant_have_the_ai_write_a_products_listing(world):
    # Refused before Claude is asked (a call to Claude would fail this test loudly).
    r = world.b.client.post(f"/api/products/{world.a.product_id}/enhance", json={})
    assert r.status_code == 404


def test_a_guessed_product_id_is_just_not_found(world):
    assert world.a.client.get(f"/api/products/{uuid.uuid4()}").status_code == 404


def test_a_business_id_in_the_request_is_ignored(world):
    # B names A's business in the body; the product is still B's (the business always comes
    # from the session).
    r = world.b.client.post("/api/products", json={"name": "Forged", "category": "Tea",
                                                   "business_id": world.a.id})
    assert r.status_code == 201
    forged = r.json()["id"]
    assert forged not in {p["id"] for p in world.a.client.get("/api/products").json()["products"]}
    with db.connection() as conn:
        owner = conn.execute("SELECT business_id::text AS b FROM figgo.products WHERE id = %s", (forged,)).fetchone()
    assert owner["b"] == world.b.id


# --- Photos (real file storage) ----------------------------------------------------------

def test_the_owner_sees_their_photo(world):
    r = world.a.client.get(f"/api/products/{world.a.product_id}/photos/{world.a.photo_id}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/")


def test_another_business_cant_see_a_photo(world):
    r = world.b.client.get(f"/api/products/{world.a.product_id}/photos/{world.a.photo_id}")
    assert r.status_code == 404


def test_another_business_cant_delete_a_photo(world):
    r = world.b.client.delete(f"/api/products/{world.a.product_id}/photos/{world.a.photo_id}")
    assert r.status_code == 404
    still = world.a.client.get(f"/api/products/{world.a.product_id}/photos/{world.a.photo_id}")
    assert still.status_code == 200


def test_another_business_cant_add_a_photo_to_a_product(world, photo_bytes):
    r = world.b.client.post(f"/api/products/{world.a.product_id}/photos", content=photo_bytes,
                            headers={"Content-Type": "image/png"})
    assert r.status_code == 404
    with db.connection() as conn:
        n = conn.execute("SELECT count(*) AS n FROM figgo.product_photos WHERE product_id = %s",
                         (world.a.product_id,)).fetchone()["n"]
    assert n == 1


# --- Linked accounts --------------------------------------------------------------------

def test_a_linked_account_shows_only_to_its_business(world):
    assert world.a.client.get("/api/connections/instagram").json()["handle"] == "a_test_cafe"
    b_sees = world.b.client.get("/api/connections/instagram").json()
    assert b_sees["status"] == "not_linked" and b_sees["handle"] is None


def test_another_business_cant_unlink_an_account(world):
    # B has nothing linked, so its "unlink" touches nothing (Zernio isn't asked either).
    assert world.b.client.post("/api/connections/instagram/disconnect").status_code == 200
    with db.connection() as conn:
        row = conn.execute("SELECT status, zernio_account_id FROM figgo.channel_connections"
                           " WHERE business_id = %s AND platform = 'instagram'", (world.a.id,)).fetchone()
    assert row == {"status": "connected", "zernio_account_id": "test-account"}


# --- Supabase's public API --------------------------------------------------------------

@pytest.mark.parametrize("table", ["businesses", "business_members", "products", "product_photos",
                                   "channel_connections"])
def test_supabases_public_api_cant_read_figgos_tables(world, table):
    # The anon key ships with every Supabase project's pages; row-level security (on, with no
    # policies) and the schema not being exposed must keep FIGGO's tables out of its reach.
    s = world.settings
    r = httpx.get(f"{s['SUPABASE_URL'].rstrip('/')}/rest/v1/{table}?select=*",
                  headers={"apikey": s["SUPABASE_ANON_KEY"], "Accept-Profile": "figgo"}, timeout=30)
    assert not (r.status_code == 200 and r.json()), f"{table}: {r.status_code} {r.text[:200]}"

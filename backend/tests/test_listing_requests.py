"""What to make for a product (pictures and a reel): saving and reading the owner's choices
through /api/products/{id}/listing-requests.

The database is FAKED: `table` stands in for listing_requests.py's two functions and
`products.get`, so the SQL in listing_requests.py and migrations/010 is NOT run by these
tests. The logged-in person and business are faked through FastAPI's dependency_overrides.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import app as app_module
import listing_requests
import products

WREN = "8c1d6f3e-1a2b-4c3d-9e8f-000000000001"           # a business id
OTHER = "5e2a9b7c-1a2b-4c3d-9e8f-000000000002"
OWNER = "3b9e4c2a-7d1f-4e8a-9c6b-000000000003"           # the logged-in person
WREN_PRODUCT = "11111111-2222-4333-8444-555555555555"
OTHER_PRODUCT = "66666666-7777-4888-9999-aaaaaaaaaaaa"

EVERYTHING = {
    "pictures": [
        {"platform": "profile", "templates": ["clean_studio"], "note": "On white", "logo": False},
        {"platform": "instagram", "templates": ["hero_poster", "sale_post"], "note": "", "logo": True},
        {"platform": "facebook", "same_as_instagram": True},
    ],
    "offer": {"text": "20% off until Sunday", "confirmed": True},
    "reel": {"templates": ["slow_push_in"], "note": "Calm and slow", "logo": True},
}


@pytest.fixture
def table(monkeypatch) -> list[dict]:
    """A fake figgo.listing_requests (and two products, one each). Like the real SQL, every
    lookup is filtered by the business, and a product has at most one waiting request."""
    rows: list[dict] = []
    owned = {WREN_PRODUCT: WREN, OTHER_PRODUCT: OTHER}

    def get_product(business_id, product_id):
        return {"id": product_id} if owned.get(product_id) == business_id else None

    def save(business_id, product_id, user_id, choices):
        now = datetime.now(timezone.utc)
        for row in rows:
            if (row["_business"], row["product_id"], row["status"]) == (business_id, product_id, "waiting"):
                row.update(choices=choices, _by=user_id, updated_at=now)
                return _shown(row)
        row = {"id": str(uuid.uuid4()), "product_id": product_id, "choices": choices,
               "status": "waiting", "created_at": now, "updated_at": now,
               "_business": business_id, "_by": user_id}
        rows.append(row)
        return _shown(row)

    def list_for(business_id, product_id):
        mine = [r for r in rows if r["_business"] == business_id and r["product_id"] == product_id]
        return [_shown(r) for r in sorted(mine, key=lambda r: r["created_at"], reverse=True)]

    monkeypatch.setattr(products, "get", get_product)
    monkeypatch.setattr(listing_requests, "save", save)
    monkeypatch.setattr(listing_requests, "list_for", list_for)
    return rows


def _shown(row: dict) -> dict:
    return {k: v for k, v in row.items() if not k.startswith("_")}


@pytest.fixture
def client(table) -> TestClient:
    overrides = app_module.app.dependency_overrides
    overrides[app_module.current_business] = lambda: WREN
    overrides[app_module.current_user] = lambda: {"id": OWNER, "email": "owner@example.com"}
    yield TestClient(app_module.app)
    overrides.clear()


def save(client, choices, product=WREN_PRODUCT):
    return client.put(f"/api/products/{product}/listing-requests/waiting", json=choices)


# --- Saving the choices -------------------------------------------------------------------

def test_nothing_is_asked_for_at_first(client):
    r = client.get(f"/api/products/{WREN_PRODUCT}/listing-requests")
    assert r.status_code == 200 and r.json() == {"requests": []}


def test_every_choice_is_kept_as_a_waiting_request(client, table):
    r = save(client, EVERYTHING)
    assert r.status_code == 200, r.text
    saved = r.json()
    assert saved["status"] == "waiting" and saved["product_id"] == WREN_PRODUCT
    assert saved["choices"]["offer"] == EVERYTHING["offer"]
    assert saved["choices"]["reel"] == {**EVERYTHING["reel"], "seconds": 6, "aspect_ratio": "9:16"}
    instagram = saved["choices"]["pictures"][1]
    assert instagram == {"platform": "instagram", "same_as_instagram": False,
                         "templates": ["hero_poster", "sale_post"], "note": "", "logo": True}
    assert table[0]["_by"] == OWNER                         # who made the choices
    # The list adds the credits making them would use: 3 pictures and a 6-second reel.
    listed = client.get(f"/api/products/{WREN_PRODUCT}/listing-requests").json()["requests"]
    assert listed == [{**saved, "credits": {"pictures": 3, "reel_seconds": 6}}]


def test_saving_again_replaces_the_waiting_request(client, table):
    first = save(client, EVERYTHING).json()
    second = save(client, {"pictures": [{"platform": "profile"}]}).json()
    assert second["id"] == first["id"] and len(table) == 1
    assert second["choices"]["pictures"] == [{"platform": "profile", "same_as_instagram": False,
                                              "templates": [], "note": "", "logo": False}]
    assert second["choices"]["reel"] is None and second["choices"]["offer"] is None


def test_only_a_reel_is_fine(client):
    r = save(client, {"reel": {}})
    assert r.status_code == 200, r.text
    assert r.json()["choices"]["pictures"] == []
    assert r.json()["choices"]["reel"] == {"templates": [], "note": "", "logo": False,
                                           "seconds": 6, "aspect_ratio": "9:16"}


@pytest.mark.parametrize("reel", [{"seconds": 10, "aspect_ratio": "16:9"}, {"seconds": 5, "aspect_ratio": "1:1"}])
def test_the_reels_length_and_shape_can_be_chosen(client, reel):
    r = save(client, {"reel": reel})
    assert r.status_code == 200, r.text
    assert {k: r.json()["choices"]["reel"][k] for k in reel} == reel


@pytest.mark.parametrize("reel", [{"seconds": 7}, {"seconds": 30}, {"aspect_ratio": "4:5"}])
def test_other_reel_lengths_and_shapes_are_refused(client, reel):
    assert save(client, {"reel": reel}).status_code == 422


def test_notes_are_trimmed(client):
    r = save(client, {"pictures": [{"platform": "instagram", "note": "  Warm morning light  "}]})
    assert r.json()["choices"]["pictures"][0]["note"] == "Warm morning light"


def test_facebook_same_as_instagram_keeps_nothing_of_its_own(client):
    r = save(client, {"pictures": [
        {"platform": "instagram"},
        {"platform": "facebook", "same_as_instagram": True, "templates": ["sale_post"],
         "note": "ignored", "logo": True},
    ]})
    assert r.status_code == 200, r.text
    assert r.json()["choices"]["pictures"][1] == {"platform": "facebook", "same_as_instagram": True,
                                                  "templates": [], "note": "", "logo": False}


def test_a_look_from_the_gallery_can_be_chosen(client):
    r = save(client, {"pictures": [{"platform": "instagram", "templates": ["golden_hour", "neon_night"]}],
                      "reel": {"templates": ["sparkle_lights"]}})
    assert r.status_code == 200, r.text


# --- Refused ------------------------------------------------------------------------------

@pytest.mark.parametrize("choices", [
    {},                                                                     # nothing at all
    {"pictures": [], "reel": None},
    {"pictures": [{"platform": "shopify"}]},                                # not a place yet
    {"pictures": [{"platform": "instagram"}, {"platform": "instagram"}]},   # twice
    {"pictures": [{"platform": "profile", "templates": ["a", "b"]}]},       # profile: one at most
    {"pictures": [{"platform": "instagram", "templates": ["a", "b", "c", "d"]}]},
    {"pictures": [{"platform": "instagram", "templates": ["hero_poster", "hero_poster"]}]},
    {"pictures": [{"platform": "instagram", "templates": ["Hero Poster!"]}]},   # not an id
    {"pictures": [{"platform": "instagram", "templates": ["no_such_look"]}]},   # not in the catalogue
    {"pictures": [{"platform": "instagram", "templates": ["clean_studio"]}]},   # a profile look
    {"pictures": [{"platform": "profile", "templates": ["hero_poster"]}]},      # a post look
    {"reel": {"templates": ["golden_hour"]}},                                   # a picture look
    {"pictures": [{"platform": "facebook", "same_as_instagram": True}]},   # no Instagram
    {"pictures": [{"platform": "instagram", "same_as_instagram": True}]},
    {"pictures": [{"platform": "instagram", "note": "x" * 501}]},
    {"reel": {"templates": ["slow_push_in", "float"]}},                     # one reel style
    {"reel": {}, "offer": {"text": "20% off", "confirmed": False}},          # not confirmed real
    {"reel": {}, "offer": {"text": "   ", "confirmed": True}},
    {"reel": {}, "offer": {"text": "x" * 121, "confirmed": True}},
    {"reel": {}, "colour": "red"},                                          # unknown choice
])
def test_choices_that_dont_make_sense_are_refused(client, table, choices):
    assert save(client, choices).status_code == 422
    assert table == []


def test_another_business_product_is_not_found(client, table):
    r = save(client, EVERYTHING, product=OTHER_PRODUCT)
    assert r.status_code == 404 and r.json()["detail"] == app_module.NO_SUCH_PRODUCT
    assert client.get(f"/api/products/{OTHER_PRODUCT}/listing-requests").status_code == 404
    assert table == []


def test_a_product_that_doesnt_exist_is_not_found(client):
    assert save(client, EVERYTHING, product=str(uuid.uuid4())).status_code == 404


def test_logged_out_is_refused():
    r = TestClient(app_module.app).put(f"/api/products/{WREN_PRODUCT}/listing-requests/waiting",
                                       json=EVERYTHING)
    assert r.status_code in (401, 403)

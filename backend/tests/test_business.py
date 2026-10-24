"""Business set-up: /api/business, and current_business() for the features that need it.

The logged-in person is FAKED (FastAPI's dependency_overrides stands in for login, which
test_login.py tests), and so is the database: `table` stands in for businesses.py's two
functions, so the SQL in businesses.py and migrations/001 is NOT run by these tests. It is
checked by hand against the development database.
"""

from __future__ import annotations

import uuid

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

import app as app_module
import businesses
import config

PRIYA = {"id": "11111111-1111-1111-1111-111111111111", "email": "priya@example.com", "name": "Priya"}
SAM = {"id": "22222222-2222-2222-2222-222222222222", "email": "sam@example.com", "name": "Sam"}
GOOD = {"name": "Bean There Café", "category": "cafes_restaurants"}


@pytest.fixture
def table(monkeypatch) -> dict:
    """A fake of the two tables: {user_id: business}."""
    rows: dict[str, dict] = {}

    def create(user_id, name, category):
        if user_id in rows:
            raise businesses.AlreadySetUp
        rows[user_id] = {"id": str(uuid.uuid4()), "name": name, "category": category}
        return rows[user_id]

    monkeypatch.setattr(businesses, "for_user", lambda user_id: rows.get(user_id))
    monkeypatch.setattr(businesses, "create", create)
    return rows


@pytest.fixture
def logged_in():
    """Log someone in for a test: logged_in(PRIYA). Undone after the test."""
    def as_(person):
        app_module.app.dependency_overrides[app_module.current_user] = lambda: person
    yield as_
    app_module.app.dependency_overrides.clear()


@pytest.fixture
def client(table, logged_in) -> TestClient:
    logged_in(PRIYA)
    return TestClient(app_module.app)


# --- Setting it up -------------------------------------------------------------------------

def test_before_set_up_there_is_no_business(client):
    r = client.get("/api/business")
    assert r.status_code == 404
    assert r.json()["detail"] == app_module.NOT_SET_UP


def test_setting_up_a_business(client, table):
    r = client.post("/api/business", json=GOOD)
    assert r.status_code == 201
    made = r.json()
    assert made["name"] == "Bean There Café" and made["category"] == "cafes_restaurants"
    assert client.get("/api/business").json() == made
    assert table[PRIYA["id"]] == made


def test_the_name_is_trimmed(client):
    r = client.post("/api/business", json={**GOOD, "name": "  Bean There Café  "})
    assert r.json()["name"] == "Bean There Café"


def test_a_person_sets_up_only_one_business(client):
    client.post("/api/business", json=GOOD)
    r = client.post("/api/business", json={**GOOD, "name": "Second Shop"})
    assert r.status_code == 409
    assert client.get("/api/business").json()["name"] == "Bean There Café"


@pytest.mark.parametrize("change", [
    {"name": ""}, {"name": "   "}, {"name": "x" * 101},
    {"category": "space_travel"}, {"category": ""}])
def test_bad_details_are_refused(client, table, change):
    assert client.post("/api/business", json={**GOOD, **change}).status_code == 422
    assert table == {}


@pytest.mark.parametrize("category", list(businesses.CATEGORIES))
def test_every_listed_kind_of_business_is_accepted(client, category):
    assert client.post("/api/business", json={**GOOD, "category": category}).status_code == 201


# --- Who sees what --------------------------------------------------------------------------

def test_each_person_sees_only_their_own_business(client, logged_in):
    client.post("/api/business", json=GOOD)
    logged_in(SAM)
    assert client.get("/api/business").status_code == 404


def test_nobody_logged_in_is_refused(table):
    client = TestClient(app_module.app)          # no fake login: the real check, no cookie
    assert client.get("/api/business").status_code == 401
    assert client.post("/api/business", json=GOOD).status_code == 401
    assert table == {}


# --- current_business(): what linked accounts and products will use --------------------------

def test_current_business_is_the_persons_business(client):
    made = client.post("/api/business", json=GOOD).json()
    assert app_module.current_business(PRIYA) == made["id"]


def test_current_business_refuses_before_set_up(table):
    with pytest.raises(HTTPException) as caught:
        app_module.current_business(PRIYA)
    assert caught.value.status_code == 409


# --- Not set up on this server, and the page ---------------------------------------------------

def test_without_a_database_the_server_says_so(client, monkeypatch, table):
    monkeypatch.setattr(config, "DATABASE_URL", "")
    assert client.post("/api/business", json=GOOD).status_code == 503
    assert table == {}


def test_the_setup_page_is_served(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<!doctype html><title>FIGGO</title>")
    monkeypatch.setattr(app_module, "FRONTEND", tmp_path)
    assert TestClient(app_module.app).get("/setup").status_code == 200

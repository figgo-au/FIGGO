"""DELETE /api/products/{id}: the product and its files go; not while something is busy."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app as app_module
import config
import products
import storage

BIZ = "8c1d6f3e-1a2b-4c3d-9e8f-000000000001"
PRODUCT = "11111111-2222-4333-8444-555555555555"


@pytest.fixture
def client(monkeypatch):
    removed: list[str] = []
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
    monkeypatch.setattr(storage, "remove", removed.append)
    overrides = app_module.app.dependency_overrides
    overrides[app_module.current_business] = lambda: BIZ
    yield TestClient(app_module.app), removed
    overrides.clear()


def test_deleting_removes_the_products_files(client, monkeypatch):
    c, removed = client
    calls = []
    monkeypatch.setattr(products, "delete", lambda b, p: calls.append((b, p)) or ["a.jpg", "b.mp4"])
    r = c.delete(f"/api/products/{PRODUCT}")
    assert r.status_code == 200 and calls == [(BIZ, PRODUCT)] and removed == ["a.jpg", "b.mp4"]


def test_not_while_something_is_being_made_or_posted(client, monkeypatch):
    c, removed = client
    monkeypatch.setattr(products, "delete", lambda b, p: products.BUSY)
    r = c.delete(f"/api/products/{PRODUCT}")
    assert r.status_code == 409 and "being made or posted" in r.json()["detail"] and removed == []


def test_another_businesss_product_is_not_found(client, monkeypatch):
    c, _ = client
    monkeypatch.setattr(products, "delete", lambda b, p: None)
    assert c.delete(f"/api/products/{PRODUCT}").status_code == 404

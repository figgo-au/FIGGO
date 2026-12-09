"""The server's health check, and how it hands out the built front end.

Each test builds a fake front end in a temporary folder, so they run without Node and
without anyone having run `npm run build`.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app as app_module


@pytest.fixture
def client() -> TestClient:
    return TestClient(app_module.app)


@pytest.fixture
def no_build(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "FRONTEND", tmp_path / "missing-dist")


@pytest.fixture
def built(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>FIGGO</title><div id=root></div>")
    (dist / "assets" / "index-abc123.js").write_text("console.log('app')")
    (tmp_path / "secret.txt").write_text("outside the build")
    monkeypatch.setattr(app_module, "FRONTEND", dist)
    return dist


# --- the API ------------------------------------------------------------------------------

def test_health_says_the_server_is_up(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "app": "FIGGO"}


def test_a_mistyped_api_path_is_a_404_not_a_web_page(client, built):
    r = client.get("/api/no-such-thing")
    assert r.status_code == 404
    assert "<title>" not in r.text


# --- pages, with a build ------------------------------------------------------------------

def test_the_home_page_is_served_and_never_cached_stale(client, built):
    r = client.get("/")
    assert r.status_code == 200
    assert "<title>FIGGO</title>" in r.text
    assert r.headers["cache-control"] == "no-cache"   # a new build shows on the next load


def test_hashed_assets_are_served_and_cached_for_good(client, built):
    r = client.get("/assets/index-abc123.js")
    assert r.status_code == 200
    assert "immutable" in r.headers["cache-control"]


def test_a_missing_asset_is_a_404(client, built):
    assert client.get("/assets/missing.js").status_code == 404


@pytest.mark.parametrize("path", [
    "/assets/..%2F..%2Fsecret.txt",                 # two folders up: out of the build
    "/assets/%2E%2E%2F%2E%2E%2Fsecret.txt",         # the same, with the dots encoded too
    "/assets/..%2Findex.html",                      # one up: in the build, but not an asset
])
def test_an_asset_path_cannot_climb_out_of_the_assets_folder(client, built, path):
    # Each of these returns a file without the check in app_asset (tried 17 Oct).
    r = client.get(path)
    assert r.status_code == 404
    assert "outside the build" not in r.text and "<title>" not in r.text


@pytest.mark.parametrize("path", ["/insights", "/insights/instagram", "/insights/facebook"])
def test_the_insights_pages_are_served(client, built, path):
    r = client.get(path)
    assert r.status_code == 200
    assert "<title>FIGGO</title>" in r.text


def test_an_unknown_insights_page_is_a_404(client, built):
    assert client.get("/insights/tiktok").status_code == 404


# "Products" became "Listings" on screen (8 Dec 2026). The new addresses open the app, and
# so do the old ones, so links saved before then still work (the app moves them along).
@pytest.mark.parametrize("path", [
    "/listings", "/listings/new", "/listings/abc", "/listings/abc/edit", "/listings/abc/create",
    "/listings/abc/posts/new",
    "/products", "/products/new", "/products/abc", "/products/abc/edit", "/products/abc/create",
    "/products/abc/posts/new",
])
def test_the_listings_pages_are_served_at_the_new_and_old_addresses(client, built, path):
    r = client.get(path)
    assert r.status_code == 200
    assert "<title>FIGGO</title>" in r.text


def test_an_unknown_listings_page_is_a_404(client, built):
    assert client.get("/listings/abc/nope").status_code == 404


# Home is the first screen after log-in (9 Dec 2026), opened straight from a link too.
def test_the_home_screen_is_served(client, built):
    r = client.get("/home")
    assert r.status_code == 200
    assert "<title>FIGGO</title>" in r.text


# Campaigns (a preview, 9 Dec 2026) opens straight from a link too.
def test_the_campaigns_screen_is_served(client, built):
    r = client.get("/campaigns")
    assert r.status_code == 200
    assert "<title>FIGGO</title>" in r.text


# The Loss Calculator has its own public page (9 Dec 2026), opened straight from a link.
def test_the_loss_calculator_page_is_served(client, built):
    r = client.get("/loss-calculator")
    assert r.status_code == 200
    assert "<title>FIGGO</title>" in r.text


def test_an_unknown_page_is_a_404(client, built):
    assert client.get("/no-such-page").status_code == 404


# --- pages, without a build -----------------------------------------------------------------

def test_without_a_build_the_home_page_says_what_to_do(client, no_build):
    r = client.get("/")
    assert r.status_code == 503
    assert "npm run build" in r.json()["detail"]

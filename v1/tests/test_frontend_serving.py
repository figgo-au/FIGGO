"""How the server hands out the web front end.

The rebuilt front end (v1/frontend, built into frontend/dist) is served when it has been
built; otherwise the classic single-file app in web/ is, so a checkout without Node still
has a working UI. Its pages and static files are public, since the app has to load before
anyone can sign in, while everything under /api stays behind a session.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app as app_module
import auth
import config

SECRET = "test-secret-long-enough-for-hs256-in-tests"


@pytest.fixture
def no_build(tmp_path, monkeypatch):
    monkeypatch.setattr(app_module, "FRONTEND", tmp_path / "missing-dist")


@pytest.fixture
def built(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>new app</title><div id=root></div>")
    (dist / "assets" / "index-abc123.js").write_text("console.log('app')")
    (dist / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("outside the build")
    monkeypatch.setattr(app_module, "FRONTEND", dist)
    return dist


@pytest.fixture
def auth_on(monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_JWT_SECRET", SECRET)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "anon-key")


def classic_html() -> bytes:
    return (app_module.WEB / "index.html").read_bytes()


# --- without a build: the classic app, exactly as before -----------------------------------

def test_without_a_build_the_classic_app_is_served_at_the_root(no_build):
    client = TestClient(app_module.app)
    assert client.get("/").content == classic_html()


def test_without_a_build_new_app_pages_send_you_to_the_classic_app(no_build):
    client = TestClient(app_module.app)
    r = client.get("/app/calendar", follow_redirects=False)
    assert r.status_code in (302, 307)
    assert r.headers["location"] == "/"


# --- with a build: the new app ---------------------------------------------------------------

@pytest.mark.parametrize("path", ["/", "/about", "/loss-calculator", "/login", "/signup", "/onboarding", "/forgot-password", "/reset-password", "/app",
                                  "/app/calendar", "/app/campaign", "/app/business"])
def test_every_page_of_the_new_app_gets_its_html(built, path):
    r = TestClient(app_module.app).get(path)
    assert r.status_code == 200
    assert "new app" in r.text
    assert r.headers["cache-control"] == "no-cache"   # a deploy shows on the next load


def test_the_classic_app_stays_reachable(built):
    assert TestClient(app_module.app).get("/classic").content == classic_html()


def test_hashed_assets_are_served_and_cached_for_good(built):
    r = TestClient(app_module.app).get("/assets/index-abc123.js")
    assert r.status_code == 200
    assert "immutable" in r.headers["cache-control"]


def test_the_icon_answers_at_both_names(built):
    client = TestClient(app_module.app)
    for path in ("/favicon.svg", "/favicon.ico"):
        r = client.get(path)
        assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")


def test_an_asset_path_cannot_climb_out_of_the_build(built):
    client = TestClient(app_module.app)
    assert client.get("/assets/..%2F..%2Fsecret.txt").status_code == 404
    assert client.get("/assets/missing.js").status_code == 404


def test_a_mistyped_api_path_is_still_a_404_not_a_web_page(built):
    assert TestClient(app_module.app).get("/api/no-such-thing").status_code == 404


# --- with accounts on: pages public, data private ---------------------------------------------

def test_signed_out_visitors_get_the_app_but_not_the_data(built, auth_on):
    with TestClient(app_module.app) as client:
        assert client.get("/app/calendar").status_code == 200
        assert client.get("/assets/index-abc123.js").status_code == 200
        assert client.get("/login").status_code == 200
        assert client.get("/api/campaigns").status_code == 401
        assert client.get("/media/pst_x.jpg").status_code == 401


def test_only_named_pages_and_prefixes_are_public():
    assert auth.is_public("/app/anything/deep")
    assert auth.is_public("/assets/index-abc123.js")
    assert not auth.is_public("/application")        # a prefix needs its slash
    assert not auth.is_public("/api/campaigns")
    assert not auth.is_public("/apps")
    assert not auth.is_public("/media/pst_x.jpg")

"""The website widget: the chat bubble a business pastes into its own site.

What has to hold: it only works on the sites the owner listed (the browser is told so in
the chat page's frame-ancestors, and the script stays hidden elsewhere); every other page
of the app refuses to be framed at all; a chat or enquiry from the widget is filed as from
the business's website, with the page and ad tags it came from; and nothing in the script
can be turned into markup by a crafted setting.
"""

from __future__ import annotations

import json
import re

import pytest
from fastapi.testclient import TestClient

import config
from core import claude
from crm import capture, settings
from crm.repo import JsonRepo
from crm.tables import ACTIVITIES, CAPTURE_PAGES, CONTACTS, NOTIFICATIONS
from tests.conftest import FakeClaude, response, text

DEMO = "demo-wren-co"
SLUG = "wren-co-property"


@pytest.fixture
def repo():
    """The demo business, with its settings row made (as it is for any real business by the
    time it has a widget): its public slug only resolves once that row exists."""
    r = JsonRepo(DEMO)
    settings.get(r)
    return r


@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


@pytest.fixture
def built(tmp_path, monkeypatch):
    """A front-end build to serve, so /c/<slug> returns a page (it 404s without one)."""
    import app as app_module
    dist = tmp_path / "dist"
    dist.mkdir()
    (dist / "index.html").write_text("<!doctype html><title>new app</title><div id=root></div>")
    monkeypatch.setattr(app_module, "FRONTEND", dist)
    return dist


def turn_on(repo, domains=("example.com.au",), **extra):
    return settings.update(repo, {"widget": {"enabled": True, "allowed_domains": list(domains), **extra}})


def script_config(body: str) -> dict:
    m = re.search(r"var CFG = (\{.*?\});\n", body)
    assert m, "the script should carry its settings"
    return json.loads(m.group(1))


# --- settings ---------------------------------------------------------------------------------

def test_the_widget_is_off_until_switched_on_with_a_site(repo):
    conf = settings.get(repo)
    assert conf["widget"] == {"enabled": False, "allowed_domains": [], "label": "Chat with us", "position": "right",
                              "feed": {"enabled": False, "count": 6, "title": "Latest from us"}}
    assert not settings.widget_live(conf)
    assert not settings.widget_live(settings.update(repo, {"widget": {"enabled": True}}))   # no site listed yet
    assert settings.widget_live(turn_on(repo))


@pytest.mark.parametrize("raw, clean", [
    ("example.com.au", "example.com.au"),
    ("https://www.Example.com.au/contact-us?x=1", "www.example.com.au"),
    ("http://shop.example.com:8080/", "shop.example.com"),
    ("  EXAMPLE.COM.  ", "example.com"),
    ("localhost", "localhost"),
])
def test_site_addresses_are_cleaned_to_a_host(raw, clean):
    assert settings.clean_domain(raw) == clean


@pytest.mark.parametrize("bad", ["*.example.com", "example", "exa mple.com", "javascript:alert(1)", "-bad-.com", "", "a" * 300 + ".com"])
def test_anything_that_is_not_a_site_address_is_refused(bad):
    with pytest.raises(ValueError):
        settings.clean_domain(bad)


def test_the_saved_list_is_cleaned_deduplicated_and_capped(repo):
    conf = settings.update(repo, {"widget": {"allowed_domains": ["https://Example.com/", "example.com", "shop.example.com", ""]}})
    assert conf["widget"]["allowed_domains"] == ["example.com", "shop.example.com"]
    with pytest.raises(ValueError, match="at most"):
        settings.update(repo, {"widget": {"allowed_domains": [f"site{i}.com" for i in range(11)]}})
    for bad in ({"label": ""}, {"label": "x" * 41}, {"label": "<b>hi</b>"}, {"position": "top"},
                {"enabled": "yes"}, {"colour": "red"}, {"allowed_domains": "example.com"}):
        with pytest.raises(ValueError):
            settings.update(repo, {"widget": bad})


def test_www_and_bare_domain_come_together(repo):
    conf = turn_on(repo, ["example.com.au", "www.shop.com", "localhost"])
    assert settings.widget_hosts(conf) == ["example.com.au", "www.example.com.au", "www.shop.com", "shop.com", "localhost"]


# --- the script -------------------------------------------------------------------------------

def test_the_script_carries_this_business_settings(client, repo):
    turn_on(repo, ["example.com.au"], label="Ask us anything", position="left")
    r = client.get(f"/widget/{SLUG}.js")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("application/javascript")
    assert r.headers["x-content-type-options"] == "nosniff"
    cfg = script_config(r.text)
    assert cfg["chat"] == SLUG and cfg["label"] == "Ask us anything" and cfg["position"] == "left"
    assert cfg["hosts"] == ["example.com.au", "www.example.com.au"]
    assert cfg["app"].startswith("http") and cfg["business"]
    page = JsonRepo(DEMO).list(CAPTURE_PAGES, {"kind": "site_widget"})
    assert len(page) == 1 and cfg["page"] == page[0]["slug"]
    client.get(f"/widget/{SLUG}.js")
    assert len(JsonRepo(DEMO).list(CAPTURE_PAGES, {"kind": "site_widget"})) == 1     # made once


def test_the_script_uses_the_public_address_when_one_is_set(client, repo, monkeypatch):
    monkeypatch.setattr(config, "APP_URL", "https://app.caretide.example")
    turn_on(repo)
    assert script_config(client.get(f"/widget/{SLUG}.js").text)["app"] == "https://app.caretide.example"


def test_a_switched_off_or_unknown_widget_does_nothing(client, repo):
    off = client.get(f"/widget/{SLUG}.js")
    assert off.status_code == 200 and "switched off" in off.text and "CFG" not in off.text
    assert client.get("/widget/no-such-business.js").status_code == 404
    assert not JsonRepo(DEMO).list(CAPTURE_PAGES, {"kind": "site_widget"})            # nothing made for an off widget


def test_no_setting_can_break_out_of_the_script(client, repo, monkeypatch):
    turn_on(repo)
    from business import profile
    real = profile.get_profile

    def sneaky(bid=None):
        return {**real(bid), "name": "</script><script>alert(1)</script>"}
    monkeypatch.setattr("routers.public.get_profile", sneaky)
    body = client.get(f"/widget/{SLUG}.js").text
    assert "</script>" not in body and "<script>" not in body
    assert script_config(body)["business"] == "</script><script>alert(1)</script>"   # same text, safely escaped


# --- who may frame what -----------------------------------------------------------------------

def test_the_chat_page_may_be_framed_only_by_the_listed_sites(client, repo, built):
    off = client.get(f"/c/{SLUG}")
    assert off.headers["content-security-policy"] == "frame-ancestors 'self'"
    assert "x-frame-options" not in off.headers
    turn_on(repo, ["example.com.au"])
    on = client.get(f"/c/{SLUG}").headers["content-security-policy"]
    assert on == ("frame-ancestors 'self' https://example.com.au http://example.com.au "
                  "https://www.example.com.au http://www.example.com.au")


def test_every_other_page_refuses_to_be_framed(client, repo, built):
    turn_on(repo)
    for path in ("/", "/app", "/app/contacts", "/api/health", "/r/anything", "/l/anything", f"/widget/{SLUG}.js",
                 f"/pub/chat/{SLUG}"):
        r = client.get(path)
        assert r.headers["content-security-policy"] == "frame-ancestors 'none'", path
        assert r.headers["x-frame-options"] == "DENY", path


def test_streamed_responses_still_stream_with_the_header(client):
    """The guard only touches opening headers, so server-sent events keep working."""
    from fastapi import FastAPI
    from fastapi.responses import StreamingResponse
    from core.security_headers import FrameGuard
    mini = FastAPI()
    mini.add_middleware(FrameGuard)

    @mini.get("/stream")
    def stream():
        return StreamingResponse((f"data: {i}\n\n" for i in range(3)), media_type="text/event-stream")
    r = TestClient(mini).get("/stream")
    assert r.text == "data: 0\n\ndata: 1\n\ndata: 2\n\n" and r.headers["x-frame-options"] == "DENY"


# --- what a visitor does through it -----------------------------------------------------------

def test_a_chat_from_the_widget_is_filed_as_from_the_website(client, repo):
    claude.set_client(FakeClaude(response(text("Hi! How can I help?")), response(text("Hello again"))))
    utm = {"utm_source": "google", "gclid": "abc", "ref": "https://example.com.au/contact", "evil": "x"}
    r = client.post(f"/pub/chat/{SLUG}/messages", json={"text": "Hi there", "via": "widget", "utm": utm})
    assert r.status_code == 200
    c = JsonRepo(DEMO).list(CONTACTS, {"source": "website_widget"})
    assert len(c) == 1
    assert c[0]["source_ref"] == {"utm_source": "google", "gclid": "abc", "ref": "https://example.com.au/contact"}
    plain = client.post(f"/pub/chat/{SLUG}/messages", json={"text": "Hi from the link"})
    assert plain.status_code == 200 and JsonRepo(DEMO).count(CONTACTS, {"source": "web_chat"}) == 1


def test_only_the_widget_marker_is_accepted(client):
    assert client.post(f"/pub/chat/{SLUG}/messages", json={"text": "Hi", "via": "somewhere"}).status_code == 422


def test_an_enquiry_from_the_widget_reaches_the_team(client, repo):
    turn_on(repo)
    page = script_config(client.get(f"/widget/{SLUG}.js").text)["page"]
    info = client.get(f"/pub/pages/{page}").json()
    assert info["kind"] == "site_widget" and info["chat_slug"] == SLUG and "reels" not in info
    assert client.post(f"/pub/pages/{page}/events", json={"kind": "view", "visitor": "v1"}).json()["ok"]
    r = client.post(f"/pub/pages/{page}/leads", json={"name": "Site Lead", "phone": "0491 570 156", "message": "Do you do weekends?",
                                                       "consent": True, "utm": {"ref": "https://example.com.au/"}})
    assert r.status_code == 200
    db = JsonRepo(DEMO)
    lead = db.list(CONTACTS, {"source": "website_widget"})[0]
    assert lead["name"] == "Site Lead" and lead["marketing_consent"] and lead["consent_source"] == "website_widget"
    assert lead["source_ref"]["ref"] == "https://example.com.au/"
    act = db.list(ACTIVITIES, {"contact_id": lead["id"], "kind": "lead_captured"})[0]
    assert act["summary"] == "Enquired from your website: “Do you do weekends?”"
    assert db.list(NOTIFICATIONS, {"kind": "lead_captured"})[0]["title"] == "New enquiry: Site Lead"
    stats = capture.stats(db, db.list(CAPTURE_PAGES, {"kind": "site_widget"})[0]["id"])
    assert stats["view"] == 1 and stats["submit"] == 1


def test_the_widget_spam_trap_and_contact_rule_still_apply(client, repo):
    turn_on(repo)
    page = script_config(client.get(f"/widget/{SLUG}.js").text)["page"]
    assert client.post(f"/pub/pages/{page}/leads", json={"name": "Bot", "phone": "0491 570 156", "website": "spam"}).status_code == 400
    assert client.post(f"/pub/pages/{page}/leads", json={"name": "No way to reach"}).status_code == 400


def test_the_owner_sees_the_snippet_and_the_numbers(client, repo):
    links = client.get("/api/links").json()["widget"]
    assert links["snippet"] == f'<script src="{links["script"]}" async></script>'
    assert links["script"].endswith(f"/widget/{SLUG}.js")
    assert links["live"] is False and links["stats"] is None and links["page"] is None
    turn_on(repo)
    client.get(f"/widget/{SLUG}.js")
    links = client.get("/api/links").json()["widget"]
    assert links["live"] and links["hosts"] == ["example.com.au", "www.example.com.au"]
    assert links["stats"]["view"] == 0 and links["page"]


def test_signed_out_visitors_can_load_the_script_with_accounts_on(client, repo, monkeypatch):
    turn_on(repo)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setattr(config, "SUPABASE_JWT_SECRET", "x" * 40)
    assert client.get(f"/widget/{SLUG}.js").status_code == 200
    assert client.get("/api/links").status_code == 401          # the owner's side still needs a session

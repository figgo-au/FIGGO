"""Lead capture from a reel's page and the link-in-bio hub, as a visitor with no account."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import config
from crm import capture
from crm.repo import JsonRepo
from crm.tables import CAPTURE_PAGES, CONTACTS, NOTIFICATIONS

DEMO = "demo-wren-co"


def stored_post(isolated, tmp_path, pid="pst_cap1", status="scheduled") -> dict:
    img = tmp_path / f"{pid}.jpg"
    Image.new("RGB", (400, 500), (120, 140, 160)).save(img)
    post = {"id": pid, "business_id": DEMO, "campaign_id": "cmp_cap", "day": 1, "scheduled_at": "2026-09-23T08:00:00+00:00",
            "timezone": "Australia/Sydney", "angle": "Open home Saturday", "platforms": ["instagram"],
            "instagram_caption": "Open home Saturday at 14 Cameron St.", "facebook_post": "", "google_business_post": "",
            "hashtags": ["#a", "#b", "#c"], "image_headline": "Open home", "image_brief": "", "rationale": "",
            "media_path": str(img), "status": status, "attempts": 0, "results": {}, "error": None,
            "approved_at": None, "source": "customer", "creative": {}}
    isolated.store.save_campaign({"id": "cmp_cap", "business_id": DEMO, "campaign_type": "open_home", "title": "t",
                                  "goal": "", "summary": "", "prompt": "", "created_at": post["scheduled_at"],
                                  "post_ids": [pid], "source": "customer"}, [post])
    return post


@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


@pytest.fixture
def accounts_on(monkeypatch):
    """Turn accounts on after the owner's set-up calls, so the visitor really has no session."""
    def on():
        monkeypatch.setattr(config, "SUPABASE_URL", "https://project.supabase.co")
        monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "anon-key")
        monkeypatch.setattr(config, "SUPABASE_JWT_SECRET", "x" * 40)
    return on


def test_a_reel_page_turns_a_viewer_into_a_lead(client, isolated, tmp_path, accounts_on):
    stored_post(isolated, tmp_path)
    page = client.post("/api/posts/pst_cap1/capture-page").json()
    assert page["url"].endswith(f"/r/{page['slug']}") and page["slug"].startswith("wren-co-property-")
    assert client.post("/api/posts/pst_cap1/capture-page").json()["id"] == page["id"]     # one per post
    accounts_on()
    info = client.get(f"/pub/pages/{page['slug']}").json()
    assert info["kind"] == "reel" and info["caption"].startswith("Open home") and info["has_image"] and not info["has_video"]
    assert info["question"].startswith("Interested?") and info["delay_seconds"] == 6
    assert client.get(f"/pub/pages/{page['slug']}/media/image.jpg").status_code == 200
    assert client.get(f"/pub/pages/{page['slug']}/media/video.mp4").status_code == 404
    assert client.post(f"/pub/pages/{page['slug']}/events", json={"kind": "view", "visitor": "v1"}).json() == {"ok": True}
    r = client.post(f"/pub/pages/{page['slug']}/leads", json={
        "name": "Nina Patel", "phone": "0491 570 144", "message": "Is parking easy?", "consent": True,
        "visitor": "v1", "utm": {"utm_source": "instagram", "utm_medium": "bio", "evil": "x"}})
    assert r.status_code == 200, r.text
    repo = JsonRepo(DEMO)
    lead = repo.list(CONTACTS, {"source": "reel_popup"})[0]
    assert lead["name"] == "Nina Patel" and lead["phone_e164"] == "+61491570144" and lead["marketing_consent"]
    assert lead["source_ref"] == {"page_id": page["id"], "post_id": "pst_cap1", "utm_source": "instagram", "utm_medium": "bio"}
    assert repo.list(NOTIFICATIONS)[0]["title"] == "New enquiry: Nina Patel"
    assert capture.stats(repo, page["id"]) == {"view": 1, "popup": 0, "submit": 1, "chat_click": 0, "call_click": 0, "conversion": 1.0}


def test_bad_or_spammy_submissions_are_refused(client, isolated, tmp_path):
    stored_post(isolated, tmp_path)
    slug = client.post("/api/posts/pst_cap1/capture-page").json()["slug"]
    url = f"/pub/pages/{slug}/leads"
    assert client.post(url, json={"name": "No details"}).status_code == 400
    assert client.post(url, json={"name": "Bad", "phone": "12"}).status_code == 400
    assert client.post(url, json={"name": "Bot", "phone": "0491 570 145", "website": "x"}).status_code == 400
    from core import ratelimit
    ratelimit.reset()                     # failed attempts count too; start the window fresh
    codes = [client.post(url, json={"name": f"P{i}", "email": f"p{i}@example.com"}).status_code for i in range(9)]
    assert codes[:8] == [200] * 8 and codes[8] == 429
    assert client.post(f"/pub/pages/{slug}/events", json={"kind": "submit"}).status_code == 400   # only the server records a submit


def test_a_switched_off_or_unknown_page_is_gone(client, isolated, tmp_path):
    stored_post(isolated, tmp_path)
    page = client.post("/api/posts/pst_cap1/capture-page").json()
    client.patch(f"/api/capture-pages/{page['id']}", json={"active": False})
    assert client.get(f"/pub/pages/{page['slug']}").status_code == 404
    assert client.post(f"/pub/pages/{page['slug']}/leads", json={"phone": "0491 570 146"}).status_code == 404
    assert client.get("/pub/pages/nobody-here").status_code == 404


def test_the_link_in_bio_hub_lists_live_reels_only(client, isolated, tmp_path):
    stored_post(isolated, tmp_path, "pst_live", status="published")
    stored_post(isolated, tmp_path, "pst_draft", status="awaiting_approval")
    client.post("/api/posts/pst_live/capture-page")
    client.post("/api/posts/pst_draft/capture-page")
    links = client.get("/api/links").json()
    assert links["hub"].endswith("/l/wren-co-property") and links["chat"].endswith("/c/wren-co-property")
    hub = client.get("/pub/pages/wren-co-property").json()
    assert hub["kind"] == "link_hub" and [r["title"] for r in hub["reels"]] == ["Open home Saturday"]
    assert client.post("/pub/pages/wren-co-property/leads", json={"name": "Hub Lead", "email": "hub@example.com"}).status_code == 200
    assert JsonRepo(DEMO).list(CONTACTS, {"source": "link_hub"})[0]["name"] == "Hub Lead"
    pages = client.get("/api/capture-pages").json()["pages"]
    assert {p["kind"] for p in pages} == {"reel", "link_hub"}


def test_capture_pages_are_per_business(isolated, tmp_path):
    a, b = JsonRepo("biz-a"), JsonRepo("biz-b")
    pa = a.insert(CAPTURE_PAGES, {"slug": "a-page", "kind": "reel", "post_id": "p1"})
    assert b.get(CAPTURE_PAGES, pa["id"]) is None and b.list(CAPTURE_PAGES) == []

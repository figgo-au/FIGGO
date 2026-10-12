"""Website content sync: the business's latest published posts on its own website.

What has to hold: only posts that actually went out, only this business's, with the words
that were actually published (the chosen translation included) and no hashtags; a link to
the live post only when the platform gave one; the list readable from a browser only on
the business's listed sites; pictures only for published posts of this business; and the
bubble and the posts section switched on and off independently.
"""

from __future__ import annotations

import json
import re

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from content import site_feed
from crm import settings
from crm.repo import JsonRepo

DEMO = "demo-wren-co"
SLUG = "wren-co-property"


@pytest.fixture
def repo():
    r = JsonRepo(DEMO)
    settings.get(r)            # the public slug resolves once the settings row exists
    return r


@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


def make_post(tmp_path, pid, *, when, status="published", business=DEMO, results=None, creative=None,
              caption="Open home Saturday at 14 Cameron St.", image=True):
    path = None
    if image:
        path = tmp_path / f"{pid}.jpg"
        Image.new("RGB", (80, 100), (120, 140, 160)).save(path)
    return {"id": pid, "business_id": business, "campaign_id": "cmp_feed", "day": 1, "scheduled_at": when,
            "timezone": "Australia/Sydney", "angle": "Open home", "platforms": ["instagram"],
            "instagram_caption": caption, "facebook_post": "Facebook words for " + pid, "google_business_post": "",
            "hashtags": ["#balmain", "#openhome", "#realestate"], "image_headline": "Open home Saturday",
            "image_brief": "", "rationale": "", "media_path": str(path) if path else None, "status": status,
            "attempts": 1, "results": results if results is not None else {"instagram": {"status": "published", "external_id": "dry_x", "url": None}},
            "error": None, "approved_at": None, "source": "customer", "creative": creative or {}}


def save(isolated, *posts):
    isolated.store.save_campaign({"id": "cmp_feed", "business_id": DEMO, "campaign_type": "open_home", "title": "t",
                                  "goal": "", "summary": "", "prompt": "", "created_at": "2026-09-20T00:00:00+00:00",
                                  "post_ids": [p["id"] for p in posts], "source": "customer"}, list(posts))


def turn_on(repo, *, bubble=False, feed=True, domains=("example.com.au",), **feed_extra):
    return settings.update(repo, {"widget": {"enabled": bubble, "allowed_domains": list(domains),
                                             "feed": {"enabled": feed, **feed_extra}}})


def script_config(body: str) -> dict:
    return json.loads(re.search(r"var CFG = (\{.*?\});\n", body).group(1))


# --- what the section shows -------------------------------------------------------------------

def test_only_published_posts_newest_first_and_capped(isolated, tmp_path):
    save(isolated,
         make_post(tmp_path, "p_old", when="2026-09-10T08:00:00+00:00"),
         make_post(tmp_path, "p_new", when="2026-09-20T08:00:00+00:00"),
         make_post(tmp_path, "p_mid", when="2026-09-15T08:00:00+00:00"),
         make_post(tmp_path, "p_waiting", when="2026-09-25T08:00:00+00:00", status="awaiting_approval"),
         make_post(tmp_path, "p_failed", when="2026-09-26T08:00:00+00:00", status="failed"))
    items = site_feed.feed(DEMO, count=2, image_url=lambda pid: f"/img/{pid}")
    assert [i["id"] for i in items] == ["p_new", "p_mid"]
    assert [i["id"] for i in site_feed.feed(DEMO, count=50, image_url=str)] == ["p_new", "p_mid", "p_old"]


def test_another_business_posts_never_appear(isolated, tmp_path):
    save(isolated, make_post(tmp_path, "p_ours", when="2026-09-20T08:00:00+00:00"),
         make_post(tmp_path, "p_theirs", when="2026-09-21T08:00:00+00:00", business="someone-else"))
    assert [i["id"] for i in site_feed.feed(DEMO, count=6, image_url=str)] == ["p_ours"]
    assert site_feed.published_post(DEMO, "p_theirs") is None


def test_the_published_words_without_hashtags(isolated, tmp_path):
    save(isolated, make_post(tmp_path, "p1", when="2026-09-20T08:00:00+00:00",
                             caption="Open home Saturday at 14 Cameron St. #inline tags too"))
    item = site_feed.feed(DEMO, count=6, image_url=str)[0]
    assert item["text"] == "Open home Saturday at 14 Cameron St. tags too"
    assert "#" not in item["text"]
    assert item["alt"] == "Open home Saturday" and item["is_reel"] is False


def test_the_translation_the_owner_chose_is_what_shows(isolated, tmp_path):
    creative = {"publish_language": "hi", "translations": {"hi": {"instagram_caption": "शनिवार को ओपन होम"}}}
    save(isolated, make_post(tmp_path, "p1", when="2026-09-20T08:00:00+00:00", creative=creative))
    assert site_feed.feed(DEMO, count=6, image_url=str)[0]["text"] == "शनिवार को ओपन होम"


def test_facebook_words_when_only_facebook_published(isolated, tmp_path):
    results = {"instagram": {"status": "skipped", "url": None},
               "facebook": {"status": "published", "url": "https://www.facebook.com/123/posts/456"}}
    save(isolated, make_post(tmp_path, "p1", when="2026-09-20T08:00:00+00:00", results=results))
    item = site_feed.feed(DEMO, count=6, image_url=str)[0]
    assert item["text"] == "Facebook words for p1"
    assert item["link"] == "https://www.facebook.com/123/posts/456" and item["platform"] == "facebook"


def test_a_link_only_when_the_platform_gave_one(isolated, tmp_path):
    live = {"instagram": {"status": "published", "url": "https://www.instagram.com/p/ABC/"}}
    odd = {"instagram": {"status": "published", "url": "javascript:alert(1)"}}
    save(isolated, make_post(tmp_path, "p_live", when="2026-09-20T08:00:00+00:00", results=live),
         make_post(tmp_path, "p_dry", when="2026-09-19T08:00:00+00:00"),
         make_post(tmp_path, "p_odd", when="2026-09-18T08:00:00+00:00", results=odd))
    links = {i["id"]: i["link"] for i in site_feed.feed(DEMO, count=6, image_url=str)}
    assert links == {"p_live": "https://www.instagram.com/p/ABC/", "p_dry": None, "p_odd": None}


def test_long_text_is_cut_at_a_word():
    words = ("Saturday open home at a renovated terrace with a sunny courtyard and a new kitchen. " * 6).strip()
    cut = site_feed.website_text(words)
    assert len(cut) <= site_feed.TEXT_LIMIT + 1 and cut.endswith("…") and not cut[:-1].endswith(" ")


def test_a_post_without_a_picture_has_no_image(isolated, tmp_path):
    save(isolated, make_post(tmp_path, "p1", when="2026-09-20T08:00:00+00:00", image=False))
    assert site_feed.feed(DEMO, count=6, image_url=lambda pid: f"/img/{pid}")[0]["image"] is None


# --- settings ---------------------------------------------------------------------------------

def test_feed_settings_are_checked(repo):
    assert settings.update(repo, {"widget": {"feed": {"count": 9, "title": "  News  "}}})["widget"]["feed"] == \
        {"enabled": False, "count": 9, "title": "News"}
    assert settings.update(repo, {"widget": {"feed": {"title": ""}}})["widget"]["feed"]["title"] == ""
    for bad in ({"count": 0}, {"count": 13}, {"count": "6"}, {"count": True}, {"enabled": "yes"},
                {"title": "x" * 61}, {"title": "<b>News</b>"}, {"style": "grid"}):
        with pytest.raises(ValueError):
            settings.update(repo, {"widget": {"feed": bad}})


def test_feed_is_live_only_with_a_site(repo):
    assert not settings.feed_live(settings.update(repo, {"widget": {"feed": {"enabled": True}}}))
    assert settings.feed_live(turn_on(repo))


# --- the public list and pictures -------------------------------------------------------------

def test_the_list_is_readable_only_from_listed_sites(client, repo, isolated, tmp_path):
    save(isolated, make_post(tmp_path, "p1", when="2026-09-20T08:00:00+00:00"))
    assert client.get(f"/pub/feed/{SLUG}").status_code == 404                 # off: nothing to read
    turn_on(repo, title="From the agency", count=3)
    mine = client.get(f"/pub/feed/{SLUG}", headers={"Origin": "https://www.example.com.au"})
    assert mine.status_code == 200
    assert mine.headers["access-control-allow-origin"] == "https://www.example.com.au"
    assert mine.headers["vary"] == "Origin"
    body = mine.json()
    assert body["title"] == "From the agency" and [p["id"] for p in body["posts"]] == ["p1"]
    assert body["posts"][0]["image"].endswith(f"/pub/feed/{SLUG}/p1/image")
    other = client.get(f"/pub/feed/{SLUG}", headers={"Origin": "https://copycat.example"})
    assert other.status_code == 200 and "access-control-allow-origin" not in other.headers   # the browser blocks it


def test_pictures_only_for_this_business_published_posts(client, repo, isolated, tmp_path):
    save(isolated, make_post(tmp_path, "p_pub", when="2026-09-20T08:00:00+00:00"),
         make_post(tmp_path, "p_draft", when="2026-09-21T08:00:00+00:00", status="awaiting_approval"),
         make_post(tmp_path, "p_theirs", when="2026-09-22T08:00:00+00:00", business="someone-else"),
         make_post(tmp_path, "p_nopic", when="2026-09-23T08:00:00+00:00", image=False))
    assert client.get(f"/pub/feed/{SLUG}/p_pub/image").status_code == 404   # feed off: no pictures either
    turn_on(repo)
    ok = client.get(f"/pub/feed/{SLUG}/p_pub/image")
    assert ok.status_code == 200 and ok.headers["content-type"].startswith("image/")
    for pid in ("p_draft", "p_theirs", "p_nopic", "no-such-post", "..%2F..%2Fsecret"):
        assert client.get(f"/pub/feed/{SLUG}/{pid}/image").status_code == 404, pid


def test_bubble_and_posts_switch_on_separately(client, repo):
    turn_on(repo, bubble=False, feed=True)
    cfg = script_config(client.get(f"/widget/{SLUG}.js").text)
    assert cfg["bubble"] is False and cfg["page"] is None
    assert cfg["feed"] == {"url": cfg["app"] + f"/pub/feed/{SLUG}", "title": "Latest from us"}
    from routers.public import frame_ancestors
    assert frame_ancestors(SLUG) == "frame-ancestors 'self'"        # posts only: nobody may frame the chat
    turn_on(repo, bubble=True, feed=False)
    cfg = script_config(client.get(f"/widget/{SLUG}.js").text)
    assert cfg["bubble"] is True and cfg["page"] and cfg["feed"] is None
    turn_on(repo, bubble=False, feed=False)
    assert "switched off" in client.get(f"/widget/{SLUG}.js").text


def test_the_owner_preview_and_snippet(client, repo, isolated, tmp_path):
    save(isolated, make_post(tmp_path, "p1", when="2026-09-20T08:00:00+00:00"),
         make_post(tmp_path, "p2", when="2026-09-21T08:00:00+00:00", status="awaiting_approval"))
    preview = client.get("/api/site-feed/preview").json()
    assert preview["published"] == 1 and preview["count"] == 6
    assert preview["posts"][0]["image"] == "/media/p1.jpg"            # the signed-in image route, works while off
    links = client.get("/api/links").json()["widget"]
    assert links["feed_snippet"] == "<div data-caretide-posts></div>" and links["feed_live"] is False
    turn_on(repo)
    assert client.get("/api/links").json()["widget"]["feed_live"] is True


def test_feed_routes_are_public_and_the_owner_side_is_not(client, repo, monkeypatch):
    import config
    turn_on(repo)
    monkeypatch.setattr(config, "SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "anon-key")
    monkeypatch.setattr(config, "SUPABASE_JWT_SECRET", "x" * 40)
    assert client.get(f"/pub/feed/{SLUG}").status_code == 200
    assert client.get("/api/site-feed/preview").status_code == 401


def test_the_feed_uses_the_business_store(isolated, tmp_path, monkeypatch):
    """The store is asked for this business, never an unscoped one."""
    seen = []
    real = site_feed.get_store

    def spy(bid=None):
        seen.append(bid)
        return real(bid)
    monkeypatch.setattr(site_feed, "get_store", spy)
    site_feed.feed(DEMO, count=3, image_url=str)
    site_feed.published_post(DEMO, "x")
    assert seen and all(b == DEMO for b in seen)

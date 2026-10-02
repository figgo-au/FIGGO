"""Carousels, the AI's photo requests, and the lighting-only correction of real photos."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageStat

import app as app_module
import brand
import scheduler
from business.profile import DEMO_BUSINESS
from campaigns import agent, rules, tools
from core import claude
from media import autogen, enhance, uploads
from tests.conftest import BRIEF, NOW, FakeClaude, make_campaign, make_post, response, text, tool_use

BID = DEMO_BUSINESS["id"]
SLIDES = [{"title": "The kitchen", "body": "North light all morning.", "picture": "photo"},
          {"title": "The garden", "body": "Room for a long table.", "picture": "photo"},
          {"title": "The street", "body": "Two streets from the water.", "picture": "none"}]


@pytest.fixture(autouse=True)
def _fresh_sessions():
    agent._sessions.clear()
    yield
    claude.set_client(None)


def save(campaign: dict) -> dict:
    claude.set_client(FakeClaude(
        response(tool_use("save_campaign", campaign, "t1"), stop="tool_use"),
        response(text("Saved.")),
    ))
    return agent.handle_message(BRIEF)


def _jpeg(colour=(200, 180, 150)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (1600, 1200), colour).save(buf, "JPEG")
    return buf.getvalue()


def _post(isolated, out, day=1):
    return isolated.store.get_post(next(p["id"] for p in out["campaign"]["posts"] if p["day"] == day))


# --- carousels ------------------------------------------------------------------------------------


def test_a_carousel_is_saved_with_its_slides_already_drawn(isolated):
    out = save(make_campaign(n=1, posts=[make_post(1, format="carousel", slides=SLIDES)]))
    spec = _post(isolated, out)["creative"]
    assert spec["format"] == "carousel" and len(spec["slides"]) == 3
    assert len(spec["slide_media"]) == 3
    assert all(Path(x["path"]).exists() and x["source"] == "graphic" for x in spec["slide_media"])


def test_slides_that_ask_for_a_photo_use_the_listing_photos_the_cover_isnt_showing(isolated):
    out = save(make_campaign(n=1, posts=[make_post(1, format="carousel", slides=SLIDES)]))
    cid = out["campaign"]["id"]
    photos = [uploads.save_photo(cid, f"{i}.jpg", "image/jpeg", _jpeg((40 * i, 90, 120)))
              for i in range(3)]
    autogen.generate_for_campaign(BID, cid)
    spec = _post(isolated, out)["creative"]
    cover = spec["provenance"]["asset_id"]
    used = [x["asset_id"] for x in spec["slide_media"]]
    assert cover == photos[0]["id"]
    assert used == [photos[1]["id"], photos[2]["id"], None]     # the third slide asked for none
    assert [x["source"] for x in spec["slide_media"]] == ["customer_photo", "customer_photo", "graphic"]


def test_a_photo_is_never_repeated_across_a_carousel(isolated):
    out = save(make_campaign(n=1, posts=[make_post(1, format="carousel", slides=SLIDES)]))
    cid = out["campaign"]["id"]
    uploads.save_photo(cid, "only.jpg", "image/jpeg", _jpeg())
    autogen.generate_for_campaign(BID, cid)
    spec = _post(isolated, out)["creative"]
    assert spec["source"] == "customer_photo"
    assert all(x["source"] == "graphic" for x in spec["slide_media"])   # the cover has it


def test_instagram_gets_the_whole_carousel_and_facebook_just_the_cover(isolated):
    out = save(make_campaign(n=1, posts=[make_post(1, format="carousel", slides=SLIDES,
                                                   platforms=["instagram", "facebook"],
                                                   facebook_post="On Facebook.")]))
    post = _post(isolated, out)
    isolated.store.update_post(post["id"], status="scheduled")
    scheduler.publish_post(post["id"])
    sent = {x["platform"]: x for x in isolated.publisher.sent}
    assert sent["instagram"]["extra_media"] == [x["path"] for x in post["creative"]["slide_media"]]
    assert sent["facebook"]["extra_media"] == []


def test_carousel_rules():
    def errors(**post):
        c = make_campaign(n=1, posts=[make_post(1, **post)])
        return " ".join(rules.validate_campaign(c, now_local=NOW, source_text=BRIEF))
    assert "2-6 slides" in errors(format="carousel", slides=SLIDES[:1])
    assert "only exists on Instagram" in errors(format="carousel", slides=SLIDES, platforms=["facebook"],
                                                facebook_post="Hi.", instagram_caption="")
    assert "only for a carousel" in errors(format="single", slides=SLIDES)
    assert "40%" in errors(format="carousel", slides=SLIDES + [
        {"title": "Growth", "body": "Prices here rose 40% last year.", "picture": "none"}])
    assert errors(format="carousel", slides=SLIDES) == ""


# --- photo requests -------------------------------------------------------------------------------


def _with_request(family, if_no_photo="keep", campaign_type="general"):
    return make_campaign(n=1, campaign_type=campaign_type, posts=[make_post(
        1, creative_family=family, photo_request="A photo of your team outside the office.",
        if_no_photo=if_no_photo)])


def test_a_photo_request_starts_open(isolated):
    out = save(_with_request("people"))
    spec = _post(isolated, out)["creative"]
    assert spec["photo_request_status"] == "open" and spec["if_no_photo"] == "keep"


@pytest.mark.parametrize("family, campaign_type, lands_in", [
    ("people", "general", "brand:office"),       # the request mentions the office
    ("local", "general", "brand:locality"),
    ("offer", "new_listing", "campaign"),
    ("advice", "general", "post"),
])
def test_answering_a_request_files_the_photo_where_it_can_be_reused(isolated, family, campaign_type, lands_in):
    out = save(_with_request(family, campaign_type=campaign_type))
    post = _post(isolated, out)
    api = TestClient(app_module.app)
    api.put("/api/brand/settings", json={"rights_acknowledged": True})
    r = api.post(f"/api/posts/{post['id']}/photo", files={"file": ("p.jpg", _jpeg(), "image/jpeg")})
    assert r.status_code == 200, r.text
    spec = r.json()["creative"]
    assert spec["photo_request_status"] == "fulfilled"
    assert spec["source"] in ("customer_photo", "business_photo")
    campaign_photos = uploads.list_photos(out["campaign"]["id"])
    if lands_in.startswith("brand:"):
        assert [a["kind"] for a in brand.list_assets(BID) if a["kind"] != "style"] == [lands_in[6:]]
    elif lands_in == "campaign":
        assert len(campaign_photos) == 1 and not campaign_photos[0]["post_id"]
    else:
        assert len(campaign_photos) == 1 and campaign_photos[0]["post_id"] == post["id"]


def test_skipping_a_request_the_agent_can_live_without_changes_nothing_else(isolated, monkeypatch):
    called = []
    monkeypatch.setattr(agent, "rework_without_photo", lambda *a, **kw: called.append(a))
    out = save(_with_request("people", "keep"))
    post = _post(isolated, out)
    r = TestClient(app_module.app).post(f"/api/posts/{post['id']}/photo-request/skip")
    assert r.status_code == 200 and r.json()["reworking"] is False
    assert r.json()["creative"]["photo_request_status"] == "skipped"
    assert called == []


def test_skipping_a_request_the_post_needs_hands_the_day_back_to_the_agent(isolated, monkeypatch):
    called = []
    monkeypatch.setattr(agent, "rework_without_photo", lambda *a, **kw: called.append(a))
    out = save(_with_request("people", "rewrite"))
    post = _post(isolated, out)
    r = TestClient(app_module.app).post(f"/api/posts/{post['id']}/photo-request/skip")
    assert r.json()["reworking"] is True
    assert called and called[0][1:4] == (out["campaign"]["id"], 1, "A photo of your team outside the office.")
    assert TestClient(app_module.app).post(f"/api/posts/{post['id']}/photo-request/skip").status_code == 409


def test_the_agent_reworks_the_day_in_the_conversation_that_wrote_it(isolated):
    out = save(_with_request("people", "rewrite"))
    edit = {"day": 1, "instagram_caption": None, "facebook_post": None, "google_business_post": None,
            "hashtags": None, "image_headline": "One agent, start to finish", "micro_label": "How we work",
            "creative_family": "advice", "visual": "graphic", "key_points": None, "image_brief": None,
            "image_prompt": None, "format": None, "slides": None, "photo_request": "", "if_no_photo": None}
    fake = FakeClaude(response(tool_use("edit_post", edit, "t1"), stop="tool_use"),
                      response(text("Reworked day 1 without the photo.")))
    claude.set_client(fake)
    agent.rework_without_photo(BID, out["campaign"]["id"], 1, "A photo of your team.")
    note = fake.requests[0]["messages"][-1]["content"]
    assert note.startswith("[Automatic note from the app") and "day 1" in note
    assert fake.requests[0]["messages"][0]["content"] == BRIEF        # the same conversation
    spec = _post(isolated, out)["creative"]
    assert spec["family"] == "advice" and spec["photo_request"] == "" and spec["photo_request_status"] is None
    assert _post(isolated, out)["image_headline"] == "One agent, start to finish"


def test_the_agent_is_told_which_photos_are_on_file(isolated):
    brand.acknowledge_rights(BID)
    brand.save_asset(BID, "t.jpg", "image/jpeg", _jpeg(), kind="team")
    brand.save_asset(BID, "l.jpg", "image/jpeg", _jpeg(), kind="locality", suburb="Balmain")
    ctx = tools.ToolContext(session_id="s", business_id=BID)
    reply = tools.dispatch("get_business_profile", {}, ctx).content
    assert "Photos on file: logo no; office photos 0; team photos 1; local photos 1 (Balmain)" in reply


# --- lighting-only correction -----------------------------------------------------------------


def test_an_underexposed_photo_is_brightened_and_nothing_else_changes():
    dark = Image.new("RGB", (800, 600), (40, 44, 50))
    dark.paste((70, 74, 80), (100, 100, 300, 300))
    fixed = enhance.lighting(dark)
    assert fixed.size == dark.size
    assert ImageStat.Stat(fixed.convert("L")).mean[0] > ImageStat.Stat(dark.convert("L")).mean[0] + 20


def test_a_colour_cast_is_only_nudged_never_neutralised():
    warm = Image.new("RGB", (400, 300), (200, 150, 110))   # a deliberately warm scene
    r, g, b = ImageStat.Stat(enhance.lighting(warm)).mean
    assert r > g > b                                        # still warm


def test_real_photos_on_posts_are_corrected_and_say_so(isolated):
    out = save(make_campaign(n=1))
    uploads.save_photo(out["campaign"]["id"], "a.jpg", "image/jpeg", _jpeg((60, 60, 70)))
    autogen.generate_for_campaign(BID, out["campaign"]["id"])
    assert _post(isolated, out)["creative"]["provenance"]["enhanced"] == "lighting only"

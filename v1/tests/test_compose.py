"""New post (content/compose.py, routers/compose.py): the owner's own post, written once and
published to the accounts they pick, as a post, a carousel, a Story or a reel -- now, at a
time, or as a draft. Dry-run publisher and a fake Claude: nothing leaves the machine."""

from __future__ import annotations

import io
import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import brand
import scheduler
from campaigns import slots
from content import compose
from core import claude, clock
from media import reels, story
from media import rules as media_rules
from tests.conftest import FakeClaude, response, text

BID = "demo-wren-co"


@pytest.fixture(autouse=True)
def small_reels(monkeypatch):
    monkeypatch.setattr(reels, "REEL_SIZE", (176, 320))
    monkeypatch.setattr(reels, "REEL_FPS", 10)


@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


def jpeg(colour=(200, 120, 80), size=(1200, 900)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, colour).save(buf, "JPEG")
    return buf.getvalue()


def upload(client, bucket="", colour=(200, 120, 80), size=(1200, 900)) -> dict:
    r = client.post("/api/compose/photos", files={"file": ("p.jpg", jpeg(colour, size), "image/jpeg")},
                    data={"bucket": bucket})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def photos(client):
    """Three photos in one draft."""
    brand.acknowledge_rights(BID)
    first = upload(client)
    rest = [upload(client, first["bucket"], c) for c in ((40, 90, 200), (90, 160, 90))]
    return first["bucket"], [first["id"], *[p["id"] for p in rest]]


def post_body(**over) -> dict:
    body = {"platforms": ["instagram", "facebook"], "format": "post", "caption": "Open home Saturday 10am at 14 Cameron St.",
            "hashtags": ["BalmainRealEstate", "#InnerWest"], "when": "now"}
    body.update(over)
    return body


def test_where_posts_go_in_test_mode(client):
    got = client.get("/api/compose/targets").json()
    assert got["live"] is False
    assert [t["platform"] for t in got["targets"]] == ["instagram", "facebook", "google_business"]
    assert all(t["available"] and t["via"] == "test" for t in got["targets"])


def test_photos_need_the_rights_box_and_stay_in_their_own_business(client):
    r = client.post("/api/compose/photos", files={"file": ("p.jpg", jpeg(), "image/jpeg")})
    assert r.status_code == 403
    brand.acknowledge_rights(BID)
    p = upload(client)
    assert p["bucket"].startswith(f"own-{BID}-") and p["url"] == f"/api/compose/photos/{p['bucket']}/{p['id']}/file"
    assert client.get(p["url"]).status_code == 200
    # Another business's draft, even with a real photo id, is simply not there.
    assert client.get(f"/api/compose/photos/own-other-biz-1234abcd/{p['id']}/file").status_code == 404
    # A bucket that isn't this business's is never written to either: a new one is made.
    again = upload(client, bucket="own-other-biz-1234abcd")
    assert again["bucket"].startswith(f"own-{BID}-")


def test_one_photo_post_now_goes_out_everywhere_as_the_photo(client, isolated, photos):
    bucket, ids = photos
    r = client.post("/api/compose", json=post_body(bucket=bucket, photos=ids[:1]))
    assert r.status_code == 200, r.text
    post = r.json()
    assert post["status"] == "published" and post["source"] == "own"
    assert post["creative"]["plain_photo"] is True and post["creative"]["format"] == "single"
    with Image.open(post["media_path"]) as im:
        assert im.size == (media_rules.TARGET_W, media_rules.TARGET_H)                 # their photo, framed 4:5, nothing on it
    sent = {s["platform"]: s for s in isolated.publisher.sent}
    assert sent["instagram"]["text"] == "Open home Saturday 10am at 14 Cameron St.\n\n#BalmainRealEstate #InnerWest"
    assert sent["facebook"]["text"] == "Open home Saturday 10am at 14 Cameron St."
    campaign = isolated.store.get_campaign(post["campaign_id"])
    assert campaign["title"] == "Your own posts" and campaign["source"] == "own"
    # A second post joins the same campaign.
    second = client.post("/api/compose", json=post_body(bucket=bucket, photos=ids[1:2], when="draft",
                                                         date=(clock.now_utc() + timedelta(days=1)).date().isoformat(), time="18:00")).json()
    assert second["campaign_id"] == post["campaign_id"] and second["day"] == 2
    assert [p["id"] for p in isolated.store.get_campaign(post["campaign_id"])["posts"]] == [post["id"], second["id"]]


def test_several_photos_are_a_carousel_on_instagram_and_an_album_on_facebook(client, isolated, photos):
    bucket, ids = photos
    post = client.post("/api/compose", json=post_body(bucket=bucket, photos=ids, platforms=["instagram", "facebook", "google_business"])).json()
    assert post["creative"]["format"] == "carousel" and len(post["creative"]["slide_media"]) == 2
    sent = {s["platform"]: s for s in isolated.publisher.sent}
    assert len(sent["instagram"]["extra_media"]) == 2 and len(sent["facebook"]["extra_media"]) == 2
    assert sent["google_business"]["extra_media"] == []


def test_a_campaign_carousel_still_gives_facebook_the_cover_alone(isolated, tmp_path):
    slide = tmp_path / "s.jpg"
    Image.new("RGB", (10, 10)).save(slide)
    post = {"id": "p1", "source": "customer", "creative": {"format": "carousel", "slide_media": [{"path": str(slide)}]}}
    assert scheduler._media_for(post, "instagram") == {"extra_media": (slide,)}
    assert scheduler._media_for(post, "facebook") == {}


def test_a_story_goes_out_as_its_9_16_picture(client, isolated, photos):
    bucket, ids = photos
    post = client.post("/api/compose", json=post_body(bucket=bucket, photos=ids[:1], format="story", caption="")).json()
    assert post["status"] == "published" and post["creative"]["publish_as"] == "story"
    sent = isolated.publisher.sent
    assert all(s["story"] for s in sent)
    with Image.open(sent[0]["media"]) as im:
        assert im.size == (story.W, story.H)


def test_words_only_make_a_brand_graphic_and_can_be_scheduled(client, isolated):
    at = clock.now_utc().astimezone(clock.now_utc().tzinfo) + timedelta(days=2)
    post = client.post("/api/compose", json=post_body(headline="Open home Saturday", when="schedule",
                                                       date=at.date().isoformat(), time="09:30")).json()
    assert post["status"] == "scheduled" and post["creative"]["source"] == "graphic"
    assert post["approved_at"] and isolated.publisher.sent == []
    with Image.open(post["media_path"]) as im:
        assert im.size == (media_rules.TARGET_W, media_rules.TARGET_H)


def test_a_reel_from_their_photos_publishes_as_video(client, isolated, photos):
    bucket, ids = photos
    post = client.post("/api/compose", json=post_body(bucket=bucket, photos=ids[:2], format="reel", reel_ai=False)).json()
    v = post["creative"]["video"]
    assert v["status"] == "ready" and v["publish_as"] == "reel" and v["photos"] == 2   # rendered inline in tests
    assert v["photo_refs"] == [f"upload:{bucket}:{i}" for i in ids[:2]]
    assert post["status"] == "published"
    assert all(s["video"].endswith(f"{post['id']}.mp4") for s in isolated.publisher.sent)


def test_several_photos_as_a_story_make_a_video_story(client, isolated, photos):
    bucket, ids = photos
    post = client.post("/api/compose", json=post_body(bucket=bucket, photos=ids, format="story", caption="", reel_ai=False)).json()
    assert post["creative"]["video"]["publish_as"] == "story" and "publish_as" not in post["creative"]
    assert all(s["publish_as"] == "story" for s in isolated.publisher.sent)


@pytest.mark.parametrize("over, says", [
    ({"platforms": []}, None),
    ({"caption": ""}, "caption"),
    ({"caption": "Guaranteed sale this weekend."}, "guarantee"),
    ({"photos": [], "headline": ""}, "photo"),
    ({"platforms": ["google_business"], "format": "story"}, "Stories"),
    ({"platforms": ["google_business"], "google_business_post": "x" * 1501}, None),
    ({"when": "schedule", "date": "2020-01-01", "time": "10:00"}, "passed"),
    ({"hashtags": ["#two words"]}, "Hashtags"),
])
def test_what_it_refuses(client, photos, over, says):
    bucket, ids = photos
    r = client.post("/api/compose", json=post_body(**{"bucket": bucket, "photos": ids[:1], **over}))
    assert r.status_code in (400, 422), r.text
    if says:
        assert says.lower() in r.json()["detail"].lower()


def test_own_posts_never_clash_with_the_calendar(isolated):
    from datetime import date
    own = slots.PostView(id="o", campaign_id="c", source="own", status="scheduled", local_day=date(2026, 9, 24), platforms=("instagram",))
    planned = slots.PostView(id="p", campaign_id="d", source="customer", status="scheduled", local_day=date(2026, 9, 24), platforms=("instagram",))
    assert slots.move_error(own, date(2026, 9, 24), [planned]) is None
    assert slots.move_error(planned, date(2026, 9, 24), [own]) is None
    assert not slots._blocks(own, "customer") and not slots._blocks(planned, "own")


def test_a_picture_post_can_be_switched_to_a_story(client, isolated, photos):
    bucket, ids = photos
    post = client.post("/api/compose", json=post_body(bucket=bucket, photos=ids[:1], when="draft",
                                                       date=(clock.now_utc() + timedelta(days=1)).date().isoformat(), time="18:00")).json()
    assert client.put(f"/api/posts/{post['id']}/placement", json={"publish_as": "story"}).json()["creative"]["publish_as"] == "story"
    preview = client.get(f"/media/{post['id']}/story.jpg")
    assert preview.status_code == 200 and Image.open(io.BytesIO(preview.content)).size == (story.W, story.H)
    assert "publish_as" not in client.put(f"/api/posts/{post['id']}/placement", json={"publish_as": "post"}).json()["creative"]
    assert client.put(f"/api/posts/{post['id']}/placement", json={"publish_as": "reel"}).status_code == 400


# --- Write it for me --------------------------------------------------------------------------

def _draft(**over):
    d = {"instagram_caption": "Open home this Saturday at 10am: a renovated 3 bed Federation home in Balmain.",
         "hashtags": ["#BalmainRealEstate", "#OpenHome", "#InnerWestSydney"],
         "facebook_post": "Come and see 14 Cameron St this Saturday at 10am.", "google_business_post": "",
         "image_headline": "Open home Saturday"}
    d.update(over)
    return response(text(json.dumps(d)))


@pytest.fixture
def fake_claude(monkeypatch):
    def use(*script):
        fake = FakeClaude(*script)
        claude.set_client(fake)
        return fake
    yield use
    claude.set_client(None)


def test_write_it_for_me(client, fake_claude):
    fake = fake_claude(_draft())
    r = client.post("/api/compose/write", json={"note": "Open home Saturday 10am, 14 Cameron St, renovated 3 bed Federation",
                                                "platforms": ["instagram", "facebook"], "format": "post"})
    assert r.status_code == 200, r.text
    got = r.json()
    assert got["image_headline"] == "Open home Saturday" and got["google_business_post"] == ""
    assert "14 Cameron St" in fake.requests[0]["messages"][0]["content"]


def test_a_draft_that_invents_a_figure_is_sent_back_once(client, fake_claude):
    fake = fake_claude(_draft(instagram_caption="Open home Saturday 10am. Offers over $2.5m."), _draft())
    r = client.post("/api/compose/write", json={"note": "Open home Saturday 10am, renovated 3 bed Federation",
                                                "platforms": ["instagram"], "format": "post"})
    assert r.status_code == 200 and "$2.5m" not in r.json()["instagram_caption"]
    assert len(fake.requests) == 2 and "2.5m" in fake.requests[1]["messages"][0]["content"]


def test_a_draft_that_keeps_breaking_the_rules_is_refused(client, fake_claude):
    bad = _draft(instagram_caption="Guaranteed result, offers over $2.5m.")
    fake_claude(bad, bad)
    r = client.post("/api/compose/write", json={"note": "Open home Saturday", "platforms": ["instagram"], "format": "post"})
    assert r.status_code == 422 and "checks" in r.json()["detail"]


def test_editing_your_own_post_uses_the_own_post_rules(client, photos):
    bucket, ids = photos
    post = client.post("/api/compose", json=post_body(bucket=bucket, photos=ids[:1], hashtags=[], when="draft",
                                                       date=(clock.now_utc() + timedelta(days=1)).date().isoformat(), time="18:00")).json()
    # No hashtags is fine on your own post (a campaign post needs 3-5).
    r = client.post(f"/api/posts/{post['id']}/edit", json={"instagram_caption": "Open home Saturday, all welcome."})
    assert r.status_code == 200, r.text
    assert r.json()["instagram_caption"] == "Open home Saturday, all welcome."
    assert client.post(f"/api/posts/{post['id']}/edit", json={"instagram_caption": "A guaranteed sale."}).status_code == 400
    # Its picture is their photo: not redrawn, re-generated or replaced from the editor.
    assert client.post(f"/api/posts/{post['id']}/edit", json={"image_headline": "New words"}).status_code == 409
    assert client.post(f"/api/posts/{post['id']}/regenerate-image", json={"brief": ""}).status_code == 409
    files = {"file": ("p.jpg", jpeg(), "image/jpeg")}
    assert client.post(f"/api/posts/{post['id']}/photo", files=files).status_code == 409


def test_a_reel_for_your_own_post_offers_each_photo_once(client, isolated, photos):
    bucket, ids = photos
    post = client.post("/api/compose", json=post_body(bucket=bucket, photos=ids, when="draft",
                                                       date=(clock.now_utc() + timedelta(days=1)).date().isoformat(), time="18:00")).json()
    refs = [p["ref"] for p in client.get(f"/api/posts/{post['id']}/video").json()["photos"]]
    assert refs == [f"upload:{bucket}:{i}" for i in ids]          # not the 4:5 copies as well

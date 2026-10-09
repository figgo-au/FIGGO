"""Reels from photos and owners' own videos: render, upload, serve, publish.

Renders here are tiny (180x320 at 10 fps) so the suite stays fast; the output is still a
real H.264 MP4 that ffmpeg reads back.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import scheduler
from media import reels, video
from publishing.zernio import ZernioPublisher

SMALL = (176, 320)


@pytest.fixture(autouse=True)
def small_reels(monkeypatch):
    monkeypatch.setattr(reels, "REEL_SIZE", SMALL)
    monkeypatch.setattr(reels, "REEL_FPS", 10)


def photo(tmp_path: Path, name: str, colour=(200, 120, 80)) -> Path:
    p = tmp_path / f"{name}.jpg"
    Image.new("RGB", (540, 675), colour).save(p)
    return p


def stored_post(isolated, tmp_path, **over) -> dict:
    post = {"id": "pst_video1", "business_id": "demo-wren-co", "campaign_id": "cmp_video", "day": 1,
            "scheduled_at": "2026-09-23T08:00:00+00:00", "timezone": "Australia/Sydney", "angle": "Open home",
            "platforms": ["instagram", "google_business"], "instagram_caption": "Open home Saturday",
            "facebook_post": "", "google_business_post": "Open home Saturday", "hashtags": ["#a", "#b", "#c"],
            "image_headline": "Open home Saturday 10am", "image_brief": "", "rationale": "",
            "media_path": str(photo(tmp_path, "post")), "status": "awaiting_approval", "attempts": 0, "results": {},
            "error": None, "approved_at": None, "source": "customer",
            "creative": {"key_points": ["3 bed terrace", "North-facing yard"]}}
    post.update(over)
    campaign = {"id": post["campaign_id"], "business_id": "demo-wren-co", "campaign_type": "open_home",
                "title": "Open home", "goal": "", "summary": "", "prompt": "", "created_at": post["scheduled_at"],
                "post_ids": [post["id"]], "source": "customer"}
    isolated.store.save_campaign(campaign, [post])
    return post


def test_a_rendered_reel_is_a_real_vertical_h264_video(tmp_path):
    spec = video.ReelSpec(photos=[photo(tmp_path, "a"), photo(tmp_path, "b", (40, 90, 200))],
                          captions=["Open home Saturday", "3 bed terrace"], end_title="Wren & Co",
                          end_line="Message us to book", seconds_per_photo=1.6, fade_seconds=0.3,
                          end_seconds=1.0, size=SMALL, fps=10)
    meta = video.render(spec, tmp_path / "out.mp4")
    got = video.probe(tmp_path / "out.mp4")
    assert (got["width"], got["height"]) == SMALL and got["codec"].startswith("h264")
    assert 3.0 <= got["duration"] <= 4.5 and meta["frames"] == pytest.approx(spec.duration * 10, abs=2)
    assert Path(meta["poster"]).exists()


def test_reel_length_limits(tmp_path):
    with pytest.raises(ValueError):
        video.render(video.ReelSpec(photos=[photo(tmp_path, "a")], seconds_per_photo=1, end_seconds=0.5, size=SMALL), tmp_path / "x.mp4")
    with pytest.raises(ValueError):
        video.render(video.ReelSpec(photos=[], size=SMALL), tmp_path / "y.mp4")


def test_probe_refuses_things_that_arent_video(tmp_path):
    junk = tmp_path / "junk.mp4"
    junk.write_bytes(b"not a video")
    with pytest.raises(ValueError):
        video.probe(junk)


@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


def test_make_a_reel_for_a_post_then_publish_it(client, isolated, tmp_path):
    stored_post(isolated, tmp_path)
    info = client.get("/api/posts/pst_video1/video").json()
    assert info["video"] is None and info["photos_available"] == 1
    assert info["suggested_captions"] == ["Open home Saturday 10am", "3 bed terrace", "North-facing yard"]
    r = client.post("/api/posts/pst_video1/reel", json={"captions": ["Open home Saturday 10am"]})
    assert r.status_code == 200, r.text
    v = r.json()["video"]
    assert v["status"] == "ready" and v["kind"] == "reel" and v["publish_as"] == "reel"   # rendered inline in tests
    mp4 = client.get("/media/pst_video1/video.mp4", headers={"Range": "bytes=0-99"})
    assert mp4.status_code == 206 and len(mp4.content) == 100
    assert client.get("/media/pst_video1/video.jpg").status_code == 200
    assert client.put("/api/posts/pst_video1/video", json={"publish_as": "story"}).json()["video"]["publish_as"] == "story"
    # Publishing: Instagram gets the video, Google Business keeps the picture.
    isolated.store.update_post("pst_video1", status="scheduled")
    scheduler.publish_post("pst_video1")
    sent = {s["platform"]: s for s in isolated.publisher.sent}
    assert sent["instagram"]["video"].endswith("pst_video1.mp4") and sent["instagram"]["publish_as"] == "story"
    assert "video" not in sent["google_business"]


def test_a_reel_needs_photos(client, isolated, tmp_path):
    stored_post(isolated, tmp_path, media_path=None)
    r = client.post("/api/posts/pst_video1/reel", json={})
    assert r.status_code == 400 and "photo" in r.json()["detail"]


def test_upload_your_own_video(client, isolated, tmp_path):
    stored_post(isolated, tmp_path)
    clip = tmp_path / "mine.mp4"
    video.render(video.ReelSpec(photos=[photo(tmp_path, "c")], seconds_per_photo=2.5, end_seconds=1.0, size=SMALL, fps=10), clip)
    r = client.post("/api/posts/pst_video1/video", files={"file": ("mine.mp4", clip.read_bytes(), "video/mp4")},
                    data={"publish_as": "reel"})
    assert r.status_code == 200, r.text
    v = r.json()["video"]
    assert v["status"] == "ready" and v["kind"] == "upload" and v["duration"] >= 3
    bad = client.post("/api/posts/pst_video1/video", files={"file": ("x.pdf", b"%PDF", "application/pdf")})
    assert bad.status_code == 400
    assert client.delete("/api/posts/pst_video1/video").json() == {"video": None}
    assert client.get("/media/pst_video1/video.mp4").status_code == 404


def test_a_published_post_cant_change_its_video(client, isolated, tmp_path):
    stored_post(isolated, tmp_path, status="published")
    assert client.post("/api/posts/pst_video1/reel", json={}).status_code == 409


def test_zernio_posts_a_reel_or_a_story(tmp_path):
    bodies = []

    def handler(request: httpx.Request):
        if request.url.path.endswith("/media/presign"):
            ct = json.loads(request.content)["contentType"]
            return httpx.Response(200, json={"uploadUrl": f"https://up.example/{ct}", "publicUrl": f"https://cdn.example/{ct}"})
        if request.method == "PUT":
            return httpx.Response(200)
        if request.url.path.endswith("/v1/posts"):
            bodies.append(json.loads(request.content))
            return httpx.Response(200, json={"post": {"_id": "zp1", "platforms": [{"status": "published"}]}})
        return httpx.Response(404)

    pub = ZernioPublisher(api_key="sk_test", http=httpx.Client(transport=httpx.MockTransport(handler)))
    pub._accounts = {"instagram": {"_id": "acc1"}, "facebook": {"_id": "acc2"}}
    clip, poster = tmp_path / "v.mp4", tmp_path / "v.jpg"
    clip.write_bytes(b"0" * 100)
    Image.new("RGB", (10, 10)).save(poster)
    pub.publish(platform="instagram", text="Hi", media_path=tmp_path / "unused.jpg", idempotency_key="k1",
                video={"path": str(clip), "poster": str(poster), "publish_as": "reel"})
    pub.publish(platform="instagram", text="Hi", media_path=tmp_path / "unused.jpg", idempotency_key="k2",
                video={"path": str(clip), "poster": str(poster), "publish_as": "story"})
    reel, story = bodies
    assert reel["mediaItems"] == [{"url": "https://cdn.example/video/mp4", "type": "video", "thumbnail": "https://cdn.example/image/jpeg"}]
    assert reel["platforms"][0]["platformSpecificData"] == {"shareToFeed": True, "instagramThumbnail": "https://cdn.example/image/jpeg"}
    assert story["platforms"][0]["platformSpecificData"] == {"contentType": "story"}

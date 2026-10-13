"""Reels v2: the AI director, scenes that fill the frame and move toward their subject, the
owner's photo picks, music, and how Zernio is told a video is a Reel or a Story on
Instagram and Facebook. Tiny renders and a fake Claude: fast, and nothing leaves the machine."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image

import brand
import scheduler
from core import claude
from media import music, reel_director, reels, video
from publishing.zernio import ZernioPublisher, video_placement
from tests.conftest import FakeClaude, response, text
from tests.test_media_video import SMALL, photo, stored_post

BID = "demo-wren-co"


@pytest.fixture(autouse=True)
def small_reels(monkeypatch):
    monkeypatch.setattr(reels, "REEL_SIZE", SMALL)
    monkeypatch.setattr(reels, "REEL_FPS", 10)


@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


@pytest.fixture
def fake_claude(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")

    def use(*script):
        fake = FakeClaude(*script)
        claude.set_client(fake)
        return fake
    yield use
    claude.set_client(None)


def wide(tmp_path: Path, name: str) -> Path:
    """A wide photo with detail across it (a flat colour looks the same wherever it pans)."""
    p = tmp_path / f"{name}.jpg"
    ramp = Image.linear_gradient("L").rotate(90).resize((900, 600))
    Image.merge("RGB", (ramp, ramp.transpose(Image.FLIP_LEFT_RIGHT), ramp)).save(p)
    return p


def tone(tmp_path: Path, seconds: int = 4) -> Path:
    import imageio_ffmpeg
    out = tmp_path / "tune.m4a"
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
                    "-c:a", "aac", str(out)], capture_output=True, check=True)
    return out


# --- the renderer -----------------------------------------------------------------------------

def test_scenes_fill_the_frame_and_glide(tmp_path):
    spec = video.ReelSpec(scenes=[video.Scene(wide(tmp_path, "a"), "Just listed", focus=(0.2, 0.5), move="pan_right"),
                                  video.Scene(photo(tmp_path, "b"), "", move="zoom_in"),
                                  video.Scene(photo(tmp_path, "c", (10, 10, 10)), "Words on it", fit=True)],
                          end_line="Message us to book · 02 9555 8100", size=SMALL, fps=10,
                          seconds_per_photo=1.6, fade_seconds=0.3, end_seconds=1.0)
    frames = list(video.frames(spec))
    assert len(frames) == pytest.approx(spec.duration * 10, abs=2)
    assert all(f.size == SMALL for f in frames)
    # A pan moves: the first and last frames of the first scene differ, frame to frame
    # changes stay small (no jumps).
    first, last = frames[0], frames[12]
    assert first.tobytes() != last.tobytes()


def test_a_pan_heads_for_the_subject(tmp_path):
    shot = video._Shot(video.Scene(wide(tmp_path, "w"), focus=(0.9, 0.5), move="pan_right"), 0, *SMALL)
    start, end = shot.boxes
    assert end[0] > start[0]                       # moving right
    assert end[2] <= shot.src.width + 1e-6 and start[0] >= 0


def test_auto_moves_pan_wide_photos_and_zoom_the_rest():
    s = video.Scene(Path("x"))
    assert video.auto_move(s, 0, 1.5, 0.5625) == "pan_right"
    assert video.auto_move(s, 1, 1.5, 0.5625) == "pan_left"
    assert video.auto_move(s, 0, 0.8, 0.5625) == "zoom_in"
    assert video.auto_move(video.Scene(Path("x"), move="zoom_out"), 0, 1.5, 0.5625) == "zoom_out"


def test_every_reel_has_an_audio_track_and_music_is_mixed_in(tmp_path):
    base = dict(size=SMALL, fps=10, seconds_per_photo=2.0, end_seconds=1.0)
    silent = video.render(video.ReelSpec(photos=[photo(tmp_path, "a")], **base), tmp_path / "s.mp4")
    assert video.has_audio(Path(silent["path"])) and silent["music"] is False
    tune = tone(tmp_path, 2)                       # shorter than the reel: it loops
    with_music = video.render(video.ReelSpec(photos=[photo(tmp_path, "b")], music=tune, **base), tmp_path / "m.mp4")
    assert video.has_audio(Path(with_music["path"])) and with_music["music"] is True
    assert video.probe(Path(with_music["path"]))["duration"] == pytest.approx(3.0, abs=0.3)


# --- music ------------------------------------------------------------------------------------

def test_music_needs_the_rights_box_and_real_audio(client, tmp_path):
    tune = tone(tmp_path).read_bytes()
    r = client.post("/api/music", files={"file": ("tune.m4a", tune, "audio/mp4")})
    assert r.status_code == 400 and "right" in r.json()["detail"]
    junk = client.post("/api/music", files={"file": ("x.mp3", b"not audio", "audio/mpeg")}, data={"rights": "true"})
    assert junk.status_code == 400
    ok = client.post("/api/music", files={"file": ("Morning walk.m4a", tune, "audio/mp4")}, data={"rights": "true"})
    assert ok.status_code == 200, ok.text
    track = ok.json()
    assert track["name"] == "Morning walk" and track["duration"] == pytest.approx(4, abs=0.3)
    assert [t["id"] for t in client.get("/api/music").json()["tracks"]] == [track["id"]]
    assert client.delete(f"/api/music/{track['id']}").json() == {"ok": True}
    assert client.get("/api/music").json()["tracks"] == []


# --- picking photos, and the director ------------------------------------------------------------

def test_the_owner_picks_and_orders_the_photos(client, isolated, tmp_path):
    stored_post(isolated, tmp_path)
    brand.acknowledge_rights(BID)
    for colour in ((10, 20, 30), (200, 210, 220)):
        brand.save_asset(BID, "office.jpg", "image/jpeg", (lambda p: p.read_bytes())(photo(tmp_path, f"o{colour[0]}", colour)), kind="office")
    info = client.get("/api/posts/pst_video1/video").json()
    refs = [p["ref"] for p in info["photos"]]
    assert refs[-1] == "post" and info["photos"][-1]["kind"] == "design" and info["photos"][0]["kind"] == "photo"
    pick = [refs[1], refs[0]]
    r = client.post("/api/posts/pst_video1/reel", json={"photos": pick, "captions": ["Second", "First"]})
    assert r.status_code == 200, r.text
    v = r.json()["video"]
    assert v["status"] == "ready" and v["photo_refs"] == pick and v["captions"] == ["Second", "First"]
    # Refs not on offer for this post are refused.
    bad = client.post("/api/posts/pst_video1/reel", json={"photos": ["upload:cmp_other:photo_x"]})
    assert bad.status_code == 400


def _direction(scenes, end_line="Book an inspection"):
    return response(text(json.dumps({"scenes": scenes, "end_line": end_line})))


def test_the_director_orders_frames_and_captions(client, isolated, tmp_path, fake_claude):
    stored_post(isolated, tmp_path)
    brand.acknowledge_rights(BID)
    for i, colour in enumerate(((10, 20, 30), (200, 210, 220))):
        brand.save_asset(BID, "office.jpg", "image/jpeg", photo(tmp_path, f"d{i}", colour).read_bytes(), kind="office")
    fake = fake_claude(_direction([
        {"photo": 2, "subject_x": 0.8, "subject_y": 0.4, "move": "pan_left", "caption": "Open home Saturday"},
        {"photo": 1, "subject_x": 1.7, "subject_y": -1, "move": "spin", "caption": "Offers over $4.5m"},   # invented figure, bad numbers
        {"photo": 3, "subject_x": 0.5, "subject_y": 0.5, "move": "zoom_in", "caption": "Anything at all"},  # designed: no caption
        {"photo": 2, "subject_x": 0.5, "subject_y": 0.5, "move": "zoom_in", "caption": "Repeat"},           # duplicate: dropped
    ]))
    r = client.post("/api/posts/pst_video1/reel", json={"ai": True})
    assert r.status_code == 200, r.text
    v = isolated.store.get_post("pst_video1")["creative"]["video"]
    assert v["status"] == "ready", v.get("error")
    assert v["captions"] == ["Open home Saturday", "", ""]
    assert v["ai"]["ran"] is True and v["ai"]["dropped"] == ["Offers over $4.5m"]
    assert v["end_line"].startswith("Book an inspection")
    assert v["photo_refs"][2] == "post"
    sent = fake.requests[0]
    images = [b for b in sent["messages"][0]["content"] if b["type"] == "image"]
    assert len(images) == 3 and "designed" in sent["messages"][0]["content"][4]["text"]
    assert sent["output_config"]["format"]["schema"] == reel_director.SCHEMA


def test_with_photos_picked_the_director_keeps_them_all_in_order(isolated, tmp_path, fake_claude):
    post = stored_post(isolated, tmp_path)
    brand.acknowledge_rights(BID)
    brand.save_asset(BID, "office.jpg", "image/jpeg", photo(tmp_path, "k", (5, 5, 5)).read_bytes(), kind="office")
    pool = reels.candidates(post, BID)
    fake_claude(_direction([{"photo": 2, "subject_x": 0.3, "subject_y": 0.3, "move": "zoom_out", "caption": "Open home Saturday"}]))
    reels.start_reel(isolated.store, post, BID, {"name": "Wren & Co"}, photos=[c["ref"] for c in pool], ai=True)
    v = isolated.store.get_post(post["id"])["creative"]["video"]
    assert v["status"] == "ready" and v["photo_refs"] == [c["ref"] for c in pool]
    assert v["captions"] == ["", ""]               # photo 2 is the designed post picture: never captioned


def test_without_the_director_the_reel_is_made_the_plain_way(client, isolated, tmp_path, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    stored_post(isolated, tmp_path)
    client.post("/api/posts/pst_video1/reel", json={"ai": True})
    v = isolated.store.get_post("pst_video1")["creative"]["video"]
    assert v["status"] == "ready" and v["ai"] == {"wanted": True, "ran": False, "reason": "no Anthropic key on this server",
                                                  "end_line": "", "model": "", "cost_usd": 0.0, "dropped": []}


def test_a_long_video_cant_be_a_story(isolated, tmp_path):
    post = stored_post(isolated, tmp_path)
    reels._set(isolated.store, post["id"], kind="upload", status="ready", duration=75.0, publish_as="reel")
    with pytest.raises(ValueError, match="60 seconds"):
        reels.set_publish_as(isolated.store, post["id"], "story")


# --- publishing ---------------------------------------------------------------------------------

def test_a_video_still_rendering_waits_and_a_failed_one_fails_the_post(isolated, tmp_path):
    post = stored_post(isolated, tmp_path, status="scheduled", platforms=["instagram", "google_business"])
    reels._set(isolated.store, post["id"], kind="reel", status="rendering")
    assert scheduler.waiting_for_video(isolated.store.get_post(post["id"]))
    scheduler.tick()
    assert isolated.publisher.sent == [] and isolated.store.get_post(post["id"])["status"] == "scheduled"
    reels._set(isolated.store, post["id"], status="failed", error="ffmpeg fell over")
    scheduler.publish_post(post["id"])
    after = isolated.store.get_post(post["id"])
    assert after["results"]["instagram"]["status"] == "failed" and "ffmpeg fell over" in after["results"]["instagram"]["error"]
    assert [s["platform"] for s in isolated.publisher.sent] == ["google_business"]     # Google still gets the picture


def test_publish_now_waits_for_a_rendering_video(client, isolated, tmp_path):
    post = stored_post(isolated, tmp_path)
    reels._set(isolated.store, post["id"], kind="reel", status="rendering")
    r = client.post(f"/api/posts/{post['id']}/publish-now")
    assert r.status_code == 409 and "being made" in r.json()["detail"]


def test_facebook_is_told_reel_or_story_and_long_clips_are_ordinary_videos():
    assert video_placement("facebook", {"publish_as": "reel", "duration": 20}) == {"contentType": "reel"}
    assert video_placement("facebook", {"publish_as": "story", "duration": 20}) == {"contentType": "story"}
    assert video_placement("facebook", {"publish_as": "reel", "duration": 75}) is None
    assert video_placement("instagram", {"publish_as": "story"}) == {"contentType": "story"}
    assert video_placement("instagram", {"publish_as": "reel"}, "https://t") == {"shareToFeed": True, "instagramThumbnail": "https://t"}
    assert video_placement("googlebusiness", {"publish_as": "reel"}) is None


def _zernio(bodies):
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
    pub._accounts = {"instagram": {"_id": "acc1"}, "facebook": {"_id": "acc2"}, "googlebusiness": {"_id": "acc3"}}
    return pub


def test_zernio_posts_a_picture_story_on_instagram_and_facebook_but_not_google(tmp_path):
    bodies: list = []
    pub = _zernio(bodies)
    pic = tmp_path / "story.jpg"
    Image.new("RGB", (10, 10)).save(pic)
    for platform in ("instagram", "facebook", "google_business"):
        assert pub.publish(platform=platform, text="Hi", media_path=pic, idempotency_key=f"k-{platform}", story=True).status == "published"
    ig, fb, google = bodies
    assert ig["platforms"][0]["platformSpecificData"] == {"contentType": "story"} == fb["platforms"][0]["platformSpecificData"]
    assert ig["mediaItems"] == [{"url": "https://cdn.example/image/jpeg", "type": "image"}]
    assert "platformSpecificData" not in google["platforms"][0]


def test_zernio_refuses_a_story_video_over_a_minute_before_uploading(tmp_path):
    bodies: list = []
    pub = _zernio(bodies)
    clip = tmp_path / "v.mp4"
    clip.write_bytes(b"0")
    r = pub.publish(platform="instagram", text="", media_path=clip, idempotency_key="k",
                    video={"path": str(clip), "publish_as": "story", "duration": 75})
    assert r.status == "failed" and "60 seconds" in r.error and bodies == []


def test_zernio_sends_the_owners_album_to_facebook(tmp_path):
    bodies: list = []
    pub = _zernio(bodies)
    pics = []
    for i in range(3):
        p = tmp_path / f"{i}.jpg"
        Image.new("RGB", (10, 10)).save(p)
        pics.append(p)
    pub.publish(platform="facebook", text="Hi", media_path=pics[0], idempotency_key="k", extra_media=tuple(pics[1:]))
    pub.publish(platform="google_business", text="Hi", media_path=pics[0], idempotency_key="k2", extra_media=tuple(pics[1:]))
    assert len(bodies[0]["mediaItems"]) == 3 and len(bodies[1]["mediaItems"]) == 1

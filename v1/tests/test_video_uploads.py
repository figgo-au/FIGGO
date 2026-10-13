"""The owner's own finished video: what phones really send (HEVC, HDR, rotated, 120 fps, no
sound), made publishable without changing what it shows; uploaded from New post or the post
editor; landscape filled to the phone screen or kept as it is; and its cover chosen.
Clips are generated tiny with ffmpeg; nothing leaves the machine."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

import brand
import config
from media import reels, video
from tests.test_media_video import stored_post

BID = "demo-wren-co"


def ffmpeg(*args: str) -> None:
    subprocess.run([video._ffmpeg(), "-hide_banner", "-loglevel", "error", "-y", *args], check=True, capture_output=True)


@pytest.fixture(scope="module")
def clips(tmp_path_factory):
    """Phone-like clips, made once for the module."""
    d = tmp_path_factory.mktemp("clips")
    raw = d / "raw.mov"
    # An iPhone portrait clip: HEVC 10-bit HLG (HDR), stored sideways with a rotation flag, 60 fps, sound.
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=60", "-f", "lavfi", "-i", "sine=frequency=330:sample_rate=48000",
           "-t", "3.4", "-c:v", "libx265", "-preset", "ultrafast", "-pix_fmt", "yuv420p10le",
           "-x265-params", "colorprim=bt2020:transfer=arib-std-b67:colormatrix=bt2020nc:log-level=error",
           "-color_primaries", "bt2020", "-color_trc", "arib-std-b67", "-colorspace", "bt2020nc", "-tag:v", "hvc1",
           "-c:a", "aac", str(raw))
    iphone = d / "iphone.mov"
    ffmpeg("-display_rotation:v:0", "90", "-i", str(raw), "-c", "copy", str(iphone))
    landscape = d / "landscape.mp4"     # a camera export: landscape, no sound
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=320x180:rate=30", "-t", "3.4", "-c:v", "libx264", "-preset", "ultrafast",
           "-pix_fmt", "yuv420p", str(landscape))
    slowmo = d / "slowmo.mp4"           # 120 fps
    ffmpeg("-f", "lavfi", "-i", "testsrc2=size=180x320:rate=120", "-f", "lavfi", "-i", "sine=frequency=440",
           "-t", "3.4", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-c:a", "aac", str(slowmo))
    return {"iphone": iphone, "landscape": landscape, "slowmo": slowmo}


@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


# --- reading and converting -------------------------------------------------------------------

def test_reads_what_phones_send(clips):
    phone = video.stream_info(clips["iphone"])
    assert (phone["width"], phone["height"]) == (180, 320)          # shown upright, not as stored
    assert phone["hdr"] and phone["codec"] == "hevc" and phone["fps"] == 60 and phone["has_audio"]
    cam = video.stream_info(clips["landscape"])
    assert (cam["width"], cam["height"]) == (320, 180) and not cam["hdr"] and not cam["has_audio"]


def test_an_iphone_hdr_clip_comes_out_upright_sdr_h264(clips, tmp_path):
    meta = video.normalise_upload(clips["iphone"], tmp_path / "o.mp4")
    assert (meta["width"], meta["height"]) == (180, 320)            # already tall: never padded or enlarged
    assert meta["codec"] == "h264" and not meta["hdr"] and meta["has_audio"] and meta["fps"] == 60
    assert meta["source"]["hdr"] and not meta["filled"]
    assert Path(meta["poster"]).exists()


def test_landscape_fills_the_phone_screen_or_keeps_its_shape(clips, tmp_path):
    filled = video.normalise_upload(clips["landscape"], tmp_path / "f.mp4", fit="fill")
    assert (filled["width"], filled["height"]) == (video.W, video.H) and filled["filled"]
    kept = video.normalise_upload(clips["landscape"], tmp_path / "k.mp4", fit="original")
    assert (kept["width"], kept["height"]) == (320, 180) and not kept["filled"]
    assert filled["has_audio"] and kept["has_audio"]                # a silent track, like every reel


def test_odd_frame_rates_become_30(clips, tmp_path):
    meta = video.normalise_upload(clips["slowmo"], tmp_path / "s.mp4")
    assert meta["fps"] == 30


def test_length_limits():
    video.check_length(45)
    video.check_length(75)
    with pytest.raises(ValueError, match="60 seconds"):
        video.check_length(75, story=True)
    with pytest.raises(ValueError, match="between 3 and 90"):
        video.check_length(2)


# --- New post with the owner's video ---------------------------------------------------------

def _upload(client, path: Path, bucket: str = "", ctype: str = "video/quicktime"):
    return client.post("/api/compose/video", files={"file": (path.name, path.read_bytes(), ctype)}, data={"bucket": bucket})


def test_new_post_with_a_finished_video(client, isolated, clips):
    brand.acknowledge_rights(BID)
    r = _upload(client, clips["landscape"], ctype="application/octet-stream")   # some phones send no type: the extension counts
    assert r.status_code == 200, r.text
    clip = r.json()
    assert clip["bucket"].startswith(f"own-{BID}-") and not clip["vertical"] and clip["duration"] == pytest.approx(3.4, abs=0.1)
    post = client.post("/api/compose", json={"platforms": ["instagram", "google_business"], "format": "reel", "bucket": clip["bucket"],
                                             "video": clip["id"], "fit": "fill", "caption": "Our new showroom, open Saturday.",
                                             "when": "now"}).json()
    assert post["status"] == "published", post
    v = post["creative"]["video"]
    assert v["kind"] == "upload" and v["status"] == "ready" and v["filled"] and v["fit"] == "fill"
    assert post["creative"]["source"] == "customer_video"
    with Image.open(post["media_path"]) as im:                      # its still is the post's picture (Google gets it)
        assert im.size[0] < im.size[1]
    sent = {s["platform"]: s for s in isolated.publisher.sent}
    assert sent["instagram"]["video"].endswith(f"{post['id']}.mp4") and "video" not in sent["google_business"]
    # The draft's copy is handed over, not left behind.
    assert not list((config.MEDIA_DIR / "compose_videos" / clip["bucket"]).glob("*.json"))


def test_a_video_can_be_a_story_only_up_to_a_minute(client, isolated, clips):
    brand.acknowledge_rights(BID)
    clip = _upload(client, clips["iphone"]).json()
    meta_path = config.MEDIA_DIR / "compose_videos" / clip["bucket"] / f"{clip['id']}.json"
    meta = json.loads(meta_path.read_text())
    meta_path.write_text(json.dumps({**meta, "duration": 75.0}))
    body = {"platforms": ["instagram"], "format": "story", "bucket": clip["bucket"], "video": clip["id"], "when": "now"}
    r = client.post("/api/compose", json=body)
    assert r.status_code == 400 and "60 seconds" in r.json()["detail"] and "reel" in r.json()["detail"]
    assert client.post("/api/compose", json={**body, "format": "post", "caption": "x"}).status_code == 400   # a video isn't a post


def test_a_video_from_another_business_or_with_photos_is_refused(client, isolated, clips):
    brand.acknowledge_rights(BID)
    clip = _upload(client, clips["landscape"]).json()
    other = clip["bucket"].replace(BID, "someone-else")
    r = client.post("/api/compose", json={"platforms": ["instagram"], "format": "reel", "bucket": other, "video": clip["id"],
                                          "caption": "x", "when": "now"})
    assert r.status_code == 400
    assert client.delete(f"/api/compose/video/{other}/{clip['id']}").status_code == 404
    assert client.delete(f"/api/compose/video/{clip['bucket']}/{clip['id']}").json() == {"ok": True}


def test_not_a_video_is_refused(client, tmp_path):
    junk = tmp_path / "notes.pdf"
    junk.write_bytes(b"%PDF-1.4")
    assert _upload(client, junk, ctype="application/pdf").status_code == 400
    fake = tmp_path / "fake.mp4"
    fake.write_bytes(b"not really a video")
    r = _upload(client, fake, ctype="video/mp4")
    assert r.status_code == 400 and "video" in r.json()["detail"].lower()


# --- the post editor --------------------------------------------------------------------------

def test_upload_in_the_editor_keeps_the_shape_when_asked(client, isolated, tmp_path, clips):
    stored_post(isolated, tmp_path)
    r = client.post("/api/posts/pst_video1/video", files={"file": ("cam.mp4", clips["landscape"].read_bytes(), "video/mp4")},
                    data={"publish_as": "reel", "fit": "original"})
    v = r.json()["video"]
    assert v["status"] == "ready" and v["fit"] == "original" and not v["filled"] and v["width"] == 320


def test_choose_a_cover(client, isolated, tmp_path, clips):
    stored_post(isolated, tmp_path)
    client.post("/api/posts/pst_video1/video", files={"file": ("cam.mp4", clips["landscape"].read_bytes(), "video/mp4")})
    got = client.get("/api/posts/pst_video1/video/covers").json()
    assert len(got["covers"]) == reels.COVER_CHOICES and got["cover_at"] is None
    first = client.get(got["covers"][2]["url"])
    assert first.status_code == 200 and first.headers["content-type"] == "image/jpeg"
    at = got["covers"][2]["at"]
    v = client.put("/api/posts/pst_video1/video/cover", json={"at": at}).json()["video"]
    assert v["cover_at"] == at and Path(v["poster"]).exists()
    # A published post's cover can't change.
    isolated.store.update_post("pst_video1", status="published")
    assert client.put("/api/posts/pst_video1/video/cover", json={"at": at}).status_code == 409

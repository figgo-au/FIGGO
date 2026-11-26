"""The Zernio publisher (prototype M6, step 4), against a FAKE Zernio.

The fake answers in the shapes Zernio's docs show (docs.zernio.com, read 25 Nov 2026) and
the old branch's live test found (old:v1/docs/PUBLISHING.md, 22 Sep 2026): a post comes back
"processing" or published; a repeat can come back as 409 with existingPostId; accountId comes
back as an object. The real service is NOT called by these tests (conftest refuses it).
"""

from __future__ import annotations

import io

import httpx
import pytest
from PIL import Image

import storage
import zernio
from publishing import media as media_prep
from publishing.base import FAILED, PROCESSING, PUBLISHED, Media
from publishing.zernio import ZernioPublisher, map_error

KEY = "figgo-post1-instagram"
UPLOAD = "https://storage.zernio.example/upload/abc?signature=xyz"
PUBLIC = "https://media.zernio.com/temp/abc.jpg"


def jpeg(width, height, mode="RGB", fmt="JPEG") -> bytes:
    out = io.BytesIO()
    Image.new(mode, (width, height), (200, 100, 50, 255)[: len(mode)] if mode != "RGB" else (200, 100, 50)).save(out, fmt)
    return out.getvalue()


def zernio_post(status="published", platform="instagram", url="https://www.instagram.com/p/abc/", **entry):
    return {"_id": "zp_1", "status": status,
            "platforms": [{"platform": platform, "status": status, "platformPostUrl": url,
                           "accountId": {"_id": "acc_ig", "platform": platform, "username": "wren"}, **entry}]}


class FakeZernio:
    """Zernio's API and its storage. Records every call; each answer can be set."""

    def __init__(self):
        self.calls: list[tuple] = []
        self.puts: list[tuple] = []
        self.post_answer = (201, {"message": "Post created", "post": zernio_post()})
        self.get_answer = (200, {"post": zernio_post()})
        self.put_status = 200

    def send(self, method, url, *, params=None, json=None, headers=None):
        path = url.removeprefix(zernio.BASE_URL)
        self.calls.append((method, path, json, headers))
        if method == "POST" and path == "/media/presign":
            return httpx.Response(200, json={"uploadUrl": UPLOAD, "publicUrl": PUBLIC, "key": "k", "expiresIn": 3600})
        if method == "POST" and path == "/posts":
            return httpx.Response(self.post_answer[0], json=self.post_answer[1])
        if method == "GET" and path.startswith("/posts/"):
            return httpx.Response(self.get_answer[0], json=self.get_answer[1])
        return httpx.Response(404, json={"error": "Not found"})

    def put(self, url, data, content_type):
        self.puts.append((url, data, content_type))
        return httpx.Response(self.put_status)


@pytest.fixture
def fake(monkeypatch) -> FakeZernio:
    f = FakeZernio()
    monkeypatch.setattr(zernio, "_send", f.send)
    monkeypatch.setattr(zernio, "_put", f.put)
    files = {"biz/posts/post1.jpg": jpeg(800, 1000), "biz/posts/tall.jpg": jpeg(900, 1600),
             "biz/posts/clip.mp4": b"mp4-bytes"}
    monkeypatch.setattr(storage, "download", lambda path: files[path])
    return f


def send(platform="instagram", path="biz/posts/post1.jpg", type_="image", key=KEY):
    return ZernioPublisher().publish(platform=platform, account_id="acc_ig", caption="Our flat white.",
                                     media=Media(path=path, type=type_), key=key)


def test_the_four_calls_presign_upload_post_with_the_key_and_publish_now(fake):
    got = send()
    assert got.status == PUBLISHED and got.url == "https://www.instagram.com/p/abc/" and got.external_id == "zp_1"
    presign, post = fake.calls
    assert presign[:2] == ("POST", "/media/presign")
    assert presign[2]["contentType"] == "image/jpeg" and presign[2]["filename"] == f"{KEY}.jpg"
    assert post[:2] == ("POST", "/posts") and post[3] == {"Idempotency-Key": KEY}
    assert post[2] == {"content": "Our flat white.", "publishNow": True,
                       "platforms": [{"platform": "instagram", "accountId": "acc_ig"}],
                       "mediaItems": [{"url": PUBLIC, "type": "image"}]}
    assert "scheduledFor" not in post[2]                   # we hold the moment: always publishNow


def test_the_upload_goes_to_zernio_s_storage_without_our_api_key(monkeypatch):
    # The conftest guard has replaced zernio._put, so load a fresh copy of zernio.py and run
    # its real _put, with httpx.put recording what it would send (nothing goes out).
    import importlib.util
    spec = importlib.util.spec_from_file_location("zernio_fresh", zernio.__file__)
    fresh = importlib.util.module_from_spec(spec)
    import sys
    monkeypatch.setitem(sys.modules, "zernio_fresh", fresh)        # its dataclass needs it
    spec.loader.exec_module(fresh)
    seen = []
    monkeypatch.setattr(httpx, "put", lambda url, **kw: (seen.append((url, kw)), httpx.Response(200))[1])
    fresh.upload(UPLOAD, b"jpeg-bytes", "image/jpeg")
    (url, kw), = seen
    assert url == UPLOAD and kw["content"] == b"jpeg-bytes"
    assert kw["headers"] == {"Content-Type": "image/jpeg"}          # no Authorization: no API key


def test_the_picture_uploaded_is_a_jpeg(fake):
    send()
    (url, data, content_type), = fake.puts
    assert url == UPLOAD and content_type == "image/jpeg" and data[:2] == bytes([0xFF, 0xD8])


def test_processing_is_reported_and_read_back_later(fake):
    fake.post_answer = (201, {"post": zernio_post(status="processing", url=None)})
    got = send()
    assert got.status == PROCESSING and got.external_id == "zp_1"
    fake.get_answer = (200, {"post": zernio_post()})
    later = ZernioPublisher().refresh(platform="instagram", external_id="zp_1")
    assert later.status == PUBLISHED and later.url == "https://www.instagram.com/p/abc/"
    assert fake.calls[-1][:2] == ("GET", "/posts/zp_1")


def test_a_409_with_existing_post_id_is_the_same_post_not_a_failure(fake):
    fake.post_answer = (409, {"error": "This exact content is already scheduled, publishing, or was posted",
                              "details": {"accountId": "acc_ig", "platform": "instagram", "existingPostId": "zp_old"}})
    fake.get_answer = (200, {"post": {**zernio_post(), "_id": "zp_old"}})
    got = send()
    assert got.status == PUBLISHED and got.external_id == "zp_old"


def test_a_repeat_of_the_key_returns_the_first_post(fake):
    fake.post_answer = (200, {"message": "Post already exists (idempotent retry)", "post": zernio_post()})
    assert send().status == PUBLISHED


def test_a_platform_that_failed_inside_a_created_post_is_failed_with_a_plain_reason(fake):
    fake.post_answer = (207, {"post": zernio_post(status="failed", url=None, errorCategory="auth_expired",
                                                  errorMessage="Error validating access token: session expired")})
    got = send()
    assert got.status == FAILED and "Reconnect it in Settings > Connections" in got.error
    assert "access token" not in got.error and got.retryable is False


def test_a_platform_rate_limit_inside_a_post_is_worth_retrying(fake):
    fake.post_answer = (207, {"post": zernio_post(status="failed", url=None, errorCategory="platform_rate_limit")})
    got = send()
    assert got.status == FAILED and got.retryable is True


@pytest.mark.parametrize("status, body, says, retry", [
    (400, {"error": "Instagram caption is 3000 characters", "code": "INSTAGRAM_CAPTION_TOO_LONG"}, "2,200", False),
    (403, {"error": "Account disconnected", "code": "ACCOUNT_DISCONNECTED"}, "Reconnect", False),
    (400, {"error": "One or more accounts do not belong to this user"}, "Reconnect", False),
    (422, {"error": "Account restricted", "code": "account_restricted"}, "Reconnect", False),
    (402, {"error": "Payment required"}, "plan", False),
    (403, {"error": "Profile over limit", "code": "PROFILE_OVER_LIMIT"}, "plan", False),
    (429, {"error": "Too many requests"}, "Try again in a minute", True),
    (503, {"error": "temporarily_unavailable"}, "Try again in a minute", True),
    (400, {"error": "Instagram Image 1: Image not found at the provided URL."}, "Try again in a minute", True),
    (400, {"error": "Something new Zernio says"}, "didn't accept the post", False),
])
def test_zernio_s_refusals_become_plain_sentences(fake, status, body, says, retry):
    fake.post_answer = (status, body)
    got = send()
    assert got.status == FAILED and says in got.error and got.retryable is retry
    assert body["error"] not in got.error                   # Zernio's own words stay in the log


def test_zernio_unreachable_is_worth_retrying(fake, monkeypatch):
    def down(*args, **kwargs):
        raise httpx.ConnectError("no route")
    monkeypatch.setattr(zernio, "_send", down)
    got = send()
    assert got.status == FAILED and got.retryable is True


def test_a_failed_upload_posts_nothing(fake):
    fake.put_status = 403
    got = send()
    assert got.status == FAILED and not any(c[1] == "/posts" for c in fake.calls)


def test_our_own_storage_down_posts_nothing(fake, monkeypatch):
    def gone(path):
        raise storage.StorageError(503, "storage is down")
    monkeypatch.setattr(storage, "download", gone)
    got = send()
    assert got.status == FAILED and got.retryable is True and fake.calls == []


def test_an_answer_without_a_post_id_is_not_counted_as_published(fake):
    fake.post_answer = (201, {"message": "ok"})
    got = send()
    assert got.status == FAILED and "Check it there" in got.error


def test_a_check_that_fails_leaves_it_processing(fake):
    fake.get_answer = (500, {"error": "oops"})
    assert ZernioPublisher().refresh(platform="instagram", external_id="zp_1").status == PROCESSING


def test_the_platform_s_own_entry_decides_not_the_whole_post(fake):
    answer = zernio_post(status="published")
    answer["status"] = "partial"                             # the other platform failed
    fake.post_answer = (207, {"post": answer})
    assert send().status == PUBLISHED


# --- The media --------------------------------------------------------------------------------

def test_a_clip_is_uploaded_as_mp4_and_is_a_reel_on_instagram(fake):
    send(path="biz/posts/clip.mp4", type_="video")
    presign, post = fake.calls
    assert presign[2]["contentType"] == "video/mp4" and fake.puts[0][1] == b"mp4-bytes"
    assert post[2]["mediaItems"] == [{"url": PUBLIC, "type": "video"}]
    assert post[2]["platforms"][0]["platformSpecificData"] == {"shareToFeed": True}


def test_a_clip_on_facebook_goes_as_an_ordinary_video(fake):
    send(platform="facebook", path="biz/posts/clip.mp4", type_="video", key="figgo-post1-facebook")
    assert "platformSpecificData" not in fake.calls[1][2]["platforms"][0]


def size_of(data: bytes) -> tuple[int, int]:
    with Image.open(io.BytesIO(data)) as picture:
        assert picture.format == "JPEG"
        return picture.size


@pytest.mark.parametrize("given, instagram", [
    ((800, 1000), (800, 1000)),            # 4:5, the tallest allowed: as it is
    ((1000, 1000), (1000, 1000)),          # square: as it is
    ((900, 1600), (1280, 1600)),           # 9:16, too tall: white sides to 4:5
    ((2000, 800), (2000, 1048)),           # 2.5:1, too wide: white above and below to 1.91:1
])
def test_instagram_gets_a_shape_it_takes_padded_never_cropped(given, instagram):
    out = media_prep.for_platform(jpeg(*given), "instagram")
    width, height = size_of(out)
    assert (width, height) == instagram and media_prep.TALLEST <= width / height <= media_prep.WIDEST


def test_facebook_gets_the_picture_s_own_shape():
    assert size_of(media_prep.for_platform(jpeg(900, 1600), "facebook")) == (900, 1600)


@pytest.mark.parametrize("mode, fmt", [("RGB", "WEBP"), ("RGBA", "PNG"), ("RGBA", "WEBP")])
def test_webp_and_png_become_jpeg_with_transparency_on_white(mode, fmt):
    out = media_prep.for_platform(jpeg(800, 1000, mode, fmt), "instagram")
    assert size_of(out) == (800, 1000)


def test_a_tall_photo_is_uploaded_padded_for_instagram(fake):
    send(path="biz/posts/tall.jpg")
    assert size_of(fake.puts[0][1]) == (1280, 1600)


# --- map_error on its own ---------------------------------------------------------------------

def test_map_error_names_the_platform():
    message, _ = map_error(zernio.ZernioError(403, "x", code="ACCOUNT_DISCONNECTED"), "facebook")
    assert message.startswith("Facebook needs linking again")


def test_a_rejected_picture_or_caption_is_a_plain_sentence_not_the_platform_s_words(fake):
    fake.post_answer = (207, {"post": zernio_post(status="failed", url=None, errorCategory="user_content",
                                                  errorMessage="(#36003) Media aspect ratio is not supported")})
    got = send()
    assert got.status == FAILED and got.retryable is False
    assert got.error == "Instagram didn't accept the post. Check the caption and picture, then try again."


def test_see_through_parts_of_a_picture_become_white_not_black():
    out = io.BytesIO()
    Image.new("RGBA", (800, 1000), (0, 0, 0, 0)).save(out, "PNG")             # fully see-through
    with Image.open(io.BytesIO(media_prep.for_platform(out.getvalue(), "facebook"))) as picture:
        assert min(picture.convert("L").getextrema()) > 240


def test_tests_can_never_reach_zernio_s_storage():
    # No fake here: only the conftest guard stands between this call and the network. The
    # address is a closed local port, so even without the guard nothing leaves the machine.
    with pytest.raises(AssertionError, match="real Zernio"):
        zernio.upload("http://127.0.0.1:9/upload", b"x", "image/jpeg")

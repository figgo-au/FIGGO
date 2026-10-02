"""The Zernio publisher against a fake HTTP server. Nothing reaches Zernio or Instagram."""

from __future__ import annotations

import json

import httpx
import pytest

import config
from publishing.zernio import ZernioPublisher, map_error

ACCOUNTS = {"accounts": [
    {"_id": "acc_other", "platform": "instagram", "username": "someoneelse", "isActive": True},
    {"_id": "acc_ig", "platform": "instagram", "username": "caretide123", "isActive": True},
]}


class FakeZernio:
    """Scripted Zernio API. `post_reply` controls what POST /v1/posts returns."""

    def __init__(self, post_reply=(200, {"post": {"_id": "zp_1", "status": "processing"}}),
                 status_reply=(200, {"post": {"_id": "zp_1", "status": "published",
                                              "platforms": [{"platformPostUrl": "https://instagram.com/p/abc"}]}})):
        self.post_reply = post_reply
        self.status_reply = status_reply
        self.calls: list[tuple[str, str, dict | bytes | None]] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        body = request.content
        try:
            parsed = json.loads(body) if body else None
        except ValueError:
            parsed = body
        self.calls.append((request.method, str(request.url), parsed, dict(request.headers)))
        path = request.url.path
        if path.endswith("/v1/accounts"):
            return httpx.Response(200, json=ACCOUNTS)
        if path.endswith("/v1/media/presign"):
            return httpx.Response(200, json={"uploadUrl": "https://r2.example/temp/up",
                                             "publicUrl": "https://media.zernio.com/temp/x.jpg"})
        if request.url.host == "r2.example":
            return httpx.Response(200)
        if path.endswith("/v1/posts") and request.method == "POST":
            code, js = self.post_reply
            return httpx.Response(code, json=js)
        if "/v1/posts/" in path:
            code, js = self.status_reply
            return httpx.Response(code, json=js)
        return httpx.Response(404, json={"message": "not found"})


@pytest.fixture
def image(tmp_path):
    p = tmp_path / "img.jpg"
    p.write_bytes(b"\xff\xd8fakejpeg")
    return p


def make(fake: FakeZernio) -> ZernioPublisher:
    return ZernioPublisher(api_key="sk_test", base_url="https://zernio.com/api",
                           http=httpx.Client(transport=httpx.MockTransport(fake.handler)))


def publish(pub, image):
    return pub.publish(platform="instagram", text="Hello Balmain", media_path=image, idempotency_key="pst_1-instagram")


def test_the_four_call_flow(image):
    fake = FakeZernio()
    r = publish(make(fake), image)
    assert r.status == "processing" and r.external_id == "zp_1"
    methods = [(m, u.split("zernio.com/api")[-1] if "zernio.com/api" in u else u) for m, u, *_ in fake.calls]
    assert methods == [("GET", "/v1/accounts"), ("POST", "/v1/media/presign"),
                       ("PUT", "https://r2.example/temp/up"), ("POST", "/v1/posts")]


def test_post_body_uses_publish_now_never_scheduled_for(image):
    fake = FakeZernio()
    publish(make(fake), image)
    _, _, body, headers = fake.calls[-1]
    assert body["publishNow"] is True
    assert "scheduledFor" not in body
    assert body["platforms"] == [{"platform": "instagram", "accountId": "acc_ig"}]
    assert body["mediaItems"] == [{"url": "https://media.zernio.com/temp/x.jpg", "type": "image"}]
    assert headers["authorization"] == "Bearer sk_test"
    assert headers["x-request-id"] == "pst_1-instagram"


def test_it_picks_the_configured_instagram_account_by_username(image):
    pub = make(FakeZernio())
    assert pub.accounts()["instagram"]["_id"] == "acc_ig"


def test_a_409_with_existing_post_id_counts_as_success(image):
    """Kalam's finding: their idempotency doesn't work as documented; dedup returns 409."""
    fake = FakeZernio(post_reply=(409, {"message": "This exact content is already scheduled...",
                                        "details": {"existingPostId": "zp_existing"}}))
    r = publish(make(fake), image)
    assert r.status == "published" and r.external_id == "zp_existing"
    assert r.url == "https://instagram.com/p/abc"


def test_caption_too_long_is_a_final_failure(image):
    fake = FakeZernio(post_reply=(400, {"message": "Instagram caption is 3000 characters...",
                                        "code": "INSTAGRAM_CAPTION_TOO_LONG"}))
    r = publish(make(fake), image)
    assert r.status == "failed" and not r.retryable and "2,200" in r.error


def test_a_server_error_is_retryable(image):
    r = publish(make(FakeZernio(post_reply=(502, {"message": "bad gateway"}))), image)
    assert r.status == "failed" and r.retryable


def test_refresh_reports_published_with_the_live_url():
    r = make(FakeZernio()).refresh(platform="instagram", external_id="zp_1")
    assert r.status == "published" and r.url == "https://instagram.com/p/abc"


def test_unconnected_platform_is_skipped_not_failed(image):
    pub = make(FakeZernio())
    assert not pub.supports("facebook")
    r = pub.publish(platform="facebook", text="x", media_path=image, idempotency_key="k")
    assert r.status == "skipped"


def test_wrong_username_means_no_instagram_account(monkeypatch):
    monkeypatch.setattr(config, "ZERNIO_INSTAGRAM_USERNAME", "nobody")
    assert not make(FakeZernio()).supports("instagram")


@pytest.mark.parametrize("status,body,retryable", [
    (401, {"message": "unauthorised"}, False),
    (400, {"message": "One or more accounts do not belong to this user"}, False),
    (429, {"message": "slow down"}, True),
    (503, {"message": "down"}, True),
    (400, {"message": "Instagram Image 1: Image not found at the provided URL."}, True),
])
def test_error_mapping(status, body, retryable):
    _, r = map_error(status, body)
    assert r is retryable


def test_a_carousel_uploads_every_slide_and_sends_them_in_order(image, tmp_path):
    slides = []
    for i in (2, 3):
        p = tmp_path / f"s{i}.jpg"
        p.write_bytes(b"\xff\xd8slide")
        slides.append(p)
    fake = FakeZernio()
    r = make(fake).publish(platform="instagram", text="Hello", media_path=image,
                           idempotency_key="pst_1-instagram", extra_media=tuple(slides))
    assert r.status == "processing"
    presigns = [c for c in fake.calls if c[1].endswith("/v1/media/presign")]
    assert [c[2]["filename"] for c in presigns] == ["img.jpg", "s2.jpg", "s3.jpg"]
    body = fake.calls[-1][2]
    assert len(body["mediaItems"]) == 3 and all(m["type"] == "image" for m in body["mediaItems"])

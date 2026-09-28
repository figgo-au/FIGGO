"""Real campaign photos: save, list, fetch, delete, and the guards around each."""

from __future__ import annotations

import io

import pytest
from PIL import Image

from media import uploads


def _jpeg(w=1200, h=900) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (30, 60, 90)).save(buf, "JPEG")
    return buf.getvalue()


def test_a_photo_round_trips(isolated):
    photo = uploads.save_photo("cmp_1", "kitchen.jpg", "image/jpeg", _jpeg())
    assert photo["id"].startswith("photo_")
    assert uploads.get_photo("cmp_1", photo["id"]) == photo
    assert uploads.list_photos("cmp_1") == [photo]


def test_a_low_res_photo_is_flagged_but_not_refused(isolated):
    photo = uploads.save_photo("cmp_1", "blurry.jpg", "image/jpeg", _jpeg(400, 300))
    assert photo["low_res"] is True


def test_a_comfortably_sized_photo_is_not_flagged(isolated):
    photo = uploads.save_photo("cmp_1", "good.jpg", "image/jpeg", _jpeg(2400, 1800))
    assert photo["low_res"] is False


def test_non_image_content_type_is_refused(isolated):
    with pytest.raises(uploads.UploadError, match="Photos only"):
        uploads.save_photo("cmp_1", "listing.pdf", "application/pdf", b"not an image")


def test_a_fake_extension_does_not_get_past_the_real_file_check(isolated):
    # A .txt file renamed to claim it's a JPEG -- the content type header lies, so the
    # actual bytes have to be checked.
    with pytest.raises(uploads.UploadError, match="doesn't look like a real image"):
        uploads.save_photo("cmp_1", "fake.jpg", "image/jpeg", b"definitely not a jpeg")


def test_an_oversized_photo_is_refused(isolated):
    huge = _jpeg() + b"\x00" * (uploads.MAX_BYTES)
    with pytest.raises(uploads.UploadError, match="12MB"):
        uploads.save_photo("cmp_1", "huge.jpg", "image/jpeg", huge)


def test_photos_are_scoped_to_their_own_campaign(isolated):
    uploads.save_photo("cmp_1", "a.jpg", "image/jpeg", _jpeg())
    uploads.save_photo("cmp_2", "b.jpg", "image/jpeg", _jpeg())
    assert len(uploads.list_photos("cmp_1")) == 1
    assert len(uploads.list_photos("cmp_2")) == 1


def test_deleting_a_photo_removes_it_and_its_file(isolated):
    photo = uploads.save_photo("cmp_1", "a.jpg", "image/jpeg", _jpeg())
    assert uploads.delete_photo("cmp_1", photo["id"]) is True
    assert uploads.get_photo("cmp_1", photo["id"]) is None
    from pathlib import Path
    assert not Path(photo["path"]).exists()


def test_deleting_a_photo_that_does_not_exist_returns_false(isolated):
    assert uploads.delete_photo("cmp_1", "photo_nope") is False


def test_the_cap_on_photos_per_campaign_is_enforced(isolated, monkeypatch):
    monkeypatch.setattr(uploads, "MAX_PHOTOS", 2)
    uploads.save_photo("cmp_1", "a.jpg", "image/jpeg", _jpeg())
    uploads.save_photo("cmp_1", "b.jpg", "image/jpeg", _jpeg())
    with pytest.raises(uploads.UploadError, match="2 photos"):
        uploads.save_photo("cmp_1", "c.jpg", "image/jpeg", _jpeg())

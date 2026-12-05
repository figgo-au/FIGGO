"""Product photos (FIGG-11): getting a photo ready (photos.prepare, with REAL image
processing), storing it (storage.py, against a FAKE Storage), and the endpoints (with a
FAKE photos table and product table, and a fake logged-in business). The real Supabase
Storage is not called by these tests.
"""

from __future__ import annotations

import io
import uuid

import httpx
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageCms

import app as app_module
import config
import photos
import products
import storage

WREN = "8c1d6f3e-1a2b-4c3d-9e8f-000000000001"
OTHER = "5e2a9b7c-1a2b-4c3d-9e8f-000000000002"
PRODUCT = "3388d67b-c71b-43a2-ae63-9c35f1d7bfdb"
GPS = 0x8825          # where EXIF keeps the location
ORIENTATION = 0x0112


def jpeg(size=(400, 300), *, exif=None, **save) -> bytes:
    out = io.BytesIO()
    Image.new("RGB", size, (200, 80, 40)).save(out, "JPEG", exif=exif or Image.Exif(), **save)
    return out.getvalue()


def opened(data: bytes) -> Image.Image:
    return Image.open(io.BytesIO(data))


# --- Getting a photo ready ------------------------------------------------------------------

def test_a_photo_comes_out_as_a_jpeg_of_the_same_size():
    out, width, height = photos.prepare(jpeg((400, 300)))
    assert opened(out).format == "JPEG" and (width, height) == (400, 300)


def test_the_location_and_camera_details_are_removed():
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"                                   # camera make
    exif.get_ifd(GPS)[2] = (33.0, 52.0, 10.0)                     # latitude
    original = jpeg(exif=exif)
    assert opened(original).getexif().get_ifd(GPS)                # it really was in there
    out, _, _ = photos.prepare(original)
    assert dict(opened(out).getexif()) == {}
    assert b"PhoneMaker" not in out


def test_a_sideways_phone_photo_is_turned_the_right_way_up():
    exif = Image.Exif()
    exif[ORIENTATION] = 6                                         # "rotate 90 degrees to show"
    out, width, height = photos.prepare(jpeg((400, 200), exif=exif))
    assert (width, height) == (200, 400)
    assert opened(out).getexif().get(ORIENTATION) is None


def test_a_big_photo_is_shrunk_and_keeps_its_shape():
    _, width, height = photos.prepare(jpeg((4000, 3000)))
    assert (width, height) == (2000, 1500)


def test_a_small_photo_is_never_enlarged():
    assert photos.prepare(jpeg((640, 480)))[1:] == (640, 480)


def test_a_transparent_png_is_set_on_white():
    picture = Image.new("RGBA", (50, 50), (0, 0, 0, 0))
    out = io.BytesIO()
    picture.save(out, "PNG")
    result = opened(photos.prepare(out.getvalue())[0])
    assert result.mode == "RGB" and min(result.getpixel((25, 25))) > 245


def test_the_colour_profile_is_kept():
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    out, _, _ = photos.prepare(jpeg(icc_profile=profile))
    assert opened(out).info.get("icc_profile") == profile


@pytest.mark.parametrize("data", [b"not a picture", b"", b"GIF89a" + b"\0" * 20])
def test_what_isnt_a_photo_is_refused(data):
    with pytest.raises(photos.PhotoRefused) as caught:
        photos.prepare(data)
    assert str(caught.value) == photos.NOT_A_PHOTO


def test_a_gif_is_refused():
    out = io.BytesIO()
    Image.new("RGB", (10, 10)).save(out, "GIF")
    with pytest.raises(photos.PhotoRefused):
        photos.prepare(out.getvalue())


def test_a_file_over_10_mb_is_refused():
    with pytest.raises(photos.PhotoRefused) as caught:
        photos.prepare(b"x" * (photos.MAX_BYTES + 1))
    assert str(caught.value) == photos.TOO_BIG


def test_a_photo_with_too_many_pixels_is_refused_before_it_is_opened_in_full():
    out = io.BytesIO()
    Image.new("1", (8000, 6000)).save(out, "PNG")                 # 48 megapixels, a small file
    with pytest.raises(photos.PhotoRefused) as caught:
        photos.prepare(out.getvalue())
    assert "pixels" in str(caught.value)


# --- storage.py against a fake Storage -----------------------------------------------------------

class FakeStorage:
    """Stands in for Supabase Storage: files kept in memory. Set `status` to make every
    call fail with it."""

    def __init__(self):
        self.files: dict[str, bytes] = {}
        self.calls: list[tuple[str, str, dict]] = []
        self.status = 200

    def __call__(self, method, url, *, content=None, json=None, headers=None):
        self.calls.append((method, url, headers or {}))
        if self.status >= 400:
            return httpx.Response(self.status, json={"error": "refused"})
        prefix = f"{config.SUPABASE_URL}/storage/v1/object/{storage.BUCKET}/"
        path = url.removeprefix(prefix)
        if method == "POST" and url.endswith("/bucket"):
            return httpx.Response(200, json={"name": storage.BUCKET})
        if method == "POST":
            self.files[path] = content
            return httpx.Response(200, json={"Key": path})
        if method == "GET" and path in self.files:
            return httpx.Response(200, content=self.files[path])
        if method == "DELETE" and path in self.files:
            del self.files[path]
            return httpx.Response(200, json={"message": "deleted"})
        return httpx.Response(404, json={"error": "not_found"})


@pytest.fixture
def fake_storage(monkeypatch) -> FakeStorage:
    fake = FakeStorage()
    monkeypatch.setattr(storage, "_send", fake)
    return fake


def test_upload_uses_the_secret_key_never_overwrites_and_reads_back(fake_storage):
    storage.upload("biz/prod/p1.jpg", b"jpeg-bytes", "image/jpeg")
    method, url, headers = fake_storage.calls[0]
    assert (method, url) == ("POST", "https://test-project.supabase.co/storage/v1/object/figgo-files/biz/prod/p1.jpg")
    assert headers["x-upsert"] == "false" and headers["Content-Type"] == "image/jpeg"
    assert storage.download("biz/prod/p1.jpg") == b"jpeg-bytes"
    storage.remove("biz/prod/p1.jpg")
    assert fake_storage.files == {}


@pytest.mark.parametrize("path", ["../other-bucket/x.jpg", "a/../../b.jpg", "a//b.jpg", "/a.jpg", "a/./b.jpg"])
def test_a_path_cannot_step_outside_the_bucket(fake_storage, path):
    with pytest.raises(ValueError):
        storage.upload(path, b"x", "image/jpeg")
    assert fake_storage.calls == []


def test_making_the_bucket_twice_is_fine(fake_storage):
    assert "created" in storage.ensure_bucket()
    fake_storage.status = 400                        # Supabase: it already exists
    assert "already there" in storage.ensure_bucket()
    fake_storage.status = 401
    with pytest.raises(storage.StorageError):
        storage.ensure_bucket()


def test_without_the_secret_key_storage_is_never_called(fake_storage, monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "")
    with pytest.raises(storage.StorageError):
        storage.upload("a/b.jpg", b"x", "image/jpeg")
    assert fake_storage.calls == []


# --- The endpoints ---------------------------------------------------------------------------------

@pytest.fixture
def table(monkeypatch) -> dict:
    """A fake figgo.product_photos, {photo_id: row}, and one product of WREN's."""
    rows: dict[str, dict] = {}
    product = {"id": PRODUCT, "name": "House Blend", "category": "Coffee beans"}
    monkeypatch.setattr(products, "get", lambda b, pid: dict(product) if (b, pid) == (WREN, PRODUCT) else None)

    def add(business_id, product_id, photo_id, path, width, height):
        rows[photo_id] = {"business": business_id, "product": product_id, "path": path,
                          "width": width, "height": height}
        return {"id": photo_id, "width": width, "height": height}

    def get(business_id, product_id, photo_id):
        r = rows.get(photo_id)
        return {"id": photo_id, "storage_path": r["path"]} if r and (r["business"], r["product"]) == (business_id, product_id) else None

    def delete(business_id, product_id, photo_id):
        return rows.pop(photo_id)["path"] if get(business_id, product_id, photo_id) else None

    def list_for(business_id, product_ids):
        found = {}
        for pid, r in rows.items():
            if r["business"] == business_id and r["product"] in product_ids:
                found.setdefault(r["product"], []).append({"id": pid, "width": r["width"], "height": r["height"]})
        return found

    monkeypatch.setattr(photos, "add", add)
    monkeypatch.setattr(photos, "get", get)
    monkeypatch.setattr(photos, "delete", delete)
    monkeypatch.setattr(photos, "list_for", list_for)
    monkeypatch.setattr(photos, "count", lambda b, pid: sum(1 for r in rows.values() if (r["business"], r["product"]) == (b, pid)))
    return rows


@pytest.fixture
def as_business():
    def as_(business_id):
        app_module.app.dependency_overrides[app_module.current_business] = lambda: business_id
    yield as_
    app_module.app.dependency_overrides.clear()


@pytest.fixture
def client(table, fake_storage, as_business) -> TestClient:
    as_business(WREN)
    return TestClient(app_module.app)


PHOTOS = f"/api/products/{PRODUCT}/photos"


def upload(client, data=None, content_type="image/jpeg"):
    return client.post(PHOTOS, content=jpeg() if data is None else data,
                       headers={"Content-Type": content_type})


def test_adding_a_photo_stores_it_and_shows_it_on_the_product(client, fake_storage):
    r = upload(client)
    assert r.status_code == 201
    photo = r.json()
    assert (photo["width"], photo["height"]) == (400, 300)
    assert list(fake_storage.files) == [f"{WREN}/{PRODUCT}/{photo['id']}.jpg"]
    shown = client.get(f"{PHOTOS}/{photo['id']}")
    assert shown.status_code == 200 and shown.headers["content-type"] == "image/jpeg"
    assert opened(shown.content).size == (400, 300)


def test_a_product_has_up_to_five_photos(client):
    for _ in range(photos.MAX_PER_PRODUCT):
        assert upload(client).status_code == 201
    r = upload(client)
    assert r.status_code == 409 and r.json()["detail"] == photos.TOO_MANY


def test_removing_a_photo_removes_the_file_too(client, fake_storage, table):
    photo = upload(client).json()
    assert client.delete(f"{PHOTOS}/{photo['id']}").json() == {"ok": True}
    assert fake_storage.files == {} and table == {}
    assert client.get(f"{PHOTOS}/{photo['id']}").status_code == 404


@pytest.mark.parametrize("content_type", ["text/plain", "image/gif", "application/json", ""])
def test_only_jpg_png_and_webp_are_taken(client, fake_storage, content_type):
    assert upload(client, content_type=content_type).status_code == 415
    assert fake_storage.files == {}


def test_an_avif_photo_saved_with_a_jpg_name_is_taken_and_kept_as_a_jpeg(client, fake_storage):
    # Online shops serve AVIF; saved from a browser it often gets a .jpg name and type.
    out = io.BytesIO()
    Image.new("RGB", (400, 300), (30, 120, 80)).save(out, "AVIF")
    r = upload(client, data=out.getvalue(), content_type="image/jpeg")
    assert r.status_code == 201, r.text
    [kept] = fake_storage.files.values()
    assert Image.open(io.BytesIO(kept)).format == "JPEG"


def test_a_file_that_isnt_a_photo_is_refused(client, fake_storage):
    r = upload(client, data=b"<html>not a photo</html>")
    assert r.status_code == 415 and r.json()["detail"] == photos.NOT_A_PHOTO
    assert fake_storage.files == {}


def test_a_file_over_10_mb_is_refused_without_reading_it_all(client, fake_storage):
    r = upload(client, data=b"x" * (photos.MAX_BYTES + 1))
    assert r.status_code == 413 and r.json()["detail"] == photos.TOO_BIG
    assert fake_storage.files == {}


def test_if_storage_fails_nothing_is_recorded(client, fake_storage, table):
    fake_storage.status = 500
    r = upload(client)
    assert r.status_code == 502 and table == {}


def test_if_the_record_fails_the_file_is_removed(client, fake_storage, monkeypatch):
    def broken(*args):
        raise RuntimeError("database down")
    monkeypatch.setattr(photos, "add", broken)
    with pytest.raises(RuntimeError):
        upload(client)
    assert fake_storage.files == {}


def test_another_business_can_neither_add_see_nor_remove_photos(client, as_business, fake_storage):
    photo = upload(client).json()
    as_business(OTHER)
    assert upload(client).status_code == 404
    assert client.get(f"{PHOTOS}/{photo['id']}").status_code == 404
    assert client.delete(f"{PHOTOS}/{photo['id']}").status_code == 404
    assert len(fake_storage.files) == 1


def test_a_product_shows_its_photos_cover_first(client):
    first = upload(client).json()
    second = upload(client).json()
    assert [p["id"] for p in client.get(f"/api/products/{PRODUCT}").json()["photos"]] == [first["id"], second["id"]]


def test_without_the_secret_key_photos_say_they_arent_set_up(client, fake_storage, monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "")
    r = upload(client)
    assert r.status_code == 503 and r.json()["detail"] == app_module.PHOTOS_UNAVAILABLE
    assert fake_storage.calls == []


def test_nobody_logged_in_is_refused(table, fake_storage):
    r = TestClient(app_module.app).post(PHOTOS, content=jpeg(), headers={"Content-Type": "image/jpeg"})
    assert r.status_code == 401 and fake_storage.files == {}


def test_an_unknown_photo_is_not_found(client):
    assert client.get(f"{PHOTOS}/{uuid.uuid4()}").status_code == 404

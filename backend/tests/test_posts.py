"""Posts (prototype M6, step 2): make, list, view, edit and approve, through /api/posts.

The database is FAKED: `table` stands in for posts.py's storage functions, products.get and
photos.get, so the SQL is NOT run here (tests/db/test_posts_storage.py runs it against a real
database). File storage is faked too (`files`). The logged-in business and person are faked
through FastAPI's dependency_overrides (test_business.py tests the real ones).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import app as app_module
import config
import photos
import posts
import products
import storage

WREN = "8c1d6f3e-1a2b-4c3d-9e8f-000000000001"            # a business id
OTHER = "5e2a9b7c-1a2b-4c3d-9e8f-000000000002"
OWNER = {"id": "0f0e0d0c-0000-4000-8000-00000000000a", "email": "owner@wren.example", "name": "Sam"}
PRODUCT = "11111111-2222-4333-8444-555555555555"
PHOTO = "66666666-7777-4888-9999-000000000000"
OTHER_PRODUCT = "11111111-2222-4333-8444-666666666666"
OTHER_PHOTO = "66666666-7777-4888-9999-111111111111"
LISTING = {"ai_tagline": "Our everyday flat white.",
           "ai_description": "Roasted in Marrickville each week. Smooth, with a chocolate finish.",
           "ai_highlights": ["Locally roasted", "Oat milk on request"],
           "ai_enhanced_at": datetime(2026, 11, 20, tzinfo=timezone.utc)}
CAPTION = ("Our everyday flat white.\n\nRoasted in Marrickville each week. Smooth, with a chocolate "
           "finish.\n\n• Locally roasted\n• Oat milk on request")


class Table:
    """The fake database: products, photos, posts and publications, by business."""

    def __init__(self):
        self.products = {(WREN, PRODUCT): {"id": PRODUCT, "name": "Flat white", **LISTING},
                         (OTHER, OTHER_PRODUCT): {"id": OTHER_PRODUCT, "name": "Latte", **LISTING}}
        self.photos = {(WREN, PRODUCT, PHOTO): {"id": PHOTO, "storage_path": f"{WREN}/{PRODUCT}/{PHOTO}.jpg"},
                       (OTHER, OTHER_PRODUCT, OTHER_PHOTO): {"id": OTHER_PHOTO,
                                                             "storage_path": f"{OTHER}/{OTHER_PRODUCT}/{OTHER_PHOTO}.jpg"}}
        self.posts: dict[tuple[str, str], dict] = {}
        self.publications: dict[tuple[str, str], list[dict]] = {}
        self.create_fails = False
        self.clock = 0

    def create(self, business_id, post_id, fields):
        if self.create_fails:
            raise RuntimeError("the database is down")
        assert (business_id, fields["product_id"]) in self.products      # the database's foreign key
        self.clock += 1
        row = {"id": post_id, **fields, "status": posts.DRAFT, "approved_at": None, "approved_by": None,
               "attempts": 0, "created_at": datetime(2026, 11, 26, 0, 0, self.clock, tzinfo=timezone.utc),
               "updated_at": None}
        self.posts[(business_id, post_id)] = row
        return dict(row)

    def get(self, business_id, post_id):
        row = self.posts.get((business_id, post_id))
        return dict(row) if row else None

    def list_for(self, business_id, product_id=None):
        rows = [dict(r) for (b, _), r in self.posts.items()
                if b == business_id and (product_id is None or r["product_id"] == product_id)]
        return sorted(rows, key=lambda r: r["created_at"], reverse=True)

    def update_caption(self, business_id, post_id, caption):
        row = self.posts.get((business_id, post_id))
        if not row or row["status"] != posts.DRAFT:
            return None
        row["caption"] = caption
        return dict(row)

    def approve(self, business_id, post_id, user_id):
        row = self.posts.get((business_id, post_id))
        if not row or row["status"] != posts.DRAFT:
            return None
        row.update(status=posts.APPROVED, approved_by=user_id, approved_at=datetime(2026, 11, 26, tzinfo=timezone.utc))
        return dict(row)

    def publications_for(self, business_id, post_ids):
        return {p: list(self.publications.get((business_id, p), [])) for p in post_ids}


@pytest.fixture
def table(monkeypatch) -> Table:
    t = Table()
    for name in ("create", "get", "list_for", "update_caption", "approve"):
        monkeypatch.setattr(posts, name, getattr(t, name))
    monkeypatch.setattr(posts, "publications", t.publications_for)
    monkeypatch.setattr(products, "get", lambda business_id, product_id: t.products.get((business_id, product_id)))
    monkeypatch.setattr(photos, "get", lambda business_id, product_id, photo_id:
                        t.photos.get((business_id, product_id, photo_id)))
    return t


class Files:
    """The fake private bucket."""

    def __init__(self):
        self.files = {f"{WREN}/{PRODUCT}/{PHOTO}.jpg": b"wren-photo-jpeg",
                      f"{OTHER}/{OTHER_PRODUCT}/{OTHER_PHOTO}.jpg": b"other-photo-jpeg"}
        self.down = False

    def upload(self, path, data, content_type):
        if self.down:
            raise storage.StorageError(0, "storage is down")
        assert path not in self.files                    # storage never overwrites
        self.files[path] = data

    def download(self, path):
        if self.down:
            raise storage.StorageError(0, "storage is down")
        return self.files[path]

    def remove(self, path):
        self.files.pop(path, None)


@pytest.fixture
def files(monkeypatch) -> Files:
    f = Files()
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
    for name in ("upload", "download", "remove"):
        monkeypatch.setattr(storage, name, getattr(f, name))
    return f


@pytest.fixture
def as_business():
    """Make every request come from this business (and its owner): as_business(WREN)."""
    def as_(business_id):
        app_module.app.dependency_overrides[app_module.current_business] = lambda: business_id
        app_module.app.dependency_overrides[app_module.current_user] = lambda: OWNER
    yield as_
    app_module.app.dependency_overrides.clear()


@pytest.fixture
def client(table, files, as_business) -> TestClient:
    as_business(WREN)
    return TestClient(app_module.app)


def make(client, product=PRODUCT, photo=PHOTO):
    return client.post(f"/api/products/{product}/posts", json={"media": {"kind": "photo", "id": photo}})


# --- 1. Make a post -----------------------------------------------------------------------

def test_a_post_starts_as_a_draft_captioned_with_the_listing_copy(client, files):
    r = make(client)
    assert r.status_code == 201
    post = r.json()
    assert post["status"] == "draft" and post["caption"] == CAPTION and post["publications"] == []
    assert post["product_id"] == PRODUCT
    assert post["media"] == {"kind": "photo", "id": PHOTO, "type": "image", "url": f"/api/posts/{post['id']}/media"}


def test_the_post_keeps_its_own_copy_of_the_photo(client, files, table):
    post = make(client).json()
    path = f"{WREN}/posts/{post['id']}.jpg"
    assert files.files[path] == b"wren-photo-jpeg"
    files.remove(f"{WREN}/{PRODUCT}/{PHOTO}.jpg")           # the owner deletes the photo later
    assert client.get(f"/api/posts/{post['id']}/media").content == b"wren-photo-jpeg"


def test_without_listing_copy_there_is_no_caption_to_start_from(client, table, files):
    table.products[(WREN, PRODUCT)]["ai_enhanced_at"] = None
    r = make(client)
    assert r.status_code == 409 and "listing copy" in r.json()["detail"]
    assert table.posts == {} and not any("/posts/" in p for p in files.files)


@pytest.mark.parametrize("product, photo", [(PRODUCT, OTHER_PHOTO), (PRODUCT, str(uuid.uuid4()))])
def test_only_this_product_s_own_photo_can_be_used(client, table, product, photo):
    r = make(client, product, photo)
    assert r.status_code == 404 and table.posts == {}


def test_another_business_s_product_is_not_found(client, table):
    r = make(client, OTHER_PRODUCT, OTHER_PHOTO)
    assert r.status_code == 404 and r.json()["detail"] == app_module.NO_SUCH_PRODUCT
    assert table.posts == {}


@pytest.mark.parametrize("body", [{}, {"media": {"kind": "generation", "id": PHOTO}},
                                  {"media": {"kind": "photo", "id": "not-a-uuid"}}, {"media": {"kind": "photo"}}])
def test_a_bad_request_is_refused(client, table, body):
    assert client.post(f"/api/products/{PRODUCT}/posts", json=body).status_code == 422
    assert table.posts == {}


def test_storage_down_says_try_again_and_keeps_nothing(client, table, files):
    files.down = True
    r = make(client)
    assert r.status_code == 502 and table.posts == {}


def test_if_the_post_can_t_be_saved_its_copy_of_the_photo_is_removed(table, files, as_business):
    as_business(WREN)
    table.create_fails = True
    r = TestClient(app_module.app, raise_server_exceptions=False).post(
        f"/api/products/{PRODUCT}/posts", json={"media": {"kind": "photo", "id": PHOTO}})
    assert r.status_code == 500
    assert not any("/posts/" in p for p in files.files)


def test_without_storage_settings_posts_say_they_aren_t_available(client, table, monkeypatch):
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "")
    r = make(client)
    assert r.status_code == 503 and r.json()["detail"] == app_module.POSTS_UNAVAILABLE


# --- 2. List and view ---------------------------------------------------------------------

def test_posts_are_listed_newest_first_and_by_product(client):
    first, second = make(client).json(), make(client).json()
    assert [p["id"] for p in client.get("/api/posts").json()["posts"]] == [second["id"], first["id"]]
    assert len(client.get("/api/posts", params={"product_id": PRODUCT}).json()["posts"]) == 2
    assert client.get("/api/posts", params={"product_id": OTHER_PRODUCT}).json()["posts"] == []


def test_a_post_shows_each_platform_s_result(client, table):
    post = make(client).json()
    table.publications[(WREN, post["id"])] = [{
        "platform": "instagram", "status": "published", "platform_post_url": "https://www.instagram.com/p/abc/",
        "last_error": None, "zernio_account_id": "acc_1", "zernio_post_id": "zp_1", "media_url": "https://media.zernio.com/x"}]
    shown = client.get(f"/api/posts/{post['id']}").json()
    assert shown["publications"] == [{"platform": "instagram", "status": "published",
                                      "url": "https://www.instagram.com/p/abc/", "error": None}]


def test_the_browser_never_sees_zernio_s_ids_storage_paths_or_who_approved(client, table):
    post = make(client).json()
    table.publications[(WREN, post["id"])] = [{
        "platform": "instagram", "status": "pending", "platform_post_url": None, "last_error": None,
        "zernio_account_id": "acc_secret", "zernio_post_id": "zp_secret", "media_url": "https://media.zernio.com/secret"}]
    client.post(f"/api/posts/{post['id']}/approve")
    for answer in (client.get(f"/api/posts/{post['id']}"), client.get("/api/posts")):
        text = answer.text
        assert "secret" not in text and f"{WREN}/posts" not in text and OWNER["id"] not in text


def test_an_unknown_post_is_not_found(client):
    for r in (client.get(f"/api/posts/{uuid.uuid4()}"), client.get(f"/api/posts/{uuid.uuid4()}/media"),
              client.patch(f"/api/posts/{uuid.uuid4()}", json={"caption": "x"}),
              client.post(f"/api/posts/{uuid.uuid4()}/approve")):
        assert r.status_code == 404 and r.json()["detail"] == app_module.NO_SUCH_POST


def test_an_address_that_is_not_a_post_id_is_refused(client):
    assert client.get("/api/posts/not-a-post").status_code == 422


def test_the_media_is_served_as_a_picture_only_to_its_business(client, as_business):
    post = make(client).json()
    r = client.get(f"/api/posts/{post['id']}/media")
    assert r.status_code == 200 and r.headers["content-type"] == "image/jpeg"
    assert r.headers["cache-control"] == "private, max-age=86400"
    as_business(OTHER)
    assert client.get(f"/api/posts/{post['id']}/media").status_code == 404


# --- 3. Edit and approve ------------------------------------------------------------------

def test_a_draft_s_caption_can_be_edited_and_is_trimmed(client):
    post = make(client).json()
    r = client.patch(f"/api/posts/{post['id']}", json={"caption": "  Fresh words  "})
    assert r.status_code == 200 and r.json()["caption"] == "Fresh words"


@pytest.mark.parametrize("caption", ["", "   ", "x" * (posts.CAPTION_MAX + 1)])
def test_an_empty_or_overlong_caption_is_refused(client, caption):
    post = make(client).json()
    assert client.patch(f"/api/posts/{post['id']}", json={"caption": caption}).status_code == 422


def test_approving_fixes_the_caption(client, table):
    post = make(client).json()
    approved = client.post(f"/api/posts/{post['id']}/approve")
    assert approved.status_code == 200 and approved.json()["status"] == "approved"
    assert table.posts[(WREN, post["id"])]["approved_by"] == OWNER["id"]
    r = client.patch(f"/api/posts/{post['id']}", json={"caption": "Changed after approval"})
    assert r.status_code == 409 and "approved" in r.json()["detail"]
    assert client.get(f"/api/posts/{post['id']}").json()["caption"] == CAPTION


def test_a_post_is_approved_once(client):
    post = make(client).json()
    client.post(f"/api/posts/{post['id']}/approve")
    again = client.post(f"/api/posts/{post['id']}/approve")
    assert again.status_code == 409 and again.json()["detail"] == "This post is already approved."


# --- 4. One business, never another's ------------------------------------------------------

def test_a_business_never_sees_or_changes_another_business_s_posts(client, as_business, table):
    post = make(client).json()
    as_business(OTHER)
    assert client.get("/api/posts").json()["posts"] == []
    assert client.get(f"/api/posts/{post['id']}").status_code == 404
    assert client.patch(f"/api/posts/{post['id']}", json={"caption": "Other's words"}).status_code == 404
    assert client.post(f"/api/posts/{post['id']}/approve").status_code == 404
    as_business(WREN)
    shown = client.get(f"/api/posts/{post['id']}").json()
    assert shown["caption"] == CAPTION and shown["status"] == "draft"


@pytest.mark.parametrize("method, path", [
    ("post", f"/api/products/{PRODUCT}/posts"), ("get", "/api/posts"), ("get", f"/api/posts/{PRODUCT}"),
    ("patch", f"/api/posts/{PRODUCT}"), ("post", f"/api/posts/{PRODUCT}/approve"),
    ("get", f"/api/posts/{PRODUCT}/media")])
def test_nobody_logged_in_is_refused(table, files, method, path):
    r = getattr(TestClient(app_module.app), method)(path, **({"json": {}} if method in ("post", "patch") else {}))
    assert r.status_code == 401


# --- 5. The caption from the listing copy --------------------------------------------------

def caption(**listing):
    return posts.caption_from({"ai_enhanced_at": datetime(2026, 11, 20, tzinfo=timezone.utc),
                               "ai_tagline": None, "ai_description": None, "ai_highlights": [], **listing})


def test_no_listing_copy_no_caption():
    assert posts.caption_from({"ai_enhanced_at": None, "ai_tagline": "x"}) is None
    assert caption() is None                                    # saved, but every part empty


def test_blank_parts_are_left_out():
    assert caption(ai_tagline="  ", ai_description="Just this.", ai_highlights=["", " "]) == "Just this."
    assert caption(ai_highlights=["One"]) == "• One"


def test_highlights_go_first_when_the_copy_is_too_long():
    long = "A sentence. " * 150                               # 1,800 characters
    got = caption(ai_tagline="Tag.", ai_description=long, ai_highlights=["h" * 200, "i" * 200])
    assert got == f"Tag.\n\n{long.strip()}" and len(got) <= posts.CAPTION_MAX


def test_an_overlong_description_ends_at_its_last_full_sentence():
    text = ("Every word counts here. " * 120).strip()            # 2,879 characters
    got = caption(ai_description=text)
    assert len(got) <= posts.CAPTION_MAX and got.endswith("counts here.")
    assert text.startswith(got)                                # nothing reworded, only cut


def test_with_no_sentence_end_it_ends_at_a_whole_word():
    got = caption(ai_description=("word " * 600).strip())
    assert len(got) <= posts.CAPTION_MAX and got.endswith("word") and "  " not in got

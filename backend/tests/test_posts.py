"""Posts (prototype M6, step 2): make, list, view, edit and approve, through /api/posts.

The database is FAKED: `table` stands in for posts.py's storage functions, products.get and
photos.get, so the SQL is NOT run here (tests/db/test_posts_storage.py runs it against a real
database). File storage is faked too (`files`). The logged-in business and person are faked
through FastAPI's dependency_overrides (test_business.py tests the real ones).
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import app as app_module
import config
import connections
import photos
import posts
import products
import publishing
import storage
from publishing import flow
from publishing.base import FAILED, PROCESSING, PUBLISHED, Publisher, Result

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
        return {p: [dict(r) for r in self.publications.get((business_id, p), [])] for p in post_ids}

    def claim(self, business_id, post_id):
        row = self.posts.get((business_id, post_id))
        if not row or row["status"] not in posts.PUBLISHABLE:
            return None
        row["status"] = posts.PUBLISHING
        row["attempts"] += 1
        row["updated_at"] = datetime.now(timezone.utc)
        return dict(row)

    def finish(self, business_id, post_id, status):
        row = self.posts.get((business_id, post_id))
        if not row or row["status"] != posts.PUBLISHING:
            return None
        row["status"] = status
        row["updated_at"] = datetime.now(timezone.utc)
        return dict(row)

    def save_publication(self, business_id, post_id, platform, row):
        assert (business_id, post_id) in self.posts              # the database's foreign key
        full = {"platform": platform, "zernio_post_id": None, "status": posts.P_PENDING,
                "platform_post_url": None, "media_url": None, "media_uploaded_at": None,
                "last_error": None, "published_at": None, **row, "updated_at": datetime.now(timezone.utc)}
        kept = [r for r in self.publications.get((business_id, post_id), []) if r["platform"] != platform]
        self.publications[(business_id, post_id)] = sorted(kept + [full], key=lambda r: r["platform"])
        return dict(full)


@pytest.fixture
def table(monkeypatch) -> Table:
    t = Table()
    for name in ("create", "get", "list_for", "update_caption", "approve", "claim", "finish", "save_publication"):
        monkeypatch.setattr(posts, name, getattr(t, name))
    # Each business's linked accounts (connections.accounts_for).
    t.linked = {WREN: {"instagram": {"zernio_account_id": "wren-ig", "handle": "wren"},
                       "facebook": {"zernio_account_id": "wren-fb", "handle": "Wren"}},
                OTHER: {"instagram": {"zernio_account_id": "other-ig", "handle": "other"}}}
    monkeypatch.setattr(connections, "accounts_for", lambda business_id: dict(t.linked.get(business_id, {})))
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


@pytest.mark.parametrize("body", [{}, {"media": {"kind": "upload", "id": PHOTO}},
                                  {"media": {"kind": "photo", "id": "not-a-uuid"}}, {"media": {"kind": "photo"}}])
def test_a_bad_request_is_refused(client, table, body):
    assert client.post(f"/api/products/{PRODUCT}/posts", json=body).status_code == 422
    assert table.posts == {}


# --- A picture or reel FIGGO made for the product (agent/making.py) ------------------------

MADE_PICTURE = "77777777-0000-4000-8000-000000000001"
MADE_REEL = "77777777-0000-4000-8000-000000000002"
STILL_MAKING = "77777777-0000-4000-8000-000000000003"


@pytest.fixture
def made(monkeypatch, files):
    """Two finished outputs of WREN's product (a PNG picture, a reel) and one still being made."""
    import io
    from PIL import Image
    from agent import outputs as agent_outputs
    png = io.BytesIO()
    Image.new("RGBA", (64, 80), (10, 120, 90, 255)).save(png, "PNG")
    rows = {
        MADE_PICTURE: {"id": MADE_PICTURE, "kind": "image", "status": "done",
                       "storage_path": f"{WREN}/{PRODUCT}/generated/{MADE_PICTURE}.png"},
        MADE_REEL: {"id": MADE_REEL, "kind": "video", "status": "done",
                    "storage_path": f"{WREN}/{PRODUCT}/generated/{MADE_REEL}.mp4"},
        STILL_MAKING: {"id": STILL_MAKING, "kind": "image", "status": "working", "storage_path": None},
    }
    files.files[rows[MADE_PICTURE]["storage_path"]] = png.getvalue()
    files.files[rows[MADE_REEL]["storage_path"]] = b"mp4-bytes"
    monkeypatch.setattr(agent_outputs, "get", lambda b, p, i: rows.get(i) if (b, p) == (WREN, PRODUCT) else None)
    monkeypatch.setattr(storage, "signed_url", lambda path, seconds=3600: f"https://signed.test/{path}")
    return rows


def make_from(client, output_id, product=PRODUCT):
    return client.post(f"/api/products/{product}/posts", json={"media": {"kind": "generation", "id": output_id}})


def test_a_made_picture_becomes_a_post_kept_as_a_jpeg(client, files, made):
    r = make_from(client, MADE_PICTURE)
    assert r.status_code == 201, r.text
    post = r.json()
    assert post["media"] == {"kind": "generation", "id": MADE_PICTURE, "type": "image",
                             "url": f"/api/posts/{post['id']}/media"}
    kept = files.files[f"{WREN}/posts/{post['id']}.jpg"]
    assert kept[:3] == bytes([0xFF, 0xD8, 0xFF])               # a JPEG, not the PNG
    assert post["caption"] == CAPTION


def test_a_made_reel_becomes_a_video_post_shown_through_a_signed_link(client, files, made):
    post = make_from(client, MADE_REEL).json()
    assert post["media"]["type"] == "video"
    path = f"{WREN}/posts/{post['id']}.mp4"
    assert files.files[path] == b"mp4-bytes"
    shown = client.get(f"/api/posts/{post['id']}/media", follow_redirects=False)
    assert shown.status_code == 307 and shown.headers["location"] == f"https://signed.test/{path}"


@pytest.mark.parametrize("output_id", [STILL_MAKING, str(uuid.uuid4())])
def test_only_a_finished_output_of_this_product_can_be_posted(client, table, made, output_id):
    assert make_from(client, output_id).status_code == 404 and table.posts == {}


def test_another_products_output_is_not_found(client, table, made):
    assert make_from(client, MADE_PICTURE, OTHER_PRODUCT).status_code == 404 and table.posts == {}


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
                                      "url": "https://www.instagram.com/p/abc/", "error": None,
                                      "practice": False}]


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
    ("get", f"/api/posts/{PRODUCT}/media"), ("post", f"/api/posts/{PRODUCT}/publish")])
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


# --- 6. Publish (M6 step 3) -----------------------------------------------------------------
# The publisher is FAKED (`publisher`): each test says what each platform answers. The real
# default, DryRun, has its own tests at the end.

class FakePublisher(Publisher):
    name = "fake"

    def __init__(self):
        self.sent: list[dict] = []
        self.answers: dict[str, object] = {}          # platform -> Result, or an exception to raise
        self.later: dict[str, Result] = {}            # platform -> what a check finds later
        self.asked: list[tuple] = []

    def publish(self, *, platform, account_id, caption, media, key, media_url=None):
        self.sent.append({"platform": platform, "account_id": account_id, "caption": caption,
                          "media": media.path, "key": key})
        answer = self.answers.get(platform, Result(status=PUBLISHED, external_id=f"zp-{platform}",
                                                   url=f"https://{platform}.example/p/1"))
        if isinstance(answer, Exception):
            raise answer
        return answer

    def refresh(self, *, platform, external_id):
        self.asked.append((platform, external_id))
        return self.later.get(platform, Result(status=PUBLISHED, external_id=external_id,
                                               url=f"https://{platform}.example/p/later"))


@pytest.fixture
def publisher(monkeypatch) -> FakePublisher:
    fake = FakePublisher()
    monkeypatch.setattr(flow, "get_publisher", lambda: fake)
    return fake


def approved(client) -> dict:
    post = make(client).json()
    client.post(f"/api/posts/{post['id']}/approve")
    return post


def publish(client, post, platforms=None):
    return client.post(f"/api/posts/{post['id']}/publish", json={} if platforms is None else {"platforms": platforms})


def test_publishing_to_both_platforms_with_the_business_s_own_accounts(client, publisher):
    post = approved(client)
    r = publish(client, post, ["instagram", "facebook"])
    assert r.status_code == 200 and r.json()["status"] == "published"
    assert r.json()["publications"] == [
        {"platform": "facebook", "status": "published", "url": "https://facebook.example/p/1", "error": None,
         "practice": False},
        {"platform": "instagram", "status": "published", "url": "https://instagram.example/p/1", "error": None,
         "practice": False}]
    assert [(s["platform"], s["account_id"], s["key"]) for s in publisher.sent] == [
        ("instagram", "wren-ig", f"figgo-{post['id']}-instagram"), ("facebook", "wren-fb", f"figgo-{post['id']}-facebook")]
    assert publisher.sent[0]["caption"] == CAPTION and publisher.sent[0]["media"] == f"{WREN}/posts/{post['id']}.jpg"


def test_a_draft_can_t_be_published(client, publisher):
    post = make(client).json()
    r = publish(client, post, ["instagram"])
    assert r.status_code == 409 and r.json()["detail"] == "Approve the post first." and publisher.sent == []


def test_a_platform_the_business_hasn_t_linked_is_refused_before_anything_changes(client, publisher, table):
    table.linked[WREN].pop("facebook")
    post = approved(client)
    r = publish(client, post, ["instagram", "facebook"])
    assert r.status_code == 409 and r.json()["detail"] == "Link Facebook first, in Settings > Connections."
    assert publisher.sent == [] and table.posts[(WREN, post["id"])]["status"] == "approved"
    assert table.posts[(WREN, post["id"])]["attempts"] == 0


def test_the_accounts_are_read_when_publishing_not_when_approving(client, publisher, table):
    post = approved(client)
    table.linked[WREN] = {}                                # unlinked since approval
    assert publish(client, post, ["instagram"]).status_code == 409 and publisher.sent == []


@pytest.mark.parametrize("body", [{}, {"platforms": []}, {"platforms": ["tiktok"]},
                                  {"platforms": ["instagram", "facebook", "instagram"]}])
def test_where_to_publish_must_be_given_and_known(client, publisher, body):
    post = approved(client)
    assert client.post(f"/api/posts/{post['id']}/publish", json=body).status_code == 422
    assert publisher.sent == []


def test_one_platform_failing_makes_it_partial_and_a_retry_sends_only_that_one(client, publisher, table):
    post = approved(client)
    publisher.answers["facebook"] = Result(status=FAILED, error="Reconnect Facebook.")
    r = publish(client, post, ["instagram", "facebook"]).json()
    assert r["status"] == "partial"
    assert {p["platform"]: (p["status"], p["error"]) for p in r["publications"]} == {
        "instagram": ("published", None), "facebook": ("failed", "Reconnect Facebook.")}
    publisher.answers.clear()
    publisher.sent.clear()
    again = publish(client, post).json()                    # a retry: no platforms given
    assert again["status"] == "published"
    assert [(s["platform"], s["key"]) for s in publisher.sent] == [("facebook", f"figgo-{post['id']}-facebook")]
    assert table.posts[(WREN, post["id"])]["attempts"] == 2


def test_every_platform_failing_makes_it_failed_and_retries_stop_after_five(client, publisher):
    post = approved(client)
    publisher.answers["instagram"] = Result(status=FAILED, error="Instagram said no.")
    assert publish(client, post, ["instagram"]).json()["status"] == "failed"
    for _ in range(4):
        assert publish(client, post).json()["status"] == "failed"
    r = publish(client, post)
    assert r.status_code == 409 and "after 5 tries" in r.json()["detail"]
    assert len(publisher.sent) == 5


def test_a_crash_on_one_platform_is_that_platform_s_failure_not_the_request_s(client, publisher):
    post = approved(client)
    publisher.answers["instagram"] = RuntimeError("the provider's answer made no sense")
    r = publish(client, post, ["instagram", "facebook"])
    assert r.status_code == 200 and r.json()["status"] == "partial"
    failed = next(p for p in r.json()["publications"] if p["platform"] == "instagram")
    assert failed["status"] == "failed" and "Try again" in failed["error"]
    assert "made no sense" not in r.text                     # the crash's own words stay in the log


def test_a_platform_still_processing_keeps_the_post_publishing(client, publisher, table):
    post = approved(client)
    publisher.answers["instagram"] = Result(status=PROCESSING, external_id="zp-1")
    assert publish(client, post, ["instagram"]).json()["status"] == "publishing"
    assert table.publications[(WREN, post["id"])][0]["zernio_post_id"] == "zp-1"
    again = publish(client, post)
    assert again.status_code == 409 and again.json()["detail"] == "This post is already publishing."
    assert len(publisher.sent) == 1


def test_a_second_click_while_the_first_publishes_sends_nothing(client, publisher, table, monkeypatch):
    post = approved(client)

    def the_other_click_won(business_id, post_id):
        table.posts[(business_id, post_id)]["status"] = posts.PUBLISHING
        return None
    monkeypatch.setattr(posts, "claim", the_other_click_won)
    r = publish(client, post, ["instagram"])
    assert r.status_code == 409 and r.json()["detail"] == "This post is already publishing." and publisher.sent == []


def test_a_published_post_is_not_published_again(client, publisher):
    post = approved(client)
    publish(client, post, ["instagram"])
    for again in (publish(client, post), publish(client, post, ["instagram"])):
        assert again.status_code == 409 and again.json()["detail"] == "This post is already published."
    assert len(publisher.sent) == 1


def test_a_business_can_t_publish_another_business_s_post(client, publisher, as_business):
    post = approved(client)
    as_business(OTHER)
    r = publish(client, post, ["instagram"])
    assert r.status_code == 404 and publisher.sent == []


def test_the_default_is_dry_run_and_nothing_leaves_the_server(client):
    post = approved(client)
    r = publish(client, post, ["instagram", "facebook"])
    assert r.status_code == 200 and r.json()["status"] == "published"
    assert all(p["url"] is None for p in r.json()["publications"])      # no made-up link
    assert [s["platform"] for s in publishing._dryrun.sent] == ["instagram", "facebook"]
    assert publishing.get_publisher().live is False


def test_a_post_says_when_this_server_only_practises(client, monkeypatch):
    # The screens show "Practice mode" from this, so a practice post never looks real.
    post = make(client).json()
    assert post["practice"] is True                                        # DryRun, the default
    monkeypatch.setattr(config, "PUBLISHER", "zernoi")                    # a typo still practises
    assert client.get(f"/api/posts/{post['id']}").json()["practice"] is True
    monkeypatch.setattr(config, "PUBLISHER", "zernio")
    assert client.get(f"/api/posts/{post['id']}").json()["practice"] is False


def test_a_practice_publish_stays_marked_after_the_server_posts_for_real(client, monkeypatch):
    post = approved(client)
    shown = publish(client, post, ["instagram"]).json()
    assert shown["status"] == "published" and shown["publications"][0]["practice"] is True
    monkeypatch.setattr(config, "PUBLISHER", "zernio")                    # switched on later
    shown = client.get(f"/api/posts/{post['id']}").json()
    assert shown["practice"] is False and shown["publications"][0]["practice"] is True


def test_an_unknown_publisher_setting_still_posts_nothing(monkeypatch):
    monkeypatch.setattr(config, "PUBLISHER", "zernoi")              # a typo
    assert publishing.get_publisher().name == "dryrun"


def test_zernio_publishing_without_its_key_refuses_rather_than_pretending(client, table, monkeypatch):
    post = approved(client)
    monkeypatch.setattr(config, "PUBLISHER", "zernio")
    monkeypatch.setattr(config, "ZERNIO_API_KEY", "")
    r = publish(client, post, ["instagram"])
    assert r.status_code == 503 and table.posts[(WREN, post["id"])]["status"] == "approved"


@pytest.mark.parametrize("results, expected", [
    ({"instagram": PUBLISHED, "facebook": PUBLISHED}, "published"),
    ({"instagram": PUBLISHED, "facebook": FAILED}, "partial"),
    ({"instagram": FAILED, "facebook": FAILED}, "failed"),
    ({"instagram": PUBLISHED, "facebook": PROCESSING}, "publishing"),
    ({"instagram": "pending"}, "publishing"),
    ({}, "failed")])
def test_the_post_s_status_comes_from_its_platforms(results, expected):
    assert flow.overall(results) == expected


def test_a_draft_is_told_to_be_approved_first_even_with_an_unlinked_platform(client, publisher, table):
    table.linked[WREN] = {}
    post = make(client).json()
    r = publish(client, post, ["instagram"])
    assert r.status_code == 409 and r.json()["detail"] == "Approve the post first."


def test_a_developer_s_publisher_setting_never_reaches_the_tests():
    # Run one publishing test in a fresh process WITH PUBLISHER=zernio, as a developer's
    # .env might have it: the conftest guard must make it dry-run anyway.
    import os
    import subprocess
    import sys
    from pathlib import Path
    backend = Path(__file__).resolve().parent.parent
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=line",
                          "tests/test_posts.py", "-k", "test_the_default_is_dry_run_and_nothing_leaves_the_server"],
                         cwd=backend, capture_output=True, text=True, env={**os.environ, "PUBLISHER": "zernio"})
    assert run.returncode == 0 and "1 passed" in run.stdout, run.stdout[-600:]


# --- 7. Checking back on a post still processing (M6 step 4) ---------------------------------

def processing(client, publisher, table, platforms=("instagram",)):
    """An approved post whose platforms all answered "processing", their last check 11 s ago."""
    post = approved(client)
    for p in platforms:
        publisher.answers[p] = Result(status=PROCESSING, external_id=f"zp-{p}")
    publish(client, post, list(platforms))
    for row in table.publications[(WREN, post["id"])]:
        row["updated_at"] = datetime.now(timezone.utc) - flow.CHECK_EVERY - timedelta(seconds=1)
    return post


def test_viewing_a_processing_post_checks_back_and_lands_it(client, publisher, table):
    post = processing(client, publisher, table)
    shown = client.get(f"/api/posts/{post['id']}").json()
    assert shown["status"] == "published" and publisher.asked == [("instagram", "zp-instagram")]
    assert shown["publications"][0]["url"] == "https://instagram.example/p/later"
    assert table.publications[(WREN, post["id"])][0]["published_at"] is not None


def test_checks_are_at_most_every_ten_seconds(client, publisher, table):
    post = processing(client, publisher, table)
    publisher.later["instagram"] = Result(status=PROCESSING, external_id="zp-instagram")
    client.get(f"/api/posts/{post['id']}")
    client.get(f"/api/posts/{post['id']}")                    # straight after: not asked again
    assert len(publisher.asked) == 1
    assert client.get(f"/api/posts/{post['id']}").json()["status"] == "publishing"


def test_a_platform_found_failed_later_makes_the_post_partial(client, publisher, table):
    post = processing(client, publisher, table, ("instagram", "facebook"))
    publisher.later["facebook"] = Result(status=FAILED, error="Facebook didn't accept the post.")
    shown = client.get(f"/api/posts/{post['id']}").json()
    assert shown["status"] == "partial"
    assert {p["platform"]: p["status"] for p in shown["publications"]} == {"instagram": "published", "facebook": "failed"}


def test_a_post_cut_off_mid_publish_lands_after_ten_minutes_so_it_can_be_retried(client, publisher, table):
    post = approved(client)
    row = table.posts[(WREN, post["id"])]
    row.update(status=posts.PUBLISHING, updated_at=datetime.now(timezone.utc) - timedelta(minutes=5))
    assert client.get(f"/api/posts/{post['id']}").json()["status"] == "publishing"     # maybe still going
    row["updated_at"] = datetime.now(timezone.utc) - flow.STALE - timedelta(seconds=1)
    assert client.get(f"/api/posts/{post['id']}").json()["status"] == "failed"
    assert publish(client, post, ["instagram"]).json()["status"] == "published"      # and retried, same key
    assert publisher.sent[-1]["key"] == f"figgo-{post['id']}-instagram"


def test_a_post_not_publishing_is_never_checked(client, publisher):
    post = approved(client)
    client.get(f"/api/posts/{post['id']}")
    assert publisher.asked == []


def test_if_publishing_can_t_run_the_post_still_shows(client, publisher, table, monkeypatch):
    post = processing(client, publisher, table)

    def unavailable():
        raise publishing.PublisherUnavailable("no key")
    monkeypatch.setattr(flow, "get_publisher", unavailable)
    r = client.get(f"/api/posts/{post['id']}")
    assert r.status_code == 200 and r.json()["status"] == "publishing"


def test_with_publisher_zernio_the_route_publishes_through_zernio_s_calls(client, table, files, monkeypatch):
    # The whole path: route -> flow -> ZernioPublisher -> zernio.py, with Zernio FAKED.
    import io

    import httpx
    from PIL import Image

    import zernio
    picture = io.BytesIO()
    Image.new("RGB", (800, 1000), (10, 20, 30)).save(picture, "JPEG")
    files.files[f"{WREN}/{PRODUCT}/{PHOTO}.jpg"] = picture.getvalue()
    calls = []

    def fake_send(method, url, *, params=None, json=None, headers=None):
        path = url.removeprefix(zernio.BASE_URL)
        calls.append((method, path, json, headers))
        if path == "/media/presign":
            return httpx.Response(200, json={"uploadUrl": "https://up.example/x", "publicUrl": "https://media.example/x.jpg"})
        if path == "/posts":
            platform = json["platforms"][0]["platform"]
            return httpx.Response(201, json={"post": {"_id": f"zp-{platform}", "status": "published", "platforms": [
                {"platform": platform, "status": "published", "platformPostUrl": f"https://{platform}.com/p/1"}]}})
        return httpx.Response(404, json={})
    monkeypatch.setattr(zernio, "_send", fake_send)
    monkeypatch.setattr(zernio, "_put", lambda url, data, content_type: httpx.Response(200))
    monkeypatch.setattr(config, "PUBLISHER", "zernio")
    post = approved(client)
    shown = publish(client, post, ["instagram", "facebook"]).json()
    assert shown["status"] == "published"
    assert {p["platform"]: p["url"] for p in shown["publications"]} == {
        "instagram": "https://instagram.com/p/1", "facebook": "https://facebook.com/p/1"}
    posted = [c for c in calls if c[1] == "/posts"]
    assert [(c[2]["platforms"][0]["accountId"], c[3]["Idempotency-Key"]) for c in posted] == [
        ("wren-ig", f"figgo-{post['id']}-instagram"), ("wren-fb", f"figgo-{post['id']}-facebook")]

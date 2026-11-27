"""Posts (prototype M6, step 2) end to end against the REAL database and file storage of the
test project: business A (conftest.world) makes a post from its product and photo, edits
and approves it; business B tries the same on A's post and gets nowhere.
"""

from __future__ import annotations

import pytest

import db
import products
import storage

pytestmark = pytest.mark.db

LISTING = {"tagline": "Our everyday flat white.", "description": "Roasted locally each week.",
           "highlights": ["Oat milk on request"]}


@pytest.fixture
def post(world):
    """A's new post, made over HTTP; removed afterwards with its file."""
    products.save_listing(world.a.id, world.a.product_id, LISTING)
    r = world.a.client.post(f"/api/products/{world.a.product_id}/posts",
                            json={"media": {"kind": "photo", "id": world.a.photo_id}})
    assert r.status_code == 201, r.text
    made = r.json()
    yield made
    with db.connection() as conn:
        row = conn.execute("DELETE FROM figgo.posts WHERE id = %s RETURNING media_path", (made["id"],)).fetchone()
    if row:
        storage.remove(row["media_path"])


def test_a_post_is_made_from_the_product_s_listing_copy_and_photo(world, post):
    assert post["status"] == "draft"
    assert post["caption"] == "Our everyday flat white.\n\nRoasted locally each week.\n\n• Oat milk on request"
    media = world.a.client.get(post["media"]["url"])
    assert media.status_code == 200 and media.content[:2] == b"\xff\xd8"          # a JPEG
    photo = world.a.client.get(f"/api/products/{world.a.product_id}/photos/{world.a.photo_id}")
    assert media.content == photo.content                                        # its own copy, same picture


def test_a_post_is_edited_then_approved_then_fixed(world, post):
    a = world.a.client
    assert a.patch(f"/api/posts/{post['id']}", json={"caption": "New words"}).json()["caption"] == "New words"
    approved = a.post(f"/api/posts/{post['id']}/approve").json()
    assert approved["status"] == "approved" and approved["approved_at"]
    assert a.patch(f"/api/posts/{post['id']}", json={"caption": "Later"}).status_code == 409
    with db.connection() as conn:
        by = conn.execute("SELECT approved_by::text AS by FROM figgo.posts WHERE id = %s", (post["id"],)).fetchone()
    assert by["by"] == world.a.user["id"]


def test_business_b_can_t_see_change_approve_or_load_a_s_post(world, post):
    b = world.b.client
    assert b.get("/api/posts").json()["posts"] == []
    for r in (b.get(f"/api/posts/{post['id']}"), b.get(post["media"]["url"]),
              b.patch(f"/api/posts/{post['id']}", json={"caption": "B's words"}),
              b.post(f"/api/posts/{post['id']}/approve")):
        assert r.status_code == 404
    shown = world.a.client.get(f"/api/posts/{post['id']}").json()
    assert shown["status"] == "draft" and shown["caption"].startswith("Our everyday")


def test_business_b_can_t_make_a_post_from_a_s_product_or_photo(world):
    b = world.b.client
    r = b.post(f"/api/products/{world.a.product_id}/posts", json={"media": {"kind": "photo", "id": world.a.photo_id}})
    assert r.status_code == 404
    with db.connection() as conn:
        n = conn.execute("SELECT count(*) AS n FROM figgo.posts WHERE business_id = %s", (world.b.id,)).fetchone()
    assert n["n"] == 0


def test_an_approved_post_publishes_with_dry_run_to_a_s_own_linked_account(world, post):
    # DryRun (the default, and forced in tests): nothing leaves the server.
    a = world.a.client
    assert a.post(f"/api/posts/{post['id']}/publish", json={"platforms": ["instagram"]}).status_code == 409
    a.post(f"/api/posts/{post['id']}/approve")
    assert world.b.client.post(f"/api/posts/{post['id']}/publish", json={"platforms": ["instagram"]}).status_code == 404
    r = a.post(f"/api/posts/{post['id']}/publish", json={"platforms": ["facebook"]})
    assert r.status_code == 409 and "Link Facebook first" in r.json()["detail"]      # A linked only Instagram
    r = a.post(f"/api/posts/{post['id']}/publish", json={"platforms": ["instagram"]})
    assert r.status_code == 200 and r.json()["status"] == "published"
    with db.connection() as conn:
        row = conn.execute("SELECT pp.zernio_account_id, pp.status, pp.zernio_post_id, pp.published_at, p.attempts"
                           " FROM figgo.post_publications pp JOIN figgo.posts p ON p.id = pp.post_id"
                           " WHERE pp.post_id = %s", (post["id"],)).fetchone()
    assert row["zernio_account_id"] == "test-account" and row["status"] == "published"
    assert row["zernio_post_id"] == f"dry-figgo-{post['id']}-instagram" and row["published_at"] and row["attempts"] == 1
    assert a.post(f"/api/posts/{post['id']}/publish", json={}).status_code == 409    # published once


def test_a_processing_post_is_checked_back_and_lands_on_the_real_database(world, post, monkeypatch):
    # The publisher is FAKED: it answers "processing", then "published" when asked again.
    from publishing import flow
    from publishing.base import PROCESSING, PUBLISHED, Publisher, Result

    class Slow(Publisher):
        def publish(self, **kw):
            return Result(status=PROCESSING, external_id="zp-slow")

        def refresh(self, *, platform, external_id):
            return Result(status=PUBLISHED, external_id=external_id, url="https://www.instagram.com/p/slow/")
    monkeypatch.setattr(flow, "get_publisher", lambda: Slow())
    a = world.a.client
    a.post(f"/api/posts/{post['id']}/approve")
    assert a.post(f"/api/posts/{post['id']}/publish", json={"platforms": ["instagram"]}).json()["status"] == "publishing"
    assert a.get(f"/api/posts/{post['id']}").json()["status"] == "publishing"           # checked under 10 s ago
    with db.connection() as conn:
        conn.execute("UPDATE figgo.post_publications SET updated_at = now() - interval '11 seconds'"
                     " WHERE post_id = %s", (post["id"],))
    shown = a.get(f"/api/posts/{post['id']}").json()
    assert shown["status"] == "published" and shown["publications"][0]["url"] == "https://www.instagram.com/p/slow/"

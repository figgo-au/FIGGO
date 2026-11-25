"""Posts (prototype M6, step 1) against the REAL database: the tables of migrations/009 and
the SQL in posts.py. Business A (conftest.world) has a product; B has none.

What only a real Postgres can prove: the database itself refuses a post for another
business's product and a publication for another business's post; the checks on captions
and approval; and that of several claims at the same moment exactly one wins.
"""

from __future__ import annotations

import threading
import uuid

import psycopg
import pytest

import db
import posts

pytestmark = pytest.mark.db


def new_post(business_id: str, product_id: str, caption: str = "Our flat white, made with care.") -> dict:
    post_id = str(uuid.uuid4())
    return posts.create(business_id, post_id, {
        "product_id": product_id, "caption": caption, "media_type": "image",
        "media_path": f"{business_id}/posts/{post_id}.jpg", "source_kind": "photo", "source_id": None})


@pytest.fixture
def clean(world):
    """Each test starts and ends with no posts for A or B."""
    def wipe():
        with db.connection() as conn:
            conn.execute("DELETE FROM figgo.posts WHERE business_id = ANY(%s::uuid[])", ([world.a.id, world.b.id],))
    wipe()
    yield world
    wipe()


def test_migration_009_made_both_tables_with_row_level_security(world):
    with db.connection() as conn:
        rows = conn.execute("SELECT relname, relrowsecurity FROM pg_class c JOIN pg_namespace n"
                            " ON n.oid = c.relnamespace WHERE n.nspname = 'figgo'"
                            " AND relname IN ('posts', 'post_publications')").fetchall()
    assert {r["relname"]: r["relrowsecurity"] for r in rows} == {"posts": True, "post_publications": True}


def test_a_new_post_is_a_draft_with_its_fields(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    assert post["status"] == posts.DRAFT and post["attempts"] == 0
    assert post["product_id"] == w.a.product_id and post["approved_at"] is None
    assert posts.get(w.a.id, post["id"]) == post


def test_the_database_refuses_a_post_for_another_business_s_product(clean):
    w = clean
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        new_post(w.b.id, w.a.product_id)


def test_one_business_never_sees_another_s_posts(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    assert posts.get(w.b.id, post["id"]) is None
    assert posts.list_for(w.b.id) == []
    assert posts.list_for(w.b.id, w.a.product_id) == []
    assert [p["id"] for p in posts.list_for(w.a.id)] == [post["id"]]
    assert [p["id"] for p in posts.list_for(w.a.id, w.a.product_id)] == [post["id"]]


def test_posts_are_listed_newest_first(clean):
    w = clean
    first, second = new_post(w.a.id, w.a.product_id), new_post(w.a.id, w.a.product_id)
    assert [p["id"] for p in posts.list_for(w.a.id)] == [second["id"], first["id"]]


@pytest.mark.parametrize("caption", ["", "   ", "x" * 2201])
def test_the_database_refuses_an_empty_or_overlong_caption(clean, caption):
    w = clean
    with pytest.raises(psycopg.errors.CheckViolation):
        new_post(w.a.id, w.a.product_id, caption)


def test_a_caption_of_exactly_2200_characters_is_kept(clean):
    w = clean
    assert len(new_post(w.a.id, w.a.product_id, "x" * 2200)["caption"]) == 2200


def test_only_a_draft_s_caption_changes(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    assert posts.update_caption(w.a.id, post["id"], "New words")["caption"] == "New words"
    assert posts.update_caption(w.b.id, post["id"], "B's words") is None          # not B's
    posts.approve(w.a.id, post["id"], w.a.user["id"])
    assert posts.update_caption(w.a.id, post["id"], "After approval") is None      # frozen
    assert posts.get(w.a.id, post["id"])["caption"] == "New words"


def test_approving_records_who_and_when_once(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    assert posts.approve(w.b.id, post["id"], w.b.user["id"]) is None                  # not B's
    approved = posts.approve(w.a.id, post["id"], w.a.user["id"])
    assert approved["status"] == posts.APPROVED and approved["approved_by"] == w.a.user["id"]
    assert approved["approved_at"] is not None
    assert posts.approve(w.a.id, post["id"], w.a.user["id"]) is None                  # once


def test_the_database_keeps_approved_at_and_approved_by_together(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    with db.connection() as conn, pytest.raises(psycopg.errors.CheckViolation):
        conn.execute("UPDATE figgo.posts SET approved_at = now() WHERE id = %s", (post["id"],))


def test_only_an_approved_post_can_be_claimed_and_each_claim_counts(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    assert posts.claim(w.a.id, post["id"]) is None                                  # a draft
    posts.approve(w.a.id, post["id"], w.a.user["id"])
    assert posts.claim(w.b.id, post["id"]) is None                                  # not B's
    claimed = posts.claim(w.a.id, post["id"])
    assert claimed["status"] == posts.PUBLISHING and claimed["attempts"] == 1
    assert posts.claim(w.a.id, post["id"]) is None                                  # already publishing
    assert posts.finish(w.a.id, post["id"], posts.PARTIAL)["status"] == posts.PARTIAL
    assert posts.claim(w.a.id, post["id"])["attempts"] == 2                         # a retry


def test_several_claims_at_the_same_moment_let_exactly_one_through(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    posts.approve(w.a.id, post["id"], w.a.user["id"])
    won, ready = [], threading.Barrier(4)

    def press():
        ready.wait()
        won.append(posts.claim(w.a.id, post["id"]) is not None)

    presses = [threading.Thread(target=press) for _ in range(4)]
    for t in presses:
        t.start()
    for t in presses:
        t.join()
    assert sorted(won) == [False, False, False, True]
    assert posts.get(w.a.id, post["id"])["attempts"] == 1


def test_finish_changes_only_a_post_that_is_publishing(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    assert posts.finish(w.a.id, post["id"], posts.PUBLISHED) is None               # a draft
    posts.approve(w.a.id, post["id"], w.a.user["id"])
    posts.claim(w.a.id, post["id"])
    assert posts.finish(w.b.id, post["id"], posts.PUBLISHED) is None               # not B's
    assert posts.finish(w.a.id, post["id"], posts.PUBLISHED)["status"] == posts.PUBLISHED


def test_a_publication_is_saved_updated_and_read_back_per_platform(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    posts.save_publication(w.a.id, post["id"], "instagram", {"zernio_account_id": "acc_ig"})
    saved = posts.save_publication(w.a.id, post["id"], "instagram", {
        "zernio_account_id": "acc_ig", "zernio_post_id": "zp_1", "status": posts.P_PUBLISHED,
        "platform_post_url": "https://www.instagram.com/p/abc/"})
    assert saved["status"] == posts.P_PUBLISHED and saved["zernio_post_id"] == "zp_1"
    posts.save_publication(w.a.id, post["id"], "facebook", {"zernio_account_id": "acc_fb"})
    found = posts.publications(w.a.id, [post["id"]])
    assert [(p["platform"], p["status"]) for p in found[post["id"]]] == [
        ("facebook", posts.P_PENDING), ("instagram", posts.P_PUBLISHED)]


def test_one_business_can_neither_read_nor_write_another_s_publications(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    posts.save_publication(w.a.id, post["id"], "instagram", {"zernio_account_id": "acc_ig"})
    assert posts.publications(w.b.id, [post["id"]]) == {post["id"]: []}
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        posts.save_publication(w.b.id, post["id"], "facebook", {"zernio_account_id": "acc_b"})


def test_deleting_a_post_deletes_its_publications(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    posts.save_publication(w.a.id, post["id"], "instagram", {"zernio_account_id": "acc_ig"})
    with db.connection() as conn:
        conn.execute("DELETE FROM figgo.posts WHERE id = %s", (post["id"],))
        left = conn.execute("SELECT count(*) AS n FROM figgo.post_publications WHERE post_id = %s",
                            (post["id"],)).fetchone()
    assert left["n"] == 0


def test_two_posts_cannot_share_a_media_file(clean):
    w = clean
    post = new_post(w.a.id, w.a.product_id)
    with pytest.raises(psycopg.errors.UniqueViolation):
        posts.create(w.a.id, str(uuid.uuid4()), {
            "product_id": w.a.product_id, "caption": "Copy", "media_type": "image",
            "media_path": post["media_path"], "source_kind": "photo", "source_id": None})


def test_media_type_is_a_picture_or_a_clip(clean):
    w = clean
    with pytest.raises(psycopg.errors.CheckViolation):
        post_id = str(uuid.uuid4())
        posts.create(w.a.id, post_id, {
            "product_id": w.a.product_id, "caption": "x", "media_type": "gif",
            "media_path": f"{w.a.id}/posts/{post_id}.gif", "source_kind": "photo", "source_id": None})

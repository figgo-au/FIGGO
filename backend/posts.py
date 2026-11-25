"""Posts (prototype M6): a product turned into a post, approved by the owner, then published
to the business's linked Instagram and Facebook Page.

The only code that reads or writes figgo.posts and figgo.post_publications (migrations/009).
Every query names the business, so one business can never see or change another's posts.
Each change of status is one conditional UPDATE ("only if it is still a draft", "only if
it is still approved"), which Postgres decides under a row lock: of two clicks at once,
one changes the row and the other changes nothing. The old branch's claim_for_publishing
worked the same way.

How a post moves:
    draft -> approved -> publishing -> published | partial | failed
    partial | failed -> publishing   (a retry sends only the platforms not yet published)
"""

from __future__ import annotations

import db

DRAFT, APPROVED, PUBLISHING = "draft", "approved", "publishing"
PUBLISHED, PARTIAL, FAILED = "published", "partial", "failed"
# What a publish (or a retry) may start from.
PUBLISHABLE = (APPROVED, PARTIAL, FAILED)

# A platform's own status (post_publications.status).
P_PENDING, P_PROCESSING, P_PUBLISHED, P_FAILED = "pending", "processing", "published", "failed"

_POST = ("id::text AS id, product_id::text AS product_id, caption, media_type, media_path,"
         " source_kind, source_id::text AS source_id, status, approved_at,"
         " approved_by::text AS approved_by, attempts, created_at, updated_at")
_PUBLICATION = ("post_id::text AS post_id, platform, zernio_account_id, zernio_post_id, status,"
                " platform_post_url, media_url, media_uploaded_at, last_error, published_at,"
                " updated_at")


def create(business_id: str, post_id: str, fields: dict) -> dict:
    """Store a new draft. `post_id` is chosen by the caller, who has already copied the media
    to `fields["media_path"]` under it. `fields`: product_id, caption, media_type,
    media_path, source_kind, source_id. The database refuses a product of another business."""
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.posts (id, business_id, product_id, caption, media_type,"
            " media_path, source_kind, source_id)"
            " VALUES (%(id)s, %(business_id)s, %(product_id)s, %(caption)s, %(media_type)s,"
            " %(media_path)s, %(source_kind)s, %(source_id)s)"
            f" RETURNING {_POST}", {**fields, "id": post_id, "business_id": business_id}).fetchone()


def get(business_id: str, post_id: str) -> dict | None:
    """One of the business's posts, or None (no such post, or another business's)."""
    with db.connection() as conn:
        return conn.execute(f"SELECT {_POST} FROM figgo.posts WHERE business_id = %s AND id = %s",
                            (business_id, post_id)).fetchone()


def list_for(business_id: str, product_id: str | None = None) -> list[dict]:
    """The business's posts, newest first; only one product's if `product_id` is given."""
    with db.connection() as conn:
        if product_id is None:
            return conn.execute(f"SELECT {_POST} FROM figgo.posts WHERE business_id = %s"
                                " ORDER BY created_at DESC LIMIT 200", (business_id,)).fetchall()
        return conn.execute(f"SELECT {_POST} FROM figgo.posts WHERE business_id = %s"
                            " AND product_id = %s ORDER BY created_at DESC LIMIT 200",
                            (business_id, product_id)).fetchall()


def update_caption(business_id: str, post_id: str, caption: str) -> dict | None:
    """Change a draft's caption. None if the business has no such post, or it is no longer
    a draft (approval freezes the caption)."""
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.posts SET caption = %s, updated_at = now()"
            f" WHERE business_id = %s AND id = %s AND status = '{DRAFT}' RETURNING {_POST}",
            (caption, business_id, post_id)).fetchone()


def approve(business_id: str, post_id: str, user_id: str) -> dict | None:
    """Approve a draft, recording who and when. None if there is no such draft."""
    with db.connection() as conn:
        return conn.execute(
            f"UPDATE figgo.posts SET status = '{APPROVED}', approved_at = now(), approved_by = %s,"
            f" updated_at = now() WHERE business_id = %s AND id = %s AND status = '{DRAFT}'"
            f" RETURNING {_POST}", (user_id, business_id, post_id)).fetchone()


def claim(business_id: str, post_id: str) -> dict | None:
    """Move an approved (or partly or wholly failed) post to publishing and count the
    attempt, only if it is still in one of those states. None if it isn't: another click
    or worker already has it, it isn't approved, or there is no such post."""
    with db.connection() as conn:
        return conn.execute(
            f"UPDATE figgo.posts SET status = '{PUBLISHING}', attempts = attempts + 1,"
            " updated_at = now() WHERE business_id = %s AND id = %s AND status = ANY(%s)"
            f" RETURNING {_POST}", (business_id, post_id, list(PUBLISHABLE))).fetchone()


def finish(business_id: str, post_id: str, status: str) -> dict | None:
    """Record where a publishing post ended up (published, partial, failed, or back to
    approved when nothing could be sent). Only a post that is publishing changes."""
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.posts SET status = %s, updated_at = now()"
            f" WHERE business_id = %s AND id = %s AND status = '{PUBLISHING}' RETURNING {_POST}",
            (status, business_id, post_id)).fetchone()


def publications(business_id: str, post_ids: list[str]) -> dict[str, list[dict]]:
    """Each post's platforms ({post id: [publication, ...]}), for the business's posts only."""
    if not post_ids:
        return {}
    with db.connection() as conn:
        rows = conn.execute(
            f"SELECT {_PUBLICATION} FROM figgo.post_publications WHERE business_id = %s"
            " AND post_id = ANY(%s::uuid[]) ORDER BY platform", (business_id, post_ids)).fetchall()
    found: dict[str, list[dict]] = {post_id: [] for post_id in post_ids}
    for row in rows:
        found[row["post_id"]].append(row)
    return found


def save_publication(business_id: str, post_id: str, platform: str, row: dict) -> dict:
    """Write one platform's publication of a post (creating it the first time). `row` has
    every column below; the post must be the business's (the database insists)."""
    values = {"zernio_post_id": None, "status": P_PENDING, "platform_post_url": None,
              "media_url": None, "media_uploaded_at": None, "last_error": None,
              "published_at": None, **row, "business_id": business_id, "post_id": post_id,
              "platform": platform}
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.post_publications (business_id, post_id, platform,"
            " zernio_account_id, zernio_post_id, status, platform_post_url, media_url,"
            " media_uploaded_at, last_error, published_at)"
            " VALUES (%(business_id)s, %(post_id)s, %(platform)s, %(zernio_account_id)s,"
            " %(zernio_post_id)s, %(status)s, %(platform_post_url)s, %(media_url)s,"
            " %(media_uploaded_at)s, %(last_error)s, %(published_at)s)"
            " ON CONFLICT (business_id, post_id, platform) DO UPDATE SET"
            " zernio_account_id = EXCLUDED.zernio_account_id,"
            " zernio_post_id = EXCLUDED.zernio_post_id, status = EXCLUDED.status,"
            " platform_post_url = EXCLUDED.platform_post_url, media_url = EXCLUDED.media_url,"
            " media_uploaded_at = EXCLUDED.media_uploaded_at, last_error = EXCLUDED.last_error,"
            " published_at = EXCLUDED.published_at, updated_at = now()"
            f" RETURNING {_PUBLICATION}", values).fetchone()

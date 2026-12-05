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

import io
import logging
import uuid

from PIL import Image

import db
import photos
import publishing
import storage
from agent import outputs as agent_outputs
from publishing.dryrun import ID_PREFIX as PRACTICE_ID

log = logging.getLogger(__name__)

# Instagram's caption limit; Facebook takes far more, and both get the same caption.
CAPTION_MAX = 2200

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


# --- Making a post ------------------------------------------------------------------------

class NoListingCopy(Exception):
    """The product has no saved listing copy, so there is no caption to start from."""


class NoSuchMedia(Exception):
    """The photo isn't one of this product's (or this business's)."""


def caption_from(product: dict, limit: int = CAPTION_MAX) -> str | None:
    """The caption a new post starts with: the product's saved listing copy (tagline,
    description, then each highlight on its own line), or None if it has none. The copy can
    run past Instagram's limit, so it is shortened without changing a word: highlights go
    first, then the description ends at its last full sentence that fits."""
    if not product.get("ai_enhanced_at"):
        return None
    body = "\n\n".join(t.strip() for t in (product.get("ai_tagline"), product.get("ai_description"))
                       if t and t.strip())
    highlights = "\n".join(f"• {h.strip()}" for h in product.get("ai_highlights") or [] if h and h.strip())
    full = "\n\n".join(t for t in (body, highlights) if t)
    if len(full) <= limit:
        return full or None
    if len(body) <= limit:
        return body or None
    return _shortened(body, limit) or None


def _shortened(text: str, limit: int) -> str:
    """The longest start of `text` within `limit` that ends a sentence (or, failing that, a
    word), so nothing is cut mid-word."""
    head = text[:limit]
    ends = [head.rfind(mark) + len(mark) - 1 for mark in (". ", "! ", "? ", "\n")]
    end = max(ends)
    if end > 0:
        return head[:end + 1].rstrip()
    space = head.rfind(" ")
    return head[:space].rstrip() if space > 0 else head


def _as_jpeg(data: bytes) -> bytes:
    """A made picture (PNG) as the JPEG every post picture is."""
    with Image.open(io.BytesIO(data)) as picture:
        out = io.BytesIO()
        picture.convert("RGB").save(out, "JPEG", quality=92, optimize=True)
    return out.getvalue()


def _media_for(business_id: str, product_id: str, kind: str, media_id: str) -> tuple[str, str, str]:
    """(where the chosen media is kept, "image" or "video", its id) for a product's own
    photo, or a picture or reel made for it (agent/making.py). Raises NoSuchMedia."""
    if kind == "photo":
        photo = photos.get(business_id, product_id, media_id)
        if photo is None:
            raise NoSuchMedia
        return photo["storage_path"], "image", photo["id"]
    if kind == "generation":
        made = agent_outputs.get(business_id, product_id, media_id)
        if made is None or made["status"] != agent_outputs.DONE or not made["storage_path"]:
            raise NoSuchMedia
        return made["storage_path"], made["kind"], made["id"]
    raise NoSuchMedia


def make_draft(business_id: str, product: dict, media_kind: str, media_id: str) -> dict:
    """A new draft post for one of the business's products, captioned with its listing copy,
    with its own copy of the chosen media: one of its photos ("photo"), or a picture or reel
    made for it ("generation"). Raises NoListingCopy, NoSuchMedia, or storage.StorageError
    if the media couldn't be copied (nothing is then kept)."""
    caption = caption_from(product)
    if caption is None:
        raise NoListingCopy
    source, media_type, source_id = _media_for(business_id, product["id"], media_kind, media_id)
    post_id = str(uuid.uuid4())
    data = storage.download(source)
    if media_type == "video":
        path = f"{business_id}/posts/{post_id}.mp4"
        storage.upload(path, data, "video/mp4")
    else:
        path = f"{business_id}/posts/{post_id}.jpg"
        storage.upload(path, data if media_kind == "photo" else _as_jpeg(data), "image/jpeg")
    try:
        return create(business_id, post_id, {
            "product_id": product["id"], "caption": caption, "media_type": media_type,
            "media_path": path, "source_kind": media_kind, "source_id": source_id})
    except Exception:
        _forget_file(path)                          # no post, so no file either
        raise


def _forget_file(path: str) -> None:
    try:
        storage.remove(path)
    except storage.StorageError as exc:
        log.error("couldn't remove %s after a failed post: %s", path, exc)


def shown(post: dict, publications: list[dict]) -> dict:
    """A post as the browser sees it. Zernio's ids, the media's storage path and who
    approved it stay on the server.
    `practice`: this server posts nothing for real (DryRun), so the screen says so before
    publishing. Each publication's own `practice` says whether IT was real, from what was
    stored, so a practice post stays marked even after the server switches to real posting."""
    return {
        "id": post["id"], "product_id": post["product_id"], "caption": post["caption"],
        "media": {"kind": post["source_kind"], "id": post["source_id"], "type": post["media_type"],
                  "url": f"/api/posts/{post['id']}/media"},
        "status": post["status"], "approved_at": post["approved_at"], "created_at": post["created_at"],
        "practice": publishing.is_practice(),
        "publications": [{"platform": p["platform"], "status": p["status"], "url": p["platform_post_url"],
                          "error": p["last_error"],
                          "practice": str(p.get("zernio_post_id") or "").startswith(PRACTICE_ID)}
                         for p in publications],
    }

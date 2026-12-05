"""Product photos (FIGG-11): getting an owner's photo ready, and recording which product
it belongs to. The files themselves go to FIGGO's private bucket (storage.py).

What happens to a photo, in order (prepare):
1. It must be a JPEG, PNG or WebP of at most 10 MB and 40 megapixels. A file that claims
   to be bigger than that once opened can be built to exhaust the server's memory.
2. It is turned the right way up: phones store many photos sideways, with a note saying
   how to rotate them.
3. It is shrunk to at most 2000 pixels on its longest side (never enlarged).
4. It is saved as a JPEG with nothing hidden inside. Phones record WHERE a photo was taken
   in the file; for a business run from home, that is the owner's address (Privacy Act).
   Only the colour profile is kept, so the colours stay true.
The picture itself is not changed: no filters, no retouching, no AI.

The only code that reads or writes figgo.product_photos (migrations/004). Every query is
filtered by the business. Tests replace the five table functions with a fake.
"""

from __future__ import annotations

import io

from PIL import Image, ImageOps, UnidentifiedImageError

import db

MAX_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000
MAX_SIDE = 2000
MAX_PER_PRODUCT = 5
# What Pillow calls the formats we take. MPO is the JPEG some phones save (an extra frame).
# AVIF is what many online shops serve, often saved with a .jpg name. Every photo is stored
# as a JPEG whatever it came as.
FORMATS = {"JPEG", "MPO", "PNG", "WEBP", "AVIF"}

# What the owner reads.
TOO_BIG = "That photo is over 10 MB. Try a smaller one."
TOO_MANY = f"A product can have up to {MAX_PER_PRODUCT} photos. Remove one to add another."
NOT_A_PHOTO = "We couldn't read that as a photo. Use a JPG, PNG or WebP."


class PhotoRefused(Exception):
    """The file can't be used. The message says why, for the owner."""


def prepare(data: bytes) -> tuple[bytes, int, int]:
    """The photo, ready to store: (JPEG bytes, width, height). Raises PhotoRefused."""
    if len(data) > MAX_BYTES:
        raise PhotoRefused(TOO_BIG)
    try:
        with Image.open(io.BytesIO(data)) as original:
            if original.format not in FORMATS:
                raise PhotoRefused(NOT_A_PHOTO)
            if original.width * original.height > MAX_PIXELS:
                raise PhotoRefused("That photo has too many pixels. Try a smaller one.")
            colour_profile = original.info.get("icc_profile")
            picture = ImageOps.exif_transpose(original)     # the right way up
            picture = _on_white(picture)
            picture.thumbnail((MAX_SIDE, MAX_SIDE))          # shrinks only, keeps the shape
            out = io.BytesIO()
            # No exif= here: nothing hidden goes into the new file (no location, no camera).
            picture.save(out, "JPEG", quality=85, optimize=True, icc_profile=colour_profile)
    except PhotoRefused:
        raise
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
        raise PhotoRefused(NOT_A_PHOTO) from exc
    return out.getvalue(), picture.width, picture.height


def _on_white(picture: Image.Image) -> Image.Image:
    # JPEG has no see-through parts: a transparent PNG is set on white, not on black.
    if picture.mode in ("RGBA", "LA") or (picture.mode == "P" and "transparency" in picture.info):
        rgba = picture.convert("RGBA")
        background = Image.new("RGB", rgba.size, "white")
        background.paste(rgba, mask=rgba.getchannel("A"))
        return background
    return picture.convert("RGB")


# --- Storage of the records ----------------------------------------------------------------

def list_for(business_id: str, product_ids: list[str]) -> dict[str, list[dict]]:
    """These products' photos, as {product_id: [{id, width, height}, ...]}, oldest first."""
    if not product_ids:
        return {}
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT id::text AS id, product_id::text AS product_id, width, height"
            " FROM figgo.product_photos WHERE business_id = %s AND product_id = ANY(%s::uuid[])"
            " ORDER BY created_at", (business_id, product_ids)).fetchall()
    found: dict[str, list[dict]] = {}
    for row in rows:
        found.setdefault(row.pop("product_id"), []).append(row)
    return found


def paths_for(business_id: str, product_id: str) -> list[str]:
    """Where the product's photos are kept in storage, oldest (the cover) first."""
    with db.connection() as conn:
        return [r["storage_path"] for r in conn.execute(
            "SELECT storage_path FROM figgo.product_photos WHERE business_id = %s AND product_id = %s"
            " ORDER BY created_at", (business_id, product_id)).fetchall()]


def count(business_id: str, product_id: str) -> int:
    with db.connection() as conn:
        return conn.execute(
            "SELECT count(*) AS n FROM figgo.product_photos WHERE business_id = %s AND product_id = %s",
            (business_id, product_id)).fetchone()["n"]


def add(business_id: str, product_id: str, photo_id: str, storage_path: str,
        width: int, height: int) -> dict:
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.product_photos (id, business_id, product_id, storage_path, width, height)"
            " VALUES (%s, %s, %s, %s, %s, %s) RETURNING id::text AS id, width, height",
            (photo_id, business_id, product_id, storage_path, width, height)).fetchone()


def get(business_id: str, product_id: str, photo_id: str) -> dict | None:
    """{id, storage_path}, or None if it isn't this business's photo of this product."""
    with db.connection() as conn:
        return conn.execute(
            "SELECT id::text AS id, storage_path FROM figgo.product_photos"
            " WHERE business_id = %s AND product_id = %s AND id = %s",
            (business_id, product_id, photo_id)).fetchone()


def delete(business_id: str, product_id: str, photo_id: str) -> str | None:
    """Forget the photo. Returns its storage path (to remove the file), or None."""
    with db.connection() as conn:
        row = conn.execute(
            "DELETE FROM figgo.product_photos WHERE business_id = %s AND product_id = %s AND id = %s"
            " RETURNING storage_path", (business_id, product_id, photo_id)).fetchone()
    return row["storage_path"] if row else None

"""Products (FIGG-11): the Products tab's catalogue.

A business lists what it sells here. The same fields suit every kind of business; what
differs by kind lives in custom_fields (the form suggests the usual ones). Later a product
is enhanced by AI, given a design and posted (FIGG-12, FIGG-13).

The only code that reads or writes figgo.products (migrations/003 and 005). Every query is filtered
by the business, so one business can never see or change another's products. Tests replace
the functions below with a fake table.

delete() is the one exception: deleting a product deletes everything that hangs off it (its
photos, plans, made pictures and reels, conversations and posts), in one transaction.
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

import db

AVAILABILITY = ("in_stock", "out_of_stock", "made_to_order", "seasonal")

# What a product looks like to the rest of the app.
_COLUMNS = ("id::text AS id, name, category, description, price_text, target_audience,"
            " features, availability, custom_fields, ai_tagline, ai_description, ai_highlights,"
            " ai_enhanced_at, created_at, updated_at")


def list_for(business_id: str) -> list[dict]:
    """The business's products, newest first."""
    with db.connection() as conn:
        return conn.execute(
            f"SELECT {_COLUMNS} FROM figgo.products WHERE business_id = %s"
            " ORDER BY created_at DESC LIMIT 500", (business_id,)).fetchall()


def get(business_id: str, product_id: str) -> dict | None:
    """One of the business's products, or None (no such product, or another business's)."""
    with db.connection() as conn:
        return conn.execute(
            f"SELECT {_COLUMNS} FROM figgo.products WHERE business_id = %s AND id = %s",
            (business_id, product_id)).fetchone()


def create(business_id: str, fields: dict) -> dict:
    """Add a product. `fields` has every column the owner fills in (see ProductIn)."""
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.products (business_id, name, category, description, price_text,"
            " target_audience, features, availability, custom_fields)"
            " VALUES (%(business_id)s, %(name)s, %(category)s, %(description)s, %(price_text)s,"
            " %(target_audience)s, %(features)s, %(availability)s, %(custom_fields)s)"
            f" RETURNING {_COLUMNS}", _params(business_id, fields)).fetchone()


def update(business_id: str, product_id: str, fields: dict) -> dict | None:
    """Replace a product's details with `fields`. None if the business has no such product."""
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.products SET name = %(name)s, category = %(category)s,"
            " description = %(description)s, price_text = %(price_text)s,"
            " target_audience = %(target_audience)s, features = %(features)s,"
            " availability = %(availability)s, custom_fields = %(custom_fields)s,"
            " updated_at = now()"
            " WHERE business_id = %(business_id)s AND id = %(id)s"
            f" RETURNING {_COLUMNS}", {**_params(business_id, fields), "id": product_id}).fetchone()


def save_listing(business_id: str, product_id: str, listing: dict) -> dict | None:
    """Save the listing copy the owner reviewed (tagline, description, highlights). The
    owner's own fields are untouched. None if the business has no such product."""
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.products SET ai_tagline = %(tagline)s, ai_description = %(description)s,"
            " ai_highlights = %(highlights)s, ai_enhanced_at = now(), updated_at = now()"
            " WHERE business_id = %(business_id)s AND id = %(id)s"
            f" RETURNING {_COLUMNS}",
            {**listing, "highlights": Jsonb(listing["highlights"]), "business_id": business_id,
             "id": product_id}).fetchone()


BUSY = "busy"


def delete(business_id: str, product_id: str) -> list[str] | str | None:
    """Delete a product and everything made for it. Returns the storage paths of its files,
    for the caller to remove; BUSY if a picture or reel is being made or a post is being
    published right now (try again when it's done); None if there's no such product.

    Posts already on Instagram or Facebook stay there: only FIGGO's copy is deleted. Credits
    used are not given back (agent/credits.py keeps its own record)."""
    with db.connection() as conn, conn.transaction():
        found = conn.execute(
            "SELECT id FROM figgo.products WHERE business_id = %s AND id = %s FOR UPDATE",
            (business_id, product_id)).fetchone()
        if found is None:
            return None
        busy = conn.execute(
            "SELECT 1 FROM figgo.agent_outputs WHERE business_id = %(b)s AND product_id = %(p)s"
            "   AND status IN ('queued', 'starting', 'working')"
            " UNION ALL SELECT 1 FROM figgo.posts WHERE business_id = %(b)s AND product_id = %(p)s"
            "   AND status = 'publishing' LIMIT 1", {"b": business_id, "p": product_id}).fetchone()
        if busy:
            return BUSY
        paths = [r["path"] for r in conn.execute(
            "SELECT storage_path AS path FROM figgo.product_photos WHERE business_id = %(b)s AND product_id = %(p)s"
            " UNION ALL SELECT storage_path FROM figgo.agent_outputs"
            "   WHERE business_id = %(b)s AND product_id = %(p)s AND storage_path IS NOT NULL"
            " UNION ALL SELECT media_path FROM figgo.posts WHERE business_id = %(b)s AND product_id = %(p)s",
            {"b": business_id, "p": product_id}).fetchall()]
        # Posts and plans point at the product without ON DELETE CASCADE, so they go first;
        # photos, conversations and made files go with the product (and its plans).
        conn.execute("DELETE FROM figgo.posts WHERE business_id = %s AND product_id = %s",
                     (business_id, product_id))
        conn.execute("DELETE FROM figgo.listing_requests WHERE business_id = %s AND product_id = %s",
                     (business_id, product_id))
        conn.execute("DELETE FROM figgo.products WHERE business_id = %s AND id = %s",
                     (business_id, product_id))
        return paths


def _params(business_id: str, fields: dict) -> dict:
    # The two lists are stored as JSON; Jsonb tells psycopg to send them that way.
    return {**fields, "business_id": business_id,
            "features": Jsonb(fields["features"]), "custom_fields": Jsonb(fields["custom_fields"])}

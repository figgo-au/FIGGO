"""Listing requests: what the owner asked FIGGO to make for one product.

Chosen on the Add product steps (frontend: pages/products/NewListingPage.tsx): pictures for
the product's profile, Instagram and Facebook (each with optional templates, a note, and
whether to add the logo and business name), the offer for a sale post, and a product reel.
The server checks the choices first (app.py, ListingRequestIn) and keeps them as they are.

Nothing makes the pictures yet. A request is saved as 'waiting'; the agent (docs/AGENT_DESIGN.md)
will start a run from each waiting request. A product has at most one waiting request:
saving again replaces it, so an owner who changes their mind never queues two.

The only code that reads or writes figgo.listing_requests (migrations/010). Every query is
filtered by the business, so one business can never see or change another's requests.
Tests replace the two functions below with a fake table.
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

import db

WAITING = "waiting"          # saved, not started (the only status until the agent exists)

# What a request looks like to the rest of the app.
_COLUMNS = ("id::text AS id, product_id::text AS product_id, choices, status, created_at,"
            " updated_at")


def save(business_id: str, product_id: str, user_id: str, choices: dict) -> dict:
    """Save the owner's choices as the product's waiting request, replacing the one already
    waiting if there is one. The product must be the business's (the caller checks; the
    database refuses it otherwise)."""
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.listing_requests (business_id, product_id, choices, requested_by)"
            " VALUES (%(business_id)s, %(product_id)s, %(choices)s, %(user_id)s)"
            " ON CONFLICT (business_id, product_id) WHERE status = 'waiting'"
            " DO UPDATE SET choices = EXCLUDED.choices, requested_by = EXCLUDED.requested_by,"
            " updated_at = now()"
            f" RETURNING {_COLUMNS}",
            {"business_id": business_id, "product_id": product_id, "user_id": user_id,
             "choices": Jsonb(choices)}).fetchone()


def list_for(business_id: str, product_id: str) -> list[dict]:
    """The product's requests, newest first."""
    with db.connection() as conn:
        return conn.execute(
            f"SELECT {_COLUMNS} FROM figgo.listing_requests"
            " WHERE business_id = %s AND product_id = %s ORDER BY created_at DESC LIMIT 20",
            (business_id, product_id)).fetchall()

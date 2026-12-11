"""Businesses, and who belongs to each (Business set-up).

Everything FIGGO stores for a customer belongs to a business, not to a person, so a team
can share it later. For now each person belongs to exactly one business: after their first
login, the /setup page asks what it is called and what kind of business it is.

The only code that reads or writes figgo.businesses and figgo.business_members
(migrations/001). Tests replace for_user and create with a fake.
"""

from __future__ import annotations

import psycopg

import db

# The kinds of business, as the landing page lists them, plus real estate (where FIGGO
# started) and a way out. The keys are stored; the labels are shown. The front end keeps
# the same list (frontend/src/lib/businessSetup.ts).
CATEGORIES = {
    "cafes_restaurants": "Cafés & Restaurants",
    "beauty_wellness": "Beauty & Wellness",
    "home_living": "Home & Living",
    "events_party": "Events & Party Services",
    "health_fitness": "Health & Fitness",
    "fashion_accessories": "Fashion & Accessories",
    "electronics_gadgets": "Electronics & Gadgets",
    "real_estate": "Real Estate",
    "other": "Something else",
}


class AlreadySetUp(Exception):
    """This person already belongs to a business."""


def for_user(user_id: str) -> dict | None:
    """The business this person belongs to, as {id, name, category}, or None before they
    have set one up."""
    with db.connection() as conn:
        return conn.execute(
            "SELECT b.id::text AS id, b.name, b.category FROM figgo.businesses b"
            " JOIN figgo.business_members m ON m.business_id = b.id WHERE m.user_id = %s",
            (user_id,)).fetchone()


def create(user_id: str, name: str, category: str) -> dict:
    """Make this person's business, with them as its owner. Returns {id, name, category}.
    Raises AlreadySetUp if they already have one."""
    try:
        # One transaction: a business with no owner must never be left behind.
        with db.connection() as conn, conn.transaction():
            business = conn.execute(
                "INSERT INTO figgo.businesses (name, category) VALUES (%s, %s)"
                " RETURNING id::text AS id, name, category", (name, category)).fetchone()
            conn.execute("INSERT INTO figgo.business_members (business_id, user_id) VALUES (%s, %s)",
                         (business["id"], user_id))
    except psycopg.errors.UniqueViolation as exc:
        # business_members allows one business per person (UNIQUE user_id). Also catches
        # two set-up requests arriving at once: the second one is refused here.
        raise AlreadySetUp from exc
    return business

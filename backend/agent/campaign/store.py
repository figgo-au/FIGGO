"""Campaigns, saved (figgo.campaigns, migrations/015).

The only code that reads or writes that table. Every query names the business, so one
business can never see or continue another's campaign, whatever id it sends.

One turn at a time per campaign, as for agent_sessions (agent/sessions.py): `begin_turn`
claims the campaign with one conditional UPDATE, and a claim older than TURN_STALE_SECONDS
is treated as abandoned.
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

import db

TURN_STALE_SECONDS = 600
PLANNING = "planning"
PLANNED = "planned"

_ROW = ("id::text AS id, started_by::text AS started_by, title, status, platforms,"
        " product_ids::text[] AS product_ids,"
        " plan, photos, messages, usage, model, turn_started_at, created_at, updated_at")
_LISTED = ("id::text AS id, title, status, platforms, plan->>'start_date' AS start_date,"
           " (plan->>'days')::int AS days, created_at, updated_at")


def create(business_id: str, user_id: str | None, platforms: list[str],
           product_ids: list[str] | None) -> dict:
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.campaigns (business_id, started_by, platforms, product_ids)"
            f" VALUES (%s, %s, %s, %s::uuid[]) RETURNING {_ROW}",
            (business_id, user_id, platforms, product_ids)).fetchone()


def get(business_id: str, campaign_id: str) -> dict | None:
    with db.connection() as conn:
        return conn.execute(f"SELECT {_ROW} FROM figgo.campaigns WHERE business_id = %s AND id = %s",
                            (business_id, campaign_id)).fetchone()


def list_for(business_id: str) -> list[dict]:
    """The business's campaigns, most recently used first, without their conversations."""
    with db.connection() as conn:
        return conn.execute(
            f"SELECT {_LISTED} FROM figgo.campaigns WHERE business_id = %s"
            " ORDER BY updated_at DESC LIMIT 30", (business_id,)).fetchall()


def set_choices(business_id: str, campaign_id: str, platforms: list[str],
                product_ids: list[str] | None) -> dict | None:
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.campaigns SET platforms = %s, product_ids = %s::uuid[], updated_at = now()"
            f" WHERE business_id = %s AND id = %s RETURNING {_ROW}",
            (platforms, product_ids, business_id, campaign_id)).fetchone()


def save_plan(business_id: str, campaign_id: str, plan: dict) -> None:
    with db.connection() as conn:
        conn.execute(
            "UPDATE figgo.campaigns SET plan = %s, title = %s, status = %s, updated_at = now()"
            " WHERE business_id = %s AND id = %s",
            (Jsonb(plan), plan.get("title") or "", PLANNED, business_id, campaign_id))


def add_photo(business_id: str, campaign_id: str, photo: dict) -> bool:
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.campaigns SET photos = photos || %s, updated_at = now()"
            " WHERE business_id = %s AND id = %s",
            (Jsonb([photo]), business_id, campaign_id)).rowcount > 0


def delete(business_id: str, campaign_id: str) -> dict | None:
    """Remove a campaign. Returns it (for its photos' files), or None if there was none."""
    with db.connection() as conn:
        return conn.execute(
            "DELETE FROM figgo.campaigns WHERE business_id = %s AND id = %s RETURNING photos",
            (business_id, campaign_id)).fetchone()


def begin_turn(business_id: str, campaign_id: str) -> dict | None:
    """Claim the campaign for one turn. None if it doesn't exist (for this business) or a
    turn is already running."""
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.campaigns SET turn_started_at = now()"
            " WHERE business_id = %s AND id = %s"
            "   AND (turn_started_at IS NULL"
            "        OR turn_started_at < now() - make_interval(secs => %s))"
            f" RETURNING {_ROW}",
            (business_id, campaign_id, TURN_STALE_SECONDS)).fetchone()


def end_turn(business_id: str, campaign_id: str, messages: list[dict] | None = None,
             usage: dict | None = None, model: str | None = None) -> None:
    """Release the campaign, saving the turn if given; without it (the turn failed), the
    conversation stays as it was."""
    with db.connection() as conn:
        if messages is None:
            conn.execute("UPDATE figgo.campaigns SET turn_started_at = NULL"
                         " WHERE business_id = %s AND id = %s", (business_id, campaign_id))
            return
        conn.execute(
            "UPDATE figgo.campaigns SET messages = %s, usage = %s, model = %s,"
            " turn_started_at = NULL, updated_at = now()"
            " WHERE business_id = %s AND id = %s",
            (Jsonb(messages), Jsonb(usage or {}), model, business_id, campaign_id))

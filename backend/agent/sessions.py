"""The agent's saved conversations (figgo.agent_sessions, migrations/010).

The only code that reads or writes that table. Every query names the business, so one
business can never see or continue another's conversation, whatever session id it sends.

One turn at a time per conversation: `begin_turn` claims the session with one conditional
UPDATE ("only if no turn is running"), which Postgres decides under a row lock, so of two
messages sent at once, one runs and the other is told to wait. A claim older than
TURN_STALE_SECONDS is treated as abandoned (the server died mid-turn), so a session can't
stay stuck.
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

import db

# Longer than any real turn (model calls are capped by loop.py and time out at 90 s each).
TURN_STALE_SECONDS = 600

_SESSION = ("id::text AS id, product_id::text AS product_id, started_by::text AS started_by,"
            " messages, usage, model, turn_started_at, created_at, updated_at")


def create(business_id: str, product_id: str, user_id: str | None) -> dict:
    """Start a conversation about one of the business's products. The database refuses a
    product of another business."""
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.agent_sessions (business_id, product_id, started_by)"
            f" VALUES (%s, %s, %s) RETURNING {_SESSION}",
            (business_id, product_id, user_id)).fetchone()


def get(business_id: str, session_id: str) -> dict | None:
    """One of the business's conversations, or None (no such session, or another
    business's)."""
    with db.connection() as conn:
        return conn.execute(
            f"SELECT {_SESSION} FROM figgo.agent_sessions WHERE business_id = %s AND id = %s",
            (business_id, session_id)).fetchone()


def list_for(business_id: str, product_id: str) -> list[dict]:
    """A product's conversations, most recently used first, without their messages."""
    with db.connection() as conn:
        return conn.execute(
            "SELECT id::text AS id, product_id::text AS product_id, model, created_at, updated_at"
            " FROM figgo.agent_sessions WHERE business_id = %s AND product_id = %s"
            " ORDER BY updated_at DESC LIMIT 50", (business_id, product_id)).fetchall()


def begin_turn(business_id: str, session_id: str) -> dict | None:
    """Claim the conversation for one turn. Returns it, or None if it doesn't exist (for
    this business) or a turn is already running."""
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.agent_sessions SET turn_started_at = now()"
            " WHERE business_id = %s AND id = %s"
            "   AND (turn_started_at IS NULL"
            "        OR turn_started_at < now() - make_interval(secs => %s))"
            f" RETURNING {_SESSION}",
            (business_id, session_id, TURN_STALE_SECONDS)).fetchone()


def end_turn(business_id: str, session_id: str, messages: list[dict] | None = None,
             usage: dict | None = None, model: str | None = None) -> None:
    """Release the conversation, saving the turn's messages and usage if given. Without
    them (the turn failed), the conversation stays as it was before the turn."""
    with db.connection() as conn:
        if messages is None:
            conn.execute("UPDATE figgo.agent_sessions SET turn_started_at = NULL"
                         " WHERE business_id = %s AND id = %s", (business_id, session_id))
            return
        conn.execute(
            "UPDATE figgo.agent_sessions SET messages = %s, usage = %s, model = %s,"
            " turn_started_at = NULL, updated_at = now()"
            " WHERE business_id = %s AND id = %s",
            (Jsonb(messages), Jsonb(usage or {}), model, business_id, session_id))

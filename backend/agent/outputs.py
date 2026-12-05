"""The pictures and reels being made, and made: figgo.agent_outputs (migrations/012).

The only code that reads or writes that table. Every query is filtered by the business, so
one business can never see or change another's outputs. Tests replace these functions with
an in-memory table (tests/agent/agent_fakes.OutputsTable).
"""

from __future__ import annotations

from psycopg.types.json import Jsonb

import db

# draft: its prompt is written and shown to the owner, nothing is made until they confirm.
DRAFT = "draft"
QUEUED, STARTING, WORKING, DONE, FAILED = "queued", "starting", "working", "done", "failed"
FINISHED = (DONE, FAILED)

_COLUMNS = ("id::text AS id, product_id::text AS product_id, request_id::text AS request_id,"
            " piece_id, kind, job, prompt_by, status, maker, maker_job_id, storage_path,"
            " content_type, cost_usd::float AS cost_usd, estimate_usd::float AS estimate_usd,"
            " error, started_at, created_at, updated_at")

# What update() may change.
_CHANGEABLE = {"status", "maker", "maker_job_id", "storage_path", "content_type", "cost_usd",
               "error"}


def add(business_id: str, product_id: str, request_id: str, rows: list[dict],
        status: str = DRAFT) -> list[dict]:
    """One output per row ({piece_id, kind, job, prompt_by, estimate_usd}), as drafts."""
    with db.connection() as conn:
        return [conn.execute(
            "INSERT INTO figgo.agent_outputs (business_id, product_id, request_id, piece_id, kind,"
            " job, prompt_by, estimate_usd, status) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)"
            f" RETURNING {_COLUMNS}",
            (business_id, product_id, request_id, r["piece_id"], r["kind"], Jsonb(r["job"]),
             r["prompt_by"], r["estimate_usd"], status)).fetchone() for r in rows]


def discard_drafts(business_id: str, request_id: str) -> None:
    """Forget a request's drafts (their prompts are being written again)."""
    with db.connection() as conn:
        conn.execute("DELETE FROM figgo.agent_outputs"
                     " WHERE business_id = %s AND request_id = %s AND status = 'draft'",
                     (business_id, request_id))


def queue_drafts(business_id: str, request_id: str, output_ids: list[str]) -> int:
    """The owner confirmed: these drafts are queued to be made. Returns how many."""
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.agent_outputs SET status = 'queued', updated_at = now()"
            " WHERE business_id = %s AND request_id = %s AND status = 'draft' AND id = ANY(%s::uuid[])",
            (business_id, request_id, output_ids)).rowcount


def for_request(business_id: str, request_id: str) -> list[dict]:
    """A request's outputs, in the order they were queued."""
    with db.connection() as conn:
        return conn.execute(
            f"SELECT {_COLUMNS} FROM figgo.agent_outputs WHERE business_id = %s AND request_id = %s"
            " ORDER BY created_at, piece_id", (business_id, request_id)).fetchall()


def get(business_id: str, product_id: str, output_id: str) -> dict | None:
    with db.connection() as conn:
        return conn.execute(
            f"SELECT {_COLUMNS} FROM figgo.agent_outputs"
            " WHERE business_id = %s AND product_id = %s AND id = %s",
            (business_id, product_id, output_id)).fetchone()


def claim(business_id: str, output_id: str) -> dict | None:
    """Mark a queued output as starting, so only one server hands it to the tool. None if
    another got there first. One left 'starting' for 10 minutes (a server died mid-start) can
    be claimed again."""
    with db.connection() as conn:
        return conn.execute(
            "UPDATE figgo.agent_outputs SET status = 'starting', started_at = now(), updated_at = now()"
            " WHERE business_id = %s AND id = %s AND (status = 'queued'"
            "   OR (status = 'starting' AND started_at < now() - interval '10 minutes'))"
            f" RETURNING {_COLUMNS}", (business_id, output_id)).fetchone()


def update(business_id: str, output_id: str, **changes) -> dict | None:
    unknown = set(changes) - _CHANGEABLE
    if unknown:
        raise ValueError(f"can't change {', '.join(sorted(unknown))}")
    sets = ", ".join(f"{name} = %({name})s" for name in changes)
    with db.connection() as conn:
        return conn.execute(
            f"UPDATE figgo.agent_outputs SET {sets}, updated_at = now()"
            " WHERE business_id = %(business_id)s AND id = %(output_id)s"
            f" RETURNING {_COLUMNS}",
            {**changes, "business_id": business_id, "output_id": output_id}).fetchone()


def spent_today(business_id: str) -> float:
    """What the business has spent on making today (UTC), counting the estimate of anything
    not finished yet, and nothing for failures or drafts."""
    with db.connection() as conn:
        return float(conn.execute(
            "SELECT coalesce(sum(CASE WHEN status = 'done' THEN coalesce(cost_usd, estimate_usd)"
            "                         WHEN status IN ('failed', 'draft') THEN 0"
            "                         ELSE estimate_usd END), 0) AS spent"
            " FROM figgo.agent_outputs WHERE business_id = %s AND created_at >= date_trunc('day', now())",
            (business_id,)).fetchone()["spent"])

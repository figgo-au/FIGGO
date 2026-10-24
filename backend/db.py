"""The database: Postgres, at Supabase.

Reached with DATABASE_URL. The database is SHARED with the live prototype (CareTide, on
the old branch), whose 27 tables live in the "public" schema: its own businesses,
channel_connections, listings, schema_migrations... So every FIGGO table lives in the
"figgo" schema and is always named with it (figgo.businesses). Nothing here may read or
write the prototype's tables; tests/test_migrations.py checks that every table named in
our SQL is figgo's.

The tables are made by the files in migrations/, run in name order, each one once. To run
any that are new:

    cd backend && .venv/Scripts/python -m db          (Windows; Mac: .venv/bin/python)

Ported from the old branch's db.py, keeping three things learned there the hard way:
- Connections are pooled (kept open and reused). Opening one to a database across the
  internet takes about 1.8 seconds.
- Autocommit is on: each statement saves by itself. That saves a round trip on every
  read. Statements that must all land or none do ask for a transaction, as migrate does.
- No prepared statements (prepare_threshold=None). Supabase's pooler (port 6543) shares
  database sessions between clients, and psycopg's prepared statements then collide.
"""

from __future__ import annotations

import logging
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

import config

log = logging.getLogger(__name__)

MIGRATIONS = Path(__file__).resolve().parent / "migrations"

_pool: ConnectionPool | None = None
_pool_lock = threading.Lock()


def is_configured() -> bool:
    # Read on every call, not at import, so a test or a late-loaded setting is seen.
    return bool(config.DATABASE_URL)


@contextmanager
def connection() -> Iterator[psycopg.Connection]:
    """Borrow a connection; it goes back to the pool afterwards. Rows come back as
    dicts ({"status": "connected", ...}). Tests replace this so no test reaches a real
    database."""
    global _pool
    if not is_configured():
        raise RuntimeError("DATABASE_URL is not set")
    with _pool_lock:                       # two first requests at once make one pool
        if _pool is None:
            _pool = ConnectionPool(
                config.DATABASE_URL, min_size=1, max_size=5, timeout=30, open=True,
                kwargs={"autocommit": True, "prepare_threshold": None, "row_factory": dict_row})
    with _pool.connection() as conn:
        yield conn


def migrate() -> list[str]:
    """Run every migration that hasn't run here before. Returns the names it ran.

    All in one transaction: if one fails part-way, the database is left exactly as it was.
    """
    ran: list[str] = []
    with connection() as conn, conn.transaction():
        # One at a time: two laptops migrating together must not both run the same file.
        # (A different lock number from the prototype's 7240901, so neither waits on the other.)
        conn.execute("SELECT pg_advisory_xact_lock(7240911)")
        conn.execute("CREATE SCHEMA IF NOT EXISTS figgo")
        # Our own record of what has run. The prototype keeps its own in public.
        conn.execute("CREATE TABLE IF NOT EXISTS figgo.schema_migrations ("
                     " name text PRIMARY KEY,"
                     " applied_at timestamptz NOT NULL DEFAULT now())")
        done = {row["name"] for row in conn.execute("SELECT name FROM figgo.schema_migrations")}
        for path in sorted(MIGRATIONS.glob("*.sql")):
            if path.name in done:
                continue
            log.info("applying migration %s", path.name)
            conn.execute(path.read_text(encoding="utf-8"))
            conn.execute("INSERT INTO figgo.schema_migrations (name) VALUES (%s)", (path.name,))
            ran.append(path.name)
    return ran


def close() -> None:
    """Close the pool's connections. The migrate command does this before it exits; the
    server never needs to."""
    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    try:
        names = migrate()
    finally:
        close()
    print(f"Applied: {', '.join(names)}" if names else "Nothing to apply: the database is up to date.")

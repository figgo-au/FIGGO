"""Postgres connection, pooling and migrations.

Ported unchanged from v0/crm/db.py. Three things in here were learned the hard way and
should not be re-derived:

- **Pooling.** Establishing a connection to hosted Postgres costs ~1.8s. Opening one per
  operation took the v0 listings page to 11.4s.
- **Autocommit on pooled connections.** The pool's context manager otherwise wraps every
  use in a transaction, so each read paid for a COMMIT round trip it had no use for:
  240ms per query against 77ms with autocommit. Multi-statement work asks for a
  transaction explicitly, as `apply_migrations` does.
- **The backend is chosen on first use, never at import.** `app.py` imports before
  `load_dotenv()` runs, so deciding early means reading an environment that isn't
  populated yet -- and silently using the wrong backend while looking fine.

Migrations live in `v1/migrations/`, applied once each and recorded in `schema_migrations`.
"""

from __future__ import annotations

import logging
import os
import pathlib

log = logging.getLogger(__name__)

MIGRATIONS_DIR = pathlib.Path(__file__).parent / "migrations"


def dsn() -> str:
    """The configured connection string, or "" when there is no database."""
    return os.getenv("DATABASE_URL", "").strip()


def is_enabled() -> bool:
    """True when a database is configured. Callers use this to pick a backend."""
    return bool(dsn())


_pool = None


def _get_pool():
    """The shared connection pool, opened on first use.

    Connections are pooled because establishing one to a hosted Postgres costs roughly
    1.8 seconds -- TLS handshake and authentication over the internet. Opening one per
    operation made the Listings tab take 11 seconds, since rendering it queries once per
    listing and again per call to inline the contact.

    Connections are also in autocommit mode, which matters more than it sounds. The
    pool's `connection()` context manager otherwise wraps every use in a transaction, so
    each read paid for a COMMIT round trip it had no use for -- measured at 240ms per
    query against 77ms with autocommit on, on the same database. Single-statement writes
    commit themselves; anything needing several statements to land together takes an
    explicit `with conn.transaction():` block, as `apply_migrations()` does.
    """
    global _pool
    if _pool is None:
        try:
            from psycopg_pool import ConnectionPool
        except ImportError as exc:  # pragma: no cover - in requirements.txt
            raise RuntimeError(
                "psycopg pool is needed: pip install 'psycopg[binary,pool]'"
            ) from exc
        _pool = ConnectionPool(
            dsn(), min_size=1, max_size=5, open=True, timeout=30,
            # prepare_threshold=None: Supabase's pooler connection string (port 6543,
            # "Transaction pooler"/Supavisor) hands out a different backend session per
            # transaction, shared across many clients. psycopg3's default behaviour --
            # server-side-prepare a query after it's run 5 times -- assumes one backend
            # session per connection, which a transaction pooler doesn't give: two pooled
            # app connections can be routed to the same backend session at different
            # moments and collide on the same prepared-statement name, raising
            # DuplicatePreparedStatement. Disabling server-side prepare (falling back to
            # the simple query protocol every time) is Supabase's own documented fix, and
            # it's what surfaced these errors the first time this app ran against a real
            # Supabase project instead of local Postgres.
            kwargs={"autocommit": True, "prepare_threshold": None},
        )
    return _pool


def connect():
    """Borrow a pooled connection. Use as a context manager; it returns to the pool on exit.

    Raises RuntimeError rather than ImportError so callers see one failure type whether
    the driver is missing or the DSN is absent.
    """
    if not is_enabled():
        raise RuntimeError("DATABASE_URL is not set")
    return _get_pool().connection()


def close_pool() -> None:
    """Close the pool and forget it. For tests, and for a clean shutdown."""
    global _pool
    if _pool is not None:
        _pool.close()
        _pool = None


def healthcheck() -> bool:
    """Can we actually reach the database? Logs the reason when we can't."""
    if not is_enabled():
        return False
    try:
        with connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT 1")
            return cur.fetchone()[0] == 1
    except Exception as exc:
        log.error("database unreachable: %s", exc)
        return False


def _applied(cur) -> set[str]:
    cur.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " name text PRIMARY KEY,"
        " applied_at timestamptz NOT NULL DEFAULT now())"
    )
    cur.execute("SELECT name FROM schema_migrations")
    return {row[0] for row in cur.fetchall()}


def apply_migrations() -> list[str]:
    """Run any migration that hasn't been applied yet. Returns the names it ran.

    Safe to call on every startup: already-applied files are skipped, and the whole run
    is one transaction, so a failure part-way leaves the schema untouched.
    """
    if not is_enabled():
        return []

    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    ran: list[str] = []

    # Connections are autocommit, so the atomicity has to be asked for explicitly here:
    # a migration that fails half way must leave the schema exactly as it found it.
    with connect() as conn, conn.transaction():
        with conn.cursor() as cur:
            # One migrator at a time: a test run and a server starting together against the
            # same database would otherwise both see a new file as unapplied and both run it.
            cur.execute("SELECT pg_advisory_xact_lock(7240901)")
            done = _applied(cur)
            for path in files:
                if path.name in done:
                    continue
                log.info("applying migration %s", path.name)
                cur.execute(path.read_text(encoding="utf-8"))
                cur.execute(
                    "INSERT INTO schema_migrations (name) VALUES (%s)"
                    " ON CONFLICT (name) DO NOTHING",
                    (path.name,),
                )
                ran.append(path.name)

    return ran

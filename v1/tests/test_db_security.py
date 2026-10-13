"""Supabase's public API must not reach our tables.

Supabase serves every table in the public schema at /rest/v1 to anyone holding the project
URL and the public (anon) key, and grants its public roles full rights on them. Row-level
security with no policies is what shuts that door; the app connects as the tables' owner,
which RLS doesn't apply to. On 13 Oct the tables from 001-008 were found open (fixed in
015). These tests keep it shut, including for tables added later.

Postgres only. Nothing is changed: the role switch happens in a transaction that is rolled
back.
"""

from __future__ import annotations

import os

import pytest

import config  # noqa: F401  -- loads .env before db reads it
import db

_REAL_DATABASE_URL = os.environ.get("DATABASE_URL", "")
pytestmark = pytest.mark.skipif(not _REAL_DATABASE_URL, reason="needs DATABASE_URL: no Postgres configured")


@pytest.fixture(autouse=True)
def _real_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)
    db.apply_migrations()


def _public_tables(cur) -> list[tuple[str, bool]]:
    cur.execute("SELECT c.relname, c.relrowsecurity FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace"
                " WHERE n.nspname = 'public' AND c.relkind IN ('r', 'p') ORDER BY c.relname")
    return cur.fetchall()


def test_every_table_has_row_level_security_on():
    with db.connect() as conn, conn.cursor() as cur:
        tables = _public_tables(cur)
    assert len(tables) >= 27
    open_tables = [name for name, rls in tables if not rls]
    assert open_tables == [], (
        f"RLS is off on {open_tables}: Supabase's public API can read and write them. "
        "Add ALTER TABLE ... ENABLE ROW LEVEL SECURITY to the migration that creates them.")


def test_the_public_role_sees_no_rows_and_cannot_add_a_post():
    with db.connect() as conn:
        try:
            with conn.transaction():
                with conn.cursor() as cur:
                    names = [name for name, _ in _public_tables(cur)]
                    cur.execute("SET LOCAL ROLE anon")
                    visible = {name: cur.execute(f'SELECT count(*) FROM public."{name}"').fetchone()[0] for name in names}
                    assert {n: c for n, c in visible.items() if c} == {}
                    with pytest.raises(Exception, match="row-level security"):
                        with conn.transaction():
                            cur.execute("INSERT INTO posts (id) VALUES ('rls-probe')")
                raise _Rollback
        except _Rollback:
            pass


class _Rollback(Exception):
    pass

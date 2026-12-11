"""The database is shared with the live prototype, so every table FIGGO's SQL names must be
in the figgo schema (db.py). This reads our SQL as text: the migrations, and the SQL inside
the Python modules that talk to the database. It never connects to a database.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parent.parent
MIGRATIONS = sorted((BACKEND / "migrations").glob("*.sql"))
# The Python modules that hold SQL. A new one is added here.
SQL_MODULES = [BACKEND / "db.py", BACKEND / "businesses.py", BACKEND / "connections.py",
               BACKEND / "products.py", BACKEND / "photos.py",
               BACKEND / "posts.py", BACKEND / "listing_requests.py",
               BACKEND / "agent" / "sessions.py", BACKEND / "agent" / "outputs.py",
               BACKEND / "agent" / "credits.py", BACKEND / "business_profile.py",
               BACKEND / "agent" / "campaign" / "store.py"]

# A table named after one of these words (SQL keywords are written in capitals here).
TABLE = re.compile(r"\b(?:FROM|JOIN|INTO|UPDATE|REFERENCES|TABLE(?: IF NOT EXISTS)?)\s+([a-z_][\w.]*)")
# Not ours, but allowed: Supabase's accounts, which business_members points at.
ALLOWED = {"auth.users"}


def tables_named(text: str) -> set[str]:
    return set(TABLE.findall(text))


def test_the_check_finds_tables():
    # Guards the check itself: if the pattern broke, every test below would pass on nothing.
    assert tables_named("SELECT x FROM figgo.a JOIN public.b ON 1 = 1") == {"figgo.a", "public.b"}


@pytest.mark.parametrize("path", MIGRATIONS + SQL_MODULES, ids=lambda p: p.name)
def test_every_table_named_is_figgos_own(path):
    named = tables_named(path.read_text(encoding="utf-8"))
    assert named, f"{path.name} names no tables: is it still in SQL_MODULES for a reason?"
    stray = sorted(t for t in named if not t.startswith("figgo.") and t not in ALLOWED)
    assert stray == [], f"{path.name} names tables outside the figgo schema: {stray}"


def test_migrations_are_numbered_in_order():
    numbers = [p.name.split("_", 1)[0] for p in MIGRATIONS]
    assert numbers == [f"{n:03d}" for n in range(1, len(numbers) + 1)]

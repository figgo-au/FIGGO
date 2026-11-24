"""Which Supabase project the real-database tests may use: only a disposable test one.

Kept apart from conftest.py so tests/test_db_guard.py can check it on every plain `pytest`
run, with no project at all.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from dotenv import dotenv_values

NEEDED = ("SUPABASE_URL", "SUPABASE_ANON_KEY", "SUPABASE_SERVICE_ROLE_KEY", "DATABASE_URL")


def _api_ref(url: str | None) -> str | None:
    found = re.search(r"https://([a-z0-9]+)\.supabase\.co", url or "")
    return found.group(1) if found else None


def _db_ref(url: str | None) -> str | None:
    found = (re.search(r"postgres\.([a-z0-9]+)[:@]", url or "")
             or re.search(r"db\.([a-z0-9]+)\.supabase\.co", url or ""))
    return found.group(1) if found else None


def load_test_settings(test_env: Path, development_env: Path) -> dict:
    """The test project's settings, or skip (no file) or fail (anything unsafe)."""
    if not test_env.is_file():
        pytest.skip("No backend/.env.test, so the real-database tests can't run (see tests/db/conftest.py).")
    settings = dotenv_values(test_env)
    if settings.get("FIGGO_DISPOSABLE_TEST_PROJECT") != "yes":
        pytest.fail("backend/.env.test must say FIGGO_DISPOSABLE_TEST_PROJECT=yes: these tests "
                    "make and delete users and businesses, so only a throwaway project will do.")
    missing = [name for name in NEEDED if not settings.get(name)]
    if missing:
        pytest.fail(f"backend/.env.test is missing {', '.join(missing)}")
    refs = {_api_ref(settings["SUPABASE_URL"]), _db_ref(settings["DATABASE_URL"])}
    if None in refs or len(refs) != 1:
        pytest.fail("In backend/.env.test, SUPABASE_URL and DATABASE_URL must name the same project.")
    development = dotenv_values(development_env) if development_env.is_file() else {}
    shared = {_api_ref(development.get("SUPABASE_URL")), _db_ref(development.get("DATABASE_URL"))} - {None}
    if refs & shared:
        pytest.fail("backend/.env.test names the same Supabase project as backend/.env (the "
                    "team's development project). Use a separate test project.")
    return settings

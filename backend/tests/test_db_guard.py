"""The guard that keeps the real-database tests (tests/db) off the team's development
project, checked on every plain `pytest` run. Made-up projects only: nothing is reached."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent / "db"))
from guard import load_test_settings  # noqa: E402

TEST = {"FIGGO_DISPOSABLE_TEST_PROJECT": "yes",
        "SUPABASE_URL": "https://testproj111.supabase.co",
        "SUPABASE_ANON_KEY": "anon", "SUPABASE_SERVICE_ROLE_KEY": "service",
        "DATABASE_URL": "postgresql://postgres.testproj111:pw@aws-0-ap-southeast-2.pooler.supabase.com:5432/postgres"}
DEV = {"SUPABASE_URL": "https://devproj222.supabase.co",
       "DATABASE_URL": "postgresql://postgres.devproj222:pw@aws-0-ap-southeast-2.pooler.supabase.com:5432/postgres"}


def files(tmp_path, test: dict | None, dev: dict | None = DEV) -> tuple[Path, Path]:
    test_env, dev_env = tmp_path / ".env.test", tmp_path / ".env"
    if test is not None:
        test_env.write_text("".join(f"{k}={v}\n" for k, v in test.items()), encoding="utf-8")
    if dev is not None:
        dev_env.write_text("".join(f"{k}={v}\n" for k, v in dev.items()), encoding="utf-8")
    return test_env, dev_env


def test_a_separate_marked_test_project_is_used(tmp_path):
    assert load_test_settings(*files(tmp_path, TEST))["SUPABASE_URL"] == TEST["SUPABASE_URL"]


def test_no_test_settings_means_the_tests_are_skipped(tmp_path):
    with pytest.raises(pytest.skip.Exception):
        load_test_settings(*files(tmp_path, None))


@pytest.mark.parametrize("change, reason", [
    ({"FIGGO_DISPOSABLE_TEST_PROJECT": ""}, "FIGGO_DISPOSABLE_TEST_PROJECT=yes"),
    ({"SUPABASE_SERVICE_ROLE_KEY": ""}, "missing SUPABASE_SERVICE_ROLE_KEY"),
    ({"DATABASE_URL": DEV["DATABASE_URL"]}, "must name the same project"),
    ({"SUPABASE_URL": DEV["SUPABASE_URL"], "DATABASE_URL": DEV["DATABASE_URL"]}, "team's development project"),
    ({"SUPABASE_URL": "http://localhost:54321"}, "must name the same project"),
])
def test_anything_unsafe_is_refused(tmp_path, change, reason):
    with pytest.raises(pytest.fail.Exception, match=reason):
        load_test_settings(*files(tmp_path, {**TEST, **change}))


def test_without_a_development_file_a_marked_project_is_still_allowed(tmp_path):
    assert load_test_settings(*files(tmp_path, TEST, dev=None))

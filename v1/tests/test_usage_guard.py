"""usage_guard: a per-business spend cap and a concurrency guard."""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

import config  # noqa: F401  -- loads .env before db reads it
import db
import usage_guard

pytestmark = pytest.mark.skipif(not db.is_enabled(),
                                reason="needs DATABASE_URL: no Postgres configured")

# Captured now, before conftest.py's `isolated` (autouse) blanks DATABASE_URL for every
# test -- this file's whole point is running against a real database, so every test here
# restores it. db.py reads the env var directly, not this module's own copy.
_REAL_DATABASE_URL = os.environ.get("DATABASE_URL", "")


@pytest.fixture(autouse=True)
def _real_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)


@pytest.fixture
def enabled():
    usage_guard.set_enabled_for_tests(True)
    yield
    usage_guard.set_enabled_for_tests(False)


@pytest.fixture
def business():
    bid = f"usagetest-{uuid.uuid4().hex[:8]}"
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO businesses (id, name, timezone) VALUES (%s,%s,%s)",
                    (bid, "Usage Test Co", "Australia/Sydney"))
    yield bid
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM businesses WHERE id = %s", (bid,))   # cascades


def test_a_fresh_business_has_no_usage_recorded(enabled, business):
    got = usage_guard.today(business)
    assert got == {"spend_usd": 0.0, "cap_usd": config.DAILY_SPEND_CAP_USD, "requests": 0}


def test_check_and_enter_then_record_and_exit_tracks_spend_and_requests(enabled, business):
    usage_guard.check_and_enter(business)
    usage_guard.record_and_exit(business, 0.27)
    got = usage_guard.today(business)
    assert got["spend_usd"] == 0.27
    assert got["requests"] == 1


def test_a_second_concurrent_turn_for_the_same_business_is_refused(enabled, business):
    usage_guard.check_and_enter(business)   # claims the one slot, never released
    with pytest.raises(usage_guard.UsageLimitError, match="Still working"):
        usage_guard.check_and_enter(business)


def test_after_record_and_exit_a_new_turn_is_allowed(enabled, business):
    usage_guard.check_and_enter(business)
    usage_guard.record_and_exit(business, 0.10)
    usage_guard.check_and_enter(business)   # would raise if the slot were still held
    usage_guard.record_and_exit(business, 0.10)
    assert usage_guard.today(business)["requests"] == 2


def test_a_stale_in_flight_marker_is_treated_as_abandoned(enabled, business):
    usage_guard.check_and_enter(business)   # sets in_flight_since = now(), never released
    stale = datetime.now(timezone.utc) - timedelta(seconds=config.USAGE_STALE_S + 5)
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE usage_ledger SET in_flight_since = %s WHERE business_id = %s",
                    (stale, business))
    usage_guard.check_and_enter(business)   # a crashed worker's turn must not wedge this shut


def test_the_spend_cap_refuses_a_new_turn_once_reached(enabled, business):
    usage_guard.check_and_enter(business)
    usage_guard.record_and_exit(business, config.DAILY_SPEND_CAP_USD)   # slot released, cap hit
    with pytest.raises(usage_guard.UsageLimitError, match="budget"):
        usage_guard.check_and_enter(business)


def test_a_new_day_resets_the_ledger(enabled, business):
    usage_guard.check_and_enter(business)
    usage_guard.record_and_exit(business, config.DAILY_SPEND_CAP_USD)
    yesterday = (datetime.now(timezone.utc) - timedelta(days=1)).date()
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("UPDATE usage_ledger SET day = %s WHERE business_id = %s",
                    (yesterday, business))

    usage_guard.check_and_enter(business)   # would raise "budget" if yesterday's cost carried over
    assert usage_guard.today(business)["spend_usd"] == 0.0


# --- wired into campaigns.agent.handle_message ----------------------------------------

def test_handle_message_refuses_a_concurrent_turn_for_the_same_business(enabled, business):
    """Proves the wiring in agent.py, not just the module in isolation: a turn already
    claimed for this business must stop handle_message before it ever calls Claude."""
    from campaigns import agent as agent_module

    usage_guard.check_and_enter(business)   # simulates another turn already in flight
    out = agent_module.handle_message("Hello", business_id=business)
    assert out["campaign"] is None
    assert "Still working" in out["error"]
    # Never got as far as creating a session -- the refusal happened before that.
    assert not any(s.ctx.business_id == business for s in agent_module._sessions.values())


def test_handle_message_records_real_cost_after_a_successful_turn(enabled, business):
    from campaigns import agent as agent_module
    from core import claude
    from tests.conftest import FakeClaude, response, text

    claude.set_client(FakeClaude(response(text("Hi there."))))
    out = agent_module.handle_message("Hello", business_id=business)
    claude.set_client(None)

    assert out.get("error") is None and out["reply"] == "Hi there."
    assert usage_guard.today(business)["requests"] == 1
    assert usage_guard.today(business)["spend_usd"] > 0    # FakeClaude still reports real usage numbers


# --- the disabled-for-tests switch, no database needed -------------------------------------

def test_disabled_for_tests_short_circuits_before_touching_the_database(monkeypatch):
    import db as db_module

    def boom():
        raise AssertionError("should never have tried to connect")
    monkeypatch.setattr(db_module, "is_enabled", lambda: True)
    monkeypatch.setattr(db_module, "connect", boom)

    usage_guard.check_and_enter("whoever")           # set_enabled_for_tests(False) by default
    usage_guard.record_and_exit("whoever", 1.23)

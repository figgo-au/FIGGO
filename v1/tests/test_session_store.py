"""session_store: chat sessions persisted to Postgres.

The round-trip tests use a hand-built stand-in for a Claude SDK content block (something
with `.model_dump()`, not a plain dict) rather than conftest's `text()`/`tool_use()`
helpers -- those build `SimpleNamespace`s for driving the agent loop's dispatch logic, and
don't have `model_dump()`, which is exactly the thing this file needs to prove works.
"""

from __future__ import annotations

import os
import uuid
from dataclasses import dataclass

import pytest

import config  # noqa: F401  -- loads .env before db reads it
import db
import session_store
from campaigns.agent import Session
from campaigns.tools import ToolContext

pytestmark = pytest.mark.skipif(not db.is_enabled(),
                                reason="needs DATABASE_URL: no Postgres configured")

# Captured now, before conftest.py's `isolated` (autouse) blanks DATABASE_URL for every
# test -- this file's whole point is running against a real database, so every test here
# restores it. db.py reads the env var directly, not this module's own copy.
_REAL_DATABASE_URL = os.environ.get("DATABASE_URL", "")


@pytest.fixture(autouse=True)
def _real_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)


@dataclass
class FakeThinkingBlock:
    """Stands in for the SDK's real ThinkingBlock: has model_dump(), carries a signature
    that must survive the round trip unchanged for extended thinking to keep working."""
    thinking: str
    signature: str
    type: str = "thinking"

    def model_dump(self) -> dict:
        return {"type": self.type, "thinking": self.thinking, "signature": self.signature}


@dataclass
class FakeTextBlockWithExtraField:
    """Found live: a real text block's model_dump() carries `parsed_output`, and sending
    that field back verbatim on the next turn got 'Extra inputs are not permitted' from the
    real API. The response shape isn't safe to replay as-is -- only known fields are kept.
    """
    text: str
    type: str = "text"

    def model_dump(self) -> dict:
        return {"type": self.type, "text": self.text, "parsed_output": None}


@pytest.fixture
def enabled():
    """test_session_store.py wants the real thing, unlike the rest of the suite."""
    session_store.set_enabled_for_tests(True)
    yield
    session_store.set_enabled_for_tests(False)


@pytest.fixture
def business():
    """A throwaway business row for the session's foreign key to point at."""
    bid = f"sesstest-{uuid.uuid4().hex[:8]}"
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO businesses (id, name, timezone) VALUES (%s,%s,%s)",
                    (bid, "Session Test Co", "Australia/Sydney"))
    yield bid
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM businesses WHERE id = %s", (bid,))   # cascades


def make_session(business_id: str, campaign_id: str | None = None) -> Session:
    sid = f"ses_{uuid.uuid4().hex[:10]}"
    ctx = ToolContext(session_id=sid, business_id=business_id, campaign_id=campaign_id,
                      prompt="New listing, 7 days", source_texts=["New listing, 7 days"])
    s = Session(id=sid, ctx=ctx)
    s.messages = [
        {"role": "user", "content": "New listing, 7 days"},
        {"role": "assistant", "content": [
            FakeThinkingBlock(thinking="Let me plan this out", signature="sig_abc123"),
        ]},
        {"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": "t1", "content": "ok", "is_error": False},
        ]},
    ]
    s.usage.input_tokens, s.usage.output_tokens, s.usage.requests = 1200, 340, 2
    return s


def test_save_then_load_round_trips_a_session(enabled, business):
    session = make_session(business)
    session_store.save(session)

    got = session_store.load(session.id, business)
    assert got is not None
    assert got.ctx.business_id == business
    assert got.ctx.prompt == "New listing, 7 days"
    assert got.ctx.source_texts == ["New listing, 7 days"]
    assert got.ctx.origin == "customer"   # the default, nothing had to opt in
    assert got.usage.input_tokens == 1200 and got.usage.requests == 2

    assert got.messages[0] == {"role": "user", "content": "New listing, 7 days"}
    thinking = got.messages[1]["content"][0]
    assert thinking == {"type": "thinking", "thinking": "Let me plan this out",
                        "signature": "sig_abc123"}
    assert got.messages[2]["content"][0]["tool_use_id"] == "t1"

    # A method must still be a method after loading back in -- see the comment in
    # session_store.load() about why a naive restore would break this.
    assert callable(got.usage.cost_usd)
    assert got.usage.cost_usd() > 0


def test_a_response_only_field_does_not_survive_the_round_trip(enabled, business):
    session = make_session(business)
    session.messages.append({"role": "assistant",
                             "content": [FakeTextBlockWithExtraField(text="Here you go.")]})
    session_store.save(session)

    got = session_store.load(session.id, business)
    saved_text_block = got.messages[-1]["content"][0]
    assert saved_text_block == {"type": "text", "text": "Here you go."}
    assert "parsed_output" not in saved_text_block


def test_a_baseline_sessions_origin_survives_the_round_trip(enabled, business):
    session = make_session(business)
    session.ctx.origin = "baseline"
    session_store.save(session)
    got = session_store.load(session.id, business)
    assert got.ctx.origin == "baseline"


def test_load_is_scoped_to_the_owning_business(enabled, business):
    session = make_session(business)
    session_store.save(session)

    other = f"sesstest-other-{uuid.uuid4().hex[:8]}"
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("INSERT INTO businesses (id, name, timezone) VALUES (%s,%s,%s)",
                    (other, "Someone Else", "Australia/Sydney"))
    try:
        assert session_store.load(session.id, other) is None
    finally:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("DELETE FROM businesses WHERE id = %s", (other,))


def test_load_of_an_unknown_session_returns_none(enabled, business):
    assert session_store.load("ses_doesnotexist", business) is None


def test_save_is_an_upsert_not_a_new_row(enabled, business):
    session = make_session(business)
    session_store.save(session)
    session.messages.append({"role": "user", "content": "actually make it 5 days"})
    session_store.save(session)

    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM agent_sessions WHERE id = %s", (session.id,))
        assert cur.fetchone()[0] == 1

    got = session_store.load(session.id, business)
    assert len(got.messages) == 4
    assert got.messages[-1]["content"] == "actually make it 5 days"


def test_a_second_worker_can_pick_up_where_the_first_left_off(enabled, business):
    """The point of the whole feature: a call to handle_message that has never seen this
    session_id in its own process's cache finds it through session_store instead of
    starting a fresh conversation and losing the campaign it was already mid-editing.
    """
    from campaigns import agent as agent_module
    from core import claude
    from tests.conftest import FakeClaude, response, text

    prior = make_session(business, campaign_id="cmp_existing")
    prior.messages = [{"role": "user", "content": "New listing, 7 days"},
                      {"role": "assistant", "content": "What's the address?"}]
    session_store.save(prior)
    assert prior.id not in agent_module._sessions   # nothing cached in *this* process

    claude.set_client(FakeClaude(response(text("Got it, thanks."))))
    out = agent_module.handle_message("14 Cameron Street, Balmain", session_id=prior.id,
                                      business_id=business)
    claude.set_client(None)

    assert out["session_id"] == prior.id             # continued, not a new session
    assert out["reply"] == "Got it, thanks."
    assert agent_module._sessions[prior.id].ctx.campaign_id == "cmp_existing"
    # (this turn's own save() logs a harmless warning: FakeClaude's content blocks are
    # SimpleNamespace test doubles with no model_dump(), unlike the real SDK's -- the
    # assertions above only depend on the in-memory session, not on that trailing write)


# --- the disabled-for-tests switch, no database needed -------------------------------------

def test_disabled_for_tests_short_circuits_before_touching_the_database(monkeypatch):
    """Confirms the flag is checked before db.connect(), not just that it returns early --
    otherwise this would need a real database to prove anything."""
    import db as db_module

    def boom():
        raise AssertionError("should never have tried to connect")
    monkeypatch.setattr(db_module, "is_enabled", lambda: True)
    monkeypatch.setattr(db_module, "connect", boom)

    ctx = ToolContext(session_id="ses_x", business_id="whoever")
    session_store.save(Session(id="ses_x", ctx=ctx))   # set_enabled_for_tests(False) by default
    assert session_store.load("ses_x", "whoever") is None


def test_the_conversation_that_wrote_a_campaign_can_be_found_by_its_owner_only(enabled, business):
    cid = f"cmp_{uuid.uuid4().hex[:8]}"
    older, newer = make_session(business, campaign_id=cid), make_session(business, campaign_id=cid)
    session_store.save(older)
    session_store.save(newer)          # saved last: the one a resumed day should continue
    assert session_store.find_for_campaign(cid, business) == newer.id
    assert session_store.find_for_campaign(cid, "someone-else") is None
    assert session_store.find_for_campaign("cmp_nope", business) is None

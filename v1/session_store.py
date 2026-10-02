"""Persists chat sessions to Postgres, so a restart or a second worker never loses or
splits a conversation in progress.

Without this, `campaigns/agent.py` held every session in a bare in-process dict: fine for
a single dev server, wrong the moment there is more than one worker or a redeploy. A
customer mid-campaign would either lose the conversation outright, or -- worse -- land on
whichever worker didn't have it and start a second one from scratch.

**Sessions round-trip through jsonb, not just user text.** An assistant turn's `content` is
a list of the Claude SDK's own content-block objects (`TextBlock`, `ToolUseBlock`,
`ThinkingBlock`, ...), not plain dicts. `block.model_dump()` turns each into exactly the
JSON shape the API itself sent over the wire, and handing that same shape back as a later
request's `content` is exactly what the API expects -- it only ever needed the fields, never
the live object. This matters most for thinking blocks: `core/claude.py` already relies on
sending them back unchanged, and a lossy round-trip here would quietly break that.

When there is no database (`db.is_enabled()` is False -- local dev, or the test suite),
every function here is a no-op / returns None. `campaigns/agent.py` keeps its in-memory
dict either way, as the fast path within one process; this is what makes a session survive
past that.
"""

from __future__ import annotations

import json
import logging

import db

log = logging.getLogger(__name__)

_COLUMNS = ("business_id", "campaign_id", "prompt", "source_texts", "messages", "usage", "origin")

_disabled_for_tests = False


def set_enabled_for_tests(enabled: bool) -> None:
    """Tests only -- mirrors `store.set_store()`'s override.

    Most unit tests call `campaigns.agent.handle_message` directly, never through the app's
    lifespan, so `ensure_business` never runs and no business row exists for a foreign key
    to point at. Without this, merely having a real `DATABASE_URL` in `.env` would make
    every one of those tests try a real write and fail on that constraint -- exactly the
    "suite depends on which machine it runs on" problem the conftest anon-key pin already
    exists to prevent. `tests/conftest.py` disables this for the whole suite by default;
    `tests/test_session_store.py` re-enables it for its own, real-database tests.
    """
    global _disabled_for_tests
    _disabled_for_tests = not enabled


def _active() -> bool:
    return db.is_enabled() and not _disabled_for_tests


# A content block's response shape carries fields the API's request schema doesn't accept
# back -- found live: a text block's model_dump() included `parsed_output`, and resending
# it verbatim got "Extra inputs are not permitted" on the very next turn. So this keeps an
# explicit allowlist per block type rather than trusting model_dump() to be safe to replay,
# which also means an unknown future block type degrades to a logged warning, not a silent
# corruption.
_SAFE_BLOCK_FIELDS = {
    "text": ("type", "text"),
    "tool_use": ("type", "id", "name", "input"),
    "thinking": ("type", "thinking", "signature"),
    "redacted_thinking": ("type", "data"),
}


def _block_to_dict(block):
    if not hasattr(block, "model_dump"):
        return block   # already a plain dict -- e.g. a tool_result we built ourselves
    full = block.model_dump()
    fields = _SAFE_BLOCK_FIELDS.get(full.get("type"))
    if fields is None:
        log.warning("unknown content block type %r while persisting a session; keeping it "
                    "as-is, which risks the same 'extra inputs' rejection on the next turn",
                    full.get("type"))
        return full
    return {k: full[k] for k in fields if k in full}


def _serialize_messages(messages: list) -> list:
    out = []
    for m in messages:
        content = m["content"]
        if isinstance(content, list):
            content = [_block_to_dict(b) for b in content]
        out.append({"role": m["role"], "content": content})
    return out


def save(session) -> None:
    """Write the full state of one session. Safe to call after every turn: it's a single
    upsert, and a session that never gets this far (no database configured) simply keeps
    living in `campaigns/agent.py`'s in-memory dict as it always did.

    Best-effort: a customer's reply and campaign come from the turn that already happened,
    not from this write, so a database hiccup here is logged rather than allowed to turn a
    successful turn into a failed one. The cost is that this one process's copy stops being
    shared -- not nothing, but far better than losing the reply that was already produced.
    """
    if not _active():
        return
    ctx = session.ctx
    row = {
        "business_id": ctx.business_id,
        "campaign_id": ctx.campaign_id,
        "prompt": ctx.prompt,
        "source_texts": ctx.source_texts,
        "messages": _serialize_messages(session.messages),
        "usage": session.usage.as_dict(),
        "origin": ctx.origin,
    }
    placeholders = ", ".join(["%s"] * (len(_COLUMNS) + 1))
    assignments = ", ".join(f"{c} = EXCLUDED.{c}" for c in _COLUMNS) + ", updated_at = now()"
    try:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"INSERT INTO agent_sessions (id, {', '.join(_COLUMNS)}) VALUES ({placeholders})"
                f" ON CONFLICT (id) DO UPDATE SET {assignments}",
                [session.id] + [
                    json.dumps(row[c]) if c in ("source_texts", "messages", "usage") else row[c]
                    for c in _COLUMNS
                ],
            )
    except Exception:
        log.exception("could not persist session %s -- it still lives in this process's "
                      "memory, just not shared or durable this turn", session.id)


def load(session_id: str, business_id: str):
    """The session for this id, if it belongs to `business_id` -- or None otherwise,
    whether that's because it doesn't exist or because it belongs to someone else. Scoping
    the WHERE clause rather than checking afterwards means the two cases are indistinguishable
    on purpose, the same structural-isolation pattern `PgStore` uses for posts and campaigns.
    """
    if not _active():
        return None
    try:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT id, {', '.join(_COLUMNS)} FROM agent_sessions"
                " WHERE id = %s AND business_id = %s",
                (session_id, business_id),
            )
            row = cur.fetchone()
    except Exception:
        log.exception("could not load session %s -- starting a new one instead", session_id)
        return None
    if row is None:
        return None

    # Imported here, not at module level: campaigns.agent imports this module, so importing
    # it back at import time would be a cycle. Both modules load fine; only the Session
    # name has to wait until it's actually needed.
    from campaigns import tools
    from campaigns.agent import Session

    _, biz_id, campaign_id, prompt, source_texts, messages, usage, origin = row
    ctx = tools.ToolContext(session_id=session_id, business_id=biz_id,
                            source_texts=list(source_texts or []),
                            campaign_id=campaign_id, prompt=prompt or "",
                            origin=origin or "customer")
    session = Session(id=session_id, ctx=ctx, messages=list(messages or []))
    # Only the four counters are real fields -- Usage.as_dict() also includes a computed
    # cost_usd key, and cost_usd is a *method* on the dataclass: setattr-ing it generically
    # would silently replace that method with a number and break the next cost calculation.
    for field in ("input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens", "requests"):
        if field in (usage or {}):
            setattr(session.usage, field, usage[field])
    return session


def find_for_campaign(campaign_id: str, business_id: str) -> str | None:
    """The id of the most recent conversation that wrote this campaign, scoped to the
    business like `load` -- or None. Lets the app hand a day back to the agent that wrote
    it (a skipped photo request) with the whole conversation intact."""
    if not _active():
        return None
    try:
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute("SELECT id FROM agent_sessions WHERE campaign_id = %s AND business_id = %s"
                        " ORDER BY updated_at DESC LIMIT 1", (campaign_id, business_id))
            row = cur.fetchone()
    except Exception:
        log.exception("could not look up the session for campaign %s", campaign_id)
        return None
    return row[0] if row else None

"""The campaign agent: a conversation with the customer that ends in a saved campaign.

A session is one conversation. The customer's first message is usually the whole brief;
if something essential is missing the agent asks, and the customer's reply continues the
same session. The campaign exists once `save_campaign` succeeds.

Sessions live in an in-process dict, the fast path within one worker, and are also written
through to Postgres via `session_store` after every turn when a database is configured --
so a restart or a second worker picks the conversation up rather than losing or splitting
it. Without a database (local dev, most tests) the dict is the only copy, same as before.
They hold Claude's raw response content, thinking blocks included, which must be sent back
unchanged on the next turn. A saved campaign was never at risk either way: `save_campaign`
writes straight to the posts table, not to the session.
"""

from __future__ import annotations

import contextvars
import logging
import queue
import threading
import uuid
from dataclasses import dataclass, field

import session_store
import usage_guard
from business.profile import get_profile
from campaigns import tools
from campaigns.prompts import SYSTEM_PROMPT
from core import claude
from store import get_store

log = logging.getLogger(__name__)


@dataclass
class Session:
    id: str
    ctx: tools.ToolContext
    messages: list = field(default_factory=list)
    usage: claude.Usage = field(default_factory=claude.Usage)
    lock: threading.Lock = field(default_factory=threading.Lock)


_sessions: dict[str, Session] = {}


def _new_session(business_id: str, origin: str = "customer") -> Session:
    sid = f"ses_{uuid.uuid4().hex[:10]}"
    s = Session(id=sid, ctx=tools.ToolContext(session_id=sid, business_id=business_id, origin=origin))
    _sessions[sid] = s
    return s


def handle_message(text: str, session_id: str | None = None, business_id: str | None = None,
                   on_event=None, origin: str = "customer") -> dict:
    """Send the customer's message to the agent. Returns its reply, and the campaign if one
    was saved during this turn.

    `origin` only matters the moment a session is first created -- it marks every campaign
    that session ever saves as customer-initiated or auto-generated-at-signup. A resumed
    session ignores it and keeps whatever it already had; there is no real caller today
    that would pass "baseline" on anything but a session's very first message, but silently
    overwriting an existing session's origin on a later call would be the wrong default if
    one ever did.
    """
    business_id = business_id or get_profile()["id"]

    try:
        usage_guard.check_and_enter(business_id)
    except usage_guard.UsageLimitError as exc:
        log.warning("turn refused for %s: %s", business_id, exc)
        return {"session_id": session_id, "reply": str(exc), "campaign": None, "error": str(exc)}

    cost_this_turn = 0.0
    try:
        session = _sessions.get(session_id) if session_id else None
        if session is not None and session.ctx.business_id != business_id:
            # session_id is a bare string the browser echoes back on every call. Trusting it
            # over the caller's own identity would let one business continue another's
            # conversation -- and its campaign -- just by supplying that id, guessed or
            # otherwise obtained. The caller's business_id always wins; a mismatch gets a new
            # session rather than someone else's.
            log.warning("session %s belongs to a different business than the caller; starting "
                        "a new one instead of reusing it", session_id)
            session = None
        if session is None and session_id:
            # Not in this process's cache -- another worker may have handled the last turn, or
            # this one just restarted. session_store scopes its lookup by business_id itself,
            # so a session belonging to someone else comes back exactly like one that never
            # existed, the same guarantee as the in-memory check just above.
            session = session_store.load(session_id, business_id)
            if session is not None:
                _sessions[session.id] = session
        if session is None:
            session = _new_session(business_id, origin=origin)

        with session.lock:   # one turn at a time per conversation
            ctx = session.ctx
            if not ctx.prompt:
                ctx.prompt = text
            ctx.source_texts.append(text)
            before = ctx.campaign_id and get_store().get_campaign(ctx.campaign_id)
            before_ids = set(before["post_ids"]) if before else set()
            ctx.changed_this_turn = False

            session.messages.append({"role": "user", "content": text})
            try:
                result = claude.run_turn(
                    system=SYSTEM_PROMPT,
                    tools=tools.TOOLS,
                    messages=session.messages,
                    dispatch=lambda name, args: tools.dispatch(name, args, ctx),
                    on_event=on_event,
                )
            except claude.AgentError as exc:
                log.warning("agent turn failed: %s", exc)
                session_store.save(session)   # keep the conversation so far, not just the failure
                # No usage figure survives an AgentError, so the spend cap under-counts this
                # attempt -- an acceptable gap: it errs toward letting a customer through,
                # not toward blocking one who hasn't actually spent anything yet.
                return {"session_id": session.id, "reply": f"Sorry, I couldn't finish that: {exc}",
                        "campaign": None, "error": str(exc)}

            for k in ("input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens", "requests"):
                setattr(session.usage, k, getattr(session.usage, k) + getattr(result.usage, k))
            cost_this_turn = result.usage.cost_usd()

            campaign = get_store().get_campaign(ctx.campaign_id) if ctx.campaign_id else None
            # A full resave changes post_ids; edit_post doesn't (same posts, in place) but
            # still sets changed_this_turn -- either one means the frontend has something new
            # to show.
            saved_now = bool(campaign) and (set(campaign["post_ids"]) != before_ids or ctx.changed_this_turn)
            session_store.save(session)

        log.info("turn done in %.1fs, %d requests, $%.4f", result.seconds, result.usage.requests,
                 result.usage.cost_usd())
        return {
            "session_id": session.id,
            "reply": result.text,
            "campaign": campaign if saved_now else None,
            "campaign_id": ctx.campaign_id,
            "usage": result.usage.as_dict(),
            "seconds": round(result.seconds, 1),
        }
    finally:
        usage_guard.record_and_exit(business_id, cost_this_turn)


# --- Streaming ----------------------------------------------------------------------------

# What each tool is doing, in words a business owner understands. Silence during a
# 100-second campaign looks like a crash; naming the work makes the wait legible.
_STARTED = {
    "get_business_profile": "Reading your business profile",
    "get_scheduling_context": "Checking what's already scheduled",
    "save_campaign": "Writing the campaign",
}
_FINISHED = {
    "get_business_profile": "Got your profile",
    "get_scheduling_context": "Got your calendar",
    "save_campaign": "Campaign saved",
}
_REJECTED = "Some posts broke the rules — fixing them"


def _readable(exc: Exception) -> str:
    """What the owner sees when a turn fails upstream: a plain sentence and a reference,
    not the API's raw error body (which is in the log, with the same request id)."""
    request_id = getattr(exc, "request_id", None)
    status = getattr(exc, "status_code", None)
    if status is None:
        return str(exc)
    ref = f" (reference {request_id})" if request_id else ""
    if status == 429 or status >= 500:
        return f"The AI service is busy right now. Please try again in a minute{ref}."
    return f"Something went wrong on our side while writing that. Please try again, or tell us{ref}."


KEEPALIVE_S = 15.0


def stream_message(text: str, session_id: str | None = None, business_id: str | None = None,
                   origin: str = "customer"):
    """Run a turn, yielding (event, data) as it happens, for server-sent events.

    `handle_message` is synchronous and reports progress through a callback, so the work
    runs on its own thread and the callback feeds this queue.
    """
    events: queue.Queue = queue.Queue()

    def on_event(kind: str, data: dict) -> None:
        if kind == "delta":
            events.put(("delta", data))
        elif kind == "tool_start":
            label = _STARTED.get(data["name"], f"Running {data['name']}")
            events.put(("status", {"label": label}))
        elif kind == "tool_done":
            label = _REJECTED if data.get("is_error") else _FINISHED.get(data["name"], "Done")
            events.put(("status", {"label": label, "done": True}))

    def work() -> None:
        try:
            events.put(("result", handle_message(text, session_id, business_id,
                                                 on_event=on_event, origin=origin)))
        except Exception as exc:                      # never leave the stream hanging
            log.exception("streamed turn failed")
            events.put(("error", {"message": _readable(exc)}))
        finally:
            events.put((None, None))

    # The turn runs on its own thread, so it must carry the request's context with it:
    # auth.Identity travels in a ContextVar and get_store() reads it to decide which
    # tenant's data to touch. A bare thread would see no identity at all.
    context = contextvars.copy_context()
    threading.Thread(target=lambda: context.run(work), name="agent-turn", daemon=True).start()
    while True:
        try:
            kind, data = events.get(timeout=KEEPALIVE_S)
        except queue.Empty:
            # Claude can write for minutes without a progress event (a 14-day campaign is one
            # long tool call). A proxy in front of the server may drop a stream that has gone
            # quiet that long, and the browser would report a failure for a campaign that then
            # saves anyway. A ping keeps the line warm; every client ignores it.
            yield "ping", {}
            continue
        if kind is None:
            return
        yield kind, data


# --- The app handing a day back to the agent ------------------------------------------------


def rework_without_photo(business_id: str, campaign_id: str, day: int, request: str,
                         origin: str = "customer") -> dict:
    """The owner skipped a photo the agent asked for, and the agent had said the post
    wouldn't work without it ("rewrite"). Resume the conversation that wrote the campaign --
    or, if that's gone, a fresh one pointed at the campaign -- and have it rework that day
    with edit_post. Costs one agent turn, like any request in chat."""
    session = next((s for s in _sessions.values() if s.ctx.business_id == business_id
                    and s.ctx.campaign_id == campaign_id), None)
    if session is None:
        sid = session_store.find_for_campaign(campaign_id, business_id)
        session = session_store.load(sid, business_id) if sid else None
        if session is not None:
            _sessions[session.id] = session
    if session is None:
        session = _new_session(business_id, origin=origin)
        session.ctx.campaign_id = campaign_id
    note = (f"[Automatic note from the app, not typed by the customer] The customer chose not "
            f"to upload the photo you asked for on day {day} (\"{request}\"). Rework day {day} "
            "with edit_post so it works well without that photo -- change its creative family, "
            "visual, headline or slides as you see fit, and clear its photo_request. Then reply "
            "in one sentence.")
    return handle_message(note, session_id=session.id, business_id=business_id)

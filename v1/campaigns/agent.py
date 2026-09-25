"""The campaign agent: a conversation with the customer that ends in a saved campaign.

A session is one conversation. The customer's first message is usually the whole brief;
if something essential is missing the agent asks, and the customer's reply continues the
same session. The campaign exists once `save_campaign` succeeds.

Sessions live in memory. They hold Claude's raw response content, thinking blocks included,
which must be sent back unchanged on the next turn. A server restart loses conversations in
progress, but never a saved campaign.
"""

from __future__ import annotations

import logging
import threading
import uuid
from dataclasses import dataclass, field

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


def _new_session(business_id: str) -> Session:
    sid = f"ses_{uuid.uuid4().hex[:10]}"
    s = Session(id=sid, ctx=tools.ToolContext(session_id=sid, business_id=business_id))
    _sessions[sid] = s
    return s


def handle_message(text: str, session_id: str | None = None, business_id: str | None = None) -> dict:
    """Send the customer's message to the agent. Returns its reply, and the campaign if one
    was saved during this turn."""
    business_id = business_id or get_profile()["id"]
    session = _sessions.get(session_id) if session_id else None
    if session is None:
        session = _new_session(business_id)

    with session.lock:   # one turn at a time per conversation
        ctx = session.ctx
        if not ctx.prompt:
            ctx.prompt = text
        ctx.source_texts.append(text)
        before = ctx.campaign_id and get_store().get_campaign(ctx.campaign_id)
        before_ids = set(before["post_ids"]) if before else set()

        session.messages.append({"role": "user", "content": text})
        try:
            result = claude.run_turn(
                system=SYSTEM_PROMPT,
                tools=tools.TOOLS,
                messages=session.messages,
                dispatch=lambda name, args: tools.dispatch(name, args, ctx),
            )
        except claude.AgentError as exc:
            log.warning("agent turn failed: %s", exc)
            return {"session_id": session.id, "reply": f"Sorry, I couldn't finish that: {exc}",
                    "campaign": None, "error": str(exc)}

        for k in ("input_tokens", "output_tokens", "cache_write_tokens", "cache_read_tokens", "requests"):
            setattr(session.usage, k, getattr(session.usage, k) + getattr(result.usage, k))

        campaign = get_store().get_campaign(ctx.campaign_id) if ctx.campaign_id else None
        saved_now = bool(campaign) and set(campaign["post_ids"]) != before_ids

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

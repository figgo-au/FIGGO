"""Public endpoints: things customers use without an account.

- /c/<slug>   the business's hosted chat page (talk to the AI front desk)
- /pub/...    the JSON behind those pages

Nobody is signed in here, so no handler may call current_business_id(): each finds the
business from the public slug (crm/routing.py), takes a repo bound to it, and never accepts
an id that would reach outside that business. Every public path is listed in PUBLIC_ROUTES,
and a test checks the app has no other public routes under /pub/, /hooks/, /c/, /r/, /l/.
"""

from __future__ import annotations

import secrets

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from assistant import prompts
from business.profile import get_profile
from channels import ingest
from core import ratelimit
from crm import contacts, conversations, routing, settings
from crm.repo import for_business

router = APIRouter()

# Every route this module (and the hooks module) serves without a session.
PUBLIC_ROUTES: set[str] = set()


def public(path: str) -> str:
    PUBLIC_ROUTES.add(path)
    return path


def _business(slug: str) -> str:
    bid = routing.business_for_slug(slug)
    if bid is None:
        raise HTTPException(404, "This link isn't active.")
    return bid


def _client_ip(request: Request) -> str:
    return (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
            or (request.client.host if request.client else "unknown"))


def _visible(messages: list[dict]) -> list[dict]:
    """What the visitor may see: the thread's messages, nothing internal."""
    return [{"id": m["id"], "from": "you" if m["direction"] == "in" else ("team" if m["author"] == "staff" else "assistant"),
             "body": m["body"], "at": m["at"]} for m in messages if m["author"] != "system" or m["direction"] == "out"]


# --- pages -------------------------------------------------------------------------------------

@router.get(public("/c/{slug}"))
def chat_page(slug: str):
    import app as app_module             # lazily: tests patch app.FRONTEND
    if not app_module._app_built():
        raise HTTPException(404, "not available")
    return app_module._app_page()


# --- web chat -----------------------------------------------------------------------------------

@router.get(public("/pub/chat/{slug}"))
def chat_info(slug: str) -> dict:
    bid = _business(slug)
    repo = for_business(bid)
    profile, conf = get_profile(bid), settings.get(repo)
    return {"business": profile["name"], "industry": profile.get("industry"), "suburb": profile.get("suburb"),
            "greeting": prompts.greeting(profile, conf), "assistant_name": conf["assistant"].get("name") or None,
            "enabled": bool(conf["assistant"].get("enabled", True))}


class ChatIn(BaseModel):
    text: str = Field(min_length=1, max_length=1000)
    token: str | None = Field(default=None, max_length=64)
    name: str | None = Field(default=None, max_length=80)
    utm: dict | None = None
    website: str | None = None            # honeypot: people never fill a hidden field


MAX_TURNS_PER_THREAD = 40


@router.post(public("/pub/chat/{slug}/messages"))
def chat_send(slug: str, body: ChatIn, request: Request) -> dict:
    bid = _business(slug)
    if body.website:
        raise HTTPException(400, "Please try again.")
    ip = _client_ip(request)
    if not ratelimit.allow(f"chat-ip:{ip}", 20, 600) or not ratelimit.allow(f"chat-biz:{bid}", 600, 86400):
        raise HTTPException(429, "You're sending messages quickly. Please wait a minute and try again.")
    repo = for_business(bid)
    conv = conversations.by_token(repo, body.token) if body.token else None
    if body.token and conv is None:
        raise HTTPException(404, "This chat has expired. Please refresh the page to start again.")
    if conv is None:
        token = secrets.token_urlsafe(24)
        source_ref = {k: v for k, v in (body.utm or {}).items() if isinstance(v, str) and k.startswith(("utm_", "gclid", "fbclid"))}
        contact, _ = contacts.find_or_create(repo, channel="web_chat", external_id=token,
                                             display_name=(body.name or "").strip() or "Website visitor",
                                             source="web_chat", source_ref=source_ref,
                                             vertical=get_profile(bid).get("industry"))
        conv = ingest.ensure_conversation(repo, channel="web_chat", contact=contact, public_token=token, greet=True)
    if repo.count(conversations.MESSAGES_TABLE, {"conversation_id": conv["id"], "direction": "in"}) >= MAX_TURNS_PER_THREAD:
        raise HTTPException(429, "This chat is getting long. Someone from the team will pick it up from here.")
    ingest.handle_inbound(repo, channel="web_chat", text=body.text, conversation=conv)
    return {"token": conv["public_token"], "messages": _visible(conversations.messages(repo, conv["id"]))}


@router.get(public("/pub/chat/{slug}/messages"))
def chat_poll(slug: str, token: str) -> dict:
    bid = _business(slug)
    repo = for_business(bid)
    conv = conversations.by_token(repo, token)
    if conv is None:
        raise HTTPException(404, "This chat has expired.")
    return {"token": token, "messages": _visible(conversations.messages(repo, conv["id"])),
            "status": conv["status"]}

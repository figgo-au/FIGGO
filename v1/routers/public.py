"""Public endpoints: things customers use without an account.

- /c/<slug>   the business's hosted chat page (talk to the AI front desk)
- /widget/<slug>.js   the chat bubble and latest-posts section a business puts on its own website
- /pub/feed/<slug>    those latest posts, readable from the business's listed websites
- /pub/...    the JSON behind those pages

Nobody is signed in here, so no handler may call current_business_id(): each finds the
business from the public slug (crm/routing.py), takes a repo bound to it, and never accepts
an id that would reach outside that business. Every public path is listed in PUBLIC_ROUTES,
and a test checks the app has no other public routes under /pub/, /hooks/, /c/, /r/, /l/,
/widget/.
"""

from __future__ import annotations

import json
import secrets
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from assistant import prompts
from business.profile import get_profile
from channels import ingest
from content import site_feed
from core import ratelimit
import config
from crm import capture, contacts, conversations, routing, settings, tables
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

def _spa_page():
    import app as app_module             # lazily: tests patch app.FRONTEND
    if not app_module._app_built():
        raise HTTPException(404, "not available")
    return app_module._app_page()


def frame_ancestors(slug: str) -> str:
    """Who may show this business's chat page inside a frame: our own app (the preview in
    Settings) and, once the widget is on, the websites the business listed. Every other page
    on this server refuses to be framed at all (core/security_headers.py)."""
    sources = ["'self'"]
    bid = routing.business_for_slug(slug)
    if bid is not None:
        conf = settings.get(for_business(bid))
        if settings.widget_live(conf):
            for h in settings.widget_hosts(conf):
                sources += ["http://localhost:*", "https://localhost:*"] if h == "localhost" else [f"https://{h}", f"http://{h}"]
    return "frame-ancestors " + " ".join(sources)


@router.get(public("/c/{slug}"))
def chat_page(slug: str):
    page = _spa_page()
    page.headers["Content-Security-Policy"] = frame_ancestors(slug)
    return page


# --- the website widget ------------------------------------------------------------------------

WIDGET_JS = Path(__file__).resolve().parent.parent / "web" / "widget.js"
JS = "application/javascript; charset=utf-8"


def _base(request: Request) -> str:
    return config.APP_URL or str(request.base_url).rstrip("/")


@router.get(public("/widget/{slug}.js"))
def widget_script(slug: str, request: Request):
    """The script a business pastes into its website: the chat bubble, the latest-posts
    section, or both. Its settings are written into it, so it needs no call back to us
    before it can show the bubble."""
    headers = {"X-Content-Type-Options": "nosniff", "Cache-Control": "public, max-age=300"}
    bid = routing.business_for_slug(slug)
    if bid is None:
        return Response("/* CareTide: this widget link isn't active. */", status_code=404, media_type=JS, headers=headers)
    repo = for_business(bid)
    conf = settings.get(repo)
    bubble, posts = settings.widget_live(conf), settings.feed_live(conf)
    if not (bubble or posts):
        return Response("/* CareTide: the website widget is switched off for this business. */", media_type=JS,
                        headers={**headers, "Cache-Control": "public, max-age=60"})
    w, base = conf["widget"], _base(request)
    cfg = {"app": base, "chat": conf["public_slug"], "hosts": settings.widget_hosts(conf),
           "business": get_profile(bid)["name"], "bubble": bubble,
           "page": capture.widget_page(repo)["slug"] if bubble else None,
           "label": w["label"], "position": w["position"],
           "feed": ({"url": f"{base}/pub/feed/{conf['public_slug']}", "title": w["feed"]["title"]}
                    if posts else None)}
    # Written into a script: escape "<" so no value can close a surrounding <script> tag.
    body = WIDGET_JS.read_text(encoding="utf-8").replace("__CARETIDE_CONFIG__", json.dumps(cfg).replace("<", "\\u003c"))
    return Response(body, media_type=JS, headers=headers)


# --- the latest posts, for the business's own website ----------------------------------------

def _feed_business(slug: str) -> tuple[str, dict]:
    bid = _business(slug)
    conf = settings.get(for_business(bid))
    if not settings.feed_live(conf):
        raise HTTPException(404, "This business isn't sharing its posts on a website.")
    return bid, conf


def _allowed_origin(request: Request, conf: dict) -> str | None:
    """The calling site, if it's one the business listed. Only those may read the list from a
    browser; the posts are public on Instagram anyway, so this keeps other sites from
    republishing a business's feed rather than guarding a secret."""
    origin = request.headers.get("origin") or ""
    host = (urlsplit(origin).hostname or "").lower()
    return origin if host and host in settings.widget_hosts(conf) else None


@router.get(public("/pub/feed/{slug}"))
def feed_posts(slug: str, request: Request):
    bid, conf = _feed_business(slug)
    if not ratelimit.allow(f"feed:{_client_ip(request)}", 120, 600):
        raise HTTPException(429, "Too many requests. Please try again shortly.")
    feed_conf = conf["widget"]["feed"]
    base = _base(request)
    images = f"{base}/pub/feed/{conf['public_slug']}"
    body = {"business": get_profile(bid)["name"], "title": feed_conf["title"] or None,
            "posts": site_feed.feed(bid, count=feed_conf["count"], image_url=lambda pid: f"{images}/{pid}/image")}
    headers = {"Cache-Control": "public, max-age=300", "Vary": "Origin"}
    origin = _allowed_origin(request, conf)
    if origin:
        headers["Access-Control-Allow-Origin"] = origin
    return JSONResponse(body, headers=headers)


@router.get(public("/pub/feed/{slug}/{post_id}/image"))
def feed_image(slug: str, post_id: str):
    """A published post's picture. Only this business's posts, only once published."""
    bid, _conf = _feed_business(slug)
    post = site_feed.published_post(bid, post_id)
    path = site_feed.image_path(post) if post else None
    if path is None:
        raise HTTPException(404, "no picture")
    return FileResponse(path, headers={"Cache-Control": "public, max-age=3600"})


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
    via: Literal["widget"] | None = None  # started from the bubble on the business's own website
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
        source_ref = {k: v[:200] for k, v in (body.utm or {}).items()
                      if isinstance(v, str) and (k.startswith(("utm_", "gclid", "fbclid")) or k == "ref")}
        contact, _ = contacts.find_or_create(repo, channel="web_chat", external_id=token,
                                             display_name=(body.name or "").strip() or "Website visitor",
                                             source="website_widget" if body.via == "widget" else "web_chat",
                                             source_ref=source_ref,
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


# --- lead capture pages: /r/<slug> (a reel's page) and /l/<slug> (link in bio) ---------------

@router.get(public("/r/{slug}"))
def reel_page(slug: str):
    return _spa_page()


@router.get(public("/l/{slug}"))
def hub_page(slug: str):
    return _spa_page()


def _page(slug: str) -> dict:
    page = routing.page_for_slug(slug)
    if page is None or not page.get("active", True):
        raise HTTPException(404, "This page isn't available any more.")
    return page


def _page_post(page: dict) -> dict | None:
    if not page.get("post_id"):
        return None
    from store import get_store
    return get_store(page["business_id"]).get_post(page["post_id"])


def _caption(post: dict) -> str:
    text = post.get("instagram_caption") or post.get("facebook_post") or ""
    return text.strip()


@router.get(public("/pub/pages/{slug}"))
def page_info(slug: str) -> dict:
    from media import reels
    page = _page(slug)
    bid = page["business_id"]
    repo = for_business(bid)
    profile, conf = get_profile(bid), settings.get(repo)
    out = {"kind": page["kind"], "business": profile["name"], "suburb": profile.get("suburb"),
           "phone": profile.get("phone"), "chat_slug": conf["public_slug"],
           "question": page.get("question") or conf["capture"]["popup_question"],
           "delay_seconds": int((page.get("settings") or {}).get("delay_seconds") or conf["capture"]["popup_delay_seconds"]),
           "title": page.get("title")}
    if page["kind"] == "reel":
        post = _page_post(page)
        if post is None:
            raise HTTPException(404, "This page isn't available any more.")
        out.update(caption=_caption(post), has_video=bool(reels.ready_video(post)),
                   has_image=bool(post.get("media_path") and Path(post["media_path"]).exists()))
    elif page["kind"] == "link_hub":
        reels_list = []
        for p in repo.list(tables.CAPTURE_PAGES, {"kind": "reel", "active": True}, order="-created_at", limit=12):
            post = _page_post(p)
            if post is None or post.get("status") not in ("published", "scheduled", "publishing"):
                continue
            reels_list.append({"slug": p["slug"], "title": p.get("title") or post.get("angle"),
                               "has_video": bool(reels.ready_video(post))})
        out["reels"] = reels_list
    return out


@router.get(public("/pub/pages/{slug}/media/{name}"))
def page_media(slug: str, name: str):
    from media import reels
    page = _page(slug)
    post = _page_post(page)
    if post is None:
        raise HTTPException(404, "no media")
    if name == "video.mp4":
        v = reels.ready_video(post)
        if v:
            return FileResponse(v["path"], media_type="video/mp4", headers={"Cache-Control": "public, max-age=300"})
    elif name == "poster.jpg":
        v = reels.info(post) or {}
        path = v.get("poster") if v.get("poster") and Path(v["poster"]).exists() else post.get("media_path")
        if path and Path(path).exists():
            return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "public, max-age=300"})
    elif name == "image.jpg" and post.get("media_path") and Path(post["media_path"]).exists():
        return FileResponse(post["media_path"], media_type="image/jpeg", headers={"Cache-Control": "public, max-age=300"})
    raise HTTPException(404, "no media")


class EventIn(BaseModel):
    kind: str = Field(max_length=20)
    visitor: str | None = Field(default=None, max_length=64)
    utm: dict | None = None


@router.post(public("/pub/pages/{slug}/events"))
def page_event(slug: str, body: EventIn, request: Request) -> dict:
    from crm import capture
    page = _page(slug)
    if body.kind not in ("view", "popup", "chat_click", "call_click"):
        raise HTTPException(400, "unknown event")
    if not ratelimit.allow(f"evt:{_client_ip(request)}", 120, 600):
        return {"ok": False}
    capture.record(for_business(page["business_id"]), page, body.kind, visitor=body.visitor, attribution=body.utm)
    return {"ok": True}


class LeadIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    message: str | None = Field(default=None, max_length=1000)
    consent: bool = False
    visitor: str | None = Field(default=None, max_length=64)
    utm: dict | None = None
    website: str | None = None            # honeypot


@router.post(public("/pub/pages/{slug}/leads"))
def page_lead(slug: str, body: LeadIn, request: Request) -> dict:
    from crm import capture
    page = _page(slug)
    if body.website:
        raise HTTPException(400, "Please try again.")
    if not ratelimit.allow(f"lead:{_client_ip(request)}", 8, 3600):
        raise HTTPException(429, "Thanks, we've got your details already. We'll be in touch soon.")
    repo = for_business(page["business_id"])
    post = _page_post(page)
    try:
        capture.capture_lead(repo, page, name=body.name, phone=body.phone, email=body.email, message=body.message,
                             consent=body.consent, visitor=body.visitor, attribution=body.utm,
                             post_title=(post or {}).get("angle"))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"ok": True, "message": f"Thanks! {get_profile(page['business_id'])['name']} will be in touch soon."}

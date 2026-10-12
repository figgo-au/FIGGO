"""The owner's side of lead capture: get a post's enquiry page, see how each page performs,
switch one off, and the business's own public links (chat and link-in-bio)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

import config
from crm import capture, settings
from crm.repo import current
from crm.tables import CAPTURE_PAGES
from routers.crm import errors
from store import get_store

router = APIRouter()


def _base(request: Request) -> str:
    return config.APP_URL or str(request.base_url).rstrip("/")


@router.get("/api/links")
def links(request: Request) -> dict:
    repo = current()
    base = _base(request)
    h = capture.hub(repo)
    conf = settings.get(repo)
    w = capture.widget_page(repo, create=False)
    script = f"{base}/widget/{conf['public_slug']}.js"
    return {"chat": f"{base}/c/{conf['public_slug']}", "hub": f"{base}/l/{h['slug']}",
            "hub_stats": capture.stats(repo, h["id"]),
            "widget": {"script": script, "snippet": f'<script src="{script}" async></script>',
                       "live": settings.widget_live(conf), "hosts": settings.widget_hosts(conf),
                       "page": w["slug"] if w else None,
                       "feed_live": settings.feed_live(conf),
                       "feed_snippet": '<div data-caretide-posts></div>',
                       # None until the widget has been served at least once: nothing to count yet.
                       "stats": capture.stats(repo, w["id"]) if w else None}}


@router.get("/api/site-feed/preview")
def site_feed_preview() -> dict:
    """What the latest-posts section on the owner's website shows (or would, once on)."""
    from content import site_feed
    repo = current()
    conf = settings.get(repo)
    count = conf["widget"]["feed"]["count"]
    return {"count": count, "published": len(site_feed.published_posts(repo.business_id)),
            "posts": site_feed.feed(repo.business_id, count=count, image_url=lambda pid: f"/media/{pid}.jpg")}


@router.post("/api/posts/{post_id}/capture-page")
def post_page(post_id: str, request: Request) -> dict:
    post = get_store().get_post(post_id)
    if post is None:
        raise HTTPException(404, "unknown post")
    repo = current()
    page = capture.page_for_post(repo, post)
    return {**page, "url": f"{_base(request)}/r/{page['slug']}", "stats": capture.stats(repo, page["id"])}


@router.get("/api/posts/{post_id}/capture-page")
def get_post_page(post_id: str, request: Request) -> dict:
    repo = current()
    rows = repo.list(CAPTURE_PAGES, {"kind": "reel", "post_id": post_id}, limit=1)
    if not rows:
        return {"page": None}
    page = rows[0]
    return {"page": {**page, "url": f"{_base(request)}/r/{page['slug']}", "stats": capture.stats(repo, page["id"])}}


@router.get("/api/capture-pages")
def list_pages(request: Request) -> dict:
    base = _base(request)
    out = []
    for p in capture.pages(current()):
        out.append({**p, "url": f"{base}/{'r' if p['kind'] == 'reel' else 'l'}/{p['slug']}"})
    return {"pages": out}


class PagePatch(BaseModel):
    active: bool | None = None
    question: str | None = Field(default=None, max_length=200)
    title: str | None = Field(default=None, max_length=120)


@router.patch("/api/capture-pages/{page_id}")
def patch_page(page_id: str, body: PagePatch) -> dict:
    with errors():
        return current().update(CAPTURE_PAGES, page_id, **body.model_dump(exclude_unset=True))

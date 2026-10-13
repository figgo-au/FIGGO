"""v1 web server: chat with the campaign agent, review the campaign, approve, publish.

    cd v1 && uvicorn app:app --reload

Flow: the customer types a brief -> the agent plans and saves a campaign -> every post waits
for approval with a proposed time -> the customer edits times and approves -> the scheduler
publishes each post when its time comes.
"""

from __future__ import annotations

import json
import logging
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, EmailStr, Field

import auth
import brand
import config
import db
import scheduler
import usage_guard
from business.onboarding import OnboardingIn, to_profile
from business.profile import DEMO_BUSINESS, current_business_id, get_profile, profile_text
from pg_store import ensure_business
from campaigns import agent, creative, rules, slots
from campaigns.starters import baseline_brief, starters_for
from campaigns.tools import slot_views
from media import autogen, compositor, generator, uploads
from publishing import get_publisher, get_publisher_for
from content.compose import SOURCE as OWN_SOURCE
from store import get_store

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
WEB = Path(__file__).parent / "web"
# The rebuilt front end (v1/frontend), once `npm run build` has produced it. Until then,
# or on a checkout without Node, the classic single-file app in web/ is served instead.
FRONTEND = Path(__file__).parent / "frontend" / "dist"
MIN_LEAD = timedelta(minutes=1)


@asynccontextmanager
async def lifespan(_app):
    # Before anything else: a database with no auth in front of it serves every business
    # to anyone who asks. This raises unless someone opted into that explicitly.
    auth.check_startup()
    # Postgres when DATABASE_URL is set; the JSON store needs none of this.
    if db.is_enabled():
        applied = db.apply_migrations()
        if applied:
            logging.getLogger(__name__).info("applied migrations: %s", ", ".join(applied))
        # Campaigns and posts carry a foreign key to businesses, so the row has to exist
        # before anything can be written against it. Real businesses arrive through
        # onboarding; this is only the sample agency the demo account shows.
        ensure_business(DEMO_BUSINESS)
    worker = scheduler.Scheduler() if config.SCHEDULER_ENABLED else None
    if worker:
        worker.start()
    else:
        logging.getLogger(__name__).info("scheduler disabled (SCHEDULER_ENABLED=0): this copy never publishes")
    from crm import lifecycle
    crm_worker = lifecycle.start()
    yield
    lifecycle.stop(crm_worker)
    if worker:
        worker.stop()


# require_session is installed on the whole app rather than per route, so a route added
# later is protected by default. auth.PUBLIC_PATHS is the allowlist of exceptions.
app = FastAPI(title="CareTide v1 — campaigns", lifespan=lifespan,
              dependencies=[Depends(auth.require_session)])
# Nothing here may be framed by another site, except the chat page a business's own website
# widget opens (core/security_headers.py).
from core.security_headers import FrameGuard  # noqa: E402
app.add_middleware(FrameGuard)


class ChatIn(BaseModel):
    message: str
    session_id: str | None = None


class RescheduleIn(BaseModel):
    date: str   # YYYY-MM-DD, business-local
    time: str   # HH:MM, business-local


class PostEditIn(BaseModel):
    instagram_caption: str | None = None
    facebook_post: str | None = None
    google_business_post: str | None = None
    hashtags: list[str] | None = None
    image_headline: str | None = None   # these two are words on the image: the image is
    micro_label: str | None = None      # redrawn, with the same picture, when they change


class BrandSettingsIn(BaseModel):
    primary: str | None = None
    accent: str | None = None
    rights_acknowledged: bool | None = None


class RegenerateImageIn(BaseModel):
    brief: str = ""   # a scene to illustrate; ignored where only real photos are allowed


def _tz() -> ZoneInfo:
    return ZoneInfo(get_profile()["timezone"])


def _post_or_404(post_id: str) -> dict:
    post = get_store().get_post(post_id)
    if post is None:
        raise HTTPException(404, "unknown post")
    return post


def _campaign_or_404(campaign_id: str) -> dict:
    campaign = get_store().get_campaign(campaign_id)
    if campaign is None:
        raise HTTPException(404, "unknown campaign")
    return campaign


# --- Pages & status --------------------------------------------------------------------

def _app_built() -> bool:
    # Checked per request, not at import: building the front end while the server runs
    # takes effect on the next page load, with no restart.
    return (FRONTEND / "index.html").is_file()


def _app_page():
    # no-cache: the page is tiny and names the current hashed bundles, so a deploy is
    # picked up on the next load rather than whenever a browser's cache expires.
    return FileResponse(FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/")
def index():
    return _app_page() if _app_built() else FileResponse(WEB / "index.html")


@app.get("/classic")
def classic():
    """The previous single-file UI, kept reachable while the new one beds in."""
    return FileResponse(WEB / "index.html")


# The new front end routes in the browser; these are its pages, all served the same HTML.
# Listed rather than a catch-all, so a mistyped /api path is still a 404, not a web page.
@app.get("/about")
@app.get("/loss-calculator")
@app.get("/login")
@app.get("/signup")
@app.get("/onboarding")
@app.get("/forgot-password")
@app.get("/reset-password")
@app.get("/app")
@app.get("/app/{rest:path}")
def app_page(rest: str = ""):
    if not _app_built():
        return RedirectResponse("/")      # no new front end built: the classic app is at /
    return _app_page()


@app.get("/assets/{name:path}")
def app_asset(name: str):
    base = (FRONTEND / "assets").resolve()
    target = (base / name).resolve()
    # Never serve anything outside dist/assets, however the path is spelled.
    if not target.is_relative_to(base) or not target.is_file():
        raise HTTPException(404, "not found")
    # File names carry a content hash, so a given name never changes: cache for a year.
    return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@app.get("/favicon.svg")
@app.get("/favicon.ico")      # browsers ask for this one on their own, whatever the page says
def favicon():
    icon = FRONTEND / "favicon.svg"
    if not icon.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(icon, media_type="image/svg+xml")


@app.get("/api/health")
def health() -> dict:
    """Status for the page header. Public, so it has to answer while signed out too."""
    publisher = get_publisher()
    body = {
        "model": config.MODEL,
        "effort": config.EFFORT,
        "publisher": publisher.name,
        "live": publisher.live,
        "publisher_detail": publisher.describe(),
        "auth_required": auth.is_enabled(),
    }
    identity = auth.current_identity()
    if auth.is_enabled() and (identity is None or identity.business_id is None):
        # Nobody signed in, or signed in but not onboarded: there is no business to name.
        return {**body, "signed_in": identity is not None,
                "needs_onboarding": identity is not None}

    profile = get_profile()
    tz = ZoneInfo(profile["timezone"])
    return {**body,
            "signed_in": identity is not None,
            "needs_onboarding": False,
            "business": profile["name"],
            "business_is_demo": profile.get("is_demo", False),
            # The UI picks its example briefs from this: a real estate prompt shown to a
            # cafe is worse than showing none at all.
            "industry": profile.get("industry"),
            "timezone": profile["timezone"],
            "now_local": datetime.now(tz).strftime("%a %d %b %Y, %H:%M")}


# --- Accounts --------------------------------------------------------------------------

class CredentialsIn(BaseModel):
    email: EmailStr
    # Supabase enforces its own minimum; this is only so an obviously empty one fails here
    # rather than after a network round trip.
    password: str = Field(min_length=8, max_length=200)


def _account_state() -> dict:
    identity = auth.current_identity()
    if identity is None:
        return {"signed_in": False}
    return {"signed_in": True, "email": identity.email,
            "needs_onboarding": identity.business_id is None}


@app.post("/api/auth/signup")
def signup(body: CredentialsIn, request: Request, response: Response) -> dict:
    """Create the account. The business itself is created later, by onboarding."""
    if not auth.is_enabled():
        raise HTTPException(503, "accounts are not configured on this server")
    base = config.APP_URL or str(request.base_url).rstrip("/")
    try:
        session = auth.signup(body.email, body.password, redirect_to=f"{base}/login")
    except auth.AuthError as exc:
        raise HTTPException(400, str(exc)) from exc

    if session.get("access_token"):
        auth.set_session_cookies(response, session)
        return {"signed_in": True, "needs_onboarding": True}
    # No token means the project has email confirmation switched on, so the account
    # exists but cannot be used until the link is clicked. Say so plainly.
    return {"signed_in": False, "needs_onboarding": True,
            "confirm_email": True,
            "message": "Check your email and click the link to finish signing up."}


@app.post("/api/auth/login")
def login(body: CredentialsIn, response: Response) -> dict:
    if not auth.is_enabled():
        raise HTTPException(503, "accounts are not configured on this server")
    try:
        session = auth.login(body.email, body.password)
    except auth.AuthError as exc:
        # Deliberately not distinguishing "no such account" from "wrong password":
        # the difference tells an attacker which emails are registered.
        raise HTTPException(401, "that email and password do not match") from exc
    auth.set_session_cookies(response, session)
    claims = auth.verify_token(session["access_token"])
    return {"signed_in": True,
            "needs_onboarding": auth.business_for_user(claims["sub"]) is None}


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    access_token: str = Field(min_length=10, max_length=8000)
    refresh_token: str = Field(default="", max_length=8000)
    password: str = Field(min_length=8, max_length=200)


RESET_SENT = ("If there is an account for that email, we have sent a link to reset its "
              "password. It works once, for an hour.")


@app.post("/api/auth/forgot")
def forgot_password(body: ForgotIn, request: Request) -> dict:
    """Email a password-reset link. The same answer whether or not the account exists."""
    if not auth.is_enabled():
        raise HTTPException(503, "accounts are not configured on this server")
    base = config.APP_URL or str(request.base_url).rstrip("/")
    try:
        auth.request_password_reset(body.email.strip(), f"{base}/reset-password")
    except auth.AuthError as exc:
        # The only failure worth telling the owner about is "too many emails": Supabase's
        # built-in sender allows a few an hour. Anything else is logged and answered the
        # same as success, so the reply never depends on whether the account exists.
        if "rate limit" in str(exc).lower():
            raise HTTPException(429, "Too many reset emails have been sent recently. "
                                     "Please try again in an hour.") from exc
        logging.getLogger(__name__).warning("password reset request failed upstream: %s", exc)
    return {"sent": True, "message": RESET_SENT}


class ConfirmIn(BaseModel):
    access_token: str = Field(min_length=10, max_length=8000)
    refresh_token: str = Field(default="", max_length=8000)


@app.post("/api/auth/confirm")
def confirm_email(body: ConfirmIn, response: Response) -> dict:
    """Finish sign-up from the emailed confirmation link. Supabase sends the person back
    with a session in the link (#access_token=...); exchanging it for this app's cookies
    signs them straight in, so the link lands on onboarding rather than a login form."""
    if not auth.is_enabled():
        raise HTTPException(503, "accounts are not configured on this server")
    try:
        claims = auth.verify_token(body.access_token)
    except Exception as exc:          # expired, forged or malformed: all mean "sign in instead"
        raise HTTPException(400, "This confirmation link has expired or was already used. "
                                 "Log in with your email and password.") from exc
    auth.set_session_cookies(response, {"access_token": body.access_token,
                                        "refresh_token": body.refresh_token or None})
    return {"signed_in": True,
            "needs_onboarding": auth.business_for_user(claims["sub"]) is None}


@app.post("/api/auth/reset")
def reset_password(body: ResetIn, response: Response) -> dict:
    """Set the new password with the one-time session from the emailed link, then sign
    the owner straight in with that same session."""
    if not auth.is_enabled():
        raise HTTPException(503, "accounts are not configured on this server")
    try:
        claims = auth.verify_token(body.access_token)
    except Exception as exc:          # expired, forged or malformed: all mean "ask again"
        raise HTTPException(400, "This reset link has expired or was already used. "
                                 "Ask for a new one.") from exc
    try:
        auth.update_password(body.access_token, body.password)
    except auth.AuthError as exc:
        raise HTTPException(400, str(exc)) from exc
    auth.set_session_cookies(response, {"access_token": body.access_token,
                                        "refresh_token": body.refresh_token or None})
    return {"signed_in": True,
            "needs_onboarding": auth.business_for_user(claims["sub"]) is None}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict:
    token = request.cookies.get(config.SESSION_COOKIE)
    if token and auth.is_enabled():
        auth.revoke(token)
    auth.clear_session_cookies(response)
    return {"signed_in": False}


@app.get("/api/auth/me")
def me() -> dict:
    return _account_state()


@app.post("/api/onboarding")
def onboarding(body: OnboardingIn) -> dict:
    """Create the business and bind it to the signed-in account.

    Idempotent from the owner's point of view only in the sense that a second call is
    refused: re-running it would create a second business and silently orphan the first,
    along with every campaign already written for it.
    """
    identity = auth.current_identity()
    if identity is None:
        raise HTTPException(503, "onboarding needs accounts to be configured")
    if identity.business_id is not None:
        raise HTTPException(409, "this account already has a business")

    profile = to_profile(body)
    ensure_business(profile)
    auth.link_user(identity.user_id, identity.email, profile["id"])
    # Refresh the request's identity so anything after this point is correctly scoped.
    auth.set_identity(auth.Identity(user_id=identity.user_id, email=identity.email,
                                    business_id=profile["id"]))
    return {"business": profile["name"], "business_id": profile["id"],
            "timezone": profile["timezone"], "needs_onboarding": False,
            # Tells the front end whether to call /api/campaigns/first-two-weeks right
            # after landing on the dashboard. Onboarding itself never waits on generation.
            "start_posting": body.start_posting}


# --- Agent -----------------------------------------------------------------------------

@app.post("/api/chat")
def chat(body: ChatIn) -> dict:
    if not body.message.strip():
        raise HTTPException(400, "empty message")
    return agent.handle_message(body.message.strip(), session_id=body.session_id)


@app.post("/api/chat/stream")
def chat_stream(body: ChatIn):
    """The same turn as /api/chat, delivered as server-sent events.

    A campaign takes about a minute and a half to write. Delivered as one response that
    is a minute and a half of nothing, which reads as a broken app; streamed, the customer
    watches it read their profile, check the calendar and write.
    """
    if not body.message.strip():
        raise HTTPException(400, "empty message")

    def events():
        for kind, data in agent.stream_message(body.message.strip(), session_id=body.session_id):
            yield f"event: {kind}\ndata: {json.dumps(data)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/campaigns/first-two-weeks")
def first_two_weeks():
    """Write and schedule this business's first 14 days, the moment they say "start
    today" at signup -- same server-sent-events shape as /api/chat/stream, same agent, same
    rules, just kicked off with a system-authored brief instead of a typed one.

    Exactly once per business: baseline_generated_at is checked before starting, and set by
    campaigns.tools._save_campaign itself in the same call that saves the campaign -- not
    here. A browser that drops mid-stream can otherwise leave a genuinely saved campaign
    with the flag never set (this happened: BuddyBuilders had a saved baseline campaign and
    an empty baseline_generated_at), because this generator function can be torn down by
    the disconnect before a line after its loop ever runs. A failed attempt (the agent asks
    a question instead of saving, which its brief is written not to need) leaves the door
    open to retry rather than refusing forever. Two overlapping calls for the same business
    can't both write a campaign either way: agent.handle_message's usage_guard already
    refuses a second turn while one is in flight.
    """
    business_id = current_business_id()
    profile = get_profile(business_id)
    if profile.get("baseline_generated_at"):
        raise HTTPException(409, "the first two weeks have already been written for this business")
    brief = baseline_brief(profile, days=14)

    def events():
        for kind, data in agent.stream_message(brief, business_id=business_id, origin="baseline"):
            yield f"event: {kind}\ndata: {json.dumps(data)}\n\n"

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def _median(values: list[float]) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    mid = len(ordered) // 2
    if len(ordered) % 2:
        return ordered[mid]
    return (ordered[mid - 1] + ordered[mid]) / 2


def _week_start(dt: datetime) -> str:
    """The Monday (UTC) of dt's week, as YYYY-MM-DD -- a stable bucket key for a weekly chart."""
    monday = dt.date() - timedelta(days=dt.weekday())
    return monday.isoformat()


def _approval_rate(posts: list, decided_statuses: tuple) -> float | None:
    approved = sum(1 for p in posts if p["status"] in decided_statuses)
    expired = sum(1 for p in posts if p["status"] == "expired")
    total = approved + expired
    return round(approved / total, 3) if total else None


@app.get("/api/stats")
def stats() -> dict:
    """What the dashboard counts. Only things we can actually measure.

    There are no engagement numbers here on purpose: likes, reach and follower growth come
    from the platforms, and we are not reading them back yet. Inventing them, or quietly
    showing zeroes as though they were real, is worse than saying so. The same rule holds
    for the numbers below it: a rate or a median with nothing to compute from is None, not
    a zero that would read as "nothing gets approved" or "everything is instant".
    """
    now = datetime.now(timezone.utc)
    campaigns = get_store().list_campaigns()
    posts = [p for c in campaigns for p in c["posts"]]
    published = [p for p in posts if p["status"] == "published"]
    week_ahead = now + timedelta(days=7)

    by_platform: dict[str, int] = {}
    for p in published:
        for platform, r in (p.get("results") or {}).items():
            if r.get("status") == "published":
                by_platform[platform] = by_platform.get(platform, 0) + 1

    def upcoming(p) -> bool:
        return (p["status"] in ("scheduled", "awaiting_approval")
                and now <= datetime.fromisoformat(p["scheduled_at"]) <= week_ahead)

    # "Approved" = ever left awaiting_approval by the customer's own action, whatever
    # happened next (published, failed, still scheduled). A post still awaiting_approval
    # hasn't been decided either way, so it counts in neither an approval rate nor a
    # per-type breakdown -- only expired (decided by inaction) is the other side of that rate.
    decided_statuses = ("scheduled", "publishing", "published", "failed")
    expired_count = sum(1 for p in posts if p["status"] == "expired")

    approve_seconds = []
    approved_types: dict[str, int] = {}
    for c in campaigns:
        created = datetime.fromisoformat(c["created_at"])
        for p in c["posts"]:
            if p["status"] in decided_statuses:
                approved_types[c["campaign_type"]] = approved_types.get(c["campaign_type"], 0) + 1
            if p.get("approved_at"):
                approve_seconds.append((datetime.fromisoformat(p["approved_at"]) - created)
                                       .total_seconds())

    failure_reasons: dict[str, int] = {}
    for p in posts:
        if p["status"] == "failed" and p.get("error"):
            failure_reasons[p["error"]] = failure_reasons.get(p["error"], 0) + 1

    # Customer-initiated vs auto-written-at-signup (K7's source tag): how many of each,
    # and whether one gets approved more than the other -- Nikhil's own §3 ask. .get()
    # defaults, not bracket access: the JSON store is schema-less, so a campaign/post from
    # before K7 shipped (or a test fixture that predates it) may simply not have the key,
    # same reasoning as pg_store._param()'s NOT NULL default for the same field.
    campaigns_by_source: dict[str, int] = {}
    for c in campaigns:
        src = c.get("source", "customer")
        campaigns_by_source[src] = campaigns_by_source.get(src, 0) + 1
    approval_rate_by_source = {
        src: _approval_rate([p for p in posts if p.get("source", "customer") == src], decided_statuses)
        for src in ("customer", "baseline") if any(p.get("source", "customer") == src for p in posts)
    }

    # Last 12 weeks including the current one, per platform -- for K9's chart. Weeks with
    # genuinely zero published posts still appear with a real, measured 0, not omitted --
    # a chart needs a continuous axis, and a real 0 is not the invented-number problem the
    # rest of this endpoint avoids.
    weeks = sorted({_week_start(now - timedelta(weeks=n)) for n in range(12)})
    by_week: dict[str, dict[str, int]] = {w: {} for w in weeks}
    for p in published:
        w = _week_start(datetime.fromisoformat(p["scheduled_at"]))
        if w not in by_week:
            continue   # older than the 12-week window
        for platform, r in (p.get("results") or {}).items():
            if r.get("status") == "published":
                by_week[w][platform] = by_week[w].get(platform, 0) + 1
    published_by_week = [{"week_start": w, "by_platform": by_week[w]} for w in weeks]

    return {
        "campaigns": len(campaigns),
        "posts_total": len(posts),
        "posts_per_campaign": round(len(posts) / len(campaigns), 1) if campaigns else None,
        "published": len(published),
        "published_30d": sum(1 for p in published
                             if datetime.fromisoformat(p["scheduled_at"]) >= now - timedelta(days=30)),
        "scheduled": sum(1 for p in posts if p["status"] == "scheduled"),
        "awaiting": sum(1 for p in posts if p["status"] == "awaiting_approval"),
        "failed": sum(1 for p in posts if p["status"] == "failed"),
        "expired": expired_count,
        "next_7_days": sum(1 for p in posts if upcoming(p)),
        "by_platform": by_platform,
        "failure_reasons": failure_reasons,
        "approval_rate": _approval_rate(posts, decided_statuses),
        "approved_campaign_types": approved_types,
        "median_approve_minutes": (round(_median(approve_seconds) / 60, 1)
                                   if approve_seconds else None),
        "campaigns_by_source": campaigns_by_source,
        "approval_rate_by_source": approval_rate_by_source,
        "published_by_week": published_by_week,
        "engagement_available": False,
        "usage_today": usage_guard.today(current_business_id()),
    }


# --- Brand kit: logo, colours, the business's own photos, style references ---------------------

def _public(asset: dict) -> dict:
    return {k: v for k, v in asset.items() if k != "path"}


@app.get("/api/brand/assets")
def brand_assets(kind: str | None = None) -> list[dict]:
    return [_public(a) for a in brand.list_assets(current_business_id(), kind)]


@app.post("/api/brand/assets")
async def upload_brand_asset(file: UploadFile = File(...), note: str = Form(""),
                             kind: str = Form("style"), suburb: str = Form("")) -> dict:
    business_id = current_business_id()
    blob = await file.read()
    try:
        asset = brand.save_asset(business_id, file.filename or "upload",
                                 file.content_type or "", blob, note, kind=kind, suburb=suburb)
    except brand.BrandError as exc:
        raise HTTPException(400, str(exc))
    # New real photos replace graphics on the posts that were waiting for exactly these;
    # a new logo (and the colours suggested from it) redraws every open post.
    if kind in ("office", "team"):
        autogen.start_business_fill(business_id, ("people",))
    elif kind == "locality":
        autogen.start_business_fill(business_id, ("local",))
    elif kind == "logo":
        autogen.start_business_rerender(business_id)
    return _public(asset)


@app.delete("/api/brand/assets/{asset_id}")
def delete_brand_asset(asset_id: str) -> dict:
    business_id = current_business_id()
    asset = brand.get_asset(business_id, asset_id)
    if asset is None or not brand.delete_asset(business_id, asset_id):
        raise HTTPException(404, "no such image")
    if asset["kind"] == "logo":
        autogen.start_business_rerender(business_id)
    return {"ok": True}


@app.get("/api/brand/assets/{asset_id}/file")
def brand_asset_file(asset_id: str):
    asset = brand.get_asset(current_business_id(), asset_id)
    if asset is None or not Path(asset["path"]).exists():
        raise HTTPException(404, "no such image")
    return FileResponse(asset["path"], media_type=asset["content_type"])


@app.get("/api/brand/settings")
def brand_settings() -> dict:
    business_id = current_business_id()
    s = brand.get_settings(business_id)
    effective = compositor.resolve_style(brand.style_for(business_id, get_profile()))
    return {
        "primary": s.get("primary"),
        "accent": s.get("accent"),
        "colours_set_by_owner": bool(s.get("colours_set_by_owner")),
        # What posts are actually drawn with: the owner's colours after the contrast
        # adjustment white type needs, or the default palette.
        "effective": {"primary": effective["primary"], "accent": effective["accent"]},
        "rights_acknowledged_at": s.get("rights_acknowledged_at"),
        "rights_text": brand.RIGHTS_TEXT,
        "has_logo": brand.logo_path(business_id) is not None,
    }


@app.put("/api/brand/settings")
def update_brand_settings(body: BrandSettingsIn) -> dict:
    business_id = current_business_id()
    if body.rights_acknowledged:
        brand.acknowledge_rights(business_id)
    if body.primary or body.accent:
        try:
            brand.update_settings(business_id, primary=body.primary, accent=body.accent)
        except brand.BrandError as exc:
            raise HTTPException(400, str(exc))
        autogen.start_business_rerender(business_id)
    return brand_settings()


# --- Campaign photos -----------------------------------------------------------------------
# Real photos of the actual listing/shop/product: the only pictures an "offer" or "proof"
# post may ever show. Never shown to an image model. See media/uploads.py.

@app.get("/api/campaigns/{campaign_id}/photos")
def campaign_photos(campaign_id: str) -> list[dict]:
    _campaign_or_404(campaign_id)
    return [_public(p) for p in uploads.list_photos(campaign_id)]


@app.post("/api/campaigns/{campaign_id}/photos")
async def upload_campaign_photo(campaign_id: str, file: UploadFile = File(...)) -> dict:
    campaign = _campaign_or_404(campaign_id)
    business_id = current_business_id()
    if not brand.rights_acknowledged(business_id):
        raise HTTPException(403, "Please confirm you have permission to use these photos first.")
    blob = await file.read()
    try:
        photo = uploads.save_photo(campaign_id, file.filename or "upload",
                                   file.content_type or "", blob)
    except uploads.UploadError as exc:
        raise HTTPException(400, str(exc))
    # The campaign's property posts re-pick from the new set straight away. Offer and proof
    # posts only ever use real photos, so this is never a paid generation.
    autogen.start_campaign_fill(business_id, campaign["id"], ("offer", "proof"))
    return _public(photo)


@app.delete("/api/campaigns/{campaign_id}/photos/{photo_id}")
def delete_campaign_photo(campaign_id: str, photo_id: str) -> dict:
    _campaign_or_404(campaign_id)
    if not uploads.delete_photo(campaign_id, photo_id):
        raise HTTPException(404, "no such photo")
    return {"ok": True}


@app.get("/api/campaigns/{campaign_id}/photos/{photo_id}/file")
def campaign_photo_file(campaign_id: str, photo_id: str):
    _campaign_or_404(campaign_id)
    photo = uploads.get_photo(campaign_id, photo_id)
    if photo is None or not Path(photo["path"]).exists():
        raise HTTPException(404, "no such photo")
    return FileResponse(photo["path"], media_type=photo["content_type"])


@app.get("/api/business")
def business() -> dict:
    """The profile the agent writes from — the Business tab reads this."""
    profile = get_profile()
    # This business's own linked accounts where it has them, else the shared account
    # (publishing.get_publisher_for) -- the same accounts its posts really go to.
    publisher = get_publisher_for(current_business_id())
    return {
        "profile": profile,
        # Only a live publisher can claim an account is connected. The dry-run one accepts
        # every platform, and showing "instagram · connected" when nothing is wired up is
        # exactly the sort of thing someone repeats to a customer.
        "connected": {p: publisher.live and publisher.supports(p)
                      for p in ("instagram", "facebook", "google_business")},
        "publisher_detail": publisher.describe(),
        "live": publisher.live,
    }


# --- Campaigns & posts -----------------------------------------------------------------

@app.get("/api/starters")
def starters() -> list[dict]:
    """Ready-made briefs for an owner who has not asked for anything yet.

    Briefs, not campaigns: the UI sends the one they pick through /api/chat like any
    typed request, so nothing about generating, validating or storing a campaign is
    duplicated here. Cheap enough to call on every page load.
    """
    return starters_for(get_profile())


@app.get("/api/campaigns")
def list_campaigns() -> list[dict]:
    return get_store().list_campaigns()


@app.get("/api/campaigns/{campaign_id}")
def get_campaign(campaign_id: str) -> dict:
    c = get_store().get_campaign(campaign_id)
    if c is None:
        raise HTTPException(404, "unknown campaign")
    return c


@app.patch("/api/posts/{post_id}")
def reschedule(post_id: str, body: RescheduleIn) -> dict:
    post = _post_or_404(post_id)
    if post["status"] not in ("awaiting_approval", "scheduled", "expired"):
        raise HTTPException(409, f"can't reschedule a post that is {post['status']}")
    try:
        local = datetime.combine(date.fromisoformat(body.date), time.fromisoformat(body.time), _tz())
    except ValueError:
        raise HTTPException(400, "date must be YYYY-MM-DD and time HH:MM")
    if local < datetime.now(_tz()) + MIN_LEAD:
        raise HTTPException(400, "that time is in the past — pick at least a minute from now")

    # Same one-post-per-platform-per-day rule as saving a campaign, checked here too so a
    # drag can't create the double-posting a chat save would have refused.
    existing = slot_views(_tz())
    me = next((v for v in existing if v.id == post_id), None)
    if me is not None:
        err = slots.move_error(me, local.date(), existing)
        if err:
            raise HTTPException(409, err)

    fields = {"scheduled_at": local.astimezone(timezone.utc).isoformat()}
    if post["status"] == "expired":
        fields["status"] = "awaiting_approval"   # a new time makes it actionable again
    return get_store().update_post(post_id, **fields)


@app.post("/api/posts/{post_id}/edit")
def edit_post(post_id: str, body: PostEditIn) -> dict:
    """Hand-edit a post's own copy. Re-validated exactly as a freshly-written post would be:
    a customer's edit can break a platform limit or slip in a figure nobody supplied just as
    easily as the model can, and the rule doesn't stop applying because a human typed it."""
    post = _post_or_404(post_id)
    if post["status"] not in ("awaiting_approval", "scheduled", "expired"):
        raise HTTPException(409, f"can't edit a post that is {post['status']}")

    fields = {k: v for k, v in body.model_dump().items() if v is not None}
    if not fields:
        return post
    if post.get("source") == OWN_SOURCE:
        # The owner's own post (New post): their words, their photo. Checked by the own-post
        # rules (any number of hashtags up to Instagram's 30, no headline required), and the
        # picture isn't redrawn from here -- it's their photo, not one of our designs.
        if "image_headline" in fields or "micro_label" in fields:
            raise HTTPException(409, "To change the picture on your own post, make a new post.")
        candidate = {**post, **fields}
        spec = post.get("creative") or {}
        story = "story" in (spec.get("publish_as"), (spec.get("video") or {}).get("publish_as"))
        problems = rules.validate_own_post(candidate, story=story)
        if problems:
            raise HTTPException(400, " ".join(problems))
        return get_store().update_post(post_id, **fields)
    new_label = fields.pop("micro_label", None)
    campaign = _campaign_or_404(post["campaign_id"])
    spec = dict(creative.creative_of(post, campaign["campaign_type"]))
    if new_label is not None:
        spec["micro_label"] = new_label
    candidate = {**post, **fields, "creative": spec}

    profile = get_profile()
    source = campaign.get("prompt", "") + "\n" + profile_text(profile)
    problems = rules.validate_post_edit(candidate, source_text=source)
    if problems:
        raise HTTPException(400, "; ".join(problems))

    store = get_store()
    updated = store.update_post(post_id, **fields, creative=spec)
    if "image_headline" in fields or new_label is not None:
        updated = autogen.rerender(updated, campaign, profile, store)
    return updated


@app.post("/api/posts/{post_id}/regenerate-image")
def regenerate_image(post_id: str, body: RegenerateImageIn) -> dict:
    """The UI's direct version of the generate_post_image agent tool -- the same decision
    (media/autogen.resolve), reached with a click instead of a sentence in chat. With a
    brief, a post that may be illustrated gets a new illustration of it; without one, the
    next of its real photos, or a fresh illustration from its own scene. A post whose
    family allows neither stays its graphic, and the 422 says what would change that."""
    post = _post_or_404(post_id)
    if post["status"] not in ("awaiting_approval", "scheduled", "expired"):
        raise HTTPException(409, f"can't change the image for a post that is {post['status']}")
    if post.get("source") == OWN_SOURCE:
        raise HTTPException(409, "This post uses your own photo. To change it, make a new post.")
    campaign = _campaign_or_404(post["campaign_id"])
    profile = get_profile()

    try:
        picture, layout = autogen.resolve(post, campaign, profile,
                                          brief=body.brief.strip() or None, rotate=True)
    except autogen.NoBackground as exc:
        status = {"not_configured": 503, "bad_photo": 500, "qa_failed": 502}.get(exc.reason, 422)
        raise HTTPException(status, str(exc))
    except generator.GenerationError as exc:
        raise HTTPException(502, f"the image model failed: {exc}")
    if picture.image is None:
        raise HTTPException(422, autogen.why_no_picture(post, campaign))
    return autogen.apply(post, campaign, profile, get_store(), picture, layout)


@app.post("/api/posts/{post_id}/photo")
async def upload_post_photo(post_id: str, file: UploadFile = File(...)) -> dict:
    """A real photo for one post -- usually the one its photo request asked for. It's filed
    where it can be reused (creative.upload_target): the listing's own photos, the business's
    team/office/local photos, or just this post. The post re-picks straight away; a photo
    never costs a generation."""
    post = _post_or_404(post_id)
    if post["status"] not in ("awaiting_approval", "scheduled", "expired"):
        raise HTTPException(409, f"can't change the image for a post that is {post['status']}")
    if post.get("source") == OWN_SOURCE:
        raise HTTPException(409, "This post uses your own photo. To change it, make a new post.")
    business_id = current_business_id()
    if not brand.rights_acknowledged(business_id):
        raise HTTPException(403, "Please confirm you have permission to use these photos first.")
    campaign = _campaign_or_404(post["campaign_id"])
    spec = creative.creative_of(post, campaign["campaign_type"])
    where, kind = creative.upload_target(spec)
    blob = await file.read()
    try:
        if where == "brand":
            brand.save_asset(business_id, file.filename or "upload", file.content_type or "", blob,
                             kind=kind, suburb=get_profile().get("suburb", "") if kind == "locality" else "")
        else:
            uploads.save_photo(campaign["id"], file.filename or "upload", file.content_type or "",
                               blob, post_id=post_id if where == "post" else "")
    except (brand.BrandError, uploads.UploadError) as exc:
        raise HTTPException(400, str(exc))
    store = get_store()
    try:
        updated = autogen.refresh(store.get_post(post_id), campaign, get_profile(), store,
                                  allow_ai=False)
    except autogen.NoBackground as exc:
        raise HTTPException(500, str(exc))
    # Everything else that was waiting for a photo like this one picks it up too.
    if where == "brand":
        autogen.start_business_fill(business_id, ("people",) if kind in ("team", "office") else ("local",))
    elif where == "campaign":
        autogen.start_campaign_fill(business_id, campaign["id"], ("offer", "proof"))
    return updated


@app.post("/api/posts/{post_id}/photo-request/skip")
def skip_photo_request(post_id: str) -> dict:
    """The owner won't upload the photo this post asked for. If the agent said the post
    still works ("keep"), that's the end of it; if it said it doesn't ("rewrite"), the day is
    handed back to the agent, in the background, to rework without it."""
    post = _post_or_404(post_id)
    campaign = _campaign_or_404(post["campaign_id"])
    spec = dict(creative.creative_of(post, campaign["campaign_type"]))
    if not spec.get("photo_request") or spec.get("photo_request_status") != "open":
        raise HTTPException(409, "this post has no open photo request")
    spec["photo_request_status"] = "skipped"
    updated = get_store().update_post(post_id, creative=spec)
    rework = spec.get("if_no_photo") == "rewrite" and post["status"] in ("awaiting_approval", "scheduled", "expired")
    if rework:
        autogen._background(agent.rework_without_photo, current_business_id(), campaign["id"],
                            post["day"], spec["photo_request"], campaign.get("source") or "customer",
                            name=f"rework-{post_id}")
    return {**updated, "reworking": rework}


@app.post("/api/posts/{post_id}/discard")
def discard(post_id: str) -> dict:
    post = _post_or_404(post_id)
    if post["status"] not in ("awaiting_approval", "expired"):
        raise HTTPException(409, f"can't discard a post that is {post['status']}")
    get_store().delete_posts([post_id])
    return {"discarded": post_id}


@app.post("/api/posts/{post_id}/approve")
def approve(post_id: str) -> dict:
    post = _post_or_404(post_id)
    if post["status"] != "awaiting_approval":
        raise HTTPException(409, f"post is already {post['status']}")
    if datetime.fromisoformat(post["scheduled_at"]) < datetime.now(timezone.utc):
        raise HTTPException(409, "its time has passed — change the time first, or use Publish now")
    return get_store().update_post(post_id, status="scheduled", error=None,
                                   approved_at=datetime.now(timezone.utc).isoformat())


@app.post("/api/posts/{post_id}/unapprove")
def unapprove(post_id: str) -> dict:
    post = _post_or_404(post_id)
    if post["status"] != "scheduled":
        raise HTTPException(409, f"post is {post['status']}")
    return get_store().update_post(post_id, status="awaiting_approval", approved_at=None)


@app.post("/api/campaigns/{campaign_id}/approve")
def approve_all(campaign_id: str) -> dict:
    c = get_campaign(campaign_id)
    now = datetime.now(timezone.utc)
    approved, skipped = [], []
    for p in c["posts"]:
        if p["status"] == "awaiting_approval" and datetime.fromisoformat(p["scheduled_at"]) > now:
            get_store().update_post(p["id"], status="scheduled", error=None,
                                    approved_at=now.isoformat())
            approved.append(p["id"])
        elif p["status"] == "awaiting_approval":
            skipped.append(p["id"])
    return {"approved": approved, "skipped_past_due": skipped}


@app.post("/api/posts/{post_id}/publish-now")
def publish_now(post_id: str) -> dict:
    """Approve and publish immediately, ignoring the scheduled time. For testing."""
    post = _post_or_404(post_id)
    if scheduler.waiting_for_video(post):
        raise HTTPException(409, "Its video is still being made. Try again in a few seconds.")
    result = scheduler.publish_post(post_id, from_statuses=("awaiting_approval", "scheduled"))
    if result is None:
        raise HTTPException(409, "post is already publishing or published")
    return result


@app.get("/media/{post_id}/slides/{number}.jpg")
def media_slide(post_id: str, number: int):
    """Slide `number` (1 = the first slide after the cover) of a carousel post."""
    post = _post_or_404(post_id)
    slides = (post.get("creative") or {}).get("slide_media") or []
    if not 1 <= number <= len(slides) or not Path(slides[number - 1]["path"]).exists():
        raise HTTPException(404, "no such slide")
    return FileResponse(slides[number - 1]["path"], media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})


@app.get("/media/{post_id}.jpg")
def media(post_id: str):
    post = _post_or_404(post_id)
    if not post.get("media_path") or not Path(post["media_path"]).exists():
        raise HTTPException(404, "no image")
    # Never cached: regenerate-image overwrites this same path in place (one deterministic
    # file per post, see media/compositor.py), and the frontend's own cache-busting query
    # params are keyed to the post's schedule, which a photo regenerate doesn't change --
    # so without this, a browser that already fetched the old picture would keep it.
    return FileResponse(post["media_path"], media_type="image/jpeg",
                        headers={"Cache-Control": "no-store"})


# --- The CRM (7 Oct 2026 scope): contacts, inbox, bookings, calls, listings, insights ------
# Each domain is its own router in routers/, so this file only learns they exist.
from routers import crm as _crm_routes  # noqa: E402

app.include_router(_crm_routes.router)
from routers import bookings as _booking_routes  # noqa: E402

app.include_router(_booking_routes.router)
from routers import inbox as _inbox_routes  # noqa: E402
from routers import public as _public_routes  # noqa: E402

app.include_router(_inbox_routes.router)
app.include_router(_public_routes.router)
from routers import connections as _connection_routes  # noqa: E402
from routers import hooks as _hook_routes  # noqa: E402

app.include_router(_connection_routes.router)
app.include_router(_hook_routes.router)
from routers import compose as _compose_routes  # noqa: E402
from routers import content as _content_routes  # noqa: E402

app.include_router(_content_routes.router)
app.include_router(_compose_routes.router)
from routers import capture as _capture_routes  # noqa: E402

app.include_router(_capture_routes.router)
from routers import insights as _insight_routes  # noqa: E402

app.include_router(_insight_routes.router)
from routers import voice as _voice_routes  # noqa: E402

app.include_router(_voice_routes.router)
from routers import listings as _listing_routes  # noqa: E402

app.include_router(_listing_routes.router)

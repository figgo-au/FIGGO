"""FIGGO web server.

    cd backend && .venv/Scripts/python.exe -m uvicorn app:app --reload     (Windows)
    cd backend && .venv/bin/python -m uvicorn app:app --reload             (Mac, Linux)

It answers the API under /api, and serves the built front end (frontend/dist) for every
other page. While developing the front end, Vite's own server (port 5173) serves the
pages and passes /api requests through to this one (frontend/vite.config.ts).
"""

from __future__ import annotations

import json
import logging
import queue
import re
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated, Literal
from urllib.parse import urlencode

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from pydantic import (AfterValidator, BaseModel, ConfigDict, EmailStr, Field, StringConstraints,
                      field_validator, model_validator)

import auth
import business_profile
import businesses
import config
import connections
import db
import enhance
import listing_requests
from listing_requests import ListingRequestIn
import photos
import posts
import products
import publishing
from publishing import flow as publishing_flow
import security
import storage
import text_ai
import zernio
from agent import conversation, credits, making, sessions as agent_sessions, templates
from agent import outputs as agent_outputs
from agent.campaign import chat as campaign_chat, store as campaign_store
from insights import kept, period, schema
from insights.performance import PLATFORMS

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)

# Facebook's headless return (connections.py) carries a temporary Facebook permission in its
# address, and uvicorn's access log writes every address it serves. Blank those values.
_SECRET_IN_ADDRESS = re.compile(r"((?:^|[?&])(?:tempToken|connect_token|userProfile)=)[^&\s]*")


def _hide_secrets_in_addresses(record: logging.LogRecord) -> bool:
    if isinstance(record.args, tuple):
        record.args = tuple(_SECRET_IN_ADDRESS.sub(r"\1[hidden]", a) if isinstance(a, str) else a
                            for a in record.args)
    return True


logging.getLogger("uvicorn.access").addFilter(_hide_secrets_in_addresses)

# Where `npm run build` puts the front end. A module-level name so tests can point it at a
# temporary folder.
FRONTEND = Path(__file__).resolve().parent.parent / "frontend" / "dist"

app = FastAPI(title="FIGGO", lifespan=security.lifespan)
# Session cookies on every answer, and refusing other websites' requests (security.py).
app.middleware("http")(security.middleware)


# --- API --------------------------------------------------------------------------------

@app.get("/api/health")
def health() -> dict:
    """Is the server up. The front end shows this, and a deploy's health check will call it."""
    return {"status": "ok", "app": "FIGGO"}


# --- Accounts ---------------------------------------------------------------------------

# Supabase stores passwords with bcrypt, which only reads the first 72 bytes, so Supabase
# refuses anything longer. Checked here in bytes (an emoji is 4), not characters.
PASSWORD_MAX_BYTES = 72


def _password_fits(password: str) -> str:
    if len(password.encode("utf-8")) > PASSWORD_MAX_BYTES:
        raise ValueError(f"must be at most {PASSWORD_MAX_BYTES} bytes")
    return password


class SignupIn(BaseModel):
    # The sign-up page checks all of this first; it is checked again here because anyone
    # can send a request to this endpoint without using the page.
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=8), AfterValidator(_password_fits)]
    # No confirm-password field: matching two boxes guards against a typo, which only the
    # page can do anything about. The server needs the password once.


CHECK_EMAIL = "Check your email and click the link to finish signing up."
# An email that already has an account is told so, against the email field (Nikhil,
# 14 Dec 2026: people signing up twice were sent to "check your email" for an email that
# never came). The trade-off: anyone can now find out whether an address has an account.
EMAIL_TAKEN = "An account already uses this email."


@app.post("/api/auth/signup")
def signup(body: SignupIn) -> dict:
    """Create an account. The person confirms their address from an emailed link, then
    logs in. Never returns a token: signing in is the login page's job."""
    if not auth.is_configured():
        raise HTTPException(503, "Accounts are not set up on this server yet.")
    try:
        result = auth.signup(body.email, body.password, body.name)
    except auth.AuthError as exc:
        if exc.kind == "already_registered":
            raise HTTPException(409, {"field": "email", "message": EMAIL_TAKEN}) from exc
        if exc.kind == "recently_sent":
            # The address signed up under a minute ago and its email has gone: the same
            # answer as then.
            return {"confirm_email": True, "message": CHECK_EMAIL}
        if exc.kind == "rate_limited":
            raise HTTPException(429, "Too many sign-up attempts. Please wait a few minutes "
                                     "and try again.") from exc
        if exc.kind == "weak_password":
            # Supabase's own rule (it says which); safe to show, it is about the password.
            raise HTTPException(400, {"field": "password", "message": str(exc)}) from exc
        if exc.kind == "unavailable":
            log.error("sign-up failed: auth service unavailable: %s", exc)
            raise HTTPException(503, "We couldn't reach our accounts service. Please try "
                                     "again in a minute.") from exc
        log.warning("sign-up refused by the auth service: %s", exc)
        raise HTTPException(400, "We couldn't create your account. Check your details and "
                                 "try again.") from exc

    if result.get("access_token"):
        # "Confirm email" is off in this Supabase project, so the account is already usable.
        # We still don't sign anyone in here; that is the login page's job.
        log.warning("Supabase returned a session at sign-up: turn on 'Confirm email'")
        return {"confirm_email": False, "message": "Your account is ready. Log in to continue."}
    return {"confirm_email": True, "message": CHECK_EMAIL}


# --- Logging in and out -----------------------------------------------------------------
# The session lives in two httpOnly cookies, which page scripts cannot read, so a script
# injected into a page cannot steal it. The browser sends them with every request to us.
# How they are written, and why every answer carries changes to them: security.py.

SESSION_COOKIE = security.SESSION_COOKIE
REFRESH_COOKIE = security.REFRESH_COOKIE

# One answer for a wrong password and for an email with no account, so nobody can find
# out which addresses are registered.
WRONG_LOGIN = "Email or password is incorrect."


class LoginIn(BaseModel):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1)]


def _person(user: dict) -> dict:
    return {"id": user["id"], "email": user.get("email", ""),
            "name": (user.get("user_metadata") or {}).get("full_name", "")}


@app.post("/api/auth/login")
def login(body: LoginIn, response: Response) -> dict:
    """Log in with email and password. Sets the session cookies; never returns a token."""
    if not auth.is_configured():
        raise HTTPException(503, "Accounts are not set up on this server yet.")
    try:
        session = auth.login(body.email, body.password)
    except auth.AuthError as exc:
        if exc.kind == "email_not_confirmed":
            raise HTTPException(403, "Confirm your email address first: open the link we "
                                     "emailed you when you signed up.") from exc
        if exc.kind == "rate_limited":
            raise HTTPException(429, "Too many attempts. Please wait a few minutes and "
                                     "try again.") from exc
        if exc.kind == "unavailable":
            log.error("login failed: auth service unavailable: %s", exc)
            raise HTTPException(503, "We couldn't reach our accounts service. Please try "
                                     "again in a minute.") from exc
        if exc.kind != "invalid_credentials":
            log.warning("login refused by the auth service: %s", exc)
        raise HTTPException(400, WRONG_LOGIN) from exc
    security.set_session(response, session)
    person = _person(session["user"])
    return {"email": person["email"], "name": person["name"]}


def current_user(request: Request) -> dict:
    """The signed-in person ({id, email, name}), or 401 "Log in first.". An expired
    session is renewed with the refresh cookie, so people stay logged in; cookies that no
    longer work are removed. Either change goes out with the answer, whatever the answer is
    (security.py)."""
    if not auth.is_configured():
        raise HTTPException(401, "Log in first.")
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        try:
            return _person(auth.user(token))
        except auth.AuthError as exc:
            if exc.kind == "unavailable":
                raise HTTPException(503, "We couldn't reach our accounts service. Please "
                                         "try again in a minute.") from exc
            # Expired or logged out: try the refresh cookie.
    refresh_token = request.cookies.get(REFRESH_COOKIE)
    if refresh_token:
        try:
            session = auth.refresh(refresh_token)
        except auth.AuthError as exc:
            if exc.kind == "unavailable":
                raise HTTPException(503, "We couldn't reach our accounts service. Please "
                                         "try again in a minute.") from exc
        else:
            security.renew(request, session)
            return _person(session["user"])
    if token or refresh_token:
        security.end(request)
    raise HTTPException(401, "Log in first.")


User = Annotated[dict, Depends(current_user)]


@app.get("/api/auth/me")
def me(user: User) -> dict:
    """Who is logged in. 401 when nobody is: pages that need a login check this."""
    return {"email": user["email"], "name": user["name"]}


@app.post("/api/auth/logout")
def logout(request: Request, response: Response) -> dict:
    """End the session at Supabase and remove the cookies. Works even if already out."""
    token = request.cookies.get(SESSION_COOKIE)
    if token and auth.is_configured():
        auth.logout(token)
    security.clear_session(response)
    return {"ok": True}


# --- Forgotten password -----------------------------------------------------------------
# Two steps. The forgot-password page asks Supabase to email a link; the link opens the
# reset-password page with a short-lived sign-in for that account after the # in the
# address, and the page sends it here with the new password. Nobody is logged in at the
# end: every session of the account is ended, and the person logs in with the new password.

# Supabase doesn't say whether the address has an account, so neither can we.
RESET_SENT = "If an account uses this email, we've sent it a link to choose a new password."
LINK_EXPIRED = "This link has expired or has already been used. Ask for a new one."


class ForgotPasswordIn(BaseModel):
    email: EmailStr


class ResetPasswordIn(BaseModel):
    # The sign-in from the emailed link. A Supabase token is around a thousand characters.
    token: Annotated[str, StringConstraints(min_length=1, max_length=4000)]
    password: Annotated[str, StringConstraints(min_length=8), AfterValidator(_password_fits)]


@app.post("/api/auth/forgot-password")
def forgot_password(body: ForgotPasswordIn) -> dict:
    """Email a link to choose a new password."""
    if not auth.is_configured():
        raise HTTPException(503, "Accounts are not set up on this server yet.")
    try:
        auth.send_password_reset(body.email)
    except auth.AuthError as exc:
        if exc.kind == "recently_sent":
            # A link went to this address under a minute ago: the same answer as then.
            return {"message": RESET_SENT}
        if exc.kind == "rate_limited":
            raise HTTPException(429, "Too many emails sent. Please wait a few minutes and "
                                     "try again.") from exc
        if exc.kind == "unavailable":
            log.error("password reset email failed: auth service unavailable: %s", exc)
            raise HTTPException(503, "We couldn't reach our accounts service. Please try "
                                     "again in a minute.") from exc
        log.warning("password reset email refused by the auth service: %s", exc)
        raise HTTPException(400, "We couldn't send the email. Check the address and try "
                                 "again.") from exc
    return {"message": RESET_SENT}


@app.post("/api/auth/reset-password")
def reset_password(body: ResetPasswordIn, response: Response) -> dict:
    """Set a new password with the sign-in from the emailed link, then end every session
    of the account, so anyone else who was logged in (or holds the link) is out."""
    if not auth.is_configured():
        raise HTTPException(503, "Accounts are not set up on this server yet.")
    try:
        auth.set_password(body.token, body.password)
    except auth.AuthError as exc:
        if exc.kind == "weak_password":
            # Supabase's own rule, or the new password is the same as the old one; its
            # message says which, and is about the password only.
            raise HTTPException(400, {"field": "password", "message": str(exc)}) from exc
        if exc.kind == "rate_limited":
            raise HTTPException(429, "Too many attempts. Please wait a few minutes and "
                                     "try again.") from exc
        if exc.kind == "unavailable":
            log.error("password reset failed: auth service unavailable: %s", exc)
            raise HTTPException(503, "We couldn't reach our accounts service. Please try "
                                     "again in a minute.") from exc
        log.warning("password reset refused by the auth service: %s", exc)
        raise HTTPException(400, LINK_EXPIRED) from exc
    auth.logout(body.token, everywhere=True)
    security.clear_session(response)          # this browser's old session, if it had one
    return {"message": "Your password is changed. Log in with your new password."}


# --- Your business (Business set-up) ----------------------------------------------------

NOT_SET_UP = "Set up your business first."


class BusinessIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
    category: Literal[tuple(businesses.CATEGORIES)]          # one of the keys, nothing else


def _database_ready() -> None:
    if not db.is_configured():
        log.error("business set-up needs DATABASE_URL")
        raise HTTPException(503, "Business set-up isn't available on this server yet.")


@app.get("/api/business")
def my_business(user: User) -> dict:
    """The logged-in person's business: {id, name, category}. 404 before they have set one
    up; the page then sends them to /setup."""
    _database_ready()
    business = businesses.for_user(user["id"])
    if business is None:
        raise HTTPException(404, NOT_SET_UP)
    return business


@app.post("/api/business", status_code=201)
def set_up_business(body: BusinessIn, user: User) -> dict:
    """Name the business and say what kind it is. Once only: a person has one business."""
    _database_ready()
    try:
        return businesses.create(user["id"], body.name, body.category)
    except businesses.AlreadySetUp as exc:
        raise HTTPException(409, "Your business is already set up.") from exc


def current_business(user: User) -> str:
    """The id of the business making this request. Features that store things for a
    business (linked accounts, products) ask for this; it replaces FIGG-4's stand-in. 409
    when the person hasn't set their business up yet."""
    _database_ready()
    business = businesses.for_user(user["id"])
    if business is None:
        raise HTTPException(409, NOT_SET_UP)
    return business["id"]


Business = Annotated[str, Depends(current_business)]


# --- Linked accounts (FIGG-4: Instagram; Facebook Pages since M4; through Zernio) ------
# /api/connections/{platform}[/start | /callback | /disconnect], platform "instagram" or
# "facebook". Anything else is "not found".

def _callback(platform: str) -> str:
    """Where Zernio sends the customer back after the platform's sign-in. Built from APP_URL,
    never from the request, because a request can claim any address it likes."""
    return f"/api/connections/{platform}/callback"


CALLBACK = _callback("instagram")


def _platform(platform: str) -> str:
    if platform not in connections.PLATFORMS:
        raise HTTPException(404, "not found")
    return platform


def _linking_ready(platform: str) -> None:
    missing = [name for name, ok in (("ZERNIO_API_KEY", zernio.is_configured()),
                                     ("DATABASE_URL", db.is_configured()),
                                     ("APP_URL", bool(config.APP_URL))) if not ok]
    if missing:
        log.error("linking accounts needs these settings: %s", ", ".join(missing))
        raise HTTPException(503, f"Linking {connections.NAMES[platform]} isn't set up on this server yet.")


def _zernio_refused(exc: zernio.ZernioError, platform: str, doing: str) -> HTTPException:
    """Zernio refused or couldn't be reached. Its billing refusal (402: our plan's account
    limit) is FIGGO's problem, so it says so plainly (503); anything else is "try again"."""
    if exc.status == 402:
        log.error("%s %s: Zernio's plan limit reached (add a payment method, or free a slot)",
                  doing, connections.NAMES[platform])
        return HTTPException(503, connections.message("plan_limit", platform))
    log.error("%s %s failed: %s", doing, connections.NAMES[platform], exc)
    return HTTPException(502, connections.message("unreachable", platform))


def linking_off(platform: str) -> str:
    return f"Linking {connections.NAMES[platform]} isn't switched on for this server yet."


LINKING_OFF = linking_off("instagram")


@app.get("/api/connections/{platform}")
def connection_status(platform: str, business_id: Business) -> dict:
    """Is this business's account on the platform linked: {status, handle, error}."""
    _linking_ready(_platform(platform))
    return connections.status(business_id, platform)


@app.post("/api/connections/{platform}/start")
def connection_start(platform: str, business_id: Business) -> dict:
    """The link to the platform's sign-in. The page sends the browser there."""
    _linking_ready(_platform(platform))
    try:
        url = connections.start(business_id, platform, config.APP_URL + _callback(platform))
    except connections.ProfileCreationOff as exc:
        log.error("linking accounts needs ZERNIO_ALLOW_PROFILE_CREATE=1 on this server")
        raise HTTPException(503, linking_off(platform)) from exc
    except zernio.ZernioError as exc:
        raise _zernio_refused(exc, platform, "starting to link") from exc
    return {"sign_in_url": url}


@app.get("/api/connections/{platform}/callback")
def connection_callback(platform: str, business_id: Business,
                        state: Annotated[str | None, Query(max_length=100)] = None,
                        error: Annotated[str | None, Query(max_length=100)] = None,
                        account_id: Annotated[str | None, Query(alias="accountId", max_length=100)] = None,
                        step: Annotated[str | None, Query(max_length=40)] = None,
                        temp_token: Annotated[str | None, Query(alias="tempToken", max_length=2000)] = None,
                        user_profile: Annotated[str | None, Query(alias="userProfile", max_length=4000)] = None,
                        connect_token: Annotated[str | None, Query(max_length=2000)] = None):
    """Where the customer's browser lands after the platform, sent by Zernio with the result
    in the address (and our one-time token, `state`). Records it, then shows the
    Connections page, which reads the result from the server. Nothing in this address is
    shown on the page as given. Logged out by then: see _back_from_linking_logged_out.
    Facebook's headless return (step=select_page) also brings a temporary token, kept on
    the server for the Page choice below."""
    _linking_ready(_platform(platform))
    connections.finish(business_id, platform, state=state, error=error, account_id=account_id,
                       step=step, temp_token=temp_token, user_profile=user_profile,
                       connect_token=connect_token)
    return RedirectResponse("/settings/connections", status_code=303)


def _facebook_only(platform: str) -> None:
    _platform(platform)
    if platform != "facebook":          # only Facebook has a Page to choose
        raise HTTPException(404, "not found")


@app.get("/api/connections/{platform}/pages")
def connection_pages(platform: str, business_id: Business) -> dict:
    """The Facebook Pages this business's owner can choose from, after signing in on
    Facebook: {"pages": [{id, name, username, category}]}. 409 with the reason if no choice
    is waiting (the page then reads the status again)."""
    _facebook_only(platform)
    _linking_ready(platform)
    try:
        return {"pages": connections.pages(business_id)}
    except connections.NoPageToChoose as exc:
        raise HTTPException(409, str(exc)) from exc
    except zernio.ZernioError as exc:
        raise _zernio_refused(exc, platform, "listing the Pages to link on") from exc


class PageChoiceIn(BaseModel):
    page_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


@app.post("/api/connections/{platform}/page")
def connection_choose_page(platform: str, body: PageChoiceIn, business_id: Business) -> dict:
    """Link the Facebook Page the owner chose. Answers with the new status (connected, or
    error with the reason); 409 if no choice is waiting."""
    _facebook_only(platform)
    _linking_ready(platform)
    try:
        return connections.choose_page(business_id, body.page_id, config.APP_URL + "/settings/connections")
    except connections.NoPageToChoose as exc:
        raise HTTPException(409, str(exc)) from exc


_CALLBACKS = {_callback(p) for p in connections.PLATFORMS}


@app.exception_handler(HTTPException)
async def _back_from_linking_logged_out(request: Request, exc: HTTPException):
    """Someone whose FIGGO login ran out while they were at Instagram or Facebook comes back
    to a 401. Instead of an error page, send them to log in, and from there back to this same
    return address, which then finishes linking (the token is good for LINK_MINUTES). Every
    other error is answered as FastAPI always does."""
    if request.url.path in _CALLBACKS and exc.status_code == 401:
        back = request.url.path + (f"?{request.url.query}" if request.url.query else "")
        if "tempToken" in request.query_params:
            # Facebook's headless return carries a Facebook permission. It is not walked
            # through the log-in page's address: the person logs in, comes back to
            # Connections, and presses "Try again".
            back = "/settings/connections"
        return RedirectResponse(f"/login?{urlencode({'next': back})}", status_code=303)
    return await http_exception_handler(request, exc)


@app.post("/api/connections/{platform}/disconnect")
def connection_disconnect(platform: str, business_id: Business) -> dict:
    """Unlink the business's account on the platform. Answers with the new status."""
    _linking_ready(_platform(platform))
    try:
        return connections.disconnect(business_id, platform)
    except zernio.ZernioError as exc:
        raise _zernio_refused(exc, platform, "disconnecting") from exc


# --- Products (FIGG-11) -----------------------------------------------------------------

def _text(max_length: int, *, required: bool = False):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=1 if required else 0,
                                            max_length=max_length)]


class CustomField(BaseModel):
    label: _text(60, required=True)
    value: _text(300)


class ProductIn(BaseModel):
    """A product as the Add product form sends it. The page checks the same rules first."""
    name: _text(200, required=True)
    category: _text(100, required=True)                 # the kind of product
    description: _text(2000) | None = None
    price_text: _text(60) | None = None                 # kept exactly as typed
    target_audience: _text(300) | None = None
    features: list[_text(200, required=True)] = Field(default_factory=list, max_length=15)
    availability: Literal[products.AVAILABILITY] | None = None
    custom_fields: list[CustomField] = Field(default_factory=list, max_length=20)

    @field_validator("description", "price_text", "target_audience", "availability", mode="before")
    @classmethod
    def _blank_is_not_given(cls, value):
        # An empty box on the form means "not given", not "the empty text".
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("features", mode="before")
    @classmethod
    def _drop_blank_features(cls, value):
        return [f for f in value if not (isinstance(f, str) and not f.strip())] if isinstance(value, list) else value

    @field_validator("custom_fields")
    @classmethod
    def _drop_unfilled_fields(cls, value: list[CustomField]) -> list[CustomField]:
        # The form suggests fields for the business's kind; one left empty wasn't filled in.
        return [f for f in value if f.value]


NO_SUCH_PRODUCT = "That listing doesn't exist, or isn't yours."


def _with_photos(business_id: str, items: list[dict]) -> list[dict]:
    """Each product with its photos ({id, width, height}, the cover first)."""
    found = photos.list_for(business_id, [p["id"] for p in items])
    return [{**p, "photos": found.get(p["id"], [])} for p in items]


@app.get("/api/products")
def list_products(business_id: Business) -> dict:
    """The business's products, newest first."""
    return {"products": _with_photos(business_id, products.list_for(business_id))}


@app.post("/api/products", status_code=201)
def add_product(body: ProductIn, business_id: Business) -> dict:
    return {**products.create(business_id, body.model_dump()), "photos": []}


@app.get("/api/products/{product_id}")
def view_product(product_id: uuid.UUID, business_id: Business) -> dict:
    product = products.get(business_id, str(product_id))
    if product is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    return _with_photos(business_id, [product])[0]


@app.put("/api/products/{product_id}")
def edit_product(product_id: uuid.UUID, body: ProductIn, business_id: Business) -> dict:
    """Replace the product's details with the form's. Photos are added and removed apart."""
    product = products.update(business_id, str(product_id), body.model_dump())
    if product is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    return _with_photos(business_id, [product])[0]


@app.delete("/api/products/{product_id}")
def delete_product(product_id: uuid.UUID, business_id: Business) -> dict:
    """Delete the product, with its photos, plans, made pictures and reels, conversations and
    FIGGO's copy of its posts. Posts already on Instagram or Facebook stay there."""
    paths = products.delete(business_id, str(product_id))
    if paths is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    if paths == products.BUSY:
        raise HTTPException(409, "Something is being made or posted for this listing right now. "
                                 "Try again when it's finished.")
    if storage.is_configured():
        for path in paths:
            _remove_file(path)
    return {"ok": True}


# --- Product photos (FIGG-11) -----------------------------------------------------------
# The page sends the file itself as the request body, with its type (image/jpeg...).

PHOTO_TYPES = {"image/jpeg", "image/png", "image/webp", "image/avif"}
PHOTOS_UNAVAILABLE = "Photos aren't set up on this server yet."
PHOTO_STORE_FAILED = "We couldn't save that photo just now. Please try again in a minute."


def _photos_ready() -> None:
    if not storage.is_configured():
        log.error("product photos need SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY")
        raise HTTPException(503, PHOTOS_UNAVAILABLE)


async def _read_upload(request: Request) -> bytes:
    """The request's body, refused as soon as it is over the limit (never read in full)."""
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > photos.MAX_BYTES:
        raise HTTPException(413, photos.TOO_BIG)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > photos.MAX_BYTES:
            raise HTTPException(413, photos.TOO_BIG)
    return bytes(data)


@app.post("/api/products/{product_id}/photos", status_code=201)
async def add_photo(product_id: uuid.UUID, request: Request, business_id: Business) -> dict:
    """Add one photo to the product: {id, width, height}."""
    _photos_ready()
    if request.headers.get("content-type", "").split(";")[0].strip() not in PHOTO_TYPES:
        raise HTTPException(415, photos.NOT_A_PHOTO)
    data = await _read_upload(request)
    # The rest talks to the database and storage, which wait: off the server's main loop.
    return await run_in_threadpool(_store_photo, business_id, str(product_id), data)


def _store_photo(business_id: str, product_id: str, data: bytes) -> dict:
    if products.get(business_id, product_id) is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    if photos.count(business_id, product_id) >= photos.MAX_PER_PRODUCT:
        raise HTTPException(409, photos.TOO_MANY)
    try:
        jpeg, width, height = photos.prepare(data)
    except photos.PhotoRefused as exc:
        raise HTTPException(415, str(exc)) from exc
    photo_id = str(uuid.uuid4())
    path = f"{business_id}/{product_id}/{photo_id}.jpg"
    try:
        storage.upload(path, jpeg, "image/jpeg")
    except storage.StorageError as exc:
        log.error("storing a product photo failed: %s", exc)
        raise HTTPException(502, PHOTO_STORE_FAILED) from exc
    try:
        return photos.add(business_id, product_id, photo_id, path, width, height)
    except Exception:
        # The record didn't save, so the file would be lost track of: remove it.
        _remove_file(path)
        raise


def _remove_file(path: str) -> None:
    try:
        storage.remove(path)
    except storage.StorageError as exc:
        log.warning("couldn't remove the file %s from storage: %s", path, exc)


@app.get("/api/products/{product_id}/photos/{photo_id}")
def photo_file(product_id: uuid.UUID, photo_id: uuid.UUID, business_id: Business) -> Response:
    """The photo itself, only for its own business."""
    _photos_ready()
    photo = photos.get(business_id, str(product_id), str(photo_id))
    if photo is None:
        raise HTTPException(404, "That photo doesn't exist, or isn't yours.")
    try:
        data = storage.download(photo["storage_path"])
    except storage.StorageError as exc:
        log.error("reading a product photo failed: %s", exc)
        raise HTTPException(502, "We couldn't load that photo just now.") from exc
    # A photo never changes (a new one gets a new id), so the browser may keep it a day.
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


@app.delete("/api/products/{product_id}/photos/{photo_id}")
def remove_photo(product_id: uuid.UUID, photo_id: uuid.UUID, business_id: Business) -> dict:
    _photos_ready()
    path = photos.delete(business_id, str(product_id), str(photo_id))
    if path is None:
        raise HTTPException(404, "That photo doesn't exist, or isn't yours.")
    _remove_file(path)
    return {"ok": True}


# --- AI listing copy (FIGG-11) ----------------------------------------------------------
# "Enhance with AI" asks for a draft, which is never saved by itself; the owner reviews and
# edits it, then saves it with PUT .../listing.

ENHANCE_FAILED = {
    "not_configured": (503, "AI enhancement isn't set up on this server yet."),
    "unavailable": (502, "The AI couldn't write this just now. Please try again in a minute."),
    "declined": (422, "The AI declined to write this. Try rewording the details, "
                      "or write it yourself."),
    "unsafe": (422, "The AI kept adding things you didn't tell us, so we didn't show its "
                    "draft. Add more details and try again, or write it yourself."),
}


class EnhanceIn(BaseModel):
    go_ahead: bool = False           # "Write it anyway": use what there is


@app.post("/api/products/{product_id}/enhance")
def enhance_product(product_id: uuid.UUID, body: EnhanceIn, business_id: Business, user: User) -> dict:
    """A draft listing from the owner's own details (and photos):
    {enough, missing: [{field, question}], draft: {tagline, description, highlights} | null}."""
    product = products.get(business_id, str(product_id))
    if product is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    business = businesses.for_user(user["id"])
    business = {**business, "category_label": businesses.CATEGORIES.get(business["category"], "")}
    try:
        return enhance.enhance(product, business, _photos_for_ai(business_id, product["id"]),
                               go_ahead=body.go_ahead)
    except enhance.EnhanceError as exc:
        status, message = ENHANCE_FAILED[exc.kind]
        raise HTTPException(status, message) from exc


def _photos_for_ai(business_id: str, product_id: str) -> list[bytes]:
    """The product's first photos, for the AI to look at. Without them it writes from the
    words alone, so a storage problem never blocks a listing."""
    if not storage.is_configured():
        return []
    found = []
    for photo in photos.list_for(business_id, [product_id]).get(product_id, [])[:enhance.MAX_PHOTOS_SENT]:
        record = photos.get(business_id, product_id, photo["id"])
        try:
            found.append(storage.download(record["storage_path"]))
        except (storage.StorageError, TypeError) as exc:
            log.warning("left a photo out of the AI request: %s", exc)
    return found


class ListingIn(BaseModel):
    """The listing copy as the owner saves it, after reviewing and editing the AI's draft."""
    tagline: _text(120)
    description: _text(3000)
    highlights: list[_text(200, required=True)] = Field(default_factory=list, max_length=8)

    @field_validator("highlights", mode="before")
    @classmethod
    def _drop_blank_highlights(cls, value):
        return [h for h in value if not (isinstance(h, str) and not h.strip())] if isinstance(value, list) else value


@app.put("/api/products/{product_id}/listing")
def save_listing(product_id: uuid.UUID, body: ListingIn, business_id: Business) -> dict:
    """Save the reviewed listing copy. The owner's words are theirs: no checks on them
    beyond length."""
    product = products.save_listing(business_id, str(product_id), body.model_dump())
    if product is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    return _with_photos(business_id, [product])[0]


# --- What to make: pictures and a reel (listing requests) ------------------------------
# The Add product steps end with the owner's choices: the places to make pictures for, a
# template or two for each, a note, the offer for a sale post, and a product reel. They are
# saved as the product's waiting request (listing_requests.py). Nothing makes them yet: the agent
# will (docs/AGENT_DESIGN.md).

# The checks on what the owner chose (ListingRequestIn) are in listing_requests.py: the
# agent's save_request tool uses them too.

@app.get("/api/products/{product_id}/listing-requests")
def list_listing_requests(product_id: uuid.UUID, business_id: Business) -> dict:
    """The product's requests, newest first: {requests: [{id, product_id, choices, status,
    created_at, updated_at}]}."""
    if products.get(business_id, str(product_id)) is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    found = listing_requests.list_for(business_id, str(product_id))
    return {"requests": [{**r, "credits": making.credits_for(r["choices"])} for r in found]}


@app.delete("/api/products/{product_id}/listing-requests/waiting")
def cancel_listing_request(product_id: uuid.UUID, business_id: Business) -> dict:
    """Cancel the waiting plan and its unmade prompts. What was made before stays."""
    if products.get(business_id, str(product_id)) is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    if not listing_requests.discard_waiting(business_id, str(product_id)):
        raise HTTPException(404, "There's no plan waiting for this listing.")
    return {"ok": True}


@app.put("/api/products/{product_id}/listing-requests/waiting")
def save_listing_request(product_id: uuid.UUID, body: ListingRequestIn, business_id: Business,
                         user: User) -> dict:
    """Save what the owner wants made as the product's waiting request, replacing the one
    already waiting. Nothing is made yet."""
    if products.get(business_id, str(product_id)) is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    return listing_requests.save(business_id, str(product_id), user["id"], body.model_dump())


# --- Making them (agent plan, A5) -------------------------------------------------------
# The owner approves making the waiting request; the page then asks for progress every few
# seconds, and each ask moves the making along one step (agent/making.py). Every call is the
# signed-in business's own: the agent can't approve anything.

MAKING_FAILED = {
    "nothing_waiting": 409, "no_photo": 409, "no_credits": 409, "busy": 409, "stale": 409,
    "not_found": 404, "not_configured": 503,
}


class MakeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # The prompts the owner saw and chose (progress' drafts[].id, all of one request):
    # exactly those are made, and only if the choices haven't changed since they were written.
    prompt_ids: list[uuid.UUID] = Field(min_length=1, max_length=20)


def _business_for_making(user: dict) -> dict:
    business = businesses.for_user(user["id"])
    return {**business, "category_label": businesses.CATEGORIES.get(business["category"], "")}


class WritePromptsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    piece_id: Annotated[str, StringConstraints(pattern=r"^[a-z]+(-[0-9])?$")] | None = None  # just this one
    everything: bool = False             # all of them again


@app.post("/api/products/{product_id}/listing-requests/waiting/prompts")
def write_listing_prompts(product_id: uuid.UUID, business_id: Business, user: User,
                          body: WritePromptsIn | None = None) -> dict:
    """Step 1, free: write the prompts for the owner to check: every picture and the reel
    without an up-to-date one (or just `piece_id`, or `everything` again). Nothing is made.
    Returns the progress, with `drafts`."""
    if products.get(business_id, str(product_id)) is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    body = body or WritePromptsIn()
    try:
        return making.write_prompts(_business_for_making(user), str(product_id),
                                    piece_id=body.piece_id, everything=body.everything)
    except making.MakingError as exc:
        raise HTTPException(MAKING_FAILED[exc.kind], str(exc)) from exc


@app.post("/api/products/{product_id}/listing-requests/waiting/make")
def make_listing_request(product_id: uuid.UUID, body: MakeIn, business_id: Business,
                         user: User) -> dict:
    """Step 2, the owner's go-ahead on the prompts they chose: make them, using their
    credits. Returns the progress: {request, outputs, drafts, credits}."""
    if products.get(business_id, str(product_id)) is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    try:
        return making.make(_business_for_making(user), str(product_id),
                           [str(i) for i in body.prompt_ids])
    except making.MakingError as exc:
        raise HTTPException(MAKING_FAILED[exc.kind], str(exc)) from exc


class RewriteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    change: _text(300) = ""               # what the owner wants different this time


@app.post("/api/products/{product_id}/outputs/{output_id}/rewrite")
def rewrite_prompt(product_id: uuid.UUID, output_id: uuid.UUID, body: RewriteIn,
                   business_id: Business, user: User) -> dict:
    """Free: write one piece's prompt again, with what the owner wants changed. From a
    prompt (it's replaced) or from a finished picture or reel (a new prompt, to make it
    again). Nothing is made. Returns the progress."""
    if products.get(business_id, str(product_id)) is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    try:
        return making.rewrite(_business_for_making(user), str(product_id), str(output_id), body.change)
    except making.MakingError as exc:
        raise HTTPException(MAKING_FAILED[exc.kind], str(exc)) from exc


@app.get("/api/templates")
def template_gallery(business_id: Business) -> dict:
    """The templates the owner can browse and choose for pictures and reels, with their
    example photo or video and its credit (agent/templates.json)."""
    return templates.shown()


@app.get("/api/credits")
def monthly_credits(business_id: Business) -> dict:
    """The business's credits this month: {month, resets_on, pictures: {used, limit, left},
    reel_seconds: {used, limit, left}}."""
    return credits.summary(business_id)


@app.get("/api/products/{product_id}/outputs")
def product_outputs(product_id: uuid.UUID, business_id: Business, look: bool = False) -> dict:
    """The newest approved request's pictures and reel, moved along one step first (so
    asking every few seconds is what makes them). Same shape as make. With ?look=true it
    only reads: what the page asks when it opens, so it shows at once (moving along can
    wait on the picture tool for half a minute); its asks every few seconds move it."""
    if products.get(business_id, str(product_id)) is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    if look:
        return making.progress(business_id, str(product_id))
    return making.advance(business_id, str(product_id))


# --- The agent's chat (agent plan, A3) ---------------------------------------------------
# One conversation per product at a time, about that product: the agent reads it, plans the
# pictures and reel with the owner, and saves the plan as the product's waiting request
# (the same one the Add product steps save). It never makes or posts anything itself.
# A turn answers in one go (a few seconds), not as a stream.

CONVERSATION_FAILED = {"not_found": 404, "busy": 409, "not_configured": 503,
                       "unavailable": 502, "rejected": 502}


class AgentMessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: _text(2000, required=True)
    session_id: uuid.UUID | None = None   # None: start a new conversation


@app.get("/api/products/{product_id}/agent")
def agent_chat(product_id: uuid.UUID, business_id: Business, user: User) -> dict:
    """The product's latest conversation: {session_id | null, messages: [{role, text}],
    configured}."""
    if products.get(business_id, str(product_id)) is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    found = agent_sessions.list_for(business_id, str(product_id))
    business = businesses.for_user(user["id"])
    messages = conversation.history(business, found[0]["id"]) if found else []
    return {"session_id": found[0]["id"] if found else None, "messages": messages,
            "configured": text_ai.is_configured()}


@app.post("/api/products/{product_id}/agent/messages")
def agent_message(product_id: uuid.UUID, body: AgentMessageIn, business_id: Business,
                  user: User) -> dict:
    """The owner's message, and the agent's reply: {session_id, reply, plan_changed,
    messages}. plan_changed: the agent saved a new plan, so the page shows it again.
    messages: the whole conversation as GET .../agent gives it (with the plan cards)."""
    if products.get(business_id, str(product_id)) is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    business = businesses.for_user(user["id"])
    try:
        if body.session_id is None:
            session_id = conversation.start(business, str(product_id), user["id"])["id"]
        else:
            session_id = str(body.session_id)
            session = agent_sessions.get(business_id, session_id)
            if session is None or session["product_id"] != str(product_id):
                raise conversation.ConversationError("not_found", "That conversation doesn't exist.")
        result = conversation.send(business, session_id, body.text, user_id=user["id"])
    except conversation.ConversationError as exc:
        raise HTTPException(CONVERSATION_FAILED[exc.kind], str(exc)) from exc
    return {"session_id": session_id, "reply": result.reply,
            "plan_changed": "save_request" in result.tool_calls,
            "messages": conversation.history(business, session_id)}


@app.get("/api/products/{product_id}/outputs/{output_id}/file")
def output_file(product_id: uuid.UUID, output_id: uuid.UUID, business_id: Business) -> Response:
    """A finished picture or reel, only for its own business."""
    output = agent_outputs.get(business_id, str(product_id), str(output_id))
    if output is None or not output["storage_path"]:
        raise HTTPException(404, "That file doesn't exist, or isn't yours.")
    # Sent on to a short-lived signed link rather than through the server: a reel is bigger
    # than a Vercel function may answer. The link is made only after the business check above.
    try:
        link = storage.signed_url(output["storage_path"], seconds=3600)
    except storage.StorageError as exc:
        log.error("signing a made file failed: %s", exc)
        raise HTTPException(502, "We couldn't load that file just now.") from exc
    return RedirectResponse(link, status_code=307, headers={"Cache-Control": "private, max-age=600"})


# --- About your business (11 Dec 2026) ---------------------------------------------------
# Asked after set-up and editable in Settings; the campaign planner reads it. The logo is a
# PNG in figgo-files, sent as the request body like a product photo.

LOGO_TYPES = {"image/png", "image/jpeg", "image/webp", "image/avif"}


def _shown_profile(profile: dict) -> dict:
    shown = {k: v for k, v in profile.items() if k != "logo_path"}
    shown["has_logo"] = bool(profile.get("logo_path"))
    return shown


@app.get("/api/business/profile")
def business_about(business_id: Business) -> dict:
    """The About section: {about, website, phone, address, audience, tone, colours, has_logo}."""
    return _shown_profile(business_profile.get(business_id))


@app.put("/api/business/profile")
def save_business_about(body: business_profile.ProfileIn, business_id: Business) -> dict:
    return _shown_profile(business_profile.save(business_id, body.model_dump()))


@app.post("/api/business/logo", status_code=201)
async def add_logo(request: Request, business_id: Business) -> dict:
    """Keep a new logo (replacing the old one): {has_logo, width, height}."""
    _photos_ready()
    if request.headers.get("content-type", "").split(";")[0].strip() not in LOGO_TYPES:
        raise HTTPException(415, business_profile.NOT_A_LOGO)
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > business_profile.LOGO_MAX_BYTES:
        raise HTTPException(413, business_profile.LOGO_TOO_BIG)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > business_profile.LOGO_MAX_BYTES:
            raise HTTPException(413, business_profile.LOGO_TOO_BIG)
    return await run_in_threadpool(_store_logo, business_id, bytes(data))


def _store_logo(business_id: str, data: bytes) -> dict:
    try:
        png, width, height = business_profile.prepare_logo(data)
    except business_profile.LogoRefused as exc:
        raise HTTPException(415, str(exc)) from exc
    path = f"{business_id}/brand/logo-{uuid.uuid4()}.png"
    try:
        storage.upload(path, png, "image/png")
    except storage.StorageError as exc:
        log.error("storing a logo failed: %s", exc)
        raise HTTPException(502, "We couldn't save that logo just now. Please try again in a minute.") from exc
    try:
        old = business_profile.set_logo(business_id, path)
    except Exception:
        _remove_file(path)
        raise
    if old:
        _remove_file(old)
    return {"has_logo": True, "width": width, "height": height}


@app.get("/api/business/logo")
def logo_file(business_id: Business) -> Response:
    _photos_ready()
    path = business_profile.get(business_id).get("logo_path")
    if not path:
        raise HTTPException(404, "No logo yet.")
    try:
        data = storage.download(path)
    except storage.StorageError as exc:
        log.error("reading a logo failed: %s", exc)
        raise HTTPException(502, "We couldn't load your logo just now.") from exc
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, no-cache"})


@app.delete("/api/business/logo")
def remove_logo(business_id: Business) -> dict:
    old = business_profile.set_logo(business_id, None)
    if old:
        _remove_file(old)
    return {"has_logo": False}


# --- Campaigns (11 Dec 2026) -------------------------------------------------------------
# The owner plans a campaign in a chat (agent/campaign). A message's answer streams back as
# lines of JSON, one event per line, so the screen shows what FIGGO is doing as it does it:
#   {"type": "status", "text": "Planning your campaign…"}   a tool started
#   {"type": "text", "text": "..."}                         a piece of the reply
#   {"type": "done", "campaign": {...}, "messages": [...]}  the turn is saved: the whole view
#   {"type": "error", "message": "...", "kind": "busy"}     safe to show as it is
# Nothing here makes, charges or posts anything.

CAMPAIGN_PLATFORMS = Literal["instagram", "facebook"]
NO_SUCH_CAMPAIGN = "That campaign doesn't exist, or isn't yours."


class CampaignChoicesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    platforms: list[CAMPAIGN_PLATFORMS] = Field(default_factory=list, max_length=2)
    product_ids: list[uuid.UUID] | None = Field(default=None, max_length=200)  # None: all


class CampaignMessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: _text(4000, required=True)


def _choices(body: CampaignChoicesIn) -> tuple[list[str], list[str] | None]:
    platforms = list(dict.fromkeys(body.platforms))
    ids = None if body.product_ids is None else list(dict.fromkeys(str(i) for i in body.product_ids))
    return platforms, ids


def _campaign_view_or_404(business_id: str, campaign_id: str) -> dict:
    view = campaign_chat.view(business_id, campaign_id)
    if view is None:
        raise HTTPException(404, NO_SUCH_CAMPAIGN)
    return view


@app.get("/api/campaigns")
def list_campaigns(business_id: Business) -> dict:
    return {"campaigns": campaign_store.list_for(business_id), "configured": text_ai.is_configured()}


@app.post("/api/campaigns", status_code=201)
def start_campaign(body: CampaignChoicesIn, business_id: Business, user: User) -> dict:
    """A new, empty campaign with the places and listings chosen: the whole view."""
    platforms, ids = _choices(body)
    created = campaign_store.create(business_id, user["id"], platforms, ids)
    return _campaign_view_or_404(business_id, created["id"])


@app.get("/api/campaigns/{campaign_id}")
def view_campaign(campaign_id: uuid.UUID, business_id: Business) -> dict:
    """{campaign: {id, title, status, platforms, product_ids, plan, summary, photos, busy},
    messages: [...], configured}."""
    return _campaign_view_or_404(business_id, str(campaign_id))


@app.patch("/api/campaigns/{campaign_id}")
def change_campaign_choices(campaign_id: uuid.UUID, body: CampaignChoicesIn,
                            business_id: Business) -> dict:
    """The places and listings chosen above the message box."""
    platforms, ids = _choices(body)
    if campaign_store.set_choices(business_id, str(campaign_id), platforms, ids) is None:
        raise HTTPException(404, NO_SUCH_CAMPAIGN)
    return _campaign_view_or_404(business_id, str(campaign_id))


@app.delete("/api/campaigns/{campaign_id}")
def delete_campaign(campaign_id: uuid.UUID, business_id: Business) -> dict:
    removed = campaign_store.delete(business_id, str(campaign_id))
    if removed is None:
        raise HTTPException(404, NO_SUCH_CAMPAIGN)
    for photo in removed.get("photos") or []:
        if photo.get("path"):
            _remove_file(photo["path"])
    return {"ok": True}


@app.post("/api/campaigns/{campaign_id}/messages")
def campaign_message(campaign_id: uuid.UUID, body: CampaignMessageIn, business_id: Business,
                     user: User) -> StreamingResponse:
    """The owner's message; the answer streams back (see above)."""
    cid = str(campaign_id)
    if campaign_store.get(business_id, cid) is None:
        raise HTTPException(404, NO_SUCH_CAMPAIGN)
    business = businesses.for_user(user["id"])
    events: queue.Queue = queue.Queue()

    def on_event(kind: str, data: dict) -> None:
        if kind in ("status", "text"):
            events.put({"type": kind, "text": data.get("text", "")})

    def work() -> None:
        try:
            campaign_chat.send(business, cid, body.text, on_event=on_event, user_id=user["id"])
            events.put({"type": "done", **(campaign_chat.view(business_id, cid) or {})})
        except conversation.ConversationError as exc:
            events.put({"type": "error", "kind": exc.kind, "message": str(exc)})
        except Exception:
            log.exception("a campaign turn failed (campaign %s)", cid)
            events.put({"type": "error", "kind": "failed",
                        "message": "Something went wrong on our side. Please try again."})
        finally:
            events.put(None)

    threading.Thread(target=work, name=f"campaign-{cid}", daemon=True).start()

    def lines():
        while (event := events.get()) is not None:
            yield json.dumps(event, ensure_ascii=False, default=str) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.post("/api/campaigns/{campaign_id}/photos", status_code=201)
async def add_campaign_photo(campaign_id: uuid.UUID, request: Request, business_id: Business,
                             note: Annotated[str, Query(max_length=200)] = "") -> dict:
    """A photo the planner asked for (its question as `note`): {id, width, height, note}."""
    _photos_ready()
    if request.headers.get("content-type", "").split(";")[0].strip() not in PHOTO_TYPES:
        raise HTTPException(415, photos.NOT_A_PHOTO)
    data = await _read_upload(request)
    return await run_in_threadpool(_store_campaign_photo, business_id, str(campaign_id), data, note)


def _store_campaign_photo(business_id: str, campaign_id: str, data: bytes, note: str) -> dict:
    campaign = campaign_store.get(business_id, campaign_id)
    if campaign is None:
        raise HTTPException(404, NO_SUCH_CAMPAIGN)
    if len(campaign.get("photos") or []) >= 10:
        raise HTTPException(409, "A campaign can have up to 10 photos of its own.")
    try:
        jpeg, width, height = photos.prepare(data)
    except photos.PhotoRefused as exc:
        raise HTTPException(415, str(exc)) from exc
    photo_id = str(uuid.uuid4())
    path = f"{business_id}/campaigns/{campaign_id}/{photo_id}.jpg"
    try:
        storage.upload(path, jpeg, "image/jpeg")
    except storage.StorageError as exc:
        log.error("storing a campaign photo failed: %s", exc)
        raise HTTPException(502, PHOTO_STORE_FAILED) from exc
    photo = {"id": photo_id, "path": path, "width": width, "height": height, "note": note.strip()}
    if not campaign_store.add_photo(business_id, campaign_id, photo):
        _remove_file(path)
        raise HTTPException(404, NO_SUCH_CAMPAIGN)
    return {k: photo[k] for k in ("id", "width", "height", "note")}


@app.get("/api/campaigns/{campaign_id}/photos/{photo_id}")
def campaign_photo(campaign_id: uuid.UUID, photo_id: uuid.UUID, business_id: Business) -> Response:
    _photos_ready()
    campaign = campaign_store.get(business_id, str(campaign_id))
    photo = next((p for p in (campaign or {}).get("photos") or [] if p.get("id") == str(photo_id)), None)
    if photo is None:
        raise HTTPException(404, "That photo doesn't exist, or isn't yours.")
    try:
        data = storage.download(photo["path"])
    except storage.StorageError as exc:
        log.error("reading a campaign photo failed: %s", exc)
        raise HTTPException(502, "We couldn't load that photo just now.") from exc
    return Response(data, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=86400"})


# --- Posts (prototype M6) ---------------------------------------------------------------
# A product turned into a post (its listing copy as the caption, its own copy of a photo),
# edited while a draft, then approved. Publishing comes in M6 step 3. Every route is for the
# logged-in business only: another business's post answers 404, like one that doesn't exist.

NO_SUCH_POST = "That post doesn't exist, or isn't yours."
POSTS_UNAVAILABLE = "Posts aren't available on this server yet."


def _posts_ready() -> None:
    if not storage.is_configured():
        log.error("posts need SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY (their media is stored)")
        raise HTTPException(503, POSTS_UNAVAILABLE)


class MediaIn(BaseModel):
    kind: Literal["photo", "generation"]   # a product photo, or a picture or reel made for it
    id: uuid.UUID


class PostIn(BaseModel):
    media: MediaIn


class CaptionIn(BaseModel):
    caption: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1,
                                              max_length=posts.CAPTION_MAX)]


def _post_or_404(business_id: str, post_id: uuid.UUID) -> dict:
    post = posts.get(business_id, str(post_id))
    if post is None:
        raise HTTPException(404, NO_SUCH_POST)
    return post


def _shown_post(business_id: str, post: dict) -> dict:
    return posts.shown(post, posts.publications(business_id, [post["id"]])[post["id"]])


@app.post("/api/products/{product_id}/posts", status_code=201)
def make_post(product_id: uuid.UUID, body: PostIn, business_id: Business) -> dict:
    """A draft post for one of the business's products: its listing copy as the caption, and
    its own copy of the chosen photo, or of a picture or reel made for it."""
    _posts_ready()
    product = products.get(business_id, str(product_id))
    if product is None:
        raise HTTPException(404, NO_SUCH_PRODUCT)
    try:
        post = posts.make_draft(business_id, product, body.media.kind, str(body.media.id))
    except posts.NoListingCopy as exc:
        raise HTTPException(409, "Save this listing's write-up first: it becomes the post's "
                                 "caption.") from exc
    except posts.NoSuchMedia as exc:
        raise HTTPException(404, "That picture doesn't exist, or isn't this listing's.") from exc
    except storage.StorageError as exc:
        log.error("copying media into a new post failed: %s", exc)
        raise HTTPException(502, "We couldn't copy the picture just now. Please try again.") from exc
    return posts.shown(post, [])


@app.get("/api/posts")
def list_posts(business_id: Business, product_id: uuid.UUID | None = None) -> dict:
    """The business's posts, newest first; one product's if product_id is given."""
    items = posts.list_for(business_id, str(product_id) if product_id else None)
    found = posts.publications(business_id, [p["id"] for p in items])
    return {"posts": [posts.shown(p, found[p["id"]]) for p in items]}


@app.get("/api/posts/{post_id}")
def view_post(post_id: uuid.UUID, business_id: Business) -> dict:
    """One post. While it is publishing, this also checks with the provider (at most every
    10 s per platform), so the screen polling it sees it land."""
    post = _post_or_404(business_id, post_id)
    try:
        post = publishing_flow.refresh(business_id, post)
    except publishing.PublisherUnavailable as exc:
        log.error("a post is publishing but publishing can't run: %s", exc)
    return _shown_post(business_id, post)


@app.patch("/api/posts/{post_id}")
def edit_post(post_id: uuid.UUID, body: CaptionIn, business_id: Business) -> dict:
    """Change a draft's caption. Once approved, the caption is what the owner approved."""
    post = posts.update_caption(business_id, str(post_id), body.caption)
    if post is None:
        _post_or_404(business_id, post_id)
        raise HTTPException(409, "This post is approved, so its caption can't change. Make a new "
                                 "post from the listing to change it.")
    return _shown_post(business_id, post)


@app.post("/api/posts/{post_id}/approve")
def approve_post(post_id: uuid.UUID, business_id: Business, user: User) -> dict:
    """The owner approves the post as it stands: its caption and media are then fixed."""
    post = posts.approve(business_id, str(post_id), user["id"])
    if post is None:
        _post_or_404(business_id, post_id)
        raise HTTPException(409, "This post is already approved.")
    return _shown_post(business_id, post)


class PublishIn(BaseModel):
    # Where to publish. Left out (or empty) on a retry: the platforms not yet published.
    platforms: list[Literal["instagram", "facebook"]] = Field(default_factory=list, max_length=2)


@app.post("/api/posts/{post_id}/publish")
def publish_post(post_id: uuid.UUID, body: PublishIn, business_id: Business) -> dict:
    """Publish the approved post now to the business's own linked accounts, or retry the
    platforms that didn't publish. DryRun (nothing really posted) unless PUBLISHER=zernio."""
    _posts_ready()
    try:
        return publishing_flow.publish(business_id, str(post_id), body.platforms or None)
    except publishing_flow.Refused as exc:
        raise HTTPException(exc.status, str(exc)) from exc
    except publishing.PublisherUnavailable as exc:
        log.error("publishing is switched on but can't run: %s", exc)
        raise HTTPException(503, "Publishing isn't available on this server yet.") from exc


@app.get("/api/posts/{post_id}/media")
def post_media(post_id: uuid.UUID, business_id: Business) -> Response:
    """The post's picture or video, only for its own business."""
    _posts_ready()
    post = _post_or_404(business_id, post_id)
    if post["media_type"] == "video":
        # Sent on to a short-lived signed link: a reel is bigger than a Vercel function may
        # answer. Only after the business check above.
        try:
            link = storage.signed_url(post["media_path"], seconds=3600)
        except storage.StorageError as exc:
            log.error("signing a post's video failed: %s", exc)
            raise HTTPException(502, "We couldn't load that video just now.") from exc
        return RedirectResponse(link, status_code=307, headers={"Cache-Control": "private, max-age=600"})
    try:
        data = storage.download(post["media_path"])
    except storage.StorageError as exc:
        log.error("reading a post's media failed: %s", exc)
        raise HTTPException(502, "We couldn't load that picture just now.") from exc
    kind = "video/mp4" if post["media_type"] == "video" else "image/jpeg"
    # A post's media never changes once made, so the browser may keep it a day.
    return Response(data, media_type=kind, headers={"Cache-Control": "private, max-age=86400"})


# --- Insights (FIGG-25; per business since prototype M8) --------------------------------
# Behind login: each business sees the numbers of its own linked accounts only, read from
# connections.accounts_for on every request (never from the browser). A platform it hasn't
# linked shows as "not linked", and Zernio isn't asked about it.

def _now() -> datetime:
    """The time now. A function so tests can set the clock."""
    return datetime.now(timezone.utc)


def _accounts(business_id: str) -> dict[str, set[str]]:
    """The business's linked Zernio accounts, by platform (an empty set: not linked)."""
    linked = connections.accounts_for(business_id)
    return {p: {linked[p]["zernio_account_id"]} if p in linked else set() for p in PLATFORMS}


def _period(range_: str | None, from_: str | None, to: str | None, now: datetime) -> period.Period:
    """The reporting period asked for (FIGG-29). A period we can't use is a 400 whose message
    the page shows as it is; nothing is fetched for it."""
    try:
        return period.resolve(range_, from_, to, now)
    except period.PeriodError as exc:
        raise HTTPException(400, str(exc)) from exc


# ?range=7d|30d|90d, or ?from=YYYY-MM-DD&to=YYYY-MM-DD; neither: the last 30 days.
RangeParam = Annotated[str | None, Query(alias="range", max_length=20)]
FromParam = Annotated[str | None, Query(alias="from", max_length=20)]
ToParam = Annotated[str | None, Query(max_length=20)]


@app.get("/api/insights")
def insights_dashboard(business_id: Business, range_: RangeParam = None, from_: FromParam = None,
                       to: ToParam = None) -> schema.DashboardOut:
    """Every platform's card for the period, and enquiries, for the business's own accounts."""
    now = _now()
    asked = _period(range_, from_, to, now)
    accounts = _accounts(business_id)
    return schema.dashboard_out(asked, now, {p: kept.shown(business_id, p, accounts[p], asked, now)
                                             for p in PLATFORMS})


@app.get("/api/insights/{platform}")
def insights_platform(platform: str, business_id: Business, range_: RangeParam = None,
                      from_: FromParam = None, to: ToParam = None) -> schema.PlatformDetailOut:
    """One platform's card and its posts, for the period."""
    if platform not in PLATFORMS:
        raise HTTPException(404, "not found")
    now = _now()
    asked = _period(range_, from_, to, now)
    accounts = _accounts(business_id)
    return schema.detail_out(platform, asked, now,
                             kept.shown(business_id, platform, accounts[platform], asked, now))


# --- Pages ------------------------------------------------------------------------------

def _app_built() -> bool:
    # Checked per request, not at import: building the front end while the server runs
    # takes effect on the next page load, with no restart.
    return (FRONTEND / "index.html").is_file()


# Pages are listed rather than caught by a catch-all route, so a mistyped /api address is
# still a 404 and not a web page. Each page the front end gains is added here.
@app.get("/")
# The Loss Calculator, public, on the website beside the landing page (9 Dec 2026).
@app.get("/loss-calculator")
@app.get("/signup")
@app.get("/login")
@app.get("/forgot-password")
@app.get("/reset-password")
@app.get("/setup")
@app.get("/settings/connections")
@app.get("/home")
# Campaigns, a preview of the chat screen (9 Dec 2026).
@app.get("/campaigns")
@app.get("/campaigns/{campaign_id}")
# About your business (11 Dec 2026).
@app.get("/settings/about")
@app.get("/products")
@app.get("/products/new")
@app.get("/products/{product_id}")
@app.get("/products/{product_id}/edit")
@app.get("/products/{product_id}/create")
@app.get("/products/{product_id}/posts/new")
# "Products" are "Listings" on screen from 8 Dec 2026. The /products pages above stay, so
# old links still open the app, which then moves them to /listings.
@app.get("/listings")
@app.get("/listings/new")
@app.get("/listings/{product_id}")
@app.get("/listings/{product_id}/edit")
@app.get("/listings/{product_id}/pictures")
@app.get("/listings/{product_id}/reels")
@app.get("/listings/{product_id}/chat")
@app.get("/listings/{product_id}/create")
@app.get("/listings/{product_id}/posts/new")
@app.get("/posts")
@app.get("/posts/{post_id}")
@app.get("/insights")
@app.get("/insights/instagram")
@app.get("/insights/facebook")
def page(product_id: str | None = None, campaign_id: str | None = None):
    if not _app_built():
        raise HTTPException(503, "The front end has not been built yet: run `npm run build` "
                                 "in frontend/, or use the Vite dev server (see README).")
    # no-cache: the page is tiny and names the current hashed bundles, so a new build is
    # picked up on the next load rather than whenever a browser's cache expires.
    return FileResponse(FRONTEND / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/assets/{name:path}")
def app_asset(name: str):
    base = (FRONTEND / "assets").resolve()
    target = (base / name).resolve()
    # Never serve anything outside dist/assets, however the path is spelled.
    if not target.is_relative_to(base) or not target.is_file():
        raise HTTPException(404, "not found")
    # File names carry a content hash, so a given name never changes: cache for a year.
    return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable"})

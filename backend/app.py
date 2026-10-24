"""FIGGO web server.

    cd backend && .venv/Scripts/python.exe -m uvicorn app:app --reload     (Windows)
    cd backend && .venv/bin/python -m uvicorn app:app --reload             (Mac, Linux)

It answers the API under /api, and serves the built front end (frontend/dist) for every
other page. While developing the front end, Vite's own server (port 5173) serves the
pages and passes /api requests through to this one (frontend/vite.config.ts).
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Query, Request, Response
from fastapi.responses import FileResponse, RedirectResponse
from pydantic import AfterValidator, BaseModel, EmailStr, StringConstraints

import auth
import businesses
import config
import connections
import db
import zernio

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger(__name__)

# Where `npm run build` puts the front end. A module-level name so tests can point it at a
# temporary folder.
FRONTEND = Path(__file__).resolve().parent.parent / "frontend" / "dist"

app = FastAPI(title="FIGGO")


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


# One answer whether or not the email already has an account: a different answer would
# tell a stranger which addresses are registered.
CHECK_EMAIL = "Check your email and click the link to finish signing up."


@app.post("/api/auth/signup")
def signup(body: SignupIn) -> dict:
    """Create an account. The person confirms their address from an emailed link, then
    logs in. Never returns a token: signing in is the login page's job."""
    if not auth.is_configured():
        raise HTTPException(503, "Accounts are not set up on this server yet.")
    try:
        result = auth.signup(body.email, body.password, body.name)
    except auth.AuthError as exc:
        if exc.kind in ("already_registered", "recently_sent"):
            # Same answer as success, so nobody can tell this address has an account.
            # already_registered: only when "Confirm email" is off in Supabase.
            # recently_sent: the address signed up under a minute ago; its email has gone.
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

SESSION_COOKIE = "figgo_session"          # Supabase's access token, about an hour
REFRESH_COOKIE = "figgo_refresh"          # trades in for a new access token
REFRESH_MAX_AGE = 30 * 24 * 3600          # stay logged in for 30 days of not visiting

# One answer for a wrong password and for an email with no account, so nobody can find
# out which addresses are registered.
WRONG_LOGIN = "Email or password is incorrect."


class LoginIn(BaseModel):
    email: EmailStr
    password: Annotated[str, StringConstraints(min_length=1)]


def _set_session(response: Response, session: dict) -> None:
    # secure: sent only over https, once the app runs on https (not on localhost).
    common = dict(httponly=True, secure=config.APP_URL.startswith("https://"),
                  samesite="lax", path="/")
    response.set_cookie(SESSION_COOKIE, session["access_token"],
                        max_age=int(session.get("expires_in") or 3600), **common)
    response.set_cookie(REFRESH_COOKIE, session["refresh_token"], max_age=REFRESH_MAX_AGE,
                        **common)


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
    _set_session(response, session)
    person = _person(session["user"])
    return {"email": person["email"], "name": person["name"]}


def current_user(request: Request, response: Response) -> dict:
    """The signed-in person ({id, email, name}), or 401 "Log in first.". An expired
    session is renewed with the refresh cookie, so people stay logged in."""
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
            _set_session(response, session)
            return _person(session["user"])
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
    for name in (SESSION_COOKIE, REFRESH_COOKIE):
        response.delete_cookie(name, path="/")
    return {"ok": True}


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


# --- Linked accounts (FIGG-4: Instagram, through Zernio) --------------------------------

# Where Zernio sends the customer back after Instagram's sign-in. Built from APP_URL, never
# from the request, because a request can claim any address it likes.
CALLBACK = "/api/connections/instagram/callback"


def _linking_ready() -> None:
    missing = [name for name, ok in (("ZERNIO_API_KEY", zernio.is_configured()),
                                     ("DATABASE_URL", db.is_configured()),
                                     ("APP_URL", bool(config.APP_URL))) if not ok]
    if missing:
        log.error("linking Instagram needs these settings: %s", ", ".join(missing))
        raise HTTPException(503, "Linking Instagram isn't set up on this server yet.")


@app.get("/api/connections/instagram")
def instagram_status(business_id: Business) -> dict:
    """Is this business's Instagram linked: {status, handle, error}."""
    _linking_ready()
    return connections.instagram(business_id)


@app.post("/api/connections/instagram/start")
def instagram_start(business_id: Business) -> dict:
    """The link to Instagram's sign-in. The page sends the browser there."""
    _linking_ready()
    try:
        url = connections.start(business_id, config.APP_URL + CALLBACK)
    except zernio.ZernioError as exc:
        log.error("starting Instagram linking failed: %s", exc)
        raise HTTPException(502, connections.UNREACHABLE) from exc
    return {"sign_in_url": url}


@app.get(CALLBACK)
def instagram_callback(business_id: Business, error: str | None = None,
                       account_id: Annotated[str | None, Query(alias="accountId")] = None):
    """Where the customer's browser lands after Instagram, sent by Zernio with the result
    in the address. Records it, then shows the Connections page, which reads the result
    from the server. Nothing in this address is shown on the page as given."""
    _linking_ready()
    connections.finish(business_id, error=error, account_id=account_id)
    return RedirectResponse("/settings/connections", status_code=303)


@app.post("/api/connections/instagram/disconnect")
def instagram_disconnect(business_id: Business) -> dict:
    """Unlink the business's Instagram. Answers with the new status."""
    _linking_ready()
    try:
        return connections.disconnect(business_id)
    except zernio.ZernioError as exc:
        log.error("disconnecting Instagram failed: %s", exc)
        raise HTTPException(502, connections.UNREACHABLE) from exc


# --- Pages ------------------------------------------------------------------------------

def _app_built() -> bool:
    # Checked per request, not at import: building the front end while the server runs
    # takes effect on the next page load, with no restart.
    return (FRONTEND / "index.html").is_file()


# Pages are listed rather than caught by a catch-all route, so a mistyped /api address is
# still a 404 and not a web page. Each page the front end gains is added here.
@app.get("/")
@app.get("/signup")
@app.get("/login")
@app.get("/setup")
@app.get("/settings/connections")
def page():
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

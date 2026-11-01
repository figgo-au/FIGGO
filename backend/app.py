"""FIGGO web server.

    cd backend && .venv/Scripts/python.exe -m uvicorn app:app --reload     (Windows)
    cd backend && .venv/bin/python -m uvicorn app:app --reload             (Mac, Linux)

It answers the API under /api, and serves the built front end (frontend/dist) for every
other page. While developing the front end, Vite's own server (port 5173) serves the
pages and passes /api requests through to this one (frontend/vite.config.ts).
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Annotated

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import AfterValidator, BaseModel, EmailStr, StringConstraints

import auth
from insights import demo, schema
from insights.performance import PLATFORMS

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


# --- Insights (FIGG-25) -----------------------------------------------------------------
# DEMO ONLY: the accounts come from a setting, not the signed-in person's business, and
# there is no login on main yet, so these answer anyone who can reach this server. Run it on
# your own machine only (uvicorn listens on 127.0.0.1 unless told otherwise). Once business
# set-up is on main, the accounts come from the business and these sit behind login.

def _now() -> datetime:
    """The time now. A function so tests can set the clock."""
    return datetime.now(timezone.utc)


def _demo_accounts() -> dict[str, set[str]]:
    try:
        return demo.accounts()
    except demo.NotSetUp as exc:
        log.warning("insights: %s", exc)
        raise HTTPException(503, "Insights aren't connected to any accounts on this server yet.") from exc


@app.get("/api/insights")
def insights_dashboard() -> schema.DashboardOut:
    """Every platform's card for the last 30 days, and enquiries."""
    accounts = _demo_accounts()
    now = _now()
    since, until = schema.default_period(now.date())
    return schema.dashboard_out(since, until, {p: demo.shown(p, accounts[p], now) for p in PLATFORMS})


@app.get("/api/insights/{platform}")
def insights_platform(platform: str) -> schema.PlatformDetailOut:
    """One platform's card and its posts."""
    if platform not in PLATFORMS:
        raise HTTPException(404, "not found")
    accounts = _demo_accounts()
    return schema.detail_out(platform, demo.shown(platform, accounts[platform], _now()))


# --- Pages ------------------------------------------------------------------------------

def _app_built() -> bool:
    # Checked per request, not at import: building the front end while the server runs
    # takes effect on the next page load, with no restart.
    return (FRONTEND / "index.html").is_file()


# Pages are listed rather than caught by a catch-all route, so a mistyped /api address is
# still a 404 and not a web page. Each page the front end gains is added here.
@app.get("/")
@app.get("/signup")
@app.get("/insights")
@app.get("/insights/instagram")
@app.get("/insights/facebook")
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

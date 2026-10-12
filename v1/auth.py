"""Who is making this request, and which business are they allowed to see.

Supabase holds the passwords and issues the tokens. It never touches our tables, and we
never see a password. Our own `/api/auth/*` endpoints sit in front of it for one reason:
the access token can then be set as an **httpOnly cookie**, and JavaScript cannot read an
httpOnly cookie -- so a script injected into the page cannot steal a session. The Supabase
browser client keeps the same token in `localStorage`, where any script can read it. For a
product that will eventually hold customers' connected Instagram accounts, that is the
difference worth the extra code.

Tokens are ES256, verified against the project's published JWKS. **There is no shared
signing secret in this application**, so there is nothing here that could leak and let
someone mint a token. Legacy HS256 projects are still supported, for a project that has
not rotated to asymmetric keys.

The authenticated business travels in a `ContextVar`, not as an argument. `get_store()` is
called deep inside code that has no access to the request, and threading a `business_id`
through every layer means a parameter someone can forget. Starlette copies the context
into the threadpool it runs sync endpoints in, so a ContextVar set in a dependency is
visible to the endpoint. The scheduler runs in its own thread with no context at all,
which is correct: it acts for nobody and uses `worker_store()`.

**Fail closed.** `PUBLIC_PATHS` is an allowlist, so a route added tomorrow is protected by
default rather than open by default.
"""

from __future__ import annotations

import contextvars
import logging
import uuid
from dataclasses import dataclass
from urllib.parse import quote

import httpx
import jwt
from fastapi import HTTPException, Request, Response

import config
import db

log = logging.getLogger(__name__)

# Reachable without signing in. They are still told who you are when a cookie says so --
# the header names the business, and it is the same endpoint before and after login.
# Everything not listed requires a session, so adding a route does not quietly expose it.
PUBLIC_PATHS = frozenset({
    "/", "/api/health", "/favicon.ico",
    "/api/auth/signup", "/api/auth/login", "/api/auth/logout",
    # Forgotten password: asked for while signed out, and finished with the one-time
    # token from the emailed link rather than a session.
    "/api/auth/forgot", "/api/auth/reset",
    # Email confirmation: the link's one-time session, exchanged for this app's cookies.
    "/api/auth/confirm",
})

# The web app's own pages and its static files. They hold no customer data -- every
# number and post comes from /api, which stays behind a session -- and the app has to
# load before anyone can sign in. Listed by exact path or a fixed prefix; /api is never
# public by prefix, so a new API route is still protected by default.
PUBLIC_PAGES = frozenset({"/about", "/loss-calculator", "/login", "/signup", "/onboarding", "/app", "/classic",
                          "/forgot-password", "/reset-password", "/favicon.svg"})
PUBLIC_PREFIXES = ("/assets/", "/app/",
                   # Customer-facing pages and their JSON (routers/public.py, routers/hooks.py):
                   # each finds its business from a public slug or a signed webhook, never a session.
                   "/c/", "/r/", "/l/", "/pub/", "/hooks/",
                   # The website widget's script, loaded by the business's own site.
                   "/widget/")


def is_public(path: str) -> bool:
    return path in PUBLIC_PATHS or path in PUBLIC_PAGES or path.startswith(PUBLIC_PREFIXES)


# Reachable with a session but no business yet -- the chicken-and-egg routes, since
# onboarding is how a business comes to exist. Everything else needs one, so a request
# from a half-finished account gets a clear 409 instead of a 500 from deeper down.
NO_BUSINESS_PATHS = frozenset({"/api/auth/me", "/api/auth/logout", "/api/onboarding"})

TOKEN_LEEWAY_S = 10          # tolerate a small clock difference with Supabase
_JWKS_CACHE_S = 600


class AuthError(Exception):
    """Supabase refused the credentials, or the token is not usable."""


@dataclass(frozen=True)
class Identity:
    user_id: str
    email: str
    business_id: str | None      # None between signing up and finishing onboarding


_identity: contextvars.ContextVar[Identity | None] = contextvars.ContextVar(
    "caretide_identity", default=None)


def is_enabled() -> bool:
    """Auth is on once it is configured, the same rule the database follows."""
    return bool(config.SUPABASE_URL and config.SUPABASE_ANON_KEY)


def current_identity() -> Identity | None:
    return _identity.get()


def set_identity(identity: Identity | None):
    """Returns the token needed to restore the previous value. Tests use it."""
    return _identity.set(identity)


def check_startup() -> None:
    """Refuse to serve real tenant data with the front door open.

    A database with no auth in front of it is an API where anyone can read any business.
    That is exactly the shape of bug this project has already shipped three times -- a
    default that quietly does the wrong thing -- so it has to be asked for out loud.
    """
    if db.is_enabled() and not is_enabled():
        if not config.ALLOW_OPEN_API:
            raise RuntimeError(
                "DATABASE_URL is set but auth is not configured, so every API route "
                "would serve the demo business to anyone who asked. Set "
                "SUPABASE_ANON_KEY, or set ALLOW_OPEN_API=1 if that is genuinely what "
                "you want for local development."
            )
        log.warning("ALLOW_OPEN_API=1: serving %s with NO AUTHENTICATION",
                    "Postgres data")


# --- Supabase, over HTTP ---------------------------------------------------------------

def _auth_url(path: str) -> str:
    return f"{config.SUPABASE_URL}/auth/v1{path}"


def _headers() -> dict:
    return {"apikey": config.SUPABASE_ANON_KEY, "Content-Type": "application/json"}


def _call(path: str, payload: dict) -> dict:
    try:
        r = httpx.post(_auth_url(path), json=payload, headers=_headers(), timeout=20)
    except httpx.HTTPError as exc:                       # network, DNS, timeout
        raise AuthError(f"could not reach the auth service: {exc}") from exc
    if r.status_code >= 400:
        raise AuthError(_message(r))
    return r.json()


def _message(response: httpx.Response) -> str:
    """Supabase is not consistent about which field carries the reason."""
    try:
        body = response.json()
    except ValueError:
        return f"auth failed ({response.status_code})"
    for key in ("error_description", "msg", "message", "error"):
        value = body.get(key)
        if isinstance(value, str) and value:
            return value
    return f"auth failed ({response.status_code})"


def signup(email: str, password: str, redirect_to: str = "") -> dict:
    """Create the account. Returns a session, or none if email confirmation is on -- in
    which case the confirmation link comes back to `redirect_to`, provided it's on the
    project's Redirect URLs allow-list (otherwise Supabase uses its Site URL)."""
    path = "/signup" + (f"?redirect_to={quote(redirect_to, safe='')}" if redirect_to else "")
    return _call(path, {"email": email, "password": password})


def login(email: str, password: str) -> dict:
    return _call("/token?grant_type=password", {"email": email, "password": password})


def refresh(refresh_token: str) -> dict:
    return _call("/token?grant_type=refresh_token", {"refresh_token": refresh_token})


def request_password_reset(email: str, redirect_to: str) -> None:
    """Ask Supabase to email a reset link that comes back to `redirect_to`.

    Supabase answers the same way whether or not the email has an account, so this
    cannot be used to find out who is a customer. The redirect must be on the project's
    allow-list (Authentication -> URL Configuration -> Redirect URLs), or Supabase sends
    people to its Site URL instead.
    """
    try:
        r = httpx.post(_auth_url("/recover"), params={"redirect_to": redirect_to},
                       json={"email": email}, headers=_headers(), timeout=20)
    except httpx.HTTPError as exc:
        raise AuthError(f"could not reach the auth service: {exc}") from exc
    if r.status_code >= 400:
        raise AuthError(_message(r))


def update_password(access_token: str, password: str) -> None:
    """Set a new password, authorised by the one-time session from the reset link."""
    try:
        r = httpx.put(_auth_url("/user"), json={"password": password}, timeout=20,
                      headers={**_headers(), "Authorization": f"Bearer {access_token}"})
    except httpx.HTTPError as exc:
        raise AuthError(f"could not reach the auth service: {exc}") from exc
    if r.status_code >= 400:
        raise AuthError(_message(r))


def revoke(access_token: str) -> None:
    """Best effort: a logout that fails upstream must still clear our cookies."""
    try:
        httpx.post(_auth_url("/logout"), timeout=10,
                   headers={**_headers(), "Authorization": f"Bearer {access_token}"})
    except httpx.HTTPError as exc:
        log.warning("logout upstream failed, clearing cookies anyway: %s", exc)


# --- Token verification ----------------------------------------------------------------

_jwks_client: jwt.PyJWKClient | None = None


def _jwks() -> jwt.PyJWKClient:
    global _jwks_client
    if _jwks_client is None:
        _jwks_client = jwt.PyJWKClient(
            _auth_url("/.well-known/jwks.json"),
            cache_keys=True, lifespan=_JWKS_CACHE_S)
    return _jwks_client


def verify_token(token: str) -> dict:
    """The claims, if the token really was signed by this project and has not expired.

    Raises `jwt.ExpiredSignatureError` on its own, so the caller can tell "expired, go
    and refresh" apart from "forged, reject".
    """
    options = {"require": ["exp", "sub"]}
    if config.SUPABASE_JWT_SECRET:           # legacy symmetric project
        key, algorithms = config.SUPABASE_JWT_SECRET, ["HS256"]
    else:
        key, algorithms = _jwks().get_signing_key_from_jwt(token).key, ["ES256", "RS256"]
    return jwt.decode(
        token, key, algorithms=algorithms, audience="authenticated",
        issuer=_auth_url(""), leeway=TOKEN_LEEWAY_S, options=options)


# --- The user row ----------------------------------------------------------------------

def business_for_user(user_id: str) -> str | None:
    """None means signed up but not onboarded: there is no business to show yet."""
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT business_id FROM users WHERE id = %s", (user_id,))
        row = cur.fetchone()
    return row[0] if row else None


def link_user(user_id: str, email: str, business_id: str) -> None:
    """Bind a Supabase account to a business. One business per user, for now.

    `users.id` is the Supabase `auth.users.id`, so the token subject maps straight to a
    business with no lookup table in between.
    """
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO users (id, business_id, email) VALUES (%s,%s,%s)"
            " ON CONFLICT (id) DO UPDATE SET business_id = EXCLUDED.business_id,"
            " email = EXCLUDED.email",
            (uuid.UUID(user_id), business_id, email.lower()))


# --- Cookies ---------------------------------------------------------------------------

def set_session_cookies(response: Response, session: dict) -> None:
    """httpOnly so no script can read the token; SameSite=Lax so no other site can use it."""
    common = dict(httponly=True, secure=config.COOKIE_SECURE, samesite="lax", path="/")
    response.set_cookie(config.SESSION_COOKIE, session["access_token"],
                        max_age=session.get("expires_in", 3600), **common)
    if session.get("refresh_token"):
        response.set_cookie(config.REFRESH_COOKIE, session["refresh_token"],
                            max_age=60 * 60 * 24 * 30, **common)


def clear_session_cookies(response: Response) -> None:
    for name in (config.SESSION_COOKIE, config.REFRESH_COOKIE):
        response.delete_cookie(name, path="/")


# --- FastAPI dependencies --------------------------------------------------------------

async def require_session(request: Request, response: Response) -> None:
    """Attach the caller's identity to this request, and reject it unless the path is public.

    Installed once on the app, so it covers every route including ones added later.

    A public path still gets an identity when the cookie provides one. "Public" means
    reachable without signing in, not blind to who you are -- the page header has to name
    the business it is showing, and it is the same endpoint before and after login.

    An expired access token is refreshed here rather than bounced to the login screen:
    Supabase access tokens last an hour, and being signed out hourly is not a product.
    """
    if not is_enabled():
        return
    optional = is_public(request.url.path)

    claims = None
    token = request.cookies.get(config.SESSION_COOKIE)
    if token:
        try:
            claims = verify_token(token)
        except jwt.ExpiredSignatureError:
            pass                                  # fall through and refresh
        except jwt.PyJWKClientError as exc:
            # We cannot reach the key server, so we cannot judge this token either way.
            # That is our fault, not a bad credential: a 401 here would send someone to
            # re-enter a password that would fail for the same reason.
            log.error("cannot fetch signing keys: %s", exc)
            if optional:
                return
            raise HTTPException(503, "cannot verify sessions right now") from exc
        except jwt.InvalidTokenError as exc:
            log.warning("rejected a token: %s", exc)
            clear_session_cookies(response)
            if optional:
                return                            # a bad cookie must not break the page
            raise HTTPException(401, "not signed in") from exc

    if claims is None:
        stale = request.cookies.get(config.REFRESH_COOKIE)
        if not stale:
            if optional:
                return
            raise HTTPException(401, "not signed in")
        try:
            session = refresh(stale)
            claims = verify_token(session["access_token"])
        except (AuthError, jwt.PyJWTError) as exc:
            clear_session_cookies(response)
            if optional:
                return
            raise HTTPException(401, "your session has expired — please sign in") from exc
        set_session_cookies(response, session)

    user_id = claims["sub"]
    business_id = business_for_user(user_id)
    set_identity(Identity(user_id=user_id, email=claims.get("email", ""),
                          business_id=business_id))

    if business_id is None and not optional and request.url.path not in NO_BUSINESS_PATHS:
        # Signed up, never told us about their business. Answered here rather than deeper
        # down, where current_business_id() would raise and the caller would see a 500.
        raise HTTPException(409, {"code": "onboarding_required",
                                  "message": "tell us about your business first"})

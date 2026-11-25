"""The session cookies, and the checks every request passes (M2, 24 Nov 2026).

Three things, applied to every request and every response:

1. **Session changes reach the browser whatever the answer is.** `current_user` (app.py) can
   renew the session (Supabase's access token lasts about an hour) or find it dead. FastAPI
   copies cookies a dependency sets only when the endpoint returns normally: not when it
   returns its own Response (a redirect, such as the return from Instagram; a file) or raises
   an error after the renewal (a 404, or 409 "Set up your business first."). The browser then
   kept the old refresh token, which Supabase had already swapped for a new one, so the next
   renewal failed and the person was logged out for no reason. Now the change is noted on the
   request (`renew` / `end`) and `middleware` writes it onto whatever response goes out.
2. **Requests from other websites are refused** when they would change something (POST, PUT,
   PATCH, DELETE under /api). The cookies are SameSite=Lax, which already stops most of this;
   this check is the second lock (CSRF: a page elsewhere making your browser act on FIGGO).
   Browsers say where a request comes from (Origin, Sec-Fetch-Site); a request with no Origin
   isn't from a browser page (curl, tests), so there is no logged-in visitor to misuse.
3. **https off this computer.** Cookies are marked Secure only when APP_URL is https, so the
   server refuses to start with an http APP_URL anywhere but localhost.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from urllib.parse import urlsplit

from fastapi import Request, Response
from fastapi.responses import JSONResponse

import config

log = logging.getLogger(__name__)

SESSION_COOKIE = "figgo_session"          # Supabase's access token, about an hour
REFRESH_COOKIE = "figgo_refresh"          # trades in for a new access token
REFRESH_MAX_AGE = 30 * 24 * 3600          # stay logged in for 30 days of not visiting

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
CHANGES = {"POST", "PUT", "PATCH", "DELETE"}
FROM_ANOTHER_SITE = "This request came from another website, so it was refused."


# --- https -------------------------------------------------------------------------------

def check_app_url(app_url: str) -> None:
    """Refuse an http APP_URL anywhere but this computer. Empty is allowed (accounts then
    aren't set up at all, and the endpoints say so)."""
    if not app_url:
        log.warning("APP_URL is not set: links in emails and secure cookies need it")
        return
    parts = urlsplit(app_url)
    if parts.scheme == "https" and parts.hostname:
        return
    if parts.scheme == "http" and parts.hostname in LOCAL_HOSTS:
        return
    raise RuntimeError(f"APP_URL must start with https:// (it is {app_url!r}). Only localhost "
                       "may use http: elsewhere the login cookies would travel unencrypted.")


@asynccontextmanager
async def lifespan(_app):
    """Runs when the server starts (FastAPI's lifespan)."""
    check_app_url(config.APP_URL)
    yield


# --- The session cookies ---------------------------------------------------------------------

def _cookie_options() -> dict:
    # httpOnly: page scripts can't read them, so a script injected into a page can't steal
    # the session. secure: sent only over https, once the app runs on https.
    return dict(httponly=True, secure=urlsplit(config.APP_URL).scheme == "https",
                samesite="lax", path="/")


def set_session(response: Response, session: dict) -> None:
    """Put a Supabase session (from logging in or renewing) into the two cookies."""
    options = _cookie_options()
    response.set_cookie(SESSION_COOKIE, session["access_token"],
                        max_age=int(session.get("expires_in") or 3600), **options)
    response.set_cookie(REFRESH_COOKIE, session["refresh_token"], max_age=REFRESH_MAX_AGE,
                        **options)


def clear_session(response: Response) -> None:
    options = _cookie_options()
    for name in (SESSION_COOKIE, REFRESH_COOKIE):
        response.delete_cookie(name, **options)


def renew(request: Request, session: dict) -> None:
    """The session was renewed during this request: send the new cookies with the answer."""
    request.state.session_change = ("renew", session)


def end(request: Request) -> None:
    """The cookies this request came with no longer work: remove them with the answer, so
    later requests don't keep trying them."""
    request.state.session_change = ("end", None)


# --- Where a request comes from -----------------------------------------------------------

def from_this_site(request: Request) -> bool:
    """Whether a request that changes something may go ahead (see 2 above)."""
    if request.method not in CHANGES:
        return True
    if request.headers.get("sec-fetch-site") == "cross-site":
        return False
    origin = request.headers.get("origin")
    if origin is None:
        return True                    # not from a browser page: no visitor's cookies to misuse
    parts = urlsplit(origin)
    if not parts.scheme or not parts.netloc:
        return False                   # "null" (sandboxed frames, some redirects) or garbage
    if parts.netloc == request.headers.get("host"):
        return True                    # the page this server (or Vite's proxy) served
    app = urlsplit(config.APP_URL)
    return bool(app.netloc) and (parts.scheme, parts.netloc) == (app.scheme, app.netloc)


async def middleware(request: Request, call_next):
    if request.url.path.startswith("/api/") and not from_this_site(request):
        log.warning("refused %s %s from origin %r", request.method, request.url.path,
                    request.headers.get("origin"))
        return JSONResponse({"detail": FROM_ANOTHER_SITE}, status_code=403)
    response = await call_next(request)
    change = getattr(request.state, "session_change", None)
    if change:
        kind, session = change
        if kind == "renew":
            set_session(response, session)
        else:
            clear_session(response)
    return response


__all__ = ["SESSION_COOKIE", "REFRESH_COOKIE", "REFRESH_MAX_AGE", "check_app_url", "lifespan",
           "set_session", "clear_session", "renew", "end", "from_this_site", "middleware"]

"""Accounts: the only code that talks to Supabase Auth.

Supabase holds the accounts and the passwords; we never store a password. The browser never
talks to Supabase directly either: our own /api/auth/* endpoints sit in front of it. When
sign-in arrives, that lets the session live in an httpOnly cookie, which page scripts cannot
read, so a script injected into the page cannot steal it.

Carried over from the old branch's auth.py (sign-up only, so far), with one change: the
error Supabase gives is turned into an `AuthError` with a `kind`, so the endpoint decides
what the person is told, and Supabase's own wording never reaches the screen unchecked.
"""

from __future__ import annotations

import logging
from urllib.parse import quote

import httpx

import config

log = logging.getLogger(__name__)

TIMEOUT_SECONDS = 15


class AuthError(Exception):
    """Supabase refused or failed. `kind` says why, in terms the endpoint can act on:

    - "recently_sent": this address was sent an email under a minute ago
    - "rate_limited": too many attempts or emails overall; try again later
    - "weak_password": Supabase's password rules said no (the message says which rule)
    - "already_registered": the email has an account (only when confirmation is off)
    - "rejected": any other refusal of the request
    - "unavailable": Supabase could not be reached, timed out, or failed on its side
    """

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


def is_configured() -> bool:
    # Read on every call, not at import, so a test or a late-loaded setting is seen.
    return bool(config.SUPABASE_URL and config.SUPABASE_ANON_KEY)


def _send(url: str, payload: dict) -> httpx.Response:
    """The one network call. Tests replace this with a fake Supabase."""
    return httpx.post(url, json=payload, timeout=TIMEOUT_SECONDS,
                      headers={"apikey": config.SUPABASE_ANON_KEY,
                               "Content-Type": "application/json"})


def _reason(response: httpx.Response) -> tuple[str, str]:
    """Supabase's error code and message. It is not consistent about which field carries
    them, so look in each."""
    try:
        body = response.json()
    except ValueError:
        return "", f"auth service answered {response.status_code}"
    if not isinstance(body, dict):
        return "", f"auth service answered {response.status_code}"
    code = str(body.get("error_code") or body.get("code") or "")
    for key in ("msg", "message", "error_description", "error"):
        value = body.get(key)
        if isinstance(value, str) and value:
            return code, value
    return code, f"auth service answered {response.status_code}"


def _call(path: str, payload: dict) -> dict:
    url = f"{config.SUPABASE_URL}/auth/v1{path}"
    try:
        response = _send(url, payload)
    except httpx.HTTPError as exc:                       # network, DNS, timeout
        raise AuthError("unavailable", f"could not reach the auth service: {exc}") from exc

    if response.status_code < 400:
        try:
            return response.json()
        except ValueError as exc:
            raise AuthError("unavailable", "the auth service sent an unreadable answer") from exc

    code, message = _reason(response)
    lowered = message.lower()
    if "only request this after" in lowered:
        # Supabase sends one email per address per 60 seconds; a repeat inside that window
        # gets "For security purposes, you can only request this after N seconds" (429,
        # checked against the real service 18 Oct). It means this address signed up moments
        # ago, so it must not be told apart from a new address.
        kind = "recently_sent"
    elif response.status_code == 429 or "rate limit" in lowered:
        kind = "rate_limited"
    # Too weak comes back as 422 weak_password; too long as 400 validation_failed ("Password
    # cannot be longer than 72 characters", checked against the real service 18 Oct).
    elif code == "weak_password" or ("password" in lowered and response.status_code in (400, 422)):
        kind = "weak_password"
    elif code in ("user_already_exists", "email_exists") or "already registered" in lowered:
        kind = "already_registered"
    elif response.status_code >= 500:
        kind = "unavailable"
    else:
        kind = "rejected"
    raise AuthError(kind, message)


def signup(email: str, password: str, name: str) -> dict:
    """Create the account; Supabase emails a link to confirm the address.

    Returns Supabase's answer. With "Confirm email" on (as it should be), there is no
    session in it: the account cannot be used until the link is clicked. The name is kept
    with the account (Supabase's user metadata), since nothing else stores people yet.
    """
    path = "/signup"
    if config.APP_URL:
        # The confirmation link brings the person back to the login page. Supabase only
        # honours this if the address is on the project's Redirect URLs list.
        path += f"?redirect_to={quote(config.APP_URL + '/login', safe='')}"
    return _call(path, {"email": email, "password": password,
                        "data": {"full_name": name}})

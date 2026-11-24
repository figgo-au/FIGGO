"""Zernio: the only code that talks to it.

Zernio holds our customers' Instagram sign-ins. A customer links Instagram on Instagram's
own page, by way of Zernio; Instagram gives Zernio the permission to post, and Zernio keeps
and renews it. We never see the customer's password or that permission. We keep only which
account is linked and its @handle.

Each business gets its own Zernio *profile*: a folder holding that business's linked
accounts. Our one API key can reach every profile, so every call names the profile it is
about, and we check that what comes back belongs to it.

Four calls, which is all linking needs (FIGG-4; Facebook Pages too since M4):
- create_profile: a new business's folder at Zernio (one per business, every platform)
- sign_in_url: the link that sends the customer to Instagram or Facebook to sign in
- accounts: the accounts of a platform linked in a profile right now
- disconnect: unlink one account

Carried over from the old branch's integrations/zernio_api.py (profiles, accounts and the
sign-in link). Disconnect is new: the prototype never called Zernio for it. Request and
answer shapes follow Zernio's docs (docs.zernio.com, read 19 Oct 2026).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from urllib.parse import quote

import httpx

import config

log = logging.getLogger(__name__)

BASE_URL = "https://zernio.com/api/v1"
TIMEOUT_SECONDS = 20


class ZernioError(Exception):
    """Zernio refused or failed. `status` is Zernio's HTTP status, or 0 when there was no
    usable answer (not set up, unreachable, or an answer we couldn't read). The message is
    for us and the logs; the endpoints decide what the customer is told."""

    def __init__(self, status: int, message: str, details: dict | None = None) -> None:
        super().__init__(message)
        self.status = status
        self.details = details or {}      # Zernio's "details" on a refusal, e.g. existingProfileId


PLATFORMS = ("instagram", "facebook")


@dataclass(frozen=True)
class Account:
    """A social account linked at Zernio."""

    id: str                 # Zernio's id for it; needed to disconnect it
    username: str           # the handle, without the @
    display_name: str = ""  # the name shown on the platform: what a Facebook Page is known by


def is_configured() -> bool:
    # Read on every call, not at import, so a test or a late-loaded setting is seen.
    return bool(config.ZERNIO_API_KEY)


def _send(method: str, url: str, *, params: dict | None = None,
          json: dict | None = None, headers: dict | None = None) -> httpx.Response:
    """The one network call. Tests replace this with a fake Zernio."""
    return httpx.request(method, url, params=params, json=json, timeout=TIMEOUT_SECONDS,
                         headers={"Authorization": f"Bearer {config.ZERNIO_API_KEY}", **(headers or {})})


# What a refusal means, in words for us. Zernio's own error text goes to the log beside it.
_MEANING = {
    401: "Zernio rejected our API key (ZERNIO_API_KEY)",
    402: "our Zernio plan doesn't cover this",
    403: "our API key isn't allowed to do this, or the plan's profile limit is reached",
    404: "Zernio has no such profile or account",
    429: "Zernio is limiting how fast we call it",
}


def _call(method: str, path: str, *, params: dict | None = None,
          json: dict | None = None, headers: dict | None = None) -> dict:
    if not is_configured():
        raise ZernioError(0, "Zernio is not set up on this server (ZERNIO_API_KEY)")
    try:
        response = _send(method, f"{BASE_URL}{path}", params=params, json=json, headers=headers)
    except httpx.HTTPError as exc:                       # network, DNS, timeout
        raise ZernioError(0, f"could not reach Zernio: {exc}") from exc

    if response.status_code >= 400:
        meaning = _MEANING.get(response.status_code, f"Zernio answered {response.status_code}")
        log.warning("Zernio %s %s: %s. Zernio said: %s", method, path, meaning,
                    response.text[:300])
        try:
            details = (response.json() or {}).get("details")
        except ValueError:
            details = None
        raise ZernioError(response.status_code, meaning,
                          details if isinstance(details, dict) else None)
    try:
        return response.json() if response.content else {}
    except ValueError as exc:
        raise ZernioError(0, "Zernio sent an answer we couldn't read") from exc


def create_profile(name: str, business_id: str) -> str:
    """Make a business's folder at Zernio and return its id. Safe to repeat (M3): if saving
    the id on our side failed after Zernio made the profile, the next try must not get stuck.
    - Idempotency-Key: Zernio answers a repeat within 24 hours with the first result.
    - Zernio refuses a name it already has (409) and names that profile in
      details.existingProfileId: it is this business's (the name holds the business id), so
      it is adopted.
    - externalId: the business id, kept by Zernio with the profile."""
    try:
        got = _call("POST", "/profiles", json={"name": name, "externalId": business_id},
                    headers={"Idempotency-Key": f"figgo-profile-{business_id}"})
    except ZernioError as exc:
        existing = exc.details.get("existingProfileId")
        if exc.status == 409 and isinstance(existing, str) and existing:
            log.info("Zernio already had this business's profile; using it")
            return existing
        raise
    profile_id = (got.get("profile") or {}).get("_id")
    if not profile_id:
        raise ZernioError(0, "Zernio made a profile but didn't say its id")
    return profile_id


def sign_in_url(platform: str, profile_id: str, redirect_url: str) -> str:
    """The link that takes the customer to the platform to sign in (for Facebook, Zernio's
    own page then asks which Page). Afterwards, signed in or not, Zernio sends their browser
    back to redirect_url with the result added to it."""
    if platform not in PLATFORMS:
        raise ValueError(f"not a platform we link: {platform!r}")
    got = _call("GET", f"/connect/{platform}",
                params={"profileId": profile_id, "redirect_url": redirect_url})
    url = got.get("authUrl")
    if not url:
        raise ZernioError(0, "Zernio didn't send a sign-in link")
    return url


def accounts(profile_id: str, platform: str) -> list[Account]:
    """The accounts of one platform linked in this profile right now."""
    got = _call("GET", "/accounts", params={"profileId": profile_id})
    linked = []
    for account in got.get("accounts", []):
        # We asked for one profile, but check anyway: if Zernio ever sent another
        # profile's accounts, we would show one business another business's account.
        if _profile_of(account) != profile_id or account.get("platform") != platform:
            continue
        # The prototype skipped accounts marked inactive, and so do we. Zernio's docs don't
        # say exactly what inactive means, so an inactive account doesn't count as linked.
        if account.get("isActive") is False:
            continue
        linked.append(Account(id=str(account["_id"]), username=account.get("username") or "",
                              display_name=account.get("displayName") or ""))
    return linked


def instagram_sign_in_url(profile_id: str, redirect_url: str) -> str:
    return sign_in_url("instagram", profile_id, redirect_url)


def instagram_accounts(profile_id: str) -> list[Account]:
    """The Instagram accounts linked in this profile right now."""
    return accounts(profile_id, "instagram")


def disconnect(account_id: str) -> None:
    """Unlink an account at Zernio. If Zernio no longer has it (disconnected already), this
    raises ZernioError with status 404."""
    _call("DELETE", f"/accounts/{quote(account_id, safe='')}")


def _profile_of(account: dict) -> str | None:
    # Zernio sends the profile as an object ({"_id": ..., "name": ...}) in its docs, and as
    # a plain id in places; accept either.
    profile = account.get("profileId")
    return profile.get("_id") if isinstance(profile, dict) else profile

"""Zernio: the only code that talks to it.

Zernio holds our customers' Instagram sign-ins. A customer links Instagram on Instagram's
own page, by way of Zernio; Instagram gives Zernio the permission to post, and Zernio keeps
and renews it. We never see the customer's password or that permission. We keep only which
account is linked and its @handle.

Each business gets its own Zernio *profile*: a folder holding that business's linked
accounts. Our one API key can reach every profile, so every call names the profile it is
about, and we check that what comes back belongs to it.

The calls linking needs (FIGG-4; Facebook Pages too since M4):
- create_profile: a new business's folder at Zernio (one per business, every platform)
- sign_in_url: the link that sends the customer to Instagram or Facebook to sign in
- facebook_pages, choose_facebook_page: Facebook's "which Page?" step, shown by FIGGO
  rather than Zernio (headless; 25 Nov 2026)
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

    def __init__(self, status: int, message: str, details: dict | None = None,
                 code: str | None = None, said: str = "") -> None:
        super().__init__(message)
        self.status = status
        self.details = details or {}      # Zernio's "details" on a refusal, e.g. existingProfileId
        self.code = code                  # Zernio's error code, when it sends one (not always)
        self.said = said                  # Zernio's own words, for the log and for map_error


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
            body = response.json()
        except ValueError:
            body = None
        body = body if isinstance(body, dict) else {}
        details = body.get("details")
        error = body.get("error")
        code = body.get("code") or (error.get("code") if isinstance(error, dict) else None)
        said = body.get("message") or (error.get("message") if isinstance(error, dict) else error) or ""
        raise ZernioError(response.status_code, meaning, details if isinstance(details, dict) else None,
                          code=str(code) if code else None, said=str(said))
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


def sign_in_url(platform: str, profile_id: str, redirect_url: str, *, headless: bool = False) -> str:
    """The link that takes the customer to the platform to sign in. Afterwards, signed in or
    not, Zernio sends their browser back to redirect_url with the result added to it.

    headless (Facebook): Zernio doesn't show its own "which Page?" screen. It sends the
    browser back with step=select_page and a temporary token instead, and FIGGO shows the
    Pages itself (facebook_pages, choose_facebook_page), so the customer never sees Zernio."""
    if platform not in PLATFORMS:
        raise ValueError(f"not a platform we link: {platform!r}")
    params = {"profileId": profile_id, "redirect_url": redirect_url}
    if headless:
        params["headless"] = "true"
    got = _call("GET", f"/connect/{platform}", params=params)
    url = got.get("authUrl")
    if not url:
        raise ZernioError(0, "Zernio didn't send a sign-in link")
    return url


# --- Facebook's "which Page?" step, shown by FIGGO (headless) ------------------------------
# Zernio's docs (docs.zernio.com: connecting accounts; list and select Facebook Pages, read
# 25 Nov 2026) disagree on how these two calls are authorised: the guide sends only our API
# key; the reference says headless connections use X-Connect-Token (the connect_token the
# return address carries). We send both. The temporary token goes in a header, not the
# address, as the reference advises: addresses get written to request logs.

@dataclass(frozen=True)
class Page:
    """A Facebook Page the customer manages, as FIGGO's Page list shows it. Its own access
    token, which Zernio also sends, is deliberately not kept."""

    id: str
    name: str
    username: str = ""          # the Page's @name, if it has one
    category: str = ""          # e.g. "Real estate agent"


def _choice_headers(temp_token: str, connect_token: str | None) -> dict:
    headers = {"X-Temp-Token": temp_token}
    if connect_token:
        headers["X-Connect-Token"] = connect_token
    return headers


def facebook_pages(profile_id: str, temp_token: str, connect_token: str | None) -> list[Page]:
    """The Pages the customer can link, after a headless Facebook sign-in."""
    got = _call("GET", "/connect/facebook/select-page", params={"profileId": profile_id},
                headers=_choice_headers(temp_token, connect_token))
    pages = []
    for page in got.get("pages") or []:
        if not isinstance(page, dict) or not page.get("id") or not page.get("name"):
            continue                    # nothing we could show or send back
        pages.append(Page(id=str(page["id"]), name=str(page["name"]),
                          username=str(page.get("username") or ""),
                          category=str(page.get("category") or "")))
    return pages


def choose_facebook_page(profile_id: str, page_id: str, temp_token: str, user_profile: dict,
                         connect_token: str | None, redirect_url: str) -> str:
    """Link the Page the customer chose. Returns the new account's Zernio id. Zernio answers
    404 if the Page isn't one this sign-in can link."""
    got = _call("POST", "/connect/facebook/select-page",
                json={"profileId": profile_id, "pageId": page_id, "tempToken": temp_token,
                      "userProfile": user_profile, "redirect_url": redirect_url},
                headers=_choice_headers(temp_token, connect_token))
    account_id = (got.get("account") or {}).get("accountId")
    if not account_id:
        raise ZernioError(0, "Zernio linked the Page but didn't say its account id")
    return str(account_id)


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


# --- Publishing (prototype M6) ------------------------------------------------------------
# The four calls Kalam's live test of 22 Sep used (old:v1/docs/PUBLISHING.md): presign,
# upload, post with publishNow, and read the post back while it is processing.

def presign(filename: str, content_type: str, size: int) -> tuple[str, str]:
    """Where to upload a file for a post: (upload address, Zernio's public address for it)."""
    got = _call("POST", "/media/presign", json={"filename": filename, "contentType": content_type, "size": size})
    upload_url, public_url = got.get("uploadUrl"), got.get("publicUrl")
    if not upload_url or not public_url:
        raise ZernioError(0, "Zernio didn't send an upload address")
    return upload_url, public_url


def _put(url: str, data: bytes, content_type: str) -> httpx.Response:
    """The upload itself, to Zernio's storage. Deliberately NOT _send: our API key must never
    go to the storage address. Tests replace this with a fake."""
    return httpx.put(url, content=data, headers={"Content-Type": content_type}, timeout=60)


def upload(upload_url: str, data: bytes, content_type: str) -> None:
    try:
        response = _put(upload_url, data, content_type)
    except httpx.HTTPError as exc:
        raise ZernioError(0, f"could not upload to Zernio: {exc}") from exc
    if response.status_code >= 400:
        raise ZernioError(response.status_code, f"Zernio's storage refused the upload ({response.status_code})")


def create_post(body: dict, key: str) -> dict:
    """POST /v1/posts with our key, so a repeat within 24 hours returns the first post."""
    return _call("POST", "/posts", json=body, headers={"Idempotency-Key": key})


def get_post(post_id: str) -> dict:
    return _call("GET", f"/posts/{quote(post_id, safe='')}")

"""Zernio's account, inbox and analytics endpoints (publishing stays in publishing/zernio.py).

What CareTide uses Zernio for beyond posting:
- profiles and the OAuth connect link, so each business links its own Instagram, Facebook,
  WhatsApp and Google Business accounts (Zernio holds the platform tokens);
- the unified inbox, so the AI front desk can read and answer DMs;
- post analytics (views, reach, clicks...) for the client dashboard.

Every call is a plain httpx request with the API key; the transport is injectable so tests
run against canned responses. Writes are few and named: create_profile (gated by
ZERNIO_ALLOW_PROFILE_CREATE) and send_message (only via channels/zernio_inbox.py, which only
runs when MESSENGER=zernio).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass

import httpx

import config

log = logging.getLogger(__name__)

PLATFORM_TO_CHANNEL = {"instagram": "instagram_dm", "facebook": "facebook_dm", "whatsapp": "whatsapp"}
CHANNEL_TO_PLATFORM = {v: k for k, v in PLATFORM_TO_CHANNEL.items()}
# Zernio's names for the platforms a business can link from CareTide.
CONNECTABLE = ("instagram", "facebook", "whatsapp", "googlebusiness")


_test_transport: httpx.BaseTransport | None = None


def set_transport_for_tests(transport: httpx.BaseTransport | None) -> None:
    """Route every ZernioClient made after this through a fake transport (tests only)."""
    global _test_transport
    _test_transport = transport


class ZernioError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class Page:
    items: list[dict]
    next_cursor: str | None


def _friendly(status: int, body: str) -> str:
    if status == 401:
        return "Zernio rejected the API key."
    if status == 402:
        return "This feature isn't included in the current Zernio plan."
    if status == 403:
        return "The linked account hasn't granted this permission. Reconnect it and allow messaging and insights."
    if status == 404:
        return "Zernio couldn't find that account or conversation."
    if status == 429:
        return "Zernio is rate-limiting us; it'll retry shortly."
    return f"Zernio error {status}: {body[:200]}"


class ZernioClient:
    def __init__(self, api_key: str | None = None, base_url: str | None = None,
                 transport: httpx.BaseTransport | None = None, timeout: float = 20.0) -> None:
        self.api_key = api_key if api_key is not None else config.ZERNIO_API_KEY
        self.base = (base_url or config.ZERNIO_BASE_URL).rstrip("/")
        self._http = httpx.Client(transport=transport or _test_transport, timeout=timeout)

    @property
    def configured(self) -> bool:
        return bool(self.api_key)

    def _call(self, method: str, path: str, *, params: dict | None = None, json: dict | None = None,
              headers: dict | None = None) -> dict:
        if not self.api_key:
            raise ZernioError(0, "Zernio isn't configured on this server (ZERNIO_API_KEY).")
        r = self._http.request(method, f"{self.base}/v1{path}", params={k: v for k, v in (params or {}).items() if v is not None},
                               json=json, headers={"Authorization": f"Bearer {self.api_key}", **(headers or {})})
        if r.status_code >= 400:
            raise ZernioError(r.status_code, _friendly(r.status_code, r.text))
        return r.json() if r.content else {}

    # --- profiles and accounts --------------------------------------------------------------

    def profiles(self) -> list[dict]:
        return self._call("GET", "/profiles").get("profiles", [])

    def create_profile(self, name: str) -> dict:
        if not config.ZERNIO_ALLOW_PROFILE_CREATE:
            raise ZernioError(0, "Linking accounts isn't switched on for this server yet "
                                 "(ZERNIO_ALLOW_PROFILE_CREATE).")
        got = self._call("POST", "/profiles", json={"name": name[:80]})
        return got.get("profile", got)

    def accounts(self, profile_id: str | None = None) -> list[dict]:
        rows = self._call("GET", "/accounts", params={"profileId": profile_id}).get("accounts", [])
        if profile_id:
            rows = [a for a in rows if _profile_id(a) == profile_id]
        return rows

    def connect_url(self, platform: str, profile_id: str, redirect_url: str) -> str:
        got = self._call("GET", f"/connect/{platform}", params={"profileId": profile_id, "redirect_url": redirect_url})
        url = got.get("authUrl") or got.get("url")
        if not url:
            raise ZernioError(0, "Zernio didn't return a connect link.")
        return url

    # --- inbox --------------------------------------------------------------------------------

    def conversations(self, *, profile_id: str | None = None, platform: str | None = None,
                      cursor: str | None = None, limit: int = 50) -> Page:
        got = self._call("GET", "/inbox/conversations", params={"profileId": profile_id, "platform": platform,
                                                                 "cursor": cursor, "limit": limit})
        return Page(got.get("data", []), (got.get("pagination") or {}).get("nextCursor"))

    def messages(self, conversation_id: str, *, account_id: str, cursor: str | None = None,
                 limit: int = 100) -> Page:
        got = self._call("GET", f"/inbox/conversations/{conversation_id}/messages",
                         params={"accountId": account_id, "cursor": cursor, "limit": limit, "sortOrder": "asc"})
        return Page(got.get("messages", []), (got.get("pagination") or {}).get("nextCursor"))

    def send_message(self, conversation_id: str, *, account_id: str, text: str, idempotency_key: str) -> str | None:
        got = self._call("POST", f"/inbox/conversations/{conversation_id}/messages",
                         json={"accountId": account_id, "message": text},
                         headers={"Idempotency-Key": idempotency_key})
        return got.get("messageId") or (got.get("messageIds") or [None])[0]

    # --- analytics ----------------------------------------------------------------------------

    def post_analytics(self, post_id: str) -> dict:
        return self._call("GET", "/analytics", params={"postId": post_id})


def _profile_id(account: dict) -> str | None:
    p = account.get("profileId")
    return p.get("_id") if isinstance(p, dict) else p

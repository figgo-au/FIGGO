"""Zernio's analytics: read-only.

Every call here is a GET: it reads numbers and can never post, change or delete anything.
Follows the conventions of FIGG-4's zernio.py (same setting, address and `_send` shape) so
these calls can move into that file once it is on main.

Reply shapes were checked against the real service on 24 Oct 2026 (a read-only check with
the live key; sanitised copies are in tests/fixtures/zernio/). Facebook replies have not
been seen yet: no Facebook Page is connected.
"""

from __future__ import annotations

import logging
from datetime import date

import httpx

import config

log = logging.getLogger(__name__)

BASE_URL = "https://zernio.com/api/v1"
TIMEOUT_SECONDS = 20


class InsightsError(Exception):
    """Zernio couldn't give us numbers. `kind` says why, in terms the summary can act on:

    - "not_configured": no Zernio key on this server
    - "unauthorized": the key was refused (401/403)
    - "not_included": analytics aren't on this Zernio plan (402)
    - "rate_limited": too many requests just now (429)
    - "pending": Zernio is still fetching this post's numbers (202)
    - "failed": every platform failed for this post (424)
    - "unavailable": Zernio unreachable, slow, or failing on its side
    - "bad_reply": an answer we couldn't read
    """

    def __init__(self, kind: str, message: str) -> None:
        super().__init__(message)
        self.kind = kind


def is_configured() -> bool:
    # Read on every call, not at import, so a test or a late-loaded setting is seen.
    return bool(config.ZERNIO_API_KEY)


def _send(method: str, url: str, **kwargs) -> httpx.Response:
    """The one network call. Tests replace it with a fake Zernio."""
    return httpx.request(method, url, timeout=TIMEOUT_SECONDS,
                         headers={"Authorization": f"Bearer {config.ZERNIO_API_KEY}"}, **kwargs)


_KIND_BY_STATUS = {401: "unauthorized", 403: "unauthorized", 402: "not_included",
                   429: "rate_limited", 424: "failed"}


def _get(path: str, params: dict) -> dict:
    if not is_configured():
        raise InsightsError("not_configured", "no Zernio key on this server")
    params = {k: v for k, v in params.items() if v is not None}
    try:
        response = _send("GET", f"{BASE_URL}{path}", params=params)
    except httpx.HTTPError as exc:                       # network, DNS, timeout
        raise InsightsError("unavailable", f"could not reach Zernio: {exc}") from exc

    status = response.status_code
    if status == 202:
        raise InsightsError("pending", "Zernio is still fetching these numbers")
    if status >= 400:
        kind = _KIND_BY_STATUS.get(status, "unavailable" if status >= 500 else "bad_reply")
        # Zernio's wording goes to the log only; the summary decides what people read.
        log.warning("Zernio analytics %s answered %s: %s", path, status, response.text[:300])
        raise InsightsError(kind, f"Zernio answered {status}")
    try:
        body = response.json()
    except ValueError as exc:
        raise InsightsError("bad_reply", "Zernio sent an answer we couldn't read") from exc
    if not isinstance(body, dict):
        raise InsightsError("bad_reply", "Zernio's answer was not an object")
    return body


def posts(platform: str, account_id: str, since: date, until: date | None = None, *,
          page: int = 1, limit: int = 50) -> dict:
    """Published posts on one linked account, newest first, with their numbers.
    The reply's posts are in body["posts"], each with a "platforms" list.

    `since` and `until` (none: up to now) are Zernio's dates. It honours toDate (checked
    18 Nov 2026: 9 of 16 posts with an end date, none after it; "endDate" is ignored), and
    refuses a fromDate more than a year back."""
    return _get("/analytics", {"platform": platform, "accountId": account_id,
                               "fromDate": since.isoformat(),
                               "toDate": until.isoformat() if until else None,
                               "page": page, "limit": limit, "sortBy": "date", "order": "desc"})


def post(post_id: str) -> dict:
    """One post's numbers, per platform in body["platformAnalytics"]."""
    return _get("/analytics", {"postId": post_id})


def instagram_account(account_id: str, since: date, until: date) -> dict:
    """Account-wide numbers for an Instagram account (reach, views...) over a period of at
    most 90 days (Zernio refuses longer: toDate - fromDate at most 89; checked 18 Nov 2026)."""
    return _get("/analytics/instagram/account-insights",
                {"accountId": account_id, "fromDate": since.isoformat(), "toDate": until.isoformat()})


def facebook_page(account_id: str, since: date, until: date) -> dict:
    """Page-wide numbers for a Facebook Page over a period of at most 89 days (Zernio refuses
    longer: toDate - fromDate at most 88; checked 18 Nov 2026). Shape seen from the real
    service on 29 Oct."""
    return _get("/analytics/facebook/page-insights",
                {"accountId": account_id, "fromDate": since.isoformat(), "toDate": until.isoformat()})

"""Linked accounts: which Instagram, Facebook, WhatsApp, Google Business and Google Ads
accounts a business has connected, and how each is used (posting, inbox, auto-reply).

Social accounts link through Zernio: each business gets its own Zernio profile, and the
platform's OAuth screen is Zernio's (they hold and refresh the tokens -- docs/PUBLISHING.md
"what is theirs"). We keep one channel_connections row per business and platform.

"Test mode" links nothing: it lets an owner see how a channel will work, with the inbox
simulator, before the real account is linked. It never sends anything anywhere.
"""

from __future__ import annotations

import config
from core import clock
from crm.repo import Conflict, Repo
from crm.tables import CONNECTIONS
from integrations.zernio_api import ZernioClient, ZernioError

# What the Connections screen offers, in order.
CATALOG = [
    {"platform": "instagram", "provider": "zernio", "label": "Instagram", "uses": ["posts", "reels", "stories", "dms", "insights"]},
    {"platform": "facebook", "provider": "zernio", "label": "Facebook", "uses": ["posts", "dms", "insights"]},
    {"platform": "whatsapp", "provider": "zernio", "label": "WhatsApp", "uses": ["dms"]},
    {"platform": "googlebusiness", "provider": "zernio", "label": "Google Business Profile", "uses": ["posts", "reviews"]},
    {"platform": "google_ads", "provider": "google_ads", "label": "Google Ads", "uses": ["ads", "conversions"]},
]
ZERNIO_TO_POST_PLATFORM = {"instagram": "instagram", "facebook": "facebook", "googlebusiness": "google_business"}


def _row(repo: Repo, provider: str, platform: str) -> dict | None:
    rows = repo.list(CONNECTIONS, {"provider": provider, "platform": platform}, limit=1)
    return rows[0] if rows else None


def overview(repo: Repo) -> list[dict]:
    """Every connectable platform, with this business's state for it."""
    out = []
    for item in CATALOG:
        row = _row(repo, item["provider"], item["platform"])
        status = row["status"] if row else "not_connected"
        available, why = availability(item["provider"])
        out.append({**item, "connection": row, "status": status, "available": available, "unavailable_reason": why})
    return out


def availability(provider: str) -> tuple[bool, str]:
    if provider == "zernio":
        if not config.ZERNIO_API_KEY:
            return False, "Social accounts link through Zernio, which isn't configured on this server."
        return True, ""
    if provider == "google_ads":
        if not (config.GOOGLE_ADS_DEVELOPER_TOKEN and config.GOOGLE_OAUTH_CLIENT_ID):
            return False, ("Google Ads needs a Google Ads developer token and an OAuth client before accounts can be "
                           "linked. Ad clicks are already tracked: every CareTide link records gclid and UTM tags.")
        return True, ""
    return False, "Not available."


def profile_id(repo: Repo) -> str | None:
    """This business's Zernio profile, if it has one yet."""
    for row in repo.list(CONNECTIONS, {"provider": "zernio"}, limit=20):
        if row.get("external_profile_id"):
            return row["external_profile_id"]
    return None


def ensure_profile(repo: Repo, business_name: str, client: ZernioClient | None = None) -> str:
    existing = profile_id(repo)
    if existing:
        return existing
    client = client or ZernioClient()
    created = client.create_profile(f"{business_name} ({repo.business_id})")
    pid = created.get("_id") or created.get("id")
    if not pid:
        raise ZernioError(0, "Zernio didn't return a profile id.")
    return pid


def upsert(repo: Repo, provider: str, platform: str, **fields) -> dict:
    row = _row(repo, provider, platform)
    if row is None:
        try:
            return repo.insert(CONNECTIONS, {"provider": provider, "platform": platform, **fields})
        except Conflict:
            row = _row(repo, provider, platform)
    return repo.update(CONNECTIONS, row["id"], **fields)


def start_link(repo: Repo, platform: str, *, business_name: str, redirect_url: str,
               client: ZernioClient | None = None) -> str:
    """The URL that sends the owner to the platform's sign-in, by way of Zernio."""
    if platform not in {c["platform"] for c in CATALOG if c["provider"] == "zernio"}:
        raise ValueError(f"{platform} isn't linked through Zernio")
    client = client or ZernioClient()
    pid = ensure_profile(repo, business_name, client)
    upsert(repo, "zernio", platform, status="pending", mode="live", external_profile_id=pid, last_error=None)
    return client.connect_url(platform, pid, redirect_url)


def refresh(repo: Repo, client: ZernioClient | None = None) -> list[dict]:
    """Ask Zernio which accounts are now linked to this business's profile and record them."""
    pid = profile_id(repo)
    if not pid:
        return []
    client = client or ZernioClient()
    accounts = client.accounts(pid)
    by_platform: dict[str, dict] = {}
    for a in accounts:
        if a.get("isActive") is False:
            continue
        by_platform.setdefault(a.get("platform"), a)
    changed = []
    for platform, acc in by_platform.items():
        if platform not in {c["platform"] for c in CATALOG}:
            continue
        row = _row(repo, "zernio", platform)
        is_new = row is None or row["status"] != "connected"
        changed.append(upsert(repo, "zernio", platform, status="connected", mode="live", external_profile_id=pid,
                              external_account_id=str(acc.get("_id")), handle=acc.get("username") or acc.get("displayName"),
                              inbox_enabled=(row or {}).get("inbox_enabled", True) if not is_new else platform in ("instagram", "facebook", "whatsapp"),
                              meta={"permissions": acc.get("permissions") or [], "connected_at": clock.iso(clock.now_utc())},
                              last_error=None))
    return changed


def enable_test_mode(repo: Repo, platform: str) -> dict:
    return upsert(repo, "zernio" if platform != "google_ads" else "google_ads", platform, status="connected",
                  mode="test", handle="Test mode", inbox_enabled=True, auto_reply=True, last_error=None)


def live_accounts(repo: Repo) -> dict[str, dict]:
    """Zernio accounts this business has really linked, keyed by Zernio platform name, in the
    shape the publisher expects."""
    out = {}
    for row in repo.list(CONNECTIONS, {"provider": "zernio", "status": "connected", "mode": "live"}, limit=20):
        if row.get("external_account_id"):
            out[row["platform"]] = {"_id": row["external_account_id"], "username": row.get("handle"), "platform": row["platform"]}
    return out

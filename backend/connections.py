"""Linked social accounts (FIGG-4): Instagram, and Facebook Pages since M4.

How linking works, the same for both platforms:
1. start: make sure the business has a Zernio profile (its folder at Zernio, shared by all
   its platforms), mark the platform's row "pending", and hand back the link to the
   platform's sign-in.
2. The customer signs in on the platform's own page (for Facebook, Zernio's own page then
   asks which Page). Zernio then sends their browser back to our callback, with the result
   added to the address.
3. finish: if it didn't work, record why. Otherwise ask Zernio what is now linked in this
   business's profile, and record it. We never take the address's word for it: anyone can
   type an address.
4. disconnect: unlink the account at Zernio, then mark the row "disconnected".

One row per business and platform in figgo.channel_connections (migrations/002). Its status:
- not_linked    nothing linked yet (also what a business with no row is shown)
- pending       sent to the platform, not back yet (or they closed the tab there)
- connected     linked: FIGGO can post to it
- error         the last try didn't work; last_error says why, for the customer
- disconnected  the customer unlinked it

Carried over from the old branch's crm/connections.py, with three fixes: coming back with
nothing linked is an error (the prototype said "linked"); the platform's error codes become
our own sentences (the prototype showed whatever the address said); and disconnect unlinks
the account at Zernio too (the prototype only changed its row).

Made safer for the prototype (M3, 24 Nov 2026):
- FIGGO's own one-time token on the way back. start puts a random token in the return
  address and keeps only its SHA-256; finish accepts the return only with that token, once,
  within LINK_MINUTES. A copied, replayed or forged return address changes nothing.
- A link left pending (the customer closed the tab) expires after LINK_MINUTES.
- Zernio's "code_already_redeemed" isn't a failure (Zernio's docs): what's linked is
  checked, as on any return.
- One account, one FIGGO business: a second business is told it is linked elsewhere, and
  the database refuses it too (migrations/006).
- Creating a business's Zernio profile is a real change in a shared Zernio account, so it
  needs ZERNIO_ALLOW_PROFILE_CREATE=1 (config.py).

Facebook Pages (M4, 25 Nov 2026): the same steps; the business's Zernio profile is kept on
the business (migrations/007) so both platforms share it; a Page is shown by its name.
"""

from __future__ import annotations

import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import psycopg

import config
import db
import zernio

log = logging.getLogger(__name__)

PLATFORMS = zernio.PLATFORMS                     # ("instagram", "facebook")
NAMES = {"instagram": "Instagram", "facebook": "Facebook"}
LINK_MINUTES = 30
# Zernio refuses a return address longer than this once encoded (docs: get connect URL).
MAX_RETURN_ADDRESS = 258


class ProfileCreationOff(Exception):
    """This server isn't allowed to create Zernio profiles (ZERNIO_ALLOW_PROFILE_CREATE)."""


# What the customer reads when something goes wrong. Fixed sentences: nothing from the
# callback's address is ever shown as given. {name} is the platform's name.
_MESSAGES = {
    "denied": ("You didn't give FIGGO permission on {name}, so nothing was linked. Try again, "
               "and allow access when {name} asks."),
    "failed": {
        "instagram": ("Linking Instagram didn't finish. Check that the account is a professional "
                      "account (Business or Creator), then try again."),
        "facebook": ("Linking Facebook didn't finish. Check that you manage the Page you chose, "
                     "then try again."),
    },
    "no_pages": ("Your Facebook account doesn't manage any Pages, so there was nothing to link. "
                 "Create a Page, or ask its admin to add you, then try again."),
    "nothing_linked": "You came back from {name}, but no account was linked. Please try again.",
    "unreachable": "We couldn't reach {name} linking just now. Please try again in a minute.",
    # Zernio refused for billing reasons (402): FIGGO's problem, not the customer's.
    "plan_limit": ("Linking more accounts isn't available on FIGGO's current plan just now. "
                   "We've been told, and are sorting it out."),
    "expired": "Linking {name} took too long, so nothing was linked. Please try again.",
    "elsewhere": ("That {name} account is already linked to another FIGGO business. Unlink it "
                  "there first, or link a different account."),
}


def message(kind: str, platform: str) -> str:
    text = _MESSAGES[kind]
    if isinstance(text, dict):
        text = text[platform]
    return text.format(name=NAMES[platform])


def message_for(exc: zernio.ZernioError, platform: str) -> str:
    """The sentence for a Zernio failure: its plan limit (402), or unreachable."""
    return message("plan_limit" if exc.status == 402 else "unreachable", platform)


# Instagram's sentences, by their earlier names.
DENIED, FAILED = message("denied", "instagram"), message("failed", "instagram")
NOTHING_LINKED, UNREACHABLE = message("nothing_linked", "instagram"), message("unreachable", "instagram")
EXPIRED, ELSEWHERE = message("expired", "instagram"), message("elsewhere", "instagram")
PLAN_LIMIT = message("plan_limit", "instagram")

# A business with no row yet.
NEW = {"status": "not_linked", "zernio_profile_id": None, "zernio_account_id": None,
       "handle": None, "last_error": None, "connect_token_hash": None, "connect_started_at": None}

_COLUMNS = ("status, zernio_profile_id, zernio_account_id, handle, last_error,"
            " connect_token_hash, connect_started_at")


# --- Storage ------------------------------------------------------------------------------
# The only code that reads or writes figgo.channel_connections (and the business's Zernio
# profile). Tests replace these with a fake table.

def _load(business_id: str, platform: str) -> dict | None:
    """This business's row for the platform, or None if it has none yet."""
    with db.connection() as conn:
        return conn.execute(
            f"SELECT {_COLUMNS} FROM figgo.channel_connections"
            " WHERE business_id = %s AND platform = %s",
            (business_id, platform)).fetchone()


def _save(business_id: str, platform: str, row: dict) -> dict:
    """Write this business's row for the platform (creating it the first time). Returns it.
    Raises psycopg's UniqueViolation if the account is connected to another business."""
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.channel_connections (business_id, platform, status, zernio_profile_id,"
            " zernio_account_id, handle, last_error, connect_token_hash, connect_started_at)"
            " VALUES (%(business_id)s, %(platform)s, %(status)s, %(zernio_profile_id)s,"
            " %(zernio_account_id)s, %(handle)s, %(last_error)s, %(connect_token_hash)s,"
            " %(connect_started_at)s)"
            " ON CONFLICT (business_id, platform) DO UPDATE SET status = EXCLUDED.status,"
            " zernio_profile_id = EXCLUDED.zernio_profile_id,"
            " zernio_account_id = EXCLUDED.zernio_account_id, handle = EXCLUDED.handle,"
            " last_error = EXCLUDED.last_error, connect_token_hash = EXCLUDED.connect_token_hash,"
            " connect_started_at = EXCLUDED.connect_started_at, updated_at = now()"
            f" RETURNING {_COLUMNS}",
            {**NEW, **row, "business_id": business_id, "platform": platform}).fetchone()


def _linked_elsewhere(business_id: str, platform: str, account_id: str) -> bool:
    """Whether another business has this account connected."""
    with db.connection() as conn:
        return conn.execute(
            "SELECT 1 FROM figgo.channel_connections WHERE platform = %s"
            " AND zernio_account_id = %s AND status = 'connected' AND business_id <> %s",
            (platform, account_id, business_id)).fetchone() is not None


def _business_profile(business_id: str) -> str | None:
    """The business's Zernio profile (migrations/007), or None before its first link."""
    with db.connection() as conn:
        row = conn.execute("SELECT zernio_profile_id FROM figgo.businesses WHERE id = %s",
                           (business_id,)).fetchone()
    return row["zernio_profile_id"] if row else None


def _set_business_profile(business_id: str, profile_id: str) -> None:
    with db.connection() as conn:
        conn.execute("UPDATE figgo.businesses SET zernio_profile_id = %s WHERE id = %s",
                     (profile_id, business_id))


def accounts_for(business_id: str) -> dict[str, dict]:
    """The business's connected accounts, by platform: {"instagram": {"zernio_account_id":
    ..., "handle": ...}}. Only connected ones. For publishing and insights, which must only
    ever use the accounts of the business making the request (prototype plan, contract 1)."""
    with db.connection() as conn:
        rows = conn.execute(
            "SELECT platform, zernio_account_id, handle FROM figgo.channel_connections"
            " WHERE business_id = %s AND status = 'connected' AND zernio_account_id IS NOT NULL",
            (business_id,)).fetchall()
    return {r["platform"]: {"zernio_account_id": r["zernio_account_id"], "handle": r["handle"]}
            for r in rows}


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now() -> datetime:
    """The time now. A function so tests can move the clock."""
    return datetime.now(timezone.utc)


def _expired(row: dict) -> bool:
    started = row.get("connect_started_at")
    # A pending link from before these checks has no start time: treat it as expired.
    return started is None or _now() - started > timedelta(minutes=LINK_MINUTES)


def _check(platform: str) -> None:
    if platform not in PLATFORMS:
        raise ValueError(f"not a platform we link: {platform!r}")


# --- Linking ------------------------------------------------------------------------------

def status(business_id: str, platform: str) -> dict:
    """What the Connections page shows: the status, the name shown (an @handle, or a
    Facebook Page's name) and the last error. A pending link past its time shows as
    expired."""
    _check(platform)
    row = _load(business_id, platform) or NEW
    if row["status"] == "pending" and _expired(row):
        return _shown({**row, "status": "error", "last_error": message("expired", platform)})
    return _shown(row)


def instagram(business_id: str) -> dict:
    return status(business_id, "instagram")


def start(business_id: str, platform: str, callback_url: str) -> str:
    """Begin linking. Returns the platform's sign-in link to send the customer to. Raises
    ZernioError if Zernio refuses or can't be reached (the row then says why), or
    ProfileCreationOff if the business has no Zernio profile yet and this server may not
    create one."""
    _check(platform)
    row = {**NEW, **(_load(business_id, platform) or {})}
    # The business's profile; before migrations/007 it lived on the Instagram row.
    stored = _business_profile(business_id)
    profile_id = stored or row["zernio_profile_id"] \
        or (_load(business_id, "instagram") or {}).get("zernio_profile_id")
    if not profile_id and not config.ZERNIO_ALLOW_PROFILE_CREATE:
        raise ProfileCreationOff
    token = secrets.token_urlsafe(24)
    return_address = f"{callback_url}?state={token}"
    if len(quote(return_address, safe="")) > MAX_RETURN_ADDRESS:
        raise ValueError(f"the return address is too long for Zernio ({callback_url!r}): check APP_URL")
    try:
        if not profile_id:
            # Zernio refuses a name it already has, and the business id is unique.
            profile_id = zernio.create_profile(f"FIGGO {business_id}", business_id)
        if stored != profile_id:
            # Saved at once (new, or moved from the Instagram row): a second profile for the
            # same business would split its accounts.
            _set_business_profile(business_id, profile_id)
        row = {**row, "zernio_profile_id": profile_id}
        url = zernio.sign_in_url(platform, profile_id, return_address)
    except zernio.ZernioError as exc:
        _save(business_id, platform, {**row, "status": "error", "last_error": message_for(exc, platform)})
        raise
    _save(business_id, platform, {**row, "status": "pending", "last_error": None,
                                  "connect_token_hash": _hash(token), "connect_started_at": _now()})
    return url


def finish(business_id: str, platform: str, *, state: str | None, error: str | None,
           account_id: str | None) -> dict:
    """The customer is back from the platform. `state` is the token start put in the return
    address; `error` is Zernio's code if it didn't work; `account_id` is the account Zernio
    says was linked. Records the result."""
    _check(platform)
    row = _load(business_id, platform)
    if row is None or row["status"] != "pending":
        # Not waiting for the platform (an old, copied or forged link): nothing to finish.
        # Without this, opening a made-up link could mark a linked account as failed.
        return status(business_id, platform)
    row = {**NEW, **row}
    if not state or not row["connect_token_hash"] or not hmac.compare_digest(_hash(state), row["connect_token_hash"]):
        # Not the return this link is waiting for: change nothing.
        log.warning("%s return for %s without its token: ignored", NAMES[platform], business_id)
        return status(business_id, platform)
    row = {**row, "connect_token_hash": None}         # used once

    def failed(kind: str) -> dict:
        return _shown(_save(business_id, platform, {**row, "status": "error", "last_error": message(kind, platform)}))

    if _expired(row):
        return failed("expired")
    if error and error != "code_already_redeemed":
        log.info("%s linking for %s came back with %r", NAMES[platform], business_id, error)
        # Zernio's list of codes is "not exhaustive", so anything else gets the general one.
        if error == "oauth_denied":
            return failed("denied")
        if error == "no_facebook_pages" and platform == "facebook":
            return failed("no_pages")
        return failed("failed")
    try:
        found = zernio.accounts(row["zernio_profile_id"], platform)
    except zernio.ZernioError as exc:
        return _shown(_save(business_id, platform, {**row, "status": "error",
                                                    "last_error": message_for(exc, platform)}))
    if not found:
        return failed("nothing_linked")
    # Prefer the account the address names, but only if it really is in this profile.
    linked = next((a for a in found if a.id == account_id), found[0])
    if _linked_elsewhere(business_id, platform, linked.id):
        return failed("elsewhere")
    # A Facebook Page is known by its name; an Instagram account by its handle.
    shown_as = (linked.display_name or linked.username) if platform == "facebook" else linked.username
    try:
        return _shown(_save(business_id, platform, {**row, "status": "connected", "zernio_account_id": linked.id,
                                                    "handle": shown_as, "last_error": None}))
    except psycopg.errors.UniqueViolation:
        # Another business linked it in the moment since the check above (migrations/006).
        return failed("elsewhere")


def disconnect(business_id: str, platform: str) -> dict:
    """Unlink the business's account on the platform, at Zernio and here. Raises
    ZernioError if Zernio can't be reached; the account then stays linked, and the page
    says so."""
    _check(platform)
    row = _load(business_id, platform)
    if row is None or row["status"] != "connected":
        return status(business_id, platform)       # nothing linked, nothing to undo
    row = {**NEW, **row}
    try:
        zernio.disconnect(row["zernio_account_id"])
    except zernio.ZernioError as exc:
        if exc.status != 404:                      # 404: Zernio no longer has it. Fine.
            raise
    # The name stays, so the page can say which account was disconnected.
    return _shown(_save(business_id, platform, {**row, "status": "disconnected",
                                                "zernio_account_id": None, "last_error": None}))


def _shown(row: dict) -> dict:
    # Only what the page needs. The Zernio ids stay on the server.
    return {"status": row["status"], "handle": row["handle"], "error": row["last_error"]}

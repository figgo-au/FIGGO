"""Linked social accounts (FIGG-4): Instagram only, for now.

How linking works:
1. start: make sure the business has a Zernio profile (its folder at Zernio), mark the
   row "pending", and hand back the link to Instagram's sign-in.
2. The customer signs in on Instagram's own page. Zernio then sends their browser back to
   our callback, with the result added to the address.
3. finish: if Instagram said no, record why. Otherwise ask Zernio what is now linked in
   this business's profile, and record it. We never take the address's word for it:
   anyone can type an address.
4. disconnect: unlink the account at Zernio, then mark the row "disconnected".

One row per business and platform in figgo.channel_connections (migrations/002). Its status:
- not_linked    nothing linked yet (also what a business with no row is shown)
- pending       sent to Instagram, not back yet (or they closed the tab there)
- connected     linked: FIGGO can post to it
- error         the last try didn't work; last_error says why, for the customer
- disconnected  the customer unlinked it

Carried over from the old branch's crm/connections.py, Instagram only, with three fixes:
coming back with nothing linked is an error (the prototype said "linked"); Instagram's
error codes become our own sentences (the prototype showed whatever the address said);
and disconnect unlinks the account at Zernio too (the prototype only changed its row).

Made safer for the prototype (M3, 24 Nov 2026):
- FIGGO's own one-time token on the way back. start puts a random token in the return
  address and keeps only its SHA-256; finish accepts the return only with that token, once,
  within LINK_MINUTES. A copied, replayed or forged return address changes nothing.
- A link left pending (the customer closed the tab at Instagram) expires after LINK_MINUTES.
- Zernio's "code_already_redeemed" isn't a failure (Zernio's docs): what's linked is
  checked, as on any return.
- One Instagram account, one FIGGO business: a second business is told it is linked
  elsewhere, and the database refuses it too (migrations/006).
- Creating a business's Zernio profile is a real change in a shared Zernio account, so it
  needs ZERNIO_ALLOW_PROFILE_CREATE=1 (config.py).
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

LINK_MINUTES = 30
# Zernio refuses a return address longer than this once encoded (docs: get connect URL).
MAX_RETURN_ADDRESS = 258


class ProfileCreationOff(Exception):
    """This server isn't allowed to create Zernio profiles (ZERNIO_ALLOW_PROFILE_CREATE)."""

# What the customer reads when something goes wrong. Fixed sentences: nothing from the
# callback's address is ever shown as given.
DENIED = ("You didn't give FIGGO permission on Instagram, so nothing was linked. Try "
          "again, and allow access when Instagram asks.")
FAILED = ("Linking Instagram didn't finish. Check that the account is a professional "
          "account (Business or Creator), then try again.")
NOTHING_LINKED = "You came back from Instagram, but no account was linked. Please try again."
UNREACHABLE = "We couldn't reach Instagram linking just now. Please try again in a minute."
EXPIRED = "Linking Instagram took too long, so nothing was linked. Please try again."
ELSEWHERE = ("That Instagram account is already linked to another FIGGO business. Unlink it "
             "there first, or link a different account.")

# A business with no row yet.
NEW = {"status": "not_linked", "zernio_profile_id": None, "zernio_account_id": None,
       "handle": None, "last_error": None, "connect_token_hash": None, "connect_started_at": None}

_COLUMNS = ("status, zernio_profile_id, zernio_account_id, handle, last_error,"
            " connect_token_hash, connect_started_at")


# --- Storage ------------------------------------------------------------------------------
# The only code that reads or writes figgo.channel_connections. Tests replace these with a
# fake table.

def _load(business_id: str) -> dict | None:
    """This business's Instagram row, or None if it has none yet."""
    with db.connection() as conn:
        return conn.execute(
            f"SELECT {_COLUMNS} FROM figgo.channel_connections"
            " WHERE business_id = %s AND platform = 'instagram'",
            (business_id,)).fetchone()


def _save(business_id: str, row: dict) -> dict:
    """Write this business's Instagram row (creating it the first time). Returns it.
    Raises psycopg's UniqueViolation if the account is connected to another business."""
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.channel_connections (business_id, platform, status, zernio_profile_id,"
            " zernio_account_id, handle, last_error, connect_token_hash, connect_started_at)"
            " VALUES (%(business_id)s, 'instagram', %(status)s, %(zernio_profile_id)s,"
            " %(zernio_account_id)s, %(handle)s, %(last_error)s, %(connect_token_hash)s,"
            " %(connect_started_at)s)"
            " ON CONFLICT (business_id, platform) DO UPDATE SET status = EXCLUDED.status,"
            " zernio_profile_id = EXCLUDED.zernio_profile_id,"
            " zernio_account_id = EXCLUDED.zernio_account_id, handle = EXCLUDED.handle,"
            " last_error = EXCLUDED.last_error, connect_token_hash = EXCLUDED.connect_token_hash,"
            " connect_started_at = EXCLUDED.connect_started_at, updated_at = now()"
            f" RETURNING {_COLUMNS}",
            {**NEW, **row, "business_id": business_id}).fetchone()


def _linked_elsewhere(business_id: str, account_id: str) -> bool:
    """Whether another business has this Instagram account connected."""
    with db.connection() as conn:
        return conn.execute(
            "SELECT 1 FROM figgo.channel_connections WHERE platform = 'instagram'"
            " AND zernio_account_id = %s AND status = 'connected' AND business_id <> %s",
            (account_id, business_id)).fetchone() is not None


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


# --- Linking ------------------------------------------------------------------------------

def instagram(business_id: str) -> dict:
    """What the Connections page shows: the status, the @handle and the last error. A
    pending link past its time shows as expired."""
    row = _load(business_id) or NEW
    if row["status"] == "pending" and _expired(row):
        return _shown({**row, "status": "error", "last_error": EXPIRED})
    return _shown(row)


def start(business_id: str, callback_url: str) -> str:
    """Begin linking. Returns the Instagram sign-in link to send the customer to. Raises
    ZernioError if Zernio can't be reached (the row then says so), or ProfileCreationOff if
    the business has no Zernio profile yet and this server may not create one."""
    row = {**NEW, **(_load(business_id) or {})}
    if not row["zernio_profile_id"] and not config.ZERNIO_ALLOW_PROFILE_CREATE:
        raise ProfileCreationOff
    token = secrets.token_urlsafe(24)
    return_address = f"{callback_url}?state={token}"
    if len(quote(return_address, safe="")) > MAX_RETURN_ADDRESS:
        raise ValueError(f"the return address is too long for Zernio ({callback_url!r}): check APP_URL")
    try:
        if not row["zernio_profile_id"]:
            # Zernio refuses a name it already has, and the business id is unique.
            profile_id = zernio.create_profile(f"FIGGO {business_id}", business_id)
            # Saved at once: a second profile for the same business would split its accounts.
            row = _save(business_id, {**row, "zernio_profile_id": profile_id})
        url = zernio.instagram_sign_in_url(row["zernio_profile_id"], return_address)
    except zernio.ZernioError:
        _save(business_id, {**row, "status": "error", "last_error": UNREACHABLE})
        raise
    _save(business_id, {**row, "status": "pending", "last_error": None,
                        "connect_token_hash": _hash(token), "connect_started_at": _now()})
    return url


def finish(business_id: str, *, state: str | None, error: str | None,
           account_id: str | None) -> dict:
    """The customer is back from Instagram. `state` is the token start put in the return
    address; `error` is Zernio's code if it didn't work; `account_id` is the account Zernio
    says was linked. Records the result."""
    row = _load(business_id)
    if row is None or row["status"] != "pending":
        # Not waiting for Instagram (an old, copied or forged link): nothing to finish.
        # Without this, opening a made-up link could mark a linked account as failed.
        return instagram(business_id)
    row = {**NEW, **row}
    if not state or not row["connect_token_hash"] or not hmac.compare_digest(_hash(state), row["connect_token_hash"]):
        # Not the return this link is waiting for: change nothing.
        log.warning("Instagram return for %s without its token: ignored", business_id)
        return instagram(business_id)
    row = {**row, "connect_token_hash": None}         # used once
    if _expired(row):
        return _shown(_save(business_id, {**row, "status": "error", "last_error": EXPIRED}))
    if error and error != "code_already_redeemed":
        log.info("Instagram linking for %s came back with %r", business_id, error)
        # Zernio's list of codes is "not exhaustive", so anything else gets the general one.
        why = DENIED if error == "oauth_denied" else FAILED
        return _shown(_save(business_id, {**row, "status": "error", "last_error": why}))
    try:
        accounts = zernio.instagram_accounts(row["zernio_profile_id"])
    except zernio.ZernioError:
        return _shown(_save(business_id, {**row, "status": "error", "last_error": UNREACHABLE}))
    if not accounts:
        return _shown(_save(business_id, {**row, "status": "error", "last_error": NOTHING_LINKED}))
    # Prefer the account the address names, but only if it really is in this profile.
    linked = next((a for a in accounts if a.id == account_id), accounts[0])
    if _linked_elsewhere(business_id, linked.id):
        return _shown(_save(business_id, {**row, "status": "error", "last_error": ELSEWHERE}))
    try:
        return _shown(_save(business_id, {**row, "status": "connected", "zernio_account_id": linked.id,
                                          "handle": linked.username, "last_error": None}))
    except psycopg.errors.UniqueViolation:
        # Another business linked it in the moment since the check above (migrations/006).
        return _shown(_save(business_id, {**row, "status": "error", "last_error": ELSEWHERE}))


def disconnect(business_id: str) -> dict:
    """Unlink the business's Instagram, at Zernio and here. Raises ZernioError if Zernio
    can't be reached; the account then stays linked, and the page says so."""
    row = _load(business_id)
    if row is None or row["status"] != "connected":
        return instagram(business_id)              # nothing linked, nothing to undo
    row = {**NEW, **row}
    try:
        zernio.disconnect(row["zernio_account_id"])
    except zernio.ZernioError as exc:
        if exc.status != 404:                      # 404: Zernio no longer has it. Fine.
            raise
    # The handle stays, so the page can say which account was disconnected.
    return _shown(_save(business_id, {**row, "status": "disconnected",
                                      "zernio_account_id": None, "last_error": None}))


def _shown(row: dict) -> dict:
    # Only what the page needs. The Zernio ids stay on the server.
    return {"status": row["status"], "handle": row["handle"], "error": row["last_error"]}

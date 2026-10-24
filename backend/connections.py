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
"""

from __future__ import annotations

import logging

import db
import zernio

log = logging.getLogger(__name__)

# What the customer reads when something goes wrong. Fixed sentences: nothing from the
# callback's address is ever shown as given.
DENIED = ("You didn't give FIGGO permission on Instagram, so nothing was linked. Try "
          "again, and allow access when Instagram asks.")
FAILED = ("Linking Instagram didn't finish. Check that the account is a professional "
          "account (Business or Creator), then try again.")
NOTHING_LINKED = "You came back from Instagram, but no account was linked. Please try again."
UNREACHABLE = "We couldn't reach Instagram linking just now. Please try again in a minute."

# A business with no row yet.
NEW = {"status": "not_linked", "zernio_profile_id": None, "zernio_account_id": None,
       "handle": None, "last_error": None}


# --- Storage ------------------------------------------------------------------------------
# The only code that reads or writes figgo.channel_connections. Tests replace these two with a
# fake table.

def _load(business_id: str) -> dict | None:
    """This business's Instagram row, or None if it has none yet."""
    with db.connection() as conn:
        return conn.execute(
            "SELECT status, zernio_profile_id, zernio_account_id, handle, last_error"
            " FROM figgo.channel_connections WHERE business_id = %s AND platform = 'instagram'",
            (business_id,)).fetchone()


def _save(business_id: str, row: dict) -> dict:
    """Write this business's Instagram row (creating it the first time). Returns it."""
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.channel_connections (business_id, platform, status, zernio_profile_id,"
            " zernio_account_id, handle, last_error)"
            " VALUES (%(business_id)s, 'instagram', %(status)s, %(zernio_profile_id)s,"
            " %(zernio_account_id)s, %(handle)s, %(last_error)s)"
            " ON CONFLICT (business_id, platform) DO UPDATE SET status = EXCLUDED.status,"
            " zernio_profile_id = EXCLUDED.zernio_profile_id,"
            " zernio_account_id = EXCLUDED.zernio_account_id, handle = EXCLUDED.handle,"
            " last_error = EXCLUDED.last_error, updated_at = now()"
            " RETURNING status, zernio_profile_id, zernio_account_id, handle, last_error",
            {**row, "business_id": business_id}).fetchone()


# --- Linking ------------------------------------------------------------------------------

def instagram(business_id: str) -> dict:
    """What the Connections page shows: the status, the @handle and the last error."""
    return _shown(_load(business_id) or NEW)


def start(business_id: str, redirect_url: str) -> str:
    """Begin linking. Returns the Instagram sign-in link to send the customer to. Raises
    ZernioError if Zernio can't be reached (the row then says so)."""
    row = _load(business_id) or NEW
    try:
        if not row["zernio_profile_id"]:
            # Zernio refuses a name it already has, and the business id is unique.
            profile_id = zernio.create_profile(f"FIGGO {business_id}")
            # Saved at once: a second profile for the same business would split its accounts.
            row = _save(business_id, {**row, "zernio_profile_id": profile_id})
        url = zernio.instagram_sign_in_url(row["zernio_profile_id"], redirect_url)
    except zernio.ZernioError:
        _save(business_id, {**row, "status": "error", "last_error": UNREACHABLE})
        raise
    _save(business_id, {**row, "status": "pending", "last_error": None})
    return url


def finish(business_id: str, *, error: str | None, account_id: str | None) -> dict:
    """The customer is back from Instagram. `error` is Zernio's code if it didn't work;
    `account_id` is the account Zernio says was linked. Records the result."""
    row = _load(business_id)
    if row is None or row["status"] != "pending":
        # Not waiting for Instagram (an old, copied or forged link): nothing to finish.
        # Without this, opening a made-up link could mark a linked account as failed.
        return instagram(business_id)
    if error:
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
    return _shown(_save(business_id, {**row, "status": "connected", "zernio_account_id": linked.id,
                                      "handle": linked.username, "last_error": None}))


def disconnect(business_id: str) -> dict:
    """Unlink the business's Instagram, at Zernio and here. Raises ZernioError if Zernio
    can't be reached; the account then stays linked, and the page says so."""
    row = _load(business_id)
    if row is None or row["status"] != "connected":
        return instagram(business_id)              # nothing linked, nothing to undo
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

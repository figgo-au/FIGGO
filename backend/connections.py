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

FIGGO's own "which Page?" step (25 Nov 2026), so the customer never sees Zernio's screen:
- start asks Zernio for a headless Facebook sign-in. Zernio then sends the browser back
  with step=select_page and a temporary token instead of showing its own Page list.
- finish keeps that token (with Zernio's userProfile and connect_token) in the row's
  page_choice, only while the link is pending (migrations/008), and the page shows
  "choose_page". The token is a Facebook permission: it never goes to the browser.
- pages lists the Pages (name, @name, category; never their access tokens).
- choose_page takes the waiting token in one database step (a second click finds nothing),
  links the chosen Page at Zernio, and records it like any other return.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
from datetime import datetime, timedelta, timezone
from urllib.parse import quote, unquote

import psycopg
from psycopg.types.json import Jsonb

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


class NoPageToChoose(Exception):
    """There is no Facebook Page choice waiting (never started, expired, already chosen,
    or Zernio no longer accepts the sign-in). The message says what to do; the row says
    why too."""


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
    "nothing_to_choose": "There's no Facebook Page waiting to be chosen. Start linking Facebook again.",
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
       "handle": None, "last_error": None, "connect_token_hash": None, "connect_started_at": None,
       "page_choice": None}

_COLUMNS = ("status, zernio_profile_id, zernio_account_id, handle, last_error,"
            " connect_token_hash, connect_started_at, page_choice")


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
    Raises psycopg's UniqueViolation if the account is connected to another business.
    A Page choice is kept only while the row is pending (the database insists too)."""
    values = {**NEW, **row, "business_id": business_id, "platform": platform}
    choice = values["page_choice"] if values["status"] == "pending" else None
    values["page_choice"] = Jsonb(choice) if choice else None
    with db.connection() as conn:
        return conn.execute(
            "INSERT INTO figgo.channel_connections (business_id, platform, status, zernio_profile_id,"
            " zernio_account_id, handle, last_error, connect_token_hash, connect_started_at,"
            " page_choice)"
            " VALUES (%(business_id)s, %(platform)s, %(status)s, %(zernio_profile_id)s,"
            " %(zernio_account_id)s, %(handle)s, %(last_error)s, %(connect_token_hash)s,"
            " %(connect_started_at)s, %(page_choice)s)"
            " ON CONFLICT (business_id, platform) DO UPDATE SET status = EXCLUDED.status,"
            " zernio_profile_id = EXCLUDED.zernio_profile_id,"
            " zernio_account_id = EXCLUDED.zernio_account_id, handle = EXCLUDED.handle,"
            " last_error = EXCLUDED.last_error, connect_token_hash = EXCLUDED.connect_token_hash,"
            " connect_started_at = EXCLUDED.connect_started_at,"
            " page_choice = EXCLUDED.page_choice, updated_at = now()"
            f" RETURNING {_COLUMNS}",
            values).fetchone()


def _take_page_choice(business_id: str) -> dict | None:
    """Take the business's waiting Facebook Page choice, clearing it, in one step: of two
    clicks at once, only one gets it (the other waits for the row, then finds it empty).
    None if there is none."""
    with db.connection() as conn:
        row = conn.execute(
            # The row joined to itself: `before` is the row as it was, so RETURNING gives
            # the choice just cleared. A second click waits for the row, re-checks it, finds
            # page_choice empty, and updates (and returns) nothing.
            "UPDATE figgo.channel_connections c SET page_choice = NULL, updated_at = now()"
            " FROM figgo.channel_connections before"
            " WHERE c.business_id = %s AND c.platform = 'facebook' AND c.status = 'pending'"
            " AND c.page_choice IS NOT NULL"
            " AND before.business_id = c.business_id AND before.platform = c.platform"
            " RETURNING before.page_choice",
            (business_id,)).fetchone()
    return row["page_choice"] if row else None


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
        # Facebook: headless, so the Page is chosen on FIGGO's page, not Zernio's.
        url = zernio.sign_in_url(platform, profile_id, return_address, headless=platform == "facebook")
    except zernio.ZernioError as exc:
        _save(business_id, platform, {**row, "status": "error", "last_error": message_for(exc, platform)})
        raise
    _save(business_id, platform, {**row, "status": "pending", "last_error": None, "page_choice": None,
                                  "connect_token_hash": _hash(token), "connect_started_at": _now()})
    return url


def finish(business_id: str, platform: str, *, state: str | None, error: str | None,
           account_id: str | None, step: str | None = None, temp_token: str | None = None,
           user_profile: str | None = None, connect_token: str | None = None) -> dict:
    """The customer is back from the platform. `state` is the token start put in the return
    address; `error` is Zernio's code if it didn't work; `account_id` is the account Zernio
    says was linked. Records the result.

    Facebook, headless: `step` is "select_page" and the temporary token, userProfile and
    connect_token come with it. They are kept for choose_page, and the page shows
    "choose_page"."""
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
    if platform == "facebook" and step == "select_page":
        choice = _page_choice(temp_token, user_profile, connect_token)
        if choice is None:
            log.warning("Facebook return for %s with an unusable Page step: ignored", business_id)
            return failed("failed")
        # The customer gets LINK_MINUTES from now to choose.
        return _shown(_save(business_id, platform, {**row, "page_choice": choice,
                                                    "connect_started_at": _now()}))
    return _record_linked(business_id, platform, row, account_id)


def _page_choice(temp_token: str | None, user_profile: str | None,
                 connect_token: str | None) -> dict | None:
    """What a headless Facebook return carries, ready to keep, or None if it's unusable.
    Zernio encodes userProfile (JSON) once more than the address itself does (docs: get
    connect URL), so after the usual decoding it may still need one more."""
    if not temp_token or not user_profile:
        return None
    profile = None
    for text in (user_profile, unquote(user_profile)):
        try:
            profile = json.loads(text)
            break
        except ValueError:
            continue
    if not isinstance(profile, dict):
        return None
    return {"temp_token": temp_token, "user_profile": profile, "connect_token": connect_token or None}


def _record_linked(business_id: str, platform: str, row: dict, account_id: str | None) -> dict:
    """Ask Zernio what is linked in the business's profile now, and record it. Used after a
    return from the platform and after a Page is chosen."""
    def failed(kind: str) -> dict:
        return _shown(_save(business_id, platform, {**row, "status": "error", "last_error": message(kind, platform)}))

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


def _waiting_choice(business_id: str) -> dict:
    """The Facebook row with a Page choice waiting, or NoPageToChoose."""
    row = _load(business_id, "facebook")
    if row is None or row["status"] != "pending" or not row.get("page_choice"):
        raise NoPageToChoose(message("nothing_to_choose", "facebook"))
    row = {**NEW, **row}
    if _expired(row):
        _save(business_id, "facebook", {**row, "status": "error", "last_error": message("expired", "facebook")})
        raise NoPageToChoose(message("expired", "facebook"))
    return row


def _choice_refused(business_id: str, row: dict, exc: zernio.ZernioError) -> str:
    """Zernio refused a Page step: record why on the row (the choice is gone) and return the
    sentence. 400: the sign-in's token no longer works (Zernio's docs give it no lifetime);
    403 or 404: not a Page or sign-in this business can use."""
    kind = {400: "expired", 403: "failed", 404: "failed"}.get(exc.status)
    said = message(kind, "facebook") if kind else message_for(exc, "facebook")
    log.warning("Facebook Page step for %s refused by Zernio (%s): %s", business_id, exc.status, exc)
    _save(business_id, "facebook", {**row, "status": "error", "last_error": said})
    return said


def pages(business_id: str) -> list[dict]:
    """The Facebook Pages the customer can choose from: [{id, name, username, category}].
    Raises NoPageToChoose if none is waiting (or Zernio says the sign-in has run out, or
    there are no Pages), or ZernioError if Zernio can't be reached (the choice then stays,
    so the page can ask again)."""
    row = _waiting_choice(business_id)
    choice = row["page_choice"]
    try:
        found = zernio.facebook_pages(row["zernio_profile_id"], choice["temp_token"], choice.get("connect_token"))
    except zernio.ZernioError as exc:
        if exc.status in (400, 403):
            raise NoPageToChoose(_choice_refused(business_id, row, exc)) from exc
        raise
    if not found:
        _save(business_id, "facebook", {**row, "status": "error", "last_error": message("no_pages", "facebook")})
        raise NoPageToChoose(message("no_pages", "facebook"))
    return [{"id": p.id, "name": p.name, "username": p.username, "category": p.category} for p in found]


def choose_page(business_id: str, page_id: str, done_url: str) -> dict:
    """Link the Page the customer chose, and record it. `done_url` is where Zernio would send
    a browser afterwards (it doesn't here: FIGGO's server makes the call). Answers with the
    new status, success or not. Raises NoPageToChoose if no choice is waiting."""
    row = _waiting_choice(business_id)
    choice = _take_page_choice(business_id)
    if choice is None:                   # another click took it a moment ago
        raise NoPageToChoose(message("nothing_to_choose", "facebook"))
    row = {**row, "page_choice": None}
    try:
        account_id = zernio.choose_facebook_page(row["zernio_profile_id"], page_id, choice["temp_token"],
                                                 choice["user_profile"], choice.get("connect_token"), done_url)
    except zernio.ZernioError as exc:
        _choice_refused(business_id, row, exc)
        return status(business_id, "facebook")
    return _record_linked(business_id, "facebook", row, account_id)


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
    # Only what the page needs. The Zernio ids and any Page-choice token stay on the server.
    # A pending link with a Page choice waiting shows as "choose_page".
    shown = "choose_page" if row["status"] == "pending" and row.get("page_choice") else row["status"]
    return {"status": shown, "handle": row["handle"], "error": row["last_error"]}

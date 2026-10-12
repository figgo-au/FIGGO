"""Contacts: the one lead table, and the rules for keeping one person one row.

A person can arrive by Instagram DM, a WhatsApp message, a phone call, a reel pop-up or the
owner typing them in. `find_or_create` is how every channel files them: by the channel
handle first, then phone, then email. A detail learned later fills a gap but never
overwrites what is already there (v0's merge rule) -- a caller who says "it's Sam" on a
second call must not rename the "Samantha Lee" the owner typed in.
"""

from __future__ import annotations

import re
from typing import Literal

from core import clock
from crm import activity
from crm.phone import to_e164
from crm.repo import Conflict, Repo
from crm.tables import CONTACTS, HANDLES

Stage = Literal["new", "contacted", "qualified", "booked", "won", "lost"]
STAGES: tuple[str, ...] = ("new", "contacted", "qualified", "booked", "won", "lost")
STAGE_LABELS = {"new": "New", "contacted": "Contacted", "qualified": "Qualified",
                "booked": "Booked", "won": "Won", "lost": "Lost"}
# How far along each stage is, so automation only ever moves a contact forward.
_STAGE_RANK = {s: i for i, s in enumerate(STAGES)}

CLASSIFICATIONS: tuple[str, ...] = ("highly_probable", "needs_follow_up", "rejected", "unclassified")
SOURCES: tuple[str, ...] = (
    "instagram_dm", "facebook_dm", "whatsapp", "web_chat", "voice_call", "reel_popup",
    "link_hub", "manual", "import", "referral", "flash_offer", "website_widget",
)

_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def clean_email(raw: str | None) -> str | None:
    if not raw:
        return None
    email = raw.strip()
    return email if _EMAIL.match(email) and len(email) <= 254 else None


def _clean_name(raw: str | None) -> str | None:
    if not raw:
        return None
    name = " ".join(raw.split())[:120]
    return name or None


def get(repo: Repo, contact_id: str) -> dict | None:
    return repo.get(CONTACTS, contact_id)


def by_phone(repo: Repo, phone: str | None) -> dict | None:
    e164 = to_e164(phone)
    if not e164:
        return None
    rows = repo.list(CONTACTS, {"phone_e164": e164}, limit=1)
    return rows[0] if rows else None


def by_email(repo: Repo, email: str | None) -> dict | None:
    email = clean_email(email)
    if not email:
        return None
    # Case-insensitive, matching the lower(email) unique index.
    for row in repo.list(CONTACTS, {"email__isnull": False}, search=(("email",), email), limit=20):
        if (row.get("email") or "").lower() == email.lower():
            return row
    return None


def by_handle(repo: Repo, channel: str, external_id: str) -> dict | None:
    rows = repo.list(HANDLES, {"channel": channel, "external_id": external_id}, limit=1)
    return repo.get(CONTACTS, rows[0]["contact_id"]) if rows else None


def create(repo: Repo, *, name: str | None = None, phone: str | None = None, email: str | None = None,
           source: str = "manual", source_ref: dict | None = None, vertical: str | None = None,
           stage: str = "new", notes: str | None = None, tags: list[str] | None = None,
           language: str | None = None, interest: dict | None = None, value_estimate: float | None = None,
           owner_member_id: str | None = None, marketing_consent: bool = False,
           consent_source: str | None = None, actor: str = "staff", is_sample: bool = False) -> dict:
    """A new contact. Raises Conflict when the phone or email is already someone's."""
    e164 = to_e164(phone)
    if phone and not e164:
        raise ValueError(f"'{phone}' doesn't look like a phone number")
    mail = clean_email(email)
    if email and not mail:
        raise ValueError(f"'{email}' doesn't look like an email address")
    if not (_clean_name(name) or e164 or mail):
        raise ValueError("a contact needs at least a name, a phone number or an email")
    now = clock.iso(clock.now_utc())
    row = repo.insert(CONTACTS, {
        "name": _clean_name(name), "phone_e164": e164, "email": mail, "source": source,
        "source_ref": source_ref or {}, "vertical": vertical, "stage": stage, "notes": notes,
        "tags": tags or [], "language": language, "interest": interest or {},
        "value_estimate": value_estimate, "owner_member_id": owner_member_id,
        "marketing_consent": marketing_consent,
        "consent_source": consent_source if marketing_consent else None,
        "consent_at": now if marketing_consent else None, "is_sample": is_sample,
        "last_activity_at": now,
    })
    who = row["name"] or row["phone_e164"] or row["email"]
    activity.log(repo, kind="created", contact_id=row["id"], actor=actor, is_sample=is_sample,
                 summary=f"{who} added from {source_label(source)}",
                 payload={"source": source, "source_ref": source_ref or {}})
    return row


def find_or_create(repo: Repo, *, channel: str | None = None, external_id: str | None = None,
                   display_name: str | None = None, name: str | None = None,
                   phone: str | None = None, email: str | None = None, source: str = "manual",
                   source_ref: dict | None = None, vertical: str | None = None,
                   language: str | None = None, actor: str = "customer") -> tuple[dict, bool]:
    """The contact this person already is, or a new one. Returns (contact, created)."""
    found = None
    if channel and external_id:
        found = by_handle(repo, channel, external_id)
    found = found or by_phone(repo, phone) or by_email(repo, email)
    created = False
    if found is None:
        try:
            found = create(repo, name=name or display_name, phone=phone, email=email, source=source,
                           source_ref=source_ref, vertical=vertical, language=language, actor=actor)
            created = True
        except Conflict:            # raced another request filing the same person
            found = by_phone(repo, phone) or by_email(repo, email)
            if found is None:
                raise
        except ValueError:
            # An anonymous visitor with nothing usable yet (a first DM, say): file them
            # under their channel name so the conversation has someone to belong to.
            found = create(repo, name=display_name or "Unknown visitor", source=source,
                           source_ref=source_ref, vertical=vertical, language=language, actor=actor)
            created = True
    else:
        found = fill_gaps(repo, found, name=name, phone=phone, email=email, language=language)
    if channel and external_id and not repo.list(
            HANDLES, {"channel": channel, "external_id": external_id}, limit=1):
        try:
            repo.insert(HANDLES, {"contact_id": found["id"], "channel": channel,
                                  "external_id": external_id, "display_name": display_name})
        except Conflict:
            pass
    return found, created


def fill_gaps(repo: Repo, contact: dict, *, name: str | None = None, phone: str | None = None,
              email: str | None = None, language: str | None = None, actor: str = "ai") -> dict:
    """Add details the contact doesn't have yet. Never overwrites, never steals a number
    another contact already holds (that would merge two people silently)."""
    changes: dict = {}
    # A name we only have from a channel (an Instagram handle, "Website visitor") is a
    # placeholder: the name the person actually gives replaces it.
    handle_names = {h["display_name"] for h in repo.list(HANDLES, {"contact_id": contact["id"]}, limit=20)
                    if h.get("display_name")}
    current_name = contact.get("name") or ""
    placeholder = current_name in ("", "Unknown visitor", "Website visitor", "Test call", "Test caller") or current_name in handle_names
    if name and _clean_name(name) and placeholder:
        changes["name"] = _clean_name(name)
    e164 = to_e164(phone)
    if e164 and not contact.get("phone_e164"):
        other = by_phone(repo, e164)
        if other is None or other["id"] == contact["id"]:
            changes["phone_e164"] = e164
    mail = clean_email(email)
    if mail and not contact.get("email"):
        other = by_email(repo, mail)
        if other is None or other["id"] == contact["id"]:
            changes["email"] = mail
    if language and not contact.get("language"):
        changes["language"] = language
    if not changes:
        return contact
    try:
        updated = repo.update(CONTACTS, contact["id"], **changes)
    except Conflict:
        return contact
    learned = ", ".join(k.replace("_e164", "") for k in changes if k != "language")
    if learned:
        activity.log(repo, kind="details_updated", contact_id=contact["id"], actor=actor,
                     summary=f"Learned {learned}", payload={k: v for k, v in changes.items()})
    return updated


def update(repo: Repo, contact_id: str, fields: dict, *, actor: str = "staff") -> dict:
    """Edit a contact, logging stage and classification changes on the timeline."""
    before = repo.get(CONTACTS, contact_id)
    if before is None:
        raise KeyError(contact_id)
    changes = dict(fields)
    if "phone" in changes:
        raw = changes.pop("phone")
        e164 = to_e164(raw)
        if raw and not e164:
            raise ValueError(f"'{raw}' doesn't look like a phone number")
        changes["phone_e164"] = e164
    if "email" in changes:
        raw = changes["email"]
        mail = clean_email(raw)
        if raw and not mail:
            raise ValueError(f"'{raw}' doesn't look like an email address")
        changes["email"] = mail
    if "name" in changes:
        changes["name"] = _clean_name(changes["name"])
    if "stage" in changes and changes["stage"] not in STAGES:
        raise ValueError(f"unknown stage {changes['stage']!r}")
    if "classification" in changes and changes["classification"] not in CLASSIFICATIONS:
        raise ValueError(f"unknown classification {changes['classification']!r}")
    if changes.get("marketing_consent") and not before.get("marketing_consent"):
        changes.setdefault("consent_at", clock.iso(clock.now_utc()))
        changes.setdefault("consent_source", "staff")
        changes["opted_out_at"] = None
    if changes.get("marketing_consent") is False and before.get("marketing_consent"):
        changes["opted_out_at"] = clock.iso(clock.now_utc())
    after = repo.update(CONTACTS, contact_id, **changes)
    if "stage" in changes and changes["stage"] != before["stage"]:
        activity.log(repo, kind="stage_changed", contact_id=contact_id, actor=actor,
                     summary=f"Stage: {STAGE_LABELS[before['stage']]} → {STAGE_LABELS[after['stage']]}",
                     payload={"from": before["stage"], "to": after["stage"]})
    if "classification" in changes and changes["classification"] != before["classification"]:
        activity.log(repo, kind="classified", contact_id=contact_id, actor=actor,
                     summary=f"Marked {classification_label(after['classification'])}",
                     payload={"from": before["classification"], "to": after["classification"]})
    if "marketing_consent" in changes and changes["marketing_consent"] != before["marketing_consent"]:
        activity.log(repo, kind="consent", contact_id=contact_id, actor=actor,
                     summary="Agreed to hear about new offers" if after["marketing_consent"]
                     else "Opted out of marketing messages")
    return after


def advance(repo: Repo, contact_id: str, stage: str, *, actor: str = "ai") -> dict | None:
    """Move a contact forward to `stage` if it's further along than where they are. The
    AI may advance a lead (new -> contacted -> qualified -> booked) but never marks won or
    lost, and never moves anyone backwards."""
    contact = repo.get(CONTACTS, contact_id)
    if contact is None or stage in ("won", "lost") or contact["stage"] in ("won", "lost"):
        return contact
    if _STAGE_RANK[stage] <= _STAGE_RANK[contact["stage"]]:
        return contact
    return update(repo, contact_id, {"stage": stage}, actor=actor)


def classify(repo: Repo, contact_id: str, classification: str, *, actor: str = "ai") -> dict | None:
    contact = repo.get(CONTACTS, contact_id)
    if contact is None or classification not in CLASSIFICATIONS or classification == "unclassified":
        return contact
    if contact["classification"] == classification:
        return contact
    return update(repo, contact_id, {"classification": classification}, actor=actor)


def add_note(repo: Repo, contact_id: str, text: str, *, actor: str = "staff") -> dict:
    if repo.get(CONTACTS, contact_id) is None:
        raise KeyError(contact_id)
    text = text.strip()
    if not text:
        raise ValueError("a note needs some text")
    return activity.log(repo, kind="note", contact_id=contact_id, actor=actor, summary=text[:500],
                        payload={"text": text[:4000]})


def search(repo: Repo, *, q: str = "", stage: str | None = None, source: str | None = None,
           classification: str | None = None, limit: int = 50, offset: int = 0) -> tuple[list[dict], int]:
    where: dict = {}
    if stage:
        where["stage"] = stage
    if source:
        where["source"] = source
    if classification:
        where["classification"] = classification
    query = q.strip()
    srch = (("name", "phone_e164", "email", "notes"), query) if query else None
    digits = re.sub(r"\D", "", query)
    if query and len(digits) >= 6 and to_e164(query):
        srch = (("phone_e164",), to_e164(query)[-9:])   # match however the number was typed
    rows = repo.list(CONTACTS, where, order="-last_activity_at", limit=limit, offset=offset, search=srch)
    total = repo.count(CONTACTS, where, search=srch)
    return rows, total


def source_label(source: str | None) -> str:
    return {
        "instagram_dm": "an Instagram message", "facebook_dm": "a Facebook message",
        "whatsapp": "WhatsApp", "web_chat": "the website chat", "voice_call": "a phone call",
        "reel_popup": "a reel enquiry form", "link_hub": "the link-in-bio page",
        "manual": "manual entry", "import": "an import", "referral": "a referral",
        "flash_offer": "a flash offer", "website_widget": "the chat on your website",
    }.get(source or "", source or "unknown")


def classification_label(c: str) -> str:
    return {"highly_probable": "highly probable", "needs_follow_up": "needs follow-up",
            "rejected": "not a fit", "unclassified": "unclassified"}.get(c, c)

"""The people at the business: who takes a booking, who a lead is assigned to, and (in real
estate) who sells and who manages rentals -- which is what a referral moves a lead between."""

from __future__ import annotations

from crm.contacts import clean_email
from crm.phone import to_e164
from crm.repo import Repo
from crm.tables import TEAM

ROLES = {
    "owner": "Owner",
    "manager": "Manager",
    "sales_agent": "Sales agent",
    "property_manager": "Property manager (rentals)",
    "staff": "Staff",
}


def members(repo: Repo, *, active_only: bool = False) -> list[dict]:
    where = {"active": True} if active_only else None
    return repo.list(TEAM, where, order="name")


def _email(raw: str | None) -> str | None:
    """Blank is no email; anything else must look like one (the same check as contacts)."""
    if not (raw or "").strip():
        return None
    email = clean_email(raw)
    if not email:
        raise ValueError(f"'{raw.strip()}' doesn't look like an email address")
    return email


def add(repo: Repo, *, name: str, role: str = "staff", email: str | None = None,
        phone: str | None = None, is_sample: bool = False) -> dict:
    name = " ".join((name or "").split())
    if not name:
        raise ValueError("a team member needs a name")
    if role not in ROLES:
        raise ValueError(f"unknown role {role!r}")
    e164 = to_e164(phone)
    if phone and not e164:
        raise ValueError(f"'{phone}' doesn't look like a phone number")
    return repo.insert(TEAM, {"name": name[:120], "role": role, "email": _email(email),
                              "phone_e164": e164, "is_sample": is_sample})


def update(repo: Repo, member_id: str, fields: dict) -> dict:
    changes = dict(fields)
    if "role" in changes and changes["role"] not in ROLES:
        raise ValueError(f"unknown role {changes['role']!r}")
    if "phone" in changes:
        raw = changes.pop("phone")
        e164 = to_e164(raw)
        if raw and not e164:
            raise ValueError(f"'{raw}' doesn't look like a phone number")
        changes["phone_e164"] = e164
    if "email" in changes:
        changes["email"] = _email(changes["email"])
    if "name" in changes:
        changes["name"] = " ".join((changes["name"] or "").split())[:120]
        if not changes["name"]:
            raise ValueError("a team member needs a name")
    return repo.update(TEAM, member_id, **changes)


def seed_from_profile(repo: Repo, profile: dict) -> list[dict]:
    """First visit: turn the onboarding team list (name + free-text role) into members."""
    if repo.count(TEAM):
        return members(repo)
    for person in profile.get("team") or []:
        text = (person.get("role") or "").lower()
        role = ("property_manager" if "property manager" in text or "rental" in text
                else "owner" if "principal" in text or "owner" in text or "director" in text
                else "sales_agent" if "sales" in text or "agent" in text
                else "manager" if "manager" in text else "staff")
        if person.get("name"):
            add(repo, name=person["name"], role=role)
    return members(repo)

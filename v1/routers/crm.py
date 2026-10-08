"""Contacts, team, CRM settings and notifications: the customer directory's API.

Every handler works through `crm.repo.current()`, bound to the signed-in business. Mounted
on the app, so `auth.require_session` covers every route here (none is public).
"""

from __future__ import annotations

import csv
import io
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from business.profile import get_profile
from crm import activity, contacts, settings, team
from crm.phone import display
from crm.repo import Conflict, Invalid, current
from crm.tables import CONTACTS, HANDLES, NOTIFICATIONS, TEAM

router = APIRouter()


@contextmanager
def errors():
    """Service errors as HTTP: bad input 400, missing 404, duplicate 409."""
    try:
        yield
    except Conflict as exc:
        raise HTTPException(409, _conflict_message(str(exc))) from exc
    except KeyError as exc:
        raise HTTPException(404, "not found") from exc
    except (ValueError, Invalid) as exc:
        raise HTTPException(400, str(exc)) from exc


def _conflict_message(raw: str) -> str:
    if "phone" in raw:
        return "Another contact already has that phone number."
    if "email" in raw:
        return "Another contact already has that email address."
    return "That already exists."


# --- Reference data ---------------------------------------------------------------------

@router.get("/api/crm/meta")
def crm_meta() -> dict:
    """Labels for the UI, so the front end never hard-codes a stage or source name."""
    return {
        "stages": [{"id": s, "label": contacts.STAGE_LABELS[s]} for s in contacts.STAGES],
        "classifications": [{"id": c, "label": contacts.classification_label(c)}
                            for c in contacts.CLASSIFICATIONS],
        "sources": [{"id": s, "label": contacts.source_label(s)} for s in contacts.SOURCES],
        "roles": [{"id": r, "label": label} for r, label in team.ROLES.items()],
        "languages": [{"id": code, "label": label} for code, label in settings.LANGUAGES.items()],
    }


# --- Contacts -----------------------------------------------------------------------------

class ContactIn(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    source: str = "manual"
    stage: str = "new"
    notes: str | None = Field(default=None, max_length=4000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    value_estimate: float | None = Field(default=None, ge=0)
    owner_member_id: str | None = None
    marketing_consent: bool = False
    language: str | None = None


class ContactPatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    phone: str | None = Field(default=None, max_length=40)
    email: str | None = Field(default=None, max_length=254)
    stage: str | None = None
    classification: str | None = None
    notes: str | None = Field(default=None, max_length=4000)
    tags: list[str] | None = Field(default=None, max_length=20)
    value_estimate: float | None = Field(default=None, ge=0)
    won_value: float | None = Field(default=None, ge=0)
    owner_member_id: str | None = None
    marketing_consent: bool | None = None
    language: str | None = None
    interest: dict | None = None


def _decorate(contact: dict) -> dict:
    return {**contact, "phone_display": display(contact.get("phone_e164"))}


@router.get("/api/contacts")
def list_contacts(q: str = "", stage: str | None = None, source: str | None = None,
                  classification: str | None = None, limit: int = Query(50, ge=1, le=200),
                  offset: int = Query(0, ge=0)) -> dict:
    repo = current()
    rows, total = contacts.search(repo, q=q, stage=stage, source=source,
                                  classification=classification, limit=limit, offset=offset)
    by_stage = {s: repo.count(CONTACTS, {"stage": s}) for s in contacts.STAGES}
    return {"contacts": [_decorate(r) for r in rows], "total": total, "by_stage": by_stage}


@router.post("/api/contacts")
def create_contact(body: ContactIn) -> dict:
    repo = current()
    with errors():
        if body.owner_member_id and repo.get(TEAM, body.owner_member_id) is None:
            raise ValueError("unknown team member")
        industry = get_profile(repo.business_id).get("industry")
        row = contacts.create(repo, name=body.name, phone=body.phone, email=body.email,
                              source=body.source if body.source in contacts.SOURCES else "manual",
                              stage=body.stage if body.stage in contacts.STAGES else "new",
                              notes=body.notes, tags=[t.strip()[:40] for t in body.tags if t.strip()],
                              value_estimate=body.value_estimate, owner_member_id=body.owner_member_id,
                              marketing_consent=body.marketing_consent,
                              consent_source="staff" if body.marketing_consent else None,
                              language=body.language, vertical=industry, actor="staff")
    return _decorate(row)


@router.get("/api/contacts/export.csv")
def export_contacts() -> StreamingResponse:
    repo = current()
    rows = repo.list(CONTACTS, order="-last_activity_at", limit=10000)
    buf = io.StringIO()
    out = csv.writer(buf)
    out.writerow(["name", "phone", "email", "stage", "classification", "source", "tags",
                  "marketing_consent", "created_at", "last_activity_at"])
    for r in rows:
        out.writerow([r["name"] or "", r["phone_e164"] or "", r["email"] or "", r["stage"],
                      r["classification"], r["source"], ";".join(r["tags"]),
                      "yes" if r["marketing_consent"] else "no", r["created_at"], r["last_activity_at"]])
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": 'attachment; filename="contacts.csv"'})


@router.get("/api/contacts/{contact_id}")
def get_contact(contact_id: str) -> dict:
    repo = current()
    row = contacts.get(repo, contact_id)
    if row is None:
        raise HTTPException(404, "unknown contact")
    owner = repo.get(TEAM, row["owner_member_id"]) if row.get("owner_member_id") else None
    handles = repo.list(HANDLES, {"contact_id": contact_id}, order="created_at")
    return {**_decorate(row), "owner": owner, "handles": handles}


@router.patch("/api/contacts/{contact_id}")
def patch_contact(contact_id: str, body: ContactPatch) -> dict:
    repo = current()
    fields = body.model_dump(exclude_unset=True)
    with errors():
        if fields.get("owner_member_id") and repo.get(TEAM, fields["owner_member_id"]) is None:
            raise ValueError("unknown team member")
        if "tags" in fields and fields["tags"] is not None:
            fields["tags"] = [t.strip()[:40] for t in fields["tags"] if t.strip()]
        row = contacts.update(repo, contact_id, fields, actor="staff")
    return _decorate(row)


@router.get("/api/contacts/{contact_id}/timeline")
def contact_timeline(contact_id: str) -> dict:
    repo = current()
    if contacts.get(repo, contact_id) is None:
        raise HTTPException(404, "unknown contact")
    return {"activities": activity.timeline(repo, contact_id)}


class NoteIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


@router.post("/api/contacts/{contact_id}/notes")
def add_note(contact_id: str, body: NoteIn) -> dict:
    with errors():
        return contacts.add_note(current(), contact_id, body.text)


# --- Team -----------------------------------------------------------------------------------

class MemberIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    role: str = "staff"
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)


class MemberPatch(BaseModel):
    name: str | None = Field(default=None, max_length=120)
    role: str | None = None
    email: str | None = Field(default=None, max_length=254)
    phone: str | None = Field(default=None, max_length=40)
    active: bool | None = None


@router.get("/api/team")
def list_team() -> dict:
    repo = current()
    return {"members": team.seed_from_profile(repo, get_profile(repo.business_id))}


@router.post("/api/team")
def add_member(body: MemberIn) -> dict:
    with errors():
        return team.add(current(), name=body.name, role=body.role, email=body.email, phone=body.phone)


@router.patch("/api/team/{member_id}")
def patch_member(member_id: str, body: MemberPatch) -> dict:
    with errors():
        return team.update(current(), member_id, body.model_dump(exclude_unset=True))


# --- Settings -------------------------------------------------------------------------------

@router.get("/api/crm/settings")
def get_settings() -> dict:
    return settings.get(current())


@router.put("/api/crm/settings")
def put_settings(patch: dict) -> dict:
    with errors():
        return settings.update(current(), patch)


# --- Notifications --------------------------------------------------------------------------

@router.get("/api/notifications")
def list_notifications(limit: int = Query(30, ge=1, le=100)) -> dict:
    repo = current()
    return {"notifications": repo.list(NOTIFICATIONS, order="-created_at", limit=limit),
            "unread": activity.unread_count(repo)}


@router.post("/api/notifications/read-all")
def read_all() -> dict:
    return {"marked": activity.mark_read(current())}


@router.post("/api/notifications/{notification_id}/read")
def read_one(notification_id: str) -> dict:
    with errors():
        return {"marked": activity.mark_read(current(), notification_id)}


# --- Sample data -----------------------------------------------------------------------------

@router.get("/api/sample-data")
def sample_status() -> dict:
    from crm import seed
    return {"loaded": seed.has_sample(current())}


@router.post("/api/sample-data")
def load_sample() -> dict:
    """Fill an empty account with clearly-marked sample customers, to see how it all works."""
    from crm import seed
    repo = current()
    return seed.load(repo, get_profile(repo.business_id).get("industry"))


@router.delete("/api/sample-data")
def clear_sample() -> dict:
    from crm import seed
    return {"cleared": seed.clear(current())}

"""The CRM's tables, as the repo sees them. Each spec mirrors a migration in v1/migrations/
(009 onwards); the column tuple here is the whitelist every query is checked against."""

from __future__ import annotations

from core import clock
from crm.repo import Table


def _now() -> str:
    return clock.iso(clock.now_utc())


T = frozenset

SETTINGS = Table(
    "business_settings", "set",
    ("public_slug", "settings", "created_at", "updated_at"),
    json_cols=T({"settings"}), time_cols=T({"created_at", "updated_at"}),
    defaults={"settings": {}},
)

TEAM = Table(
    "team_members", "mem",
    ("name", "role", "email", "phone_e164", "hours", "active", "is_sample", "created_at", "updated_at"),
    json_cols=T({"hours"}), time_cols=T({"created_at", "updated_at"}),
    defaults={"role": "staff", "active": True, "is_sample": False},
    order="name",
)

CONTACTS = Table(
    "contacts", "con",
    ("name", "phone_e164", "email", "source", "source_ref", "vertical", "stage", "classification",
     "interest", "language", "owner_member_id", "marketing_consent", "consent_source", "consent_at",
     "opted_out_at", "tags", "value_estimate", "won_value", "notes", "last_activity_at",
     "is_sample", "created_at", "updated_at"),
    json_cols=T({"source_ref", "interest"}), array_cols=T({"tags"}),
    time_cols=T({"consent_at", "opted_out_at", "last_activity_at", "created_at", "updated_at"}),
    numeric_cols=T({"value_estimate", "won_value"}),
    defaults={"source": "manual", "source_ref": {}, "stage": "new", "classification": "unclassified",
              "interest": {}, "marketing_consent": False, "tags": [], "is_sample": False,
              "last_activity_at": _now},
    unique=(("phone_e164",), ("email",)),
    order="-last_activity_at",
)

HANDLES = Table(
    "contact_handles", "hdl",
    ("contact_id", "channel", "external_id", "display_name", "created_at"),
    time_cols=T({"created_at"}),
    unique=(("channel", "external_id"),),
)

ACTIVITIES = Table(
    "activities", "act",
    ("contact_id", "kind", "actor", "ref_type", "ref_id", "summary", "payload", "at", "is_sample",
     "created_at"),
    json_cols=T({"payload"}), time_cols=T({"at", "created_at"}),
    defaults={"actor": "system", "payload": {}, "at": _now, "is_sample": False},
    order="-at",
)

NOTIFICATIONS = Table(
    "notifications", "ntf",
    ("kind", "title", "body", "ref_type", "ref_id", "contact_id", "read_at", "is_sample", "created_at"),
    time_cols=T({"read_at", "created_at"}),
    defaults={"is_sample": False},
)

BOOKINGS = Table(
    "bookings", "bkg",
    ("contact_id", "member_id", "listing_id", "kind", "title", "starts_at", "ends_at", "status", "location",
     "notes", "created_via", "conversation_id", "call_id", "reminder_sent_at", "is_sample", "created_at",
     "updated_at"),
    time_cols=T({"starts_at", "ends_at", "reminder_sent_at", "created_at", "updated_at"}),
    defaults={"status": "confirmed", "created_via": "staff", "is_sample": False},
    order="starts_at",
)

# Sample data is cleared child-first (crm/seed.py): the JSON backend has no cascades.
SAMPLE_CLEAR_ORDER = ("BOOKINGS",)

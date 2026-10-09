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

CONNECTIONS = Table(
    "channel_connections", "cnx",
    ("provider", "platform", "status", "mode", "external_profile_id", "external_account_id", "handle",
     "inbox_enabled", "auto_reply", "sync_cursor", "last_synced_at", "last_error", "meta", "created_at",
     "updated_at"),
    json_cols=T({"meta"}), time_cols=T({"last_synced_at", "created_at", "updated_at"}),
    defaults={"status": "pending", "mode": "test", "inbox_enabled": False, "auto_reply": False, "meta": {}},
    unique=(("provider", "platform"),),
    order="platform",
)

CONVERSATIONS = Table(
    "conversations", "cnv",
    ("contact_id", "channel", "connection_id", "external_id", "status", "ai_enabled", "language", "intent",
     "classification", "summary", "report", "ai_transcript", "cost_usd", "last_inbound_at", "last_outbound_at",
     "window_expires_at", "followups_sent", "next_followup_at", "escalated_at", "escalation_reason",
     "closed_at", "public_token", "is_test", "is_sample", "created_at", "updated_at"),
    json_cols=T({"report", "ai_transcript"}),
    time_cols=T({"last_inbound_at", "last_outbound_at", "window_expires_at", "next_followup_at",
                 "escalated_at", "closed_at", "created_at", "updated_at"}),
    numeric_cols=T({"cost_usd"}),
    defaults={"status": "ai_active", "ai_enabled": True, "ai_transcript": [], "cost_usd": 0.0,
              "followups_sent": 0, "is_test": False, "is_sample": False},
    unique=(("channel", "external_id"),),
    order="-updated_at",
)

MESSAGES = Table(
    "messages", "msg",
    ("conversation_id", "direction", "author", "body", "external_id", "delivery", "error", "meta", "at",
     "is_sample", "created_at"),
    json_cols=T({"meta"}), time_cols=T({"at", "created_at"}),
    defaults={"meta": {}, "at": _now, "is_sample": False},
    unique=(("external_id",),),
    order="at",
)

KNOWLEDGE = Table(
    "knowledge_items", "kno",
    ("title", "body", "category", "source", "active", "is_sample", "created_at", "updated_at"),
    time_cols=T({"created_at", "updated_at"}),
    defaults={"source": "manual", "active": True, "is_sample": False},
    order="created_at",
)

ASSISTANT_USAGE = Table(
    "assistant_usage", "use",
    ("day", "cost_usd", "turns", "created_at", "updated_at"),
    time_cols=T({"created_at", "updated_at"}), numeric_cols=T({"cost_usd"}),
    defaults={"cost_usd": 0.0, "turns": 0},
    order="-day",
)

CAPTURE_PAGES = Table(
    "capture_pages", "pg",
    ("slug", "kind", "post_id", "title", "question", "settings", "active", "is_sample", "created_at", "updated_at"),
    json_cols=T({"settings"}), time_cols=T({"created_at", "updated_at"}),
    defaults={"settings": {}, "active": True, "is_sample": False},
    unique=(("slug",),),
)

CAPTURE_EVENTS = Table(
    "capture_events", "evt",
    ("page_id", "kind", "visitor_key", "contact_id", "attribution", "at", "is_sample", "created_at"),
    json_cols=T({"attribution"}), time_cols=T({"at", "created_at"}),
    defaults={"attribution": {}, "at": _now, "is_sample": False},
    order="-at",
)

POST_METRICS = Table(
    "post_metrics", "met",
    ("post_id", "platform", "external_id", "impressions", "reach", "views", "likes", "comments", "shares", "saves",
     "clicks", "engagement_rate", "raw", "fetched_at", "is_sample", "created_at"),
    json_cols=T({"raw"}), time_cols=T({"fetched_at", "created_at"}), numeric_cols=T({"engagement_rate"}),
    defaults={"fetched_at": _now, "is_sample": False},
    unique=(("post_id", "platform"),),
    order="-fetched_at",
)

PHONE_NUMBERS = Table(
    "phone_numbers", "num",
    ("e164", "provider", "external_id", "language", "voice_enabled", "created_at", "updated_at"),
    time_cols=T({"created_at", "updated_at"}),
    defaults={"provider": "twilio", "language": "en-AU", "voice_enabled": True},
    unique=(("e164",),),
)

CALLS = Table(
    "calls", "call",
    ("contact_id", "provider", "external_id", "direction", "from_e164", "to_e164", "status", "started_at", "ended_at",
     "duration_s", "after_hours", "language", "transcript", "ai_state", "summary", "report", "classification",
     "recording_url", "booking_id", "cost_usd", "is_test", "is_sample", "created_at", "updated_at"),
    json_cols=T({"transcript", "ai_state", "report"}),
    time_cols=T({"started_at", "ended_at", "created_at", "updated_at"}), numeric_cols=T({"cost_usd"}),
    defaults={"direction": "inbound", "status": "in_progress", "started_at": _now, "after_hours": False,
              "transcript": [], "ai_state": [], "classification": "unclassified", "cost_usd": 0.0,
              "is_test": False, "is_sample": False},
    order="-started_at",
)

LISTINGS = Table(
    "listings", "lst",
    ("ref", "type", "status", "address", "suburb", "postcode", "property_kind", "beds", "baths", "parking",
     "headline", "description", "features", "price_text", "price_min", "price_max", "rent_pw", "available_from",
     "open_home", "agent_member_id", "photos", "listed_at", "status_changed_at", "is_sample", "created_at",
     "updated_at"),
    json_cols=T({"photos"}), array_cols=T({"features"}),
    time_cols=T({"listed_at", "status_changed_at", "created_at", "updated_at"}),
    defaults={"status": "available", "beds": 0, "baths": 0, "parking": 0, "features": [], "photos": [],
              "is_sample": False},
    unique=(("ref",),),
)

REFERRALS = Table(
    "referrals", "ref",
    ("contact_id", "kind", "status", "from_member_id", "to_member_id", "listing_id", "property_address", "notes",
     "share_pct", "sale_price", "commission_rate_pct", "commission_amount", "closed_at", "is_sample",
     "created_at", "updated_at"),
    time_cols=T({"closed_at", "created_at", "updated_at"}),
    numeric_cols=T({"share_pct", "sale_price", "commission_rate_pct", "commission_amount"}),
    defaults={"kind": "rental_to_sales", "status": "new", "is_sample": False},
)

LISTING_ALERTS = Table(
    "listing_alerts", "alr",
    ("listing_id", "contact_id", "trigger", "status", "channel", "conversation_id", "reason", "message", "sent_at",
     "is_sample", "created_at", "updated_at"),
    time_cols=T({"sent_at", "created_at", "updated_at"}),
    defaults={"status": "task", "is_sample": False},
    unique=(("listing_id", "contact_id"),),
)

# Sample data is cleared child-first (crm/seed.py): the JSON backend has no cascades.
SAMPLE_CLEAR_ORDER = ("LISTING_ALERTS", "REFERRALS", "MESSAGES", "CONVERSATIONS", "CALLS", "BOOKINGS", "KNOWLEDGE",
                      "CAPTURE_EVENTS", "CAPTURE_PAGES", "POST_METRICS", "LISTINGS")

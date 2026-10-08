"""The timeline and the bell.

Everything that happens to a customer -- a DM, a call, a booking, a stage change, a note --
is written here as an activity, so the contact page can show one story in order. Things the
owner should act on also raise a notification (the bell in the app header).
"""

from __future__ import annotations

from core import clock
from crm.repo import Repo
from crm.tables import ACTIVITIES, CONTACTS, NOTIFICATIONS

KINDS = (
    "created", "note", "stage_changed", "classified", "message_in", "message_out", "call",
    "booking_created", "booking_changed", "escalated", "lead_captured", "consent", "alert",
    "referral", "follow_up", "details_updated",
)


def log(repo: Repo, *, kind: str, summary: str, contact_id: str | None = None, actor: str = "system",
        ref_type: str | None = None, ref_id: str | None = None, payload: dict | None = None,
        at: str | None = None, is_sample: bool = False) -> dict:
    """Append to the timeline and bump the contact's last activity."""
    row = repo.insert(ACTIVITIES, {
        "contact_id": contact_id, "kind": kind, "actor": actor, "ref_type": ref_type,
        "ref_id": ref_id, "summary": summary[:500], "payload": payload or {},
        "at": at or clock.iso(clock.now_utc()), "is_sample": is_sample,
    })
    if contact_id:
        try:
            repo.update(CONTACTS, contact_id, last_activity_at=row["at"])
        except KeyError:
            pass
    return row


def notify(repo: Repo, *, kind: str, title: str, body: str = "", ref_type: str | None = None,
           ref_id: str | None = None, contact_id: str | None = None, is_sample: bool = False) -> dict:
    return repo.insert(NOTIFICATIONS, {
        "kind": kind, "title": title[:200], "body": body[:1000], "ref_type": ref_type,
        "ref_id": ref_id, "contact_id": contact_id, "is_sample": is_sample,
    })


def timeline(repo: Repo, contact_id: str, limit: int = 200) -> list[dict]:
    return repo.list(ACTIVITIES, {"contact_id": contact_id}, order="-at", limit=limit)


def recent(repo: Repo, limit: int = 30) -> list[dict]:
    return repo.list(ACTIVITIES, order="-at", limit=limit)


def unread_count(repo: Repo) -> int:
    return repo.count(NOTIFICATIONS, {"read_at__isnull": True})


def mark_read(repo: Repo, notification_id: str | None = None) -> int:
    now = clock.iso(clock.now_utc())
    if notification_id:
        repo.update(NOTIFICATIONS, notification_id, read_at=now)
        return 1
    n = 0
    for row in repo.list(NOTIFICATIONS, {"read_at__isnull": True}, limit=500):
        repo.update(NOTIFICATIONS, row["id"], read_at=now)
        n += 1
    return n

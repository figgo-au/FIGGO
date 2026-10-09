"""The owner's dashboard numbers: where enquiries came from, how fast they were answered,
what got booked, how posts performed, and how the pipeline is moving.

Everything is counted from real rows -- contacts, conversations, messages, bookings, calls,
posts, post_metrics -- for the chosen period. A number we can't know is None ("—" on
screen), never a made-up zero.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from statistics import median

from core import clock
from crm import tables
from crm.contacts import STAGES
from crm.repo import Repo


def _since(days: int) -> datetime:
    return clock.now_utc() - timedelta(days=days)


def _week(dt: datetime) -> str:
    d = dt.date()
    return (d - timedelta(days=d.weekday())).isoformat()


def leads(repo: Repo, days: int) -> dict:
    since = clock.iso(_since(days))
    rows = repo.list(tables.CONTACTS, {"created_at__gte": since}, limit=5000)
    by_source = Counter(r["source"] for r in rows)
    weeks = Counter(_week(clock.parse(r["created_at"])) for r in rows)
    all_rows = repo.list(tables.CONTACTS, limit=10000)
    return {
        "new": len(rows),
        "by_source": [{"source": s, "count": n} for s, n in by_source.most_common()],
        "by_week": [{"week": w, "count": weeks[w]} for w in sorted(weeks)],
        "by_stage": [{"stage": s, "count": sum(1 for r in all_rows if r["stage"] == s)} for s in STAGES],
        "highly_probable": sum(1 for r in rows if r["classification"] == "highly_probable"),
        "won_value": round(sum(r.get("won_value") or 0 for r in all_rows if r["stage"] == "won"), 2) or None,
    }


def conversations(repo: Repo, days: int) -> dict:
    since = clock.iso(_since(days))
    convs = repo.list(tables.CONVERSATIONS, {"created_at__gte": since, "is_test": False}, limit=5000)
    first_response: list[float] = []
    ai_replies = staff_replies = 0
    for c in convs:
        msgs = repo.list(tables.MESSAGES, {"conversation_id": c["id"]}, order="at", limit=200)
        first_in = next((m for m in msgs if m["direction"] == "in"), None)
        if first_in:
            reply = next((m for m in msgs if m["direction"] == "out" and m["author"] in ("ai", "staff")
                          and clock.parse(m["at"]) >= clock.parse(first_in["at"])), None)
            if reply:
                first_response.append((clock.parse(reply["at"]) - clock.parse(first_in["at"])).total_seconds())
        ai_replies += sum(1 for m in msgs if m["author"] == "ai")
        staff_replies += sum(1 for m in msgs if m["author"] == "staff")
    by_channel = Counter(c["channel"] for c in convs)
    return {
        "total": len(convs),
        "by_channel": [{"channel": k, "count": n} for k, n in by_channel.most_common()],
        "needs_you": repo.count(tables.CONVERSATIONS, {"status": "needs_human"}),
        "ai_replies": ai_replies, "staff_replies": staff_replies,
        "median_first_response_seconds": round(median(first_response)) if first_response else None,
        "ai_share": round(ai_replies / (ai_replies + staff_replies), 3) if (ai_replies + staff_replies) else None,
    }


def bookings(repo: Repo, days: int) -> dict:
    since = clock.iso(_since(days))
    made = repo.list(tables.BOOKINGS, {"created_at__gte": since}, limit=5000)
    upcoming = repo.count(tables.BOOKINGS, {"status": "confirmed", "starts_at__gte": clock.iso(clock.now_utc())})
    by_via = Counter(b["created_via"] for b in made)
    return {"made": len(made), "by_ai": by_via.get("ai_chat", 0) + by_via.get("ai_voice", 0),
            "by_via": dict(by_via), "upcoming": upcoming,
            "completed": sum(1 for b in made if b["status"] == "completed"),
            "no_shows": sum(1 for b in made if b["status"] == "no_show")}


def calls(repo: Repo, days: int) -> dict | None:
    table = getattr(tables, "CALLS", None)
    if table is None:
        return None
    since = clock.iso(_since(days))
    rows = repo.list(table, {"started_at__gte": since}, limit=5000)
    return {"total": len(rows), "answered_by_ai": sum(1 for c in rows if c["status"] in ("completed", "in_progress")),
            "after_hours": sum(1 for c in rows if c.get("after_hours")),
            "highly_probable": sum(1 for c in rows if c["classification"] == "highly_probable")}


def content(repo: Repo, store, days: int) -> dict:
    since = _since(days)
    published = [p for p in store.posts_with_status("published") if clock.parse(p["scheduled_at"]) >= since]
    ids = {p["id"]: p for p in published}
    metrics = [m for m in repo.list(tables.POST_METRICS, limit=5000) if m["post_id"] in ids]

    def total(key):
        vals = [m[key] for m in metrics if m.get(key) is not None]
        return sum(vals) if vals else None

    per_post: dict[str, dict] = {}
    for m in metrics:
        agg = per_post.setdefault(m["post_id"], {"views": None, "reach": None, "clicks": None, "likes": None})
        for key in agg:
            if m.get(key) is not None:
                agg[key] = (agg[key] or 0) + m[key]
    top = sorted(per_post.items(), key=lambda kv: (kv[1]["views"] or kv[1]["reach"] or 0), reverse=True)[:5]
    synced = max((m["fetched_at"] for m in metrics), default=None)
    return {
        "published": len(published), "with_metrics": len(per_post),
        "views": total("views"), "reach": total("reach"), "impressions": total("impressions"),
        "clicks": total("clicks"), "likes": total("likes"), "comments": total("comments"), "shares": total("shares"),
        "saves": total("saves"), "last_synced": synced,
        "top_posts": [{"post_id": pid, "angle": ids[pid].get("angle"), "scheduled_at": ids[pid]["scheduled_at"], **v}
                      for pid, v in top],
    }


def overview(repo: Repo, store, days: int = 30) -> dict:
    days = max(1, min(days, 365))
    return {"days": days, "leads": leads(repo, days), "conversations": conversations(repo, days),
            "bookings": bookings(repo, days), "calls": calls(repo, days), "content": content(repo, store, days)}

"""Campaigns and posts, persisted to a JSON file.

A stand-in for Kalam's posts table. It is file-backed rather than in memory so a scheduled
campaign survives a server restart, which matters because a 7-day test campaign outlives
any single run of the dev server.

Every method takes the lock and writes the whole file. That's fine for a demo holding
dozens of posts, and wrong for production: the Postgres store replaces it.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import config
import db
from business.profile import current_business_id
from contracts import Campaign, Post
from pg_store import PgStore


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:10]}"


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Store:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.RLock()
        self._data = {"campaigns": {}, "posts": {}}
        if path.exists():
            self._data = json.loads(path.read_text(encoding="utf-8"))

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, indent=2), encoding="utf-8")
        tmp.replace(self.path)   # atomic on the same filesystem

    # --- campaigns -----------------------------------------------------------------

    def save_campaign(self, campaign: Campaign, posts: list[Post]) -> None:
        with self._lock:
            self._data["campaigns"][campaign["id"]] = campaign
            for p in posts:
                self._data["posts"][p["id"]] = p
            self._save()

    def delete_posts(self, post_ids: list[str]) -> None:
        with self._lock:
            for pid in post_ids:
                self._data["posts"].pop(pid, None)
            self._save()

    def get_campaign(self, campaign_id: str) -> dict | None:
        with self._lock:
            c = self._data["campaigns"].get(campaign_id)
            if c is None:
                return None
            posts = [self._data["posts"][pid] for pid in c["post_ids"] if pid in self._data["posts"]]
            return {**c, "posts": sorted(posts, key=lambda p: p["day"])}

    def list_campaigns(self) -> list[dict]:
        with self._lock:
            ids = sorted(self._data["campaigns"], key=lambda i: self._data["campaigns"][i]["created_at"],
                         reverse=True)
        return [self.get_campaign(i) for i in ids]

    # --- posts -----------------------------------------------------------------------

    def get_post(self, post_id: str) -> Post | None:
        with self._lock:
            p = self._data["posts"].get(post_id)
            return dict(p) if p else None

    def update_post(self, post_id: str, **fields) -> Post:
        with self._lock:
            p = self._data["posts"][post_id]
            p.update(fields)
            self._save()
            return dict(p)

    def claim_for_publishing(self, post_id: str, from_statuses: tuple[str, ...]) -> Post | None:
        """Atomically move a post to 'publishing' if it's in one of `from_statuses`.

        The guard against double-posting: the scheduler and a "publish now" click can race,
        and only one of them may win.
        """
        with self._lock:
            p = self._data["posts"].get(post_id)
            if not p or p["status"] not in from_statuses:
                return None
            p["status"] = "publishing"
            p["attempts"] = p.get("attempts", 0) + 1
            self._save()
            return dict(p)

    def posts_with_status(self, *statuses: str) -> list[Post]:
        with self._lock:
            return [dict(p) for p in self._data["posts"].values() if p["status"] in statuses]

    def due_posts(self, now: datetime | None = None) -> list[Post]:
        now = now or utcnow()
        return [p for p in self.posts_with_status("scheduled")
                if datetime.fromisoformat(p["scheduled_at"]) <= now]

    def overdue_unapproved(self, now: datetime | None = None) -> list[Post]:
        """The other half of `due_posts`: posts nobody approved before their time came."""
        now = now or utcnow()
        return [p for p in self.posts_with_status("awaiting_approval")
                if datetime.fromisoformat(p["scheduled_at"]) <= now]


_json_store: Store | None = None
_override = None


def _json() -> Store:
    global _json_store
    if _json_store is None:
        _json_store = Store(config.STORE_PATH)
    return _json_store


def get_store(business_id: str | None = None):
    """The store for one business. Postgres when DATABASE_URL is set, JSON otherwise.

    The backend is chosen here, on first *use*, never at import: `app.py` imports this
    module before `load_dotenv()` has run, so deciding at import reads an environment
    that is not populated yet. v0 shipped that bug and quietly wrote every request to
    memory while a perfectly good database sat idle.

    The returned Postgres store is bound to a business and physically cannot see another
    one. The JSON store has no tenant concept at all, which is fine because it only runs
    single-tenant in tests and local demos.
    """
    if _override is not None:
        return _override
    if db.is_enabled():
        business_id = business_id or current_business_id()
        if not business_id:
            # current_business_id() raises rather than returning nothing, so reaching here
            # means someone passed an empty string in. PgStore(None) is unscoped, and an
            # unscoped store handed to a request is a cross-tenant read.
            raise RuntimeError("get_store() needs a business. Use worker_store() for "
                               "background work that legitimately spans tenants.")
        return PgStore(business_id)
    return _json()


def worker_store():
    """The scheduler's store: every business, because a sweep for due posts is
    cross-tenant by nature. The only unscoped door, deliberately named so that using it
    anywhere else is obvious in a diff."""
    if _override is not None:
        return _override
    if db.is_enabled():
        return PgStore(None)
    return _json()


def set_store(store) -> None:
    """Override both doors. Tests only."""
    global _override, _json_store
    _override = store
    if store is None:
        _json_store = None

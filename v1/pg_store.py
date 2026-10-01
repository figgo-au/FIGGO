"""Postgres-backed campaigns and posts. Replaces the JSON `Store` in production.

Same methods as `store.Store`, so nothing above this file changes.

**Tenant isolation is structural, not remembered.** A store is bound to one business at
construction and every query carries that filter. There is no per-method `business_id`
argument to forget, and no way to widen the scope of a store you already hold.

The scheduler is the one legitimate cross-tenant caller -- it sweeps every business for
posts that are due -- so it gets its own clearly-named door, `worker_store()`. Two doors,
and the unsafe one is obvious in a diff.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import db
from contracts import Campaign, Post

# Whitelist for update_post: field names reach SQL as identifiers, so they can never come
# from a caller unchecked.
_POST_COLUMNS = (
    "business_id", "campaign_id", "day", "scheduled_at", "timezone", "angle", "platforms",
    "instagram_caption", "facebook_post", "google_business_post", "hashtags",
    "image_headline", "image_brief", "rationale", "media_path", "status", "attempts",
    "results", "error", "approved_at", "source", "creative",
)
_POST_SELECT = "id, " + ", ".join(_POST_COLUMNS)

_CAMPAIGN_COLUMNS = ("business_id", "campaign_type", "title", "goal", "summary", "prompt",
                     "created_at", "source")
_CAMPAIGN_SELECT = "id, " + ", ".join(_CAMPAIGN_COLUMNS)


def _iso(value) -> str:
    return value.isoformat() if isinstance(value, datetime) else str(value)


def _post_row(row) -> Post:
    d = dict(zip(("id",) + _POST_COLUMNS, row))
    d["scheduled_at"] = _iso(d["scheduled_at"])
    d["approved_at"] = _iso(d["approved_at"]) if d["approved_at"] is not None else None
    d["platforms"] = list(d["platforms"] or [])
    d["hashtags"] = list(d["hashtags"] or [])
    d["results"] = d["results"] or {}
    d["creative"] = d["creative"] or None
    return d  # type: ignore[return-value]


def _campaign_row(row) -> dict:
    d = dict(zip(("id",) + _CAMPAIGN_COLUMNS, row))
    d["created_at"] = _iso(d["created_at"])
    return d


def _param(post: dict, column: str):
    """`results` is jsonb, encoded here. `source` is NOT NULL with no per-row default in
    code before this -- a post dict that omits it (hand-built in a test, mostly) would
    otherwise send an explicit NULL and fail the column's NOT NULL constraint, since a
    default only applies when a column is left out of the INSERT entirely, not when NULL
    is passed explicitly. Everything else goes across as-is.
    """
    if column == "results":
        return json.dumps(post.get(column))
    if column == "creative":
        value = post.get(column)
        return json.dumps(value) if value is not None else None
    if column == "source":
        return post.get(column) or "customer"
    return post.get(column)


def ensure_business(profile: dict) -> None:
    """Upsert a business row from a profile dict.

    Posts and campaigns carry a foreign key to `businesses`, so the row has to exist
    before anything can be saved against it. Called at startup for the demo business;
    onboarding will call it for real ones, which is why it takes a profile rather than
    hardcoding anything.
    """
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(
            "INSERT INTO businesses (id, name, industry, suburb, state, country, timezone,"
            " areas_served, phone, website, instagram_handle, team, brand_voice, avoid,"
            " is_demo) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)"
            " ON CONFLICT (id) DO UPDATE SET name = EXCLUDED.name,"
            " industry = EXCLUDED.industry, suburb = EXCLUDED.suburb,"
            " state = EXCLUDED.state, country = EXCLUDED.country,"
            " timezone = EXCLUDED.timezone, areas_served = EXCLUDED.areas_served,"
            " phone = EXCLUDED.phone, website = EXCLUDED.website,"
            " instagram_handle = EXCLUDED.instagram_handle, team = EXCLUDED.team,"
            " brand_voice = EXCLUDED.brand_voice, avoid = EXCLUDED.avoid",
            (profile["id"], profile["name"], profile.get("industry"), profile.get("suburb"),
             profile.get("state"), profile.get("country", "Australia"),
             profile.get("timezone", "Australia/Sydney"),
             json.dumps(profile.get("areas_served", [])), profile.get("phone"),
             profile.get("website"), profile.get("instagram_handle"),
             json.dumps(profile.get("team", [])), profile.get("brand_voice"),
             json.dumps(profile.get("avoid", [])), bool(profile.get("is_demo"))),
        )


def mark_baseline_generated(business_id: str) -> None:
    """Flip the one-way switch: this business's first-two-weeks auto-generation has run.
    Called once, after the campaign is actually saved -- never before, so a failed attempt
    (the agent asks a question instead of saving) leaves the door open to retry.

    A no-op without a database, same as the rest of the storage layer: the demo business
    and local dev never really "onboard", so there is nothing to flip and nothing to crash.
    """
    if not db.is_enabled():
        return
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(
            "UPDATE businesses SET baseline_generated_at = now() WHERE id = %s", (business_id,))


class PgStore:
    """Bound to one business, or to none at all for the worker's cross-tenant sweep."""

    def __init__(self, business_id: str | None) -> None:
        self.business_id = business_id

    def _scope(self) -> tuple[str, list]:
        """The WHERE fragment and params that pin a query to this store's business."""
        if self.business_id is None:
            return "", []
        return " AND business_id = %s", [self.business_id]

    # --- campaigns -------------------------------------------------------------------

    def save_campaign(self, campaign: Campaign, posts: list[Post]) -> None:
        """Upsert a campaign and insert its posts, in one transaction.

        A half-saved campaign -- some posts new, some left over from a previous attempt --
        would publish the wrong thing, so it lands whole or not at all.
        """
        placeholders = ", ".join(["%s"] * (len(_POST_COLUMNS) + 1))
        with db.connect() as conn, conn.transaction():
            with conn.cursor() as cur:
                cur.execute(
                    "INSERT INTO campaigns (id, business_id, campaign_type, title, goal,"
                    " summary, prompt, created_at, source) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)"
                    " ON CONFLICT (id) DO UPDATE SET campaign_type = EXCLUDED.campaign_type,"
                    " title = EXCLUDED.title, goal = EXCLUDED.goal,"
                    " summary = EXCLUDED.summary, prompt = EXCLUDED.prompt",
                    (campaign["id"], campaign["business_id"], campaign["campaign_type"],
                     campaign["title"], campaign.get("goal"), campaign.get("summary"),
                     campaign.get("prompt"), campaign["created_at"],
                     campaign.get("source", "customer")),
                )
                for post in posts:
                    cur.execute(
                        f"INSERT INTO posts (id, {', '.join(_POST_COLUMNS)})"
                        f" VALUES ({placeholders}) ON CONFLICT (id) DO NOTHING",
                        [post["id"]] + [_param(post, c) for c in _POST_COLUMNS],
                    )

    def delete_posts(self, post_ids: list[str]) -> None:
        if not post_ids:
            return
        scope, params = self._scope()
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"DELETE FROM posts WHERE id = ANY(%s){scope}",
                        [list(post_ids)] + params)

    def get_campaign(self, campaign_id: str) -> dict | None:
        scope, params = self._scope()
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {_CAMPAIGN_SELECT} FROM campaigns WHERE id = %s{scope}",
                        [campaign_id] + params)
            row = cur.fetchone()
            if row is None:
                return None
            campaign = _campaign_row(row)
            cur.execute(f"SELECT {_POST_SELECT} FROM posts WHERE campaign_id = %s"
                        " ORDER BY day", (campaign_id,))
            posts = [_post_row(r) for r in cur.fetchall()]
        # post_ids is derived rather than stored, so the two can never disagree.
        return {**campaign, "post_ids": [p["id"] for p in posts], "posts": posts}

    def list_campaigns(self) -> list[dict]:
        scope, params = self._scope()
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {_CAMPAIGN_SELECT} FROM campaigns WHERE true{scope}"
                        " ORDER BY created_at DESC", params)
            campaigns = [_campaign_row(r) for r in cur.fetchall()]
            ids = [c["id"] for c in campaigns]
            by_campaign: dict[str, list] = {i: [] for i in ids}
            if ids:
                # One query for every campaign's posts, not one query per campaign.
                cur.execute(f"SELECT {_POST_SELECT} FROM posts WHERE campaign_id = ANY(%s)"
                            " ORDER BY campaign_id, day", (ids,))
                for r in cur.fetchall():
                    post = _post_row(r)
                    by_campaign[post["campaign_id"]].append(post)
        return [{**c, "post_ids": [p["id"] for p in by_campaign[c["id"]]],
                 "posts": by_campaign[c["id"]]} for c in campaigns]

    # --- posts -----------------------------------------------------------------------

    def get_post(self, post_id: str) -> Post | None:
        scope, params = self._scope()
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {_POST_SELECT} FROM posts WHERE id = %s{scope}",
                        [post_id] + params)
            row = cur.fetchone()
        return _post_row(row) if row else None

    def update_post(self, post_id: str, **fields) -> Post:
        unknown = set(fields) - set(_POST_COLUMNS)
        if unknown:
            raise ValueError(f"unknown post columns: {sorted(unknown)}")
        if not fields:
            current = self.get_post(post_id)
            if current is None:
                raise KeyError(post_id)
            return current

        assignments = ", ".join(f"{c} = %s" for c in fields)
        values = [_param(fields, c) for c in fields]
        scope, params = self._scope()
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"UPDATE posts SET {assignments} WHERE id = %s{scope}"
                        f" RETURNING {_POST_SELECT}", values + [post_id] + params)
            row = cur.fetchone()
        if row is None:
            raise KeyError(post_id)
        return _post_row(row)

    def claim_for_publishing(self, post_id: str, from_statuses: tuple[str, ...]) -> Post | None:
        """Move a post to 'publishing' only if it is still in one of `from_statuses`.

        One conditional UPDATE, which Postgres evaluates under a row lock. If the
        scheduler and a "publish now" click race, one UPDATE matches and the other finds
        the status already changed and returns nothing -- so a post cannot go out twice.

        SELECT ... FOR UPDATE SKIP LOCKED would be the tool for pulling unknown work off a
        queue. Here the row is known by id, and the conditional UPDATE is both simpler and
        a single round trip.
        """
        scope, params = self._scope()
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE posts SET status = 'publishing', attempts = attempts + 1"
                f" WHERE id = %s AND status = ANY(%s){scope}"
                f" RETURNING {_POST_SELECT}",
                [post_id, list(from_statuses)] + params,
            )
            row = cur.fetchone()
        return _post_row(row) if row else None

    def posts_with_status(self, *statuses: str) -> list[Post]:
        scope, params = self._scope()
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {_POST_SELECT} FROM posts WHERE status = ANY(%s){scope}"
                        " ORDER BY scheduled_at", [list(statuses)] + params)
            return [_post_row(r) for r in cur.fetchall()]

    def due_posts(self, now: datetime | None = None) -> list[Post]:
        now = now or datetime.now(timezone.utc)
        scope, params = self._scope()
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {_POST_SELECT} FROM posts WHERE status = 'scheduled'"
                        f" AND scheduled_at <= %s{scope} ORDER BY scheduled_at",
                        [now] + params)
            return [_post_row(r) for r in cur.fetchall()]

    def overdue_unapproved(self, now: datetime | None = None) -> list[Post]:
        """Posts nobody approved before their time came.

        The scheduler only ever publishes `scheduled` posts, so one left `awaiting_approval`
        was never at risk of going out unapproved -- but it was also never at risk of
        *telling anyone*. This is the other half of `due_posts`: what the sweep in
        `scheduler.py` moves to `expired` instead of silently leaving stuck.
        """
        now = now or datetime.now(timezone.utc)
        scope, params = self._scope()
        with db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {_POST_SELECT} FROM posts WHERE status = 'awaiting_approval'"
                        f" AND scheduled_at <= %s{scope} ORDER BY scheduled_at",
                        [now] + params)
            return [_post_row(r) for r in cur.fetchall()]

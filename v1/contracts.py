"""Shared shapes: the seam between the campaign generator (Nikhil) and the posts table
and worker (Kalam).

Per PHASE1_PLAN.md §8, change this file only on a PR both of us approve.

DRAFT — not yet agreed with Kalam. Differences from his plan to discuss:
- Adds a `publishing` status between `scheduled` and `published`. Zernio returns
  "processing" after publishNow, and a post in that window must not be picked up again.
- Results are per platform, because one post goes to several platforms and they can
  succeed and fail independently.
"""

from __future__ import annotations

from typing import Literal, TypedDict

PostStatus = Literal[
    "awaiting_approval",   # generated, the customer hasn't said yes
    "scheduled",           # approved, waiting for its time
    "publishing",          # sent to the publisher, not confirmed live yet
    "published",           # live on at least one platform, nothing left in flight
    "failed",              # nothing went live and retries are exhausted
]

Platform = Literal["instagram", "facebook", "google_business"]
PLATFORMS: tuple[str, ...] = ("instagram", "facebook", "google_business")

PlatformStatus = Literal["processing", "published", "failed", "skipped"]


class PlatformResult(TypedDict):
    status: PlatformStatus
    external_id: str | None     # the publisher's post id (Zernio post id)
    url: str | None             # live link once published
    error: str | None


class Post(TypedDict):
    id: str
    campaign_id: str
    day: int
    scheduled_at: str           # UTC ISO-8601. Never local time.
    timezone: str               # IANA name, e.g. "Australia/Sydney" — for display only
    angle: str
    platforms: list[str]
    instagram_caption: str      # without hashtags
    facebook_post: str
    google_business_post: str
    hashtags: list[str]
    image_headline: str
    image_brief: str            # instructions for the image model (next phase)
    rationale: str
    media_path: str | None
    status: PostStatus
    attempts: int
    results: dict[str, PlatformResult]
    error: str | None


class Campaign(TypedDict):
    id: str
    business_id: str
    campaign_type: str
    title: str
    goal: str
    summary: str
    prompt: str                 # what the customer asked for, verbatim
    created_at: str             # UTC ISO-8601
    post_ids: list[str]

"""Shared shapes: the seam between the campaign generator (Nikhil) and the posts table
and worker (Kalam).

Per PHASE1_PLAN.md §8, change this file only on a PR both of us approve.

DRAFT — under review between us. State of the discussion:

Nikhil proposed, Kalam accepts:
- A `publishing` status between `scheduled` and `published`. Zernio returns "processing"
  after publishNow, and a post in that window must not be picked up again. Correct fix
  for the double-publish race.
- Per-platform results, because one post goes to several platforms and they can succeed
  and fail independently.

Kalam proposed, Nikhil agreed (2026-09-28 handover: "you were right"):
- `business_id` on `Post`, not only on `Campaign`. Every tenant-scoped query on posts
  otherwise has to join through campaigns, which makes the filter easy to forget -- and
  a forgotten filter shows one customer another customer's content. Denormalised here so
  the filter is impossible to omit.

Kalam proposes, pending Nikhil:
- An `expired` status on `Post`. A post left `awaiting_approval` past its scheduled time
  had nowhere to go before this: the scheduler correctly never publishes it (only
  `scheduled` posts are due), but nothing told anyone, and the dashboard kept counting it
  as actionable -- real data from Nikhil's demo showed four posts stuck like this at once.
  A sweep in `scheduler.py` moves it here automatically; from `expired`, rescheduling a
  new time sends it back to `awaiting_approval`, or it can be discarded.
- `approved_at` on `Post`. Analytics needs "median time from generated to approved"
  (`v1/docs/HANDOVER_UI.md` §4), and nothing recorded *when* a post was approved --
  `scheduled_at` is the intended posting time, not the approval moment. Set by
  `POST /api/posts/{id}/approve` and its all-in-one sibling; cleared by unapprove.
  Starts empty for every post approved before this shipped -- the metric is honest about
  having no history, not backfilled with a guess.
- `source` on both `Campaign` and `Post` (Nikhil's own proposal, 2026-09-29 handover):
  `"customer"` for a real conversation, `"baseline"` for the auto-generated-at-signup
  campaigns planned next. Denormalised onto `Post` too for the same reason as
  `business_id` -- the Posts tab filters posts directly, and a filter that needs a join
  back to its campaign is a filter that's easy to leave out. Unlike `expired`/
  `approved_at`, this one backfills safely: every campaign that exists today really was
  customer-initiated (the auto-generator doesn't exist yet), so the migration default is
  `'customer'`, not null.
"""

from __future__ import annotations

from typing import Literal, TypedDict

PostStatus = Literal[
    "awaiting_approval",   # generated, the customer hasn't said yes
    "scheduled",           # approved, waiting for its time
    "publishing",          # sent to the publisher, not confirmed live yet
    "published",           # live on at least one platform, nothing left in flight
    "failed",              # nothing went live and retries are exhausted
    "expired",             # still awaiting approval when its scheduled time passed
]

CampaignSource = Literal["customer", "baseline", "flash", "own"]   # a real conversation, auto-written at signup, a same-week flash offer, or a post the owner wrote themselves (New post)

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
    business_id: str            # denormalised from Campaign: see the note at the top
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
    image_brief: str            # for the owner: which of their photos would suit
                                # this post. Never sent to the image model.
    rationale: str
    media_path: str | None
    status: PostStatus
    attempts: int
    results: dict[str, PlatformResult]
    error: str | None
    approved_at: str | None    # UTC ISO-8601, set on approval. None until approved once.
    source: CampaignSource      # denormalised from Campaign -- see the note at the top
    # The creative spec and the provenance of the post's picture: family, micro label, key
    # points, image prompt, layout, source, labels, provenance, background path. Documented
    # in campaigns/creative.py; None for posts saved before it existed.
    creative: dict | None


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
    source: CampaignSource

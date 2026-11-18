"""The dashboard's answer format: what the screens receive (FIGG-25).

Written as Pydantic models, so the code is the written-down format: FastAPI publishes it at
/docs once the routes exist. The routes wait for business set-up on main (which business is
this person, which accounts it linked); these models and builders don't need it.

    GET /api/insights             -> DashboardOut: every platform's card, and enquiries
    GET /api/insights/{platform}  -> PlatformDetailOut: one card plus its posts
    Both take ?range=7d|30d|90d, or ?from=YYYY-MM-DD&to=YYYY-MM-DD (FIGG-29; insights/period.py),
    and say which period they cover, with the limits the page's picker must keep to.

What the browser gets, and what it never gets:
- Each platform has its own card, always both, in a fixed order; nothing is combined
  across platforms. The card's "platform" is the source of every number on it.
- Unknown numbers are null ("—"), never 0.
- Older numbers carry the time they were fetched and why they couldn't be updated.
- No linked-account ids and no Zernio wording: those stay on the server.
- Enquiries are one dashboard-level entry, "not available yet" (Kalam, 29 Oct).
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from insights import highlights
from insights import period as periods
from insights.performance import PLATFORMS, PostPerformance
from insights.snapshot import Shown
from insights.summary import ACCOUNT_METRICS, GROUPS

Platform = Literal["instagram", "facebook"]
CardState = Literal["fetching", "not_connected", "unavailable", "no_posts", "counting", "ready"]
GroupName = Literal["all", "figgo", "elsewhere"]
Counts = dict[str, int | None]

FETCHING_MESSAGE = "We're fetching your numbers for the first time. Check back shortly."
ENQUIRIES_MESSAGE = "Enquiries will show here once FIGGO can record them."


PresetName = Literal["7d", "30d", "90d"]


class PeriodOut(BaseModel):
    """The period the numbers cover (Sydney days, both included), and what the page may
    offer: its picker's limits come from here, so the page and the server can't disagree."""
    model_config = ConfigDict(populate_by_name=True)
    from_: date = Field(alias="from")
    to: date
    preset: PresetName | None       # null: the person's own dates
    default_preset: PresetName
    earliest: date                  # the earliest start day allowed
    latest: date                    # today, in Sydney: the latest end day allowed
    max_days: int
    time_zone: str


class GroupOut(BaseModel):
    posts_ready: int                # settled posts, counted in the totals
    posts_counting: int             # posts still inside the platform's reporting delay
    totals: Counts                  # empty when no post in the group has settled


class AccountOut(BaseModel):
    scope: Literal["whole_account"] = "whole_account"   # not split by where posts were made
    figures: Counts
    up_to: date | None              # the figures cover days up to this one


class PostOut(BaseModel):
    post_id: str
    published_at: datetime | None
    url: str | None
    media_type: str | None
    caption: str | None             # the first 100 characters, to recognise the post
    thumbnail: str | None           # the post's picture (https only); links can expire
    origin: Literal["figgo", "elsewhere"]
    state: Literal["counting", "ready"]
    metrics: Counts                 # empty while counting
    last_updated: datetime | None


HighlightKind = Literal["best_post", "post_types", "origins"]


class SideOut(BaseModel):
    name: str                       # a kind of post ("image", "carousel"...) or "figgo"/"elsewhere"
    posts: int
    usual: float | None             # median views; null when this side has too few posts


class HighlightOut(BaseModel):
    """One "What's working" fact (insights/highlights.py). The page words it."""
    kind: HighlightKind
    enough: bool
    needed: int                     # more posts needed before it says anything
    post: PostOut | None = None     # best_post: the post itself, so the page can name it
    best: int | None = None
    usual: float | None = None
    times: float | None = None      # only when the lead is clear
    sides: list[SideOut] = []
    winner: str | None = None       # only when the lead is clear


class PlatformCardOut(BaseModel):
    platform: Platform
    state: CardState
    message: str | None
    groups: dict[GroupName, GroupOut]
    account: AccountOut
    highlights: list[HighlightOut]  # "What's working"; empty when there are no numbers
    last_updated: datetime | None   # the oldest update among the numbers shown
    delayed: bool                   # some numbers may still change
    truncated: bool                 # only the latest posts are included
    fetched_at: datetime | None     # when these numbers were fetched
    stale_since: datetime | None    # set when older numbers are shown because a fetch failed
    stale_reason: str | None
    notes: list[str]


class PlatformDetailOut(PlatformCardOut):
    period: PeriodOut
    posts: list[PostOut]


class EnquiriesOut(BaseModel):
    state: Literal["not_available"]
    message: str


class DashboardOut(BaseModel):
    period: PeriodOut
    platforms: list[PlatformCardOut]
    enquiries: EnquiriesOut


def period_out(period: periods.Period, now: datetime) -> PeriodOut:
    return PeriodOut(from_=period.since, to=period.until, preset=period.preset,
                     default_preset=periods.DEFAULT_PRESET, earliest=periods.earliest(now),
                     latest=periods.today(now), max_days=periods.MAX_DAYS,
                     time_zone=periods.REPORTING_TZ.key)


def card_out(platform: str, shown: Shown | None) -> PlatformCardOut:
    """One platform's card. `shown` is None when nothing has been fetched for it yet."""
    if shown is None:
        return PlatformCardOut(
            platform=platform, state="fetching", message=FETCHING_MESSAGE,
            groups={g: GroupOut(posts_ready=0, posts_counting=0, totals={}) for g in GROUPS},
            account=AccountOut(figures={name: None for name in ACCOUNT_METRICS[platform]}, up_to=None),
            highlights=[], last_updated=None, delayed=False, truncated=False, fetched_at=None,
            stale_since=None, stale_reason=None, notes=[])
    card = shown.card
    return PlatformCardOut(
        platform=card.platform, state=card.state, message=card.message,
        groups={name: GroupOut(posts_ready=g.posts_ready, posts_counting=g.posts_counting,
                               totals=dict(g.totals))
                for name, g in card.groups.items()},
        account=AccountOut(figures=dict(card.account), up_to=card.account_until),
        highlights=_highlights_out(card.posts) if card.state in ("ready", "counting") else [],
        last_updated=card.last_updated, delayed=card.delayed, truncated=card.truncated,
        fetched_at=shown.fetched_at, stale_since=shown.stale_since, stale_reason=shown.stale_reason,
        notes=list(card.notes))


def detail_out(platform: str, period: periods.Period, now: datetime, shown: Shown | None) -> PlatformDetailOut:
    posts = [] if shown is None else [_post_out(p) for p in shown.card.posts]
    return PlatformDetailOut(**card_out(platform, shown).model_dump(), period=period_out(period, now), posts=posts)


def dashboard_out(period: periods.Period, now: datetime, shown_by_platform: dict[str, Shown | None]) -> DashboardOut:
    return DashboardOut(
        period=period_out(period, now),
        platforms=[card_out(p, shown_by_platform.get(p)) for p in PLATFORMS],
        enquiries=EnquiriesOut(state="not_available", message=ENQUIRIES_MESSAGE))


def _highlights_out(posts: list[PostPerformance]) -> list[HighlightOut]:
    by_id = {p.post_id: p for p in posts}
    out = []
    for f in highlights.facts(posts):
        best = by_id.get(f.post_id) if f.post_id else None
        out.append(HighlightOut(
            kind=f.kind, enough=f.enough, needed=f.needed,
            post=_post_out(best) if best else None, best=f.best, usual=f.usual, times=f.times,
            sides=[SideOut(name=s.name, posts=s.posts, usual=s.usual) for s in f.sides],
            winner=f.winner))
    return out


def _post_out(p: PostPerformance) -> PostOut:
    # account_id is left out on purpose: it stays on the server.
    return PostOut(post_id=p.post_id, published_at=p.published_at, url=p.url,
                   media_type=p.media_type, caption=p.caption, origin=p.origin, state=p.state,
                   metrics=dict(p.metrics), last_updated=p.last_updated, thumbnail=p.thumbnail)


__all__ = ["DashboardOut", "PeriodOut", "PlatformCardOut", "PlatformDetailOut", "period_out",
           "card_out", "detail_out", "dashboard_out"]

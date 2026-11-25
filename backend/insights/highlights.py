""""What's working": a few facts about one platform's posts, under its card (Kalam, 9 Nov 2026).

Facts, not sentences: the page words them. Each fact says whether there is enough to go on,
and if not, how many more posts it needs (except FIGGO vs elsewhere, below).

The rules:
- Compared by views, the one number with enough activity to compare on small accounts.
- Only settled posts with known views count. A post still being counted, or whose views are
  unknown, is left out and doesn't count towards a minimum: unknown is never 0.
- "Usual" is the median: the middle post. One post that takes off would drag an average up
  and make every other post look poor; it barely moves the middle.
- Nothing is called a winner, and no "N times" is given, unless the higher number is at
  least 1.5 times the lower AND at least 10 more (`is_clear`). On real Instagram numbers
  photos usually got 5 views and carousels 3.5: a rule on the ratio alone would have
  announced that photos do better.
- The business is compared only with itself. No industry averages.
- "Made through FIGGO vs made elsewhere" appears only when both sides have enough posts; it
  never asks for more, because asking for posts made elsewhere would be FIGGO nudging an
  owner to post outside FIGGO.

Instagram and Facebook are never combined: each card gets its own facts.
"""

from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from datetime import datetime, timezone

from insights.performance import ORIGINS, PostPerformance

METRIC = "views"
MIN_POSTS_BEST = 5          # best post vs usual
MIN_PER_SIDE = 3            # each side of a comparison
CLEAR_RATIO = 1.5           # a winner is at least this many times the other...
CLEAR_GAP = 10              # ...and at least this many views more

KINDS = ("best_post", "post_types", "origins")      # the order the facts come in


@dataclass(frozen=True)
class Side:
    name: str                       # a kind of post ("image", "carousel"...) or an origin
    posts: int                      # settled posts with known views
    usual: float | None             # their median views; None under MIN_PER_SIDE


@dataclass(frozen=True)
class Fact:
    kind: str                       # one of KINDS
    enough: bool
    needed: int = 0                 # more posts needed before it says anything; 0 if enough
    # best_post
    post_id: str | None = None
    best: int | None = None
    usual: float | None = None
    times: float | None = None      # best / usual, one decimal place; only when the lead is clear
    # post_types and origins
    sides: tuple[Side, ...] = field(default_factory=tuple)
    winner: str | None = None       # a side's name, only when its lead is clear


def is_clear(high: float, low: float) -> bool:
    """Is `high` clearly ahead of `low`? At least 1.5 times as much and at least 10 more."""
    return high - low >= CLEAR_GAP and high >= CLEAR_RATIO * low


def usual(values: list[int]) -> float:
    """The middle value (the median); with an even count, halfway between the middle two."""
    return statistics.median(values)


def _counted(posts: list[PostPerformance]) -> list[PostPerformance]:
    out = []
    for p in posts:
        value = p.metrics.get(METRIC) if p.state == "ready" else None
        if isinstance(value, int) and not isinstance(value, bool):
            out.append(p)
    return out


def _views(p: PostPerformance) -> int:
    return p.metrics[METRIC]


_OLDEST = datetime.min.replace(tzinfo=timezone.utc)


def _best_post(counted: list[PostPerformance]) -> Fact:
    if len(counted) < MIN_POSTS_BEST:
        return Fact("best_post", enough=False, needed=MIN_POSTS_BEST - len(counted))
    # Most views; on a tie the newer post (one with no date counts as oldest).
    best = max(counted, key=lambda p: (_views(p), p.published_at or _OLDEST))
    middle = usual([_views(p) for p in counted])
    lead = is_clear(_views(best), middle) and middle > 0
    return Fact("best_post", enough=True, post_id=best.post_id, best=_views(best), usual=middle,
                times=round(_views(best) / middle, 1) if lead else None)


def _side(name: str, members: list[PostPerformance]) -> Side:
    enough = len(members) >= MIN_PER_SIDE
    return Side(name, len(members), usual([_views(p) for p in members]) if enough else None)


def _winner(sides: list[Side]) -> str | None:
    ranked = sorted((s for s in sides if s.usual is not None), key=lambda s: s.usual, reverse=True)
    if len(ranked) < 2:
        return None
    first, second = ranked[0], ranked[1]
    return first.name if is_clear(first.usual, second.usual) else None


def _post_types(counted: list[PostPerformance]) -> Fact:
    by_kind: dict[str, list[PostPerformance]] = {}
    for p in counted:
        if isinstance(p.media_type, str) and p.media_type:
            by_kind.setdefault(p.media_type, []).append(p)
    # Highest usual views first; kinds without enough posts after them, then by name.
    sides = sorted((_side(k, m) for k, m in by_kind.items()),
                   key=lambda s: (s.usual is None, -(s.usual or 0), -s.posts, s.name))
    qualified = [s for s in sides if s.usual is not None]
    if len(qualified) >= 2:
        return Fact("post_types", enough=True, sides=tuple(sides), winner=_winner(sides))
    counts = sorted((s.posts for s in sides), reverse=True)
    second = counts[1] if len(counts) > 1 else 0
    return Fact("post_types", enough=False, needed=MIN_PER_SIDE - second, sides=tuple(sides))


def _origins(counted: list[PostPerformance]) -> Fact | None:
    sides = [_side(o, [p for p in counted if p.origin == o]) for o in ORIGINS]   # figgo, elsewhere
    if any(s.usual is None for s in sides):
        return None
    return Fact("origins", enough=True, sides=tuple(sides), winner=_winner(sides))


def facts(posts: list[PostPerformance]) -> list[Fact]:
    """The facts for one platform's posts in the period, in a fixed order."""
    counted = _counted(posts)
    out = [_best_post(counted), _post_types(counted)]
    origins = _origins(counted)
    if origins is not None:
        out.append(origins)
    return out


__all__ = ["Fact", "Side", "facts", "is_clear", "usual", "KINDS",
           "MIN_POSTS_BEST", "MIN_PER_SIDE", "CLEAR_RATIO", "CLEAR_GAP"]

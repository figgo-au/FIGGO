"""
One post per platform per local day, per business, across all campaigns.

Pure logic, no database access. Callers load a business's posts, turn them into
PostView objects with view_from_post(), ask this module what to do, and then
apply the result in their own store. Because of that, the tests for this module
never touch Supabase.

Policy:
  * Customer campaigns beat the written-for-you baseline.
  * A baseline post that is still awaiting_approval is "flexible":
      - if it has other platforms that day, only the clashing platform is dropped;
      - otherwise the whole post moves to the next free day after the campaign ends.
  * Everything else is "fixed": approved (scheduled) baseline posts, anything
    published, and every customer campaign post. A new post that lands on a fixed
    platform-day is refused, with a message that names the slot.
  * When a baseline campaign is being generated, every existing post counts as fixed.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta, timezone
from typing import Iterable, Optional

# --- Adjust these to match your codebase ------------------------------------

BASELINE = "baseline"                 # campaign.source of the written-for-you fortnight
FLASH = "flash"                       # campaign.source of a same-week flash offer
OWN = "own"                           # campaign.source of the owner's own posts (New post)
FLEXIBLE_STATUS = "awaiting_approval"  # the only baseline status that may be moved
# Statuses that hold a platform-day. Any other status (expired, failed,
# skipped, deleted...) frees the slot.
OCCUPYING_STATUSES = {"awaiting_approval", "scheduled", "publishing", "published"}

PLATFORM_LABELS = {
    "instagram": "Instagram",
    "facebook": "Facebook",
    "google_business": "Google Business",
}

MAX_BUMP_SEARCH_DAYS = 60

# -----------------------------------------------------------------------------


@dataclass(frozen=True)
class PostView:
    id: str
    campaign_id: str
    source: str            # campaign.source: "baseline" or anything else (= customer)
    status: str
    local_day: date        # the day in the business's timezone
    platforms: tuple
    campaign_name: str = ""

    @property
    def occupies(self) -> bool:
        return self.status in OCCUPYING_STATUSES and bool(self.platforms)

    @property
    def flexible(self) -> bool:
        return self.source == BASELINE and self.status == FLEXIBLE_STATUS


def view_from_post(post: dict, *, source: str, tz, campaign_name: str = "") -> PostView:
    """Adapter: the only function that knows your post dict's field names."""
    return PostView(
        id=post["id"],
        campaign_id=post["campaign_id"],
        source=source,
        status=post["status"],
        local_day=to_local_day(post["scheduled_at"], tz),
        platforms=tuple(post["platforms"]),
        campaign_name=campaign_name,
    )


# --- Time helpers ------------------------------------------------------------

def parse_dt(value) -> datetime:
    if isinstance(value, datetime):
        dt = value
    else:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)  # naive timestamps are treated as UTC
    return dt


def to_local_day(value, tz) -> date:
    return parse_dt(value).astimezone(tz).date()


def reschedule_to_day(value, new_day: date, tz) -> datetime:
    """Same local clock time on new_day, returned in UTC.

    DST-safe: Sydney/Melbourne switch to daylight time on 4 Oct 2026, so adding
    timedelta(days=n) to a UTC timestamp would shift a moved 9:00am post to 10:00am.
    """
    local = parse_dt(value).astimezone(tz)
    return datetime.combine(new_day, local.time(), tzinfo=tz).astimezone(timezone.utc)


def _fmt_day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"      # Thu 1 Oct


def _fmt_short(d: date) -> str:
    return f"{d.day} {d:%b}"             # 1 Oct


def _label(platform: str) -> str:
    return PLATFORM_LABELS.get(platform, platform)


# --- Occupancy ---------------------------------------------------------------

def slot_map(views: Iterable[PostView]) -> dict:
    """(platform, day) -> [PostView, ...] for every post that holds a slot."""
    taken = defaultdict(list)
    for v in views:
        if v.occupies:
            for p in v.platforms:
                taken[(p, v.local_day)].append(v)
    return taken


def _blocks(occupant: PostView, new_source: str) -> bool:
    # A post the owner writes and places themselves (New post) goes exactly where they put
    # it: it never blocks the calendar and nothing blocks it.
    if new_source == OWN or occupant.source == OWN:
        return False
    # A flash offer is a same-week push on top of the regular calendar: it may share a
    # platform-day with the planned posts (in either direction), but two flash posts never
    # share one.
    if new_source == FLASH or occupant.source == FLASH:
        return new_source == FLASH and occupant.source == FLASH
    return new_source == BASELINE or not occupant.flexible


@dataclass(frozen=True)
class Clash:
    platform: str
    day: date
    post_id: str           # the new post that wants the slot
    taken_by: PostView     # who already holds it (may be another new post)


def find_clashes(new_posts, existing, *, new_source: str,
                 ignore_campaign_id: Optional[str] = None) -> list:
    """Platform-days the new posts may not use.

    ignore_campaign_id: pass the campaign's own id when re-saving an edited
    campaign, so its old posts don't clash with its new ones.
    """
    others = [v for v in existing if v.campaign_id != ignore_campaign_id]
    taken = slot_map(others)
    clashes, seen = [], {}
    for v in sorted(new_posts, key=lambda v: (v.local_day, v.id)):
        for p in v.platforms:
            key = (p, v.local_day)
            if key in seen:                           # two posts in the same campaign
                clashes.append(Clash(p, v.local_day, v.id, seen[key]))
                continue
            seen[key] = v
            for occ in taken.get(key, []):
                if _blocks(occ, new_source):
                    clashes.append(Clash(p, v.local_day, v.id, occ))
    return clashes


def _owner(v: PostView, new_ids: set) -> str:
    if v.id in new_ids:
        return "another post in this campaign"
    if v.status == "published":
        return "a post that has already gone out"
    if v.source == BASELINE:
        return "an approved written-for-you post" if not v.flexible else "a written-for-you post"
    return f"the campaign '{v.campaign_name}'" if v.campaign_name else "another of the customer's campaigns"


def slot_error(new_posts, existing, *, new_source: str,
               ignore_campaign_id: Optional[str] = None) -> Optional[str]:
    """None if the new posts fit, otherwise a message for the model to act on."""
    new_posts = list(new_posts)
    clashes = find_clashes(new_posts, existing, new_source=new_source,
                           ignore_campaign_id=ignore_campaign_id)
    if not clashes:
        return None

    others = [v for v in existing if v.campaign_id != ignore_campaign_id]
    blocked = defaultdict(set)                        # day -> platforms unavailable
    for (p, d), occs in slot_map(others).items():
        if any(_blocks(o, new_source) for o in occs):
            blocked[d].add(p)
    used_by_new = defaultdict(set)
    for v in new_posts:
        used_by_new[v.local_day].update(v.platforms)
    new_ids = {v.id for v in new_posts}

    lines = ["Not saved: each platform can have at most one post per day. These are taken:"]
    done = set()
    for c in clashes:
        key = (c.post_id, c.platform, c.day)
        if key in done:
            continue
        done.add(key)
        free = [p for p in PLATFORM_LABELS if p not in blocked[c.day] and p not in used_by_new[c.day]]
        hint = f"Free that day: {', '.join(_label(p) for p in free)}." if free else "Nothing is free that day, so use another day."
        lines.append(f"- {_label(c.platform)} on {_fmt_day(c.day)} is taken by "
                     f"{_owner(c.taken_by, new_ids)}. {hint}")
    lines.append("Change the platform or the day for these posts and try again.")
    return "\n".join(lines)


# --- Moving baseline posts out of the way -------------------------------------

@dataclass(frozen=True)
class Move:
    post_id: str
    from_day: date
    to_day: date


@dataclass(frozen=True)
class Drop:
    post_id: str
    day: date
    platforms: tuple       # platforms removed from this post


@dataclass
class BumpPlan:
    moves: list = field(default_factory=list)
    drops: list = field(default_factory=list)
    unplaced: list = field(default_factory=list)   # post ids with no free day in range
    campaign_end: Optional[date] = None

    @property
    def empty(self) -> bool:
        return not (self.moves or self.drops or self.unplaced)


def plan_baseline_bumps(new_posts, existing, *,
                        ignore_campaign_id: Optional[str] = None) -> BumpPlan:
    """What happens to flexible baseline posts when a customer campaign is saved.

    Call only after slot_error() returned None, so the only clashes left are
    with flexible baseline posts.
    """
    new_posts = list(new_posts)
    new_taken = {(p, v.local_day) for v in new_posts for p in v.platforms}
    if not new_taken:
        return BumpPlan()
    end = max(v.local_day for v in new_posts)
    plan = BumpPlan(campaign_end=end)

    others = [v for v in existing if v.campaign_id != ignore_campaign_id and v.occupies]
    occ = defaultdict(set)                            # live occupancy while planning
    for v in others:
        for p in v.platforms:
            occ[(p, v.local_day)].add(v.id)
    for key in new_taken:
        occ[key].add("__new__")

    victims = sorted(
        (v for v in others if v.flexible and any((p, v.local_day) in new_taken for p in v.platforms)),
        key=lambda v: (v.local_day, v.id),
    )
    for v in victims:
        hit = tuple(p for p in v.platforms if (p, v.local_day) in new_taken)
        keep = tuple(p for p in v.platforms if p not in hit)
        if keep:                                      # still has a platform that day
            plan.drops.append(Drop(v.id, v.local_day, hit))
            for p in hit:
                occ[(p, v.local_day)].discard(v.id)
            continue

        for p in v.platforms:
            occ[(p, v.local_day)].discard(v.id)
        day = end + timedelta(days=1)
        for _ in range(MAX_BUMP_SEARCH_DAYS):
            if all(not occ[(p, day)] for p in v.platforms):
                plan.moves.append(Move(v.id, v.local_day, day))
                for p in v.platforms:
                    occ[(p, day)].add(v.id)
                break
            day += timedelta(days=1)
        else:
            plan.unplaced.append(v.id)
    return plan


def apply_plan_to_views(views, plan: BumpPlan) -> list:
    """The views as they'd look after the plan. Used by tests; handy for dry runs."""
    moves = {m.post_id: m for m in plan.moves}
    drops = {d.post_id: d for d in plan.drops}
    out = []
    for v in views:
        if v.id in moves:
            v = replace(v, local_day=moves[v.id].to_day)
        elif v.id in drops:
            v = replace(v, platforms=tuple(p for p in v.platforms if p not in drops[v.id].platforms))
        out.append(v)
    return out


def summarize_bumps(plan: BumpPlan) -> str:
    """One or two sentences for the customer-facing reply. Empty if nothing changed."""
    parts = []
    if plan.moves:
        n = len(plan.moves)
        noun = "post" if n == 1 else "posts"
        parts.append(f"Adding this moved {n} of your written-for-you {noun} "
                     f"to after {_fmt_short(plan.campaign_end)}.")
    if plan.drops:
        n = len(plan.drops)
        dropped = sorted({p for d in plan.drops for p in d.platforms})
        names = " and ".join(_label(p) for p in dropped)
        noun = "post" if n == 1 else "posts"
        parts.append(f"On days this campaign uses {names}, {n} written-for-you {noun} "
                     f"will go out on the other platforms only.")
    return " ".join(parts)


# --- What the model is told up front -----------------------------------------

def scheduling_context_lines(existing, *, today: date, days: int = 21, for_source: str,
                             ignore_campaign_id: Optional[str] = None) -> str:
    """Taken platform-days for _scheduling_context. for_source is the campaign being planned."""
    taken = slot_map(v for v in existing if v.campaign_id != ignore_campaign_id)
    by_day = defaultdict(list)
    for (p, d), occs in taken.items():
        if today <= d < today + timedelta(days=days):
            by_day[d].append((p, occs))

    rule = "Rule: at most one post per platform per day, across all campaigns."
    if not by_day:
        return rule + " No platform-days are taken yet."

    lines = [rule, "Platform-days already taken:"]
    for d in sorted(by_day):
        items = []
        for p, occs in sorted(by_day[d], key=lambda x: x[0]):
            fixed = any(_blocks(o, for_source) for o in occs)
            customer = [o for o in occs if o.source != BASELINE]
            if customer:
                who = f"campaign '{customer[0].campaign_name}'" if customer[0].campaign_name else "customer campaign"
            elif any(not o.flexible for o in occs):
                who = "written-for-you, approved"
            else:
                who = "written-for-you"
            items.append(f"{_label(p)} ({who}, {'fixed' if fixed else 'flexible — will move'})")
        lines.append(f"- {_fmt_day(d)}: " + ", ".join(items))
    if for_source == BASELINE:
        lines.append("Don't plan a post on any platform-day listed above.")
    else:
        lines.append("Never use a fixed platform-day. Flexible ones are fine to use: "
                     "those written-for-you posts are moved automatically.")
    return "\n".join(lines)


# --- Drag-to-reschedule -------------------------------------------------------

def move_error(post: PostView, new_day: date, existing) -> Optional[str]:
    """None if the post can move to new_day, otherwise a message for the UI. The owner's own
    posts move freely and never stand in another post's way."""
    if post.source == OWN:
        return None
    taken = slot_map(v for v in existing if v.id != post.id and v.source != OWN)
    hits = [p for p in post.platforms if taken.get((p, new_day))]
    if not hits:
        return None
    names = " and ".join(_label(p) for p in hits)
    verb = "has" if len(hits) == 1 else "have"
    return f"{names} already {verb} a post on {_fmt_day(new_day)}. Pick another day."

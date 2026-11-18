"""One summary per platform for a business's linked accounts: the dashboard's cards.

Each platform is summarised on its own, so Instagram failing never hides Facebook (the
ticket's scenarios 5 and 7). A summary always says what state it is in, never pretends:

- "not_connected": the business has no linked account on this platform
- "unavailable": we couldn't get numbers (the message says why, in plain words)
- "no_posts": connected, but nothing published in the period
- "counting": posts exist, but all are still inside the platform's reporting delay
- "ready": numbers to show

Totals add up only settled posts ("ready"), and a total is None ("—") if any settled post's
number is unknown. Reach is never added up across posts: the same person reached by three
posts would count three times. It comes from the account's own figures instead.

Per-post numbers come in three groups (Kalam, 29 Oct): posts made through FIGGO, posts made
elsewhere, and all of them; the same rules apply inside each. Account-wide figures are not
split: the platforms report them only for the whole account.

Account-wide figures follow the same rule as posts: they are asked for only up to the last
whole day the platform has finished counting (Kalam, 29 Oct). The real Page insights showed
why: 0 views and 0 engagements on a day whose posts already had likes and comments.

The period (FIGG-29, insights/period.py): `since` and `until` are Sydney days. A post belongs
to the period if it was published on one of them, and its numbers are all it has had since
(Kalam, 18 Nov: option A; Zernio's per-day numbers are running totals, one call per post).
Account-wide figures are the platform's own for those days, up to the last settled one.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone

from insights import period as periods
from insights import zernio_analytics as zernio
from insights.performance import (METRICS, ORIGINS, REPORTING_DELAY, PostPerformance, from_zernio,
                                  parse_time)

PAGE_SIZE = 50
# At most this many pages per account (200 posts): bounds the calls one summary makes, so a
# busy account can't run us into Zernio's rate limit. If there are more, we say so.
MAX_PAGES = 4

# Account-wide numbers, by our name -> the platform's name in Zernio's reply. Both seen in
# real replies (Instagram 24 Oct, Facebook 29 Oct). "engagements" means the same kind of count
# on both platforms (likes, comments, shares... added up); "people_engaged" is how many
# different people did any of that (Instagram only; seen filled in a real reply, 9 Nov).
ACCOUNT_METRICS = {
    "instagram": {"reach": "reach", "views": "views",
                  "people_engaged": "accounts_engaged", "engagements": "total_interactions"},
    "facebook": {"views": "page_media_view", "engagements": "page_post_engagements"},
}

# The longest period Zernio gives account-wide figures for in one request (checked 18 Nov
# 2026: Instagram 90 days, Facebook 89). A longer one is asked for in parts and added up,
# which is right only where every figure is a count that adds up across days: Facebook's
# views and engagements do; Instagram's reach and people engaged count different people, so
# Instagram is never split (period.MAX_DAYS is 90, so it never needs to be).
ACCOUNT_MAX_DAYS = {"instagram": 90, "facebook": 89}
ACCOUNT_FIGURES_ADD_UP = {"facebook"}

# What people read when a platform's numbers can't be fetched. Zernio's own wording stays in
# the logs. Each says only what went wrong: the same sentence also explains why older numbers
# are being shown (snapshot.what_to_show), so none may say what is or isn't on screen.
UNAVAILABLE_MESSAGES = {
    "not_configured": "Insights aren't set up on this server yet.",
    "unauthorized": "We couldn't sign in to our insights service. We're looking into it.",
    "not_included": "Insights aren't included in our current plan with our insights service.",
    "rate_limited": "Too many requests just now. These numbers will update shortly.",
    "pending": "These numbers are still being fetched.",
    "failed": "The platform didn't return numbers for these posts.",
    "unavailable": "We couldn't reach our insights service just now.",
    "bad_reply": "We received numbers we couldn't read, so we're not showing them.",
}


STATES = ("not_connected", "unavailable", "no_posts", "counting", "ready")
GROUPS = ("all", *ORIGINS)                 # "all", "figgo", "elsewhere"


@dataclass
class PostGroup:
    posts_ready: int = 0
    posts_counting: int = 0
    totals: dict[str, int | None] = field(default_factory=dict)   # empty: no settled post


@dataclass
class PlatformSummary:
    platform: str
    state: str
    message: str | None = None
    groups: dict[str, PostGroup] = field(default_factory=lambda: {g: PostGroup() for g in GROUPS})
    account: dict[str, int | None] = field(default_factory=dict)
    account_until: date | None = None      # the account figures cover days up to this one
    last_updated: datetime | None = None
    delayed: bool = False
    truncated: bool = False
    posts: list[PostPerformance] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


def _additive(platform: str) -> tuple[str, ...]:
    return tuple(m for m in METRICS[platform] if m != "reach")


def _totals(platform: str, ready: list[PostPerformance]) -> dict[str, int | None]:
    totals: dict[str, int | None] = {}
    for name in _additive(platform):
        values = [p.metrics.get(name) for p in ready]
        totals[name] = None if not values or any(v is None for v in values) else sum(values)
    return totals


def last_settled_day(platform: str, now: datetime) -> date:
    """The last whole day the platform has finished counting: the day before the one the
    reporting delay reaches back into. Days are UTC dates; which time zone Zernio's dates
    use is not yet verified."""
    return (now.astimezone(timezone.utc) - REPORTING_DELAY[platform]).date() - timedelta(days=1)


def _account_numbers(platform: str, body: dict) -> dict[str, int | None]:
    metrics = body.get("metrics") if isinstance(body.get("metrics"), dict) else {}
    out = {}
    for ours, theirs in ACCOUNT_METRICS[platform].items():
        entry = metrics.get(theirs)
        total = entry.get("total") if isinstance(entry, dict) else None
        out[ours] = total if isinstance(total, int) and not isinstance(total, bool) and total >= 0 else None
    return out


def _account_figures(platform: str, account_id: str, since: date, until: date) -> dict[str, int | None]:
    """The account-wide figures for since..until, asked for in parts no longer than Zernio
    allows, and added up (a figure unknown in any part is unknown). Raises InsightsError."""
    fetch = zernio.instagram_account if platform == "instagram" else zernio.facebook_page
    parts = []
    start = since
    while start <= until:
        end = min(until, start + timedelta(days=ACCOUNT_MAX_DAYS[platform] - 1))
        parts.append((start, end))
        start = end + timedelta(days=1)
    if len(parts) > 1 and platform not in ACCOUNT_FIGURES_ADD_UP:
        # A programming error, not a Zernio problem: period.MAX_DAYS should make it impossible.
        raise ValueError(f"{platform} account figures can't be added up over {len(parts)} parts")
    total: dict[str, int | None] | None = None
    for start, end in parts:
        numbers = _account_numbers(platform, fetch(account_id, start, end))
        total = numbers if total is None else {
            name: (total[name] + value if total[name] is not None and value is not None else None)
            for name, value in numbers.items()}
    return total or {name: None for name in ACCOUNT_METRICS[platform]}


def summarise(platform: str, account_ids: set[str], since: date, until: date, now: datetime) -> PlatformSummary:
    """The card for one platform. Never raises for a Zernio problem: it becomes the card's
    state and message, so the other platforms' cards still show."""
    summary = PlatformSummary(platform=platform, state="no_posts")
    if not account_ids:
        summary.state = "not_connected"
        return summary

    failures: list[str] = []
    seen: set[tuple[str, str]] = set()
    account_until = min(until, last_settled_day(platform, now))
    wanted = periods.Period(since, until, None)
    # Zernio's dates are UTC days, and a Sydney day starts on the previous UTC day: ask for a
    # day more on each side, then keep exactly the posts published on the period's own days.
    # No end date when the period ends today (nothing after it yet), and never a UTC day
    # that hasn't started.
    ask_from = since - timedelta(days=1)
    ask_to = None if until >= periods.today(now) else min(until + timedelta(days=1), now.astimezone(timezone.utc).date())
    for account_id in sorted(account_ids):
        try:
            page = 1
            while True:
                body = zernio.posts(platform, account_id, ask_from, ask_to, page=page, limit=PAGE_SIZE)
                for item in body.get("posts") or []:
                    if not isinstance(item, dict):
                        continue
                    for perf in from_zernio(item, platform, {account_id}, now):
                        # Only posts published on the period's days. One with no publish time
                        # can't be placed in any period, so it is left out.
                        if perf.published_at is None or not periods.contains(wanted, perf.published_at):
                            continue
                        # A post published while we page through shifts the rest down a
                        # page, so the same post can come back twice. Count it once.
                        key = (perf.post_id, perf.account_id)
                        if key not in seen:
                            seen.add(key)
                            summary.posts.append(perf)
                overview = body.get("overview") if isinstance(body.get("overview"), dict) else {}
                stale = (overview.get("dataStaleness") or {}).get("staleAccountCount")
                if isinstance(stale, int) and stale > 0:
                    summary.delayed = True
                pages = (body.get("pagination") or {}).get("pages")
                if not isinstance(pages, int) or page >= pages:
                    break
                if page >= MAX_PAGES:
                    summary.truncated = True
                    summary.notes.append(f"Showing the latest {MAX_PAGES * PAGE_SIZE} posts.")
                    break
                page += 1
        except zernio.InsightsError as exc:
            failures.append(exc.kind)
            continue

        if account_until < since:
            continue                       # no settled day in the period yet: handled below
        try:
            # Zernio's "dataDelay" notice comes on every reply, so it isn't a sign of delay:
            # these days are settled.
            summary.account = _account_figures(platform, account_id, since, account_until)
            summary.account_until = account_until
        except zernio.InsightsError:
            # The posts still show; only the account-wide figures are missing.
            summary.account = {name: None for name in ACCOUNT_METRICS[platform]}
            summary.notes.append("Account-wide figures couldn't be fetched just now.")

    if failures and len(failures) == len(account_ids):
        summary.state = "unavailable"
        summary.message = UNAVAILABLE_MESSAGES.get(failures[0], UNAVAILABLE_MESSAGES["unavailable"])
        summary.posts = []
        return summary
    if failures:
        summary.notes.append("Some linked accounts couldn't be read just now.")
    if account_until < since:
        summary.account = {name: None for name in ACCOUNT_METRICS[platform]}
        summary.notes.append("Account-wide figures are still being counted.")

    for name in GROUPS:
        members = [p for p in summary.posts if name == "all" or p.origin == name]
        ready_in_group = [p for p in members if p.state == "ready"]
        summary.groups[name] = PostGroup(
            posts_ready=len(ready_in_group),
            posts_counting=len(members) - len(ready_in_group),
            totals=_totals(platform, ready_in_group) if ready_in_group else {},
        )

    ready = [p for p in summary.posts if p.state == "ready"]
    if summary.groups["all"].posts_counting:
        summary.delayed = True
    if not summary.posts:
        summary.state = "no_posts"
    elif not ready:
        summary.state = "counting"
    else:
        summary.state = "ready"
        updated = [p.last_updated for p in ready if p.last_updated]
        # The oldest update among the numbers shown: honest about how fresh the card is.
        summary.last_updated = min(updated) if updated else None
    return summary


__all__ = ["GROUPS", "STATES", "PlatformSummary", "PostGroup", "summarise", "parse_time"]

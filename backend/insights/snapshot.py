"""What is saved each time the numbers are fetched, and what the dashboard shows from it.

A snapshot is one platform's finished card, labelled with the moment it was fetched
(Kalam, 29 Oct: store the finished card, not Zernio's raw answers; fetch every 6 hours).

- The fetch time is the card's "now". Whether a post is still being counted is decided as
  of that moment and saved that way; nothing is worked out again when the page is opened,
  so numbers fetched while a post was still counting are never shown as final.
- It becomes plain JSON for a database column, with a version number, and reads back
  exactly. A saved card that doesn't read back cleanly is refused (ValueError), never
  guessed at: a wrong number is worse than none.
- If the newest fetch failed, the last good card is shown, marked with when it was fetched
  and why it couldn't be updated (FIGG-25 scenarios 5 and 7).

Which business a snapshot belongs to is not in here: the database row holds that, and only
the business-scoped store reads it.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime

from insights.performance import METRICS, ORIGINS, PostPerformance
from insights.summary import GROUPS, STATES, PlatformSummary, PostGroup, summarise

VERSION = 1
POST_STATES = ("counting", "ready")


@dataclass(frozen=True)
class Snapshot:
    fetched_at: datetime
    card: PlatformSummary


@dataclass(frozen=True)
class Shown:
    """What the dashboard shows for one platform."""
    card: PlatformSummary
    fetched_at: datetime                   # when these numbers were fetched
    stale_since: datetime | None = None    # set when older numbers are shown: their fetch time
    stale_reason: str | None = None        # why the newest fetch failed, in plain words


def take(platform: str, account_ids: set[str], since: date, until: date, fetched_at: datetime) -> Snapshot:
    """Fetch one platform's card now, with the fetch time as the card's "now"."""
    if fetched_at.tzinfo is None:
        raise ValueError("fetched_at needs a time zone")
    return Snapshot(fetched_at, summarise(platform, account_ids, since, until, fetched_at))


def is_good(snapshot: Snapshot) -> bool:
    """A fetch worth keeping as "the last good numbers": anything but a failed one."""
    return snapshot.card.state != "unavailable"


def what_to_show(last_good: Snapshot | None, newest: Snapshot | None) -> Shown | None:
    if newest is None:
        return None if last_good is None else Shown(last_good.card, last_good.fetched_at)
    if is_good(newest) or last_good is None:
        return Shown(newest.card, newest.fetched_at)
    return Shown(last_good.card, last_good.fetched_at,
                 stale_since=last_good.fetched_at, stale_reason=newest.card.message)


# --- to and from plain JSON ---------------------------------------------------------------------

def to_json(snapshot: Snapshot) -> dict:
    card = snapshot.card
    return {
        "version": VERSION,
        "fetched_at": _time_out(snapshot.fetched_at),
        "card": {
            "platform": card.platform,
            "state": card.state,
            "message": card.message,
            "groups": {name: {"posts_ready": g.posts_ready, "posts_counting": g.posts_counting,
                              "totals": dict(g.totals)}
                       for name, g in card.groups.items()},
            "account": dict(card.account),
            "account_until": card.account_until.isoformat() if card.account_until else None,
            "last_updated": _time_out(card.last_updated),
            "delayed": card.delayed,
            "truncated": card.truncated,
            "posts": [_post_out(p) for p in card.posts],
            "notes": list(card.notes),
        },
    }


def from_json(data) -> Snapshot:
    """The snapshot saved by to_json. Raises ValueError if anything doesn't read back cleanly."""
    try:
        if not isinstance(data, dict) or data.get("version") != VERSION:
            raise ValueError("not a saved card in a format we know")
        c = data["card"]
        platform = _choice(c["platform"], tuple(METRICS))
        groups = c["groups"]
        if not isinstance(groups, dict) or set(groups) != set(GROUPS):
            raise ValueError("groups don't match")
        card = PlatformSummary(
            platform=platform,
            state=_choice(c["state"], STATES),
            message=_text(c["message"]),
            groups={name: PostGroup(posts_ready=_whole(groups[name]["posts_ready"]),
                                    posts_counting=_whole(groups[name]["posts_counting"]),
                                    totals=_counts(groups[name]["totals"]))
                    for name in GROUPS},
            account=_counts(c["account"]),
            account_until=date.fromisoformat(c["account_until"]) if c["account_until"] is not None else None,
            last_updated=_time_in(c["last_updated"]),
            delayed=_flag(c["delayed"]),
            truncated=_flag(c["truncated"]),
            posts=[_post_in(p, platform) for p in _list(c["posts"])],
            notes=[_text(n) for n in _list(c["notes"])],
        )
        fetched_at = _time_in(data["fetched_at"])
        if fetched_at is None:
            raise ValueError("no fetch time")
        return Snapshot(fetched_at, card)
    except (KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"saved card is damaged: {exc!r}") from exc


def _post_out(p: PostPerformance) -> dict:
    return {"post_id": p.post_id, "platform": p.platform, "account_id": p.account_id,
            "published_at": _time_out(p.published_at), "url": p.url, "media_type": p.media_type,
            "state": p.state, "origin": p.origin, "metrics": dict(p.metrics),
            "last_updated": _time_out(p.last_updated), "caption": p.caption, "thumbnail": p.thumbnail}


def _post_in(p: dict, platform: str) -> PostPerformance:
    _choice(p["platform"], (platform,))            # a post from another platform: refused
    return PostPerformance(
        post_id=_text(p["post_id"], required=True), platform=platform,
        account_id=_text(p["account_id"], required=True),
        published_at=_time_in(p["published_at"]), url=_text(p["url"]),
        media_type=_text(p["media_type"]), state=_choice(p["state"], POST_STATES),
        origin=_choice(p["origin"], ORIGINS), metrics=_counts(p["metrics"]),
        last_updated=_time_in(p["last_updated"]), caption=_text(p["caption"]),
        thumbnail=_text(p.get("thumbnail")))           # cards saved before 9 Nov have none


def _time_out(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _time_in(value) -> datetime | None:
    if value is None:
        return None
    parsed = datetime.fromisoformat(value) if isinstance(value, str) else None
    if parsed is None or parsed.tzinfo is None:
        raise ValueError(f"not a time with a time zone: {value!r}")
    return parsed


def _choice(value, allowed: tuple[str, ...]) -> str:
    if value not in allowed:
        raise ValueError(f"unexpected value {value!r}")
    return value


def _text(value, required: bool = False) -> str | None:
    if value is None and not required:
        return None
    if not isinstance(value, str):
        raise ValueError(f"not text: {value!r}")
    return value


def _whole(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ValueError(f"not a count: {value!r}")
    return value


def _counts(value) -> dict[str, int | None]:
    if not isinstance(value, dict):
        raise ValueError("numbers aren't a mapping")
    return {_text(k, required=True): (None if v is None else _whole(v)) for k, v in value.items()}


def _flag(value) -> bool:
    if not isinstance(value, bool):
        raise ValueError(f"not true/false: {value!r}")
    return value


def _list(value) -> list:
    if not isinstance(value, list):
        raise ValueError("not a list")
    return value


__all__ = ["VERSION", "Snapshot", "Shown", "take", "is_good", "what_to_show", "to_json", "from_json"]

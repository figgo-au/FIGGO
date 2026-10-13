"""The publishing interface.

Everything above this line — the scheduler, the API — talks to a `Publisher` and never knows
which one is running. `DryRunPublisher` now for development, `ZernioPublisher` for live
posting, `DirectMetaPublisher` later once our own Meta app is approved (Kalam's Track 2).
Same pattern as v0's agent/llm.py.

The line between us and the provider (Kalam's publishing note, §3):
  theirs — the platform connection, tokens, the publish call, platform quirks
  ours   — posts and their states, the calendar, when things publish, content, media
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class PublishResult:
    status: str                    # processing | published | failed | skipped
    external_id: str | None = None
    url: str | None = None
    error: str | None = None
    retryable: bool = False        # worth trying again later (timeouts, 5xx, rate limits)

    def as_dict(self) -> dict:
        d = asdict(self)
        d.pop("retryable")
        return d


class Publisher(ABC):
    name: str = "base"
    live: bool = False             # True means real posts reach real accounts

    @abstractmethod
    def describe(self) -> str:
        """One line for the UI header, e.g. 'LIVE — Instagram @caretide123'."""

    @abstractmethod
    def supports(self, platform: str) -> bool:
        """Is there a connected account we can publish this platform to?"""

    @abstractmethod
    def publish(self, *, platform: str, text: str, media_path: Path, idempotency_key: str,
                extra_media: tuple[Path, ...] = ()) -> PublishResult:
        """Publish now. Must be safe to retry with the same idempotency_key. `extra_media`
        are a carousel's slides after the cover, in order.

        A post with a video is published with an extra keyword, `video` = {"path", "poster",
        "publish_as": "reel" | "story", "duration"}, passed only when there is one -- so a
        publisher written before video existed keeps working for every other post.

        A picture going out as a Story gets `story=True` (and `media_path` is then the 9:16
        Story picture, media/story.py), again passed only when it applies. Instagram and
        Facebook only. `extra_media` is Instagram's carousel, or a Facebook album of the
        owner's own photos -- up to 9 after the cover either way."""

    @abstractmethod
    def refresh(self, *, platform: str, external_id: str) -> PublishResult:
        """Current state of something previously published."""

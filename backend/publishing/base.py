"""The publishing interface (prototype M6).

Everything above this line (the publish flow, the API) talks to a Publisher and never knows
which one is running: DryRunPublisher by default, ZernioPublisher when PUBLISHER=zernio,
and later perhaps a publisher on FIGGO's own Meta app.

Ported from the old branch's v1/publishing/base.py (Nikhil, built on Kalam's live Zernio
test of 22 Sep 2026), with one change that matters: the account to post to is passed IN,
from the business's own linked accounts (connections.accounts_for), instead of the publisher
looking accounts up itself. The old one could fall back to the server's shared account; this
one can only post where the caller says, and the caller only says the business's own.

The line between us and the provider (Kalam's publishing note, 22 Sep):
  theirs: the platform connection, tokens, the publish call, platform quirks
  ours:   posts and their states, when things publish, the content, the media
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

PROCESSING, PUBLISHED, FAILED = "processing", "published", "failed"


@dataclass(frozen=True)
class Media:
    """What a post shows: its own copy in FIGGO's private bucket."""

    path: str              # storage path
    type: str              # "image" or "video"


@dataclass(frozen=True)
class Result:
    """What happened to one platform's post."""

    status: str                       # processing | published | failed
    external_id: str | None = None    # the provider's post id, to check on it later
    url: str | None = None            # the live post
    error: str | None = None          # a sentence for the owner
    retryable: bool = False           # worth trying again (timeouts, rate limits, 5xx)
    media_url: str | None = None      # the provider's copy of the media, reusable on a retry


class Publisher(ABC):
    name: str = "base"
    live: bool = False                # True: real posts reach real accounts

    @abstractmethod
    def publish(self, *, platform: str, account_id: str, caption: str, media: Media, key: str,
                media_url: str | None = None) -> Result:
        """Publish now to one platform's account. Must be safe to repeat with the same key:
        a repeat after a timeout must not post twice. `media_url`: the provider's copy from
        an earlier try, if still usable."""

    @abstractmethod
    def refresh(self, *, platform: str, external_id: str) -> Result:
        """The current state of a post published earlier that was still processing."""

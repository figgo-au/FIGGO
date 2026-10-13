"""Publishes nothing. Logs what it would have sent and reports success.

The default whenever there's no Zernio key, so development can never post to a real
account by accident.
"""

from __future__ import annotations

import logging
from pathlib import Path

from publishing.base import Publisher, PublishResult

log = logging.getLogger(__name__)


class DryRunPublisher(Publisher):
    name = "dryrun"
    live = False

    def __init__(self) -> None:
        self.sent: list[dict] = []   # inspectable in tests

    def describe(self) -> str:
        return "DRY RUN — nothing is actually posted"

    def supports(self, platform: str) -> bool:
        return True

    def publish(self, *, platform: str, text: str, media_path: Path, idempotency_key: str,
                extra_media: tuple[Path, ...] = (), video: dict | None = None,
                story: bool = False) -> PublishResult:
        self.sent.append({"platform": platform, "text": text, "media": str(media_path),
                          "extra_media": [str(x) for x in extra_media], "key": idempotency_key,
                          **({"video": video["path"], "publish_as": video.get("publish_as", "reel")} if video else {}),
                          **({"story": True} if story else {})})
        log.info("[dry run] %s: %s", platform, text[:80].replace("\n", " "))
        # No url on purpose. A fake link that goes nowhere is worse than no link,
        # especially with someone watching over your shoulder.
        return PublishResult(status="published", external_id=f"dry_{idempotency_key}")

    def refresh(self, *, platform: str, external_id: str) -> PublishResult:
        return PublishResult(status="published", external_id=external_id)

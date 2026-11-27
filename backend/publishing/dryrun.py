"""Publishes nothing: records what it would have sent and reports success.

The default everywhere (PUBLISHER unset or "dryrun"), so development, tests and a demo can
never post to a real account by accident. Ported from the old branch's dryrun.py.
"""

from __future__ import annotations

import logging

from publishing.base import PUBLISHED, Media, Publisher, Result

log = logging.getLogger(__name__)

# Starts the id of every practice "post", so a stored publication says whether it was real
# (Zernio's ids are 24 hex characters and never start with it).
ID_PREFIX = "dry-"


class DryRunPublisher(Publisher):
    name = "dryrun"
    live = False

    def __init__(self) -> None:
        self.sent: list[dict] = []      # what it would have sent, for tests and the log

    def publish(self, *, platform: str, account_id: str, caption: str, media: Media, key: str,
                media_url: str | None = None) -> Result:
        self.sent.append({"platform": platform, "account_id": account_id, "caption": caption,
                          "media": media.path, "type": media.type, "key": key})
        log.info("[dry run] would publish to %s: %s", platform, caption[:80].replace("\n", " "))
        # No link on purpose: a link that goes nowhere is worse than none.
        return Result(status=PUBLISHED, external_id=f"{ID_PREFIX}{key}")

    def refresh(self, *, platform: str, external_id: str) -> Result:
        return Result(status=PUBLISHED, external_id=external_id)

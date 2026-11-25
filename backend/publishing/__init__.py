"""Picks the publisher (prototype M6): DryRun unless PUBLISHER=zernio is set on purpose."""

from __future__ import annotations

import logging

import config
from publishing.base import Publisher

log = logging.getLogger(__name__)

_dryrun: Publisher | None = None


class PublisherUnavailable(Exception):
    """PUBLISHER=zernio, but this server can't publish through Zernio."""


def get_publisher() -> Publisher:
    """The publisher for this request. Read on every call, not at import, so a setting
    loaded late (or changed by a test) is seen."""
    global _dryrun
    choice = config.PUBLISHER
    if choice == "zernio":
        # M6 step 4 brings the Zernio publisher. Until then, refusing is the safe answer:
        # quietly dry-running would show posts as published that never went out.
        raise PublisherUnavailable("Zernio publishing isn't built yet (M6 step 4)")
    if choice not in ("", "dryrun"):
        log.warning("PUBLISHER=%r isn't a publisher we know: nothing will be posted (dry run)", choice)
    if _dryrun is None:
        from publishing.dryrun import DryRunPublisher
        _dryrun = DryRunPublisher()
    return _dryrun

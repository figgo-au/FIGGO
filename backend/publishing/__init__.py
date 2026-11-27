"""Picks the publisher (prototype M6): DryRun unless PUBLISHER=zernio is set on purpose."""

from __future__ import annotations

import logging

import config
from publishing.base import Publisher

log = logging.getLogger(__name__)

_dryrun: Publisher | None = None


class PublisherUnavailable(Exception):
    """PUBLISHER=zernio, but this server can't publish through Zernio."""


def is_practice() -> bool:
    """True when this server publishes nothing for real (everything but PUBLISHER=zernio), so
    the screens can say so instead of showing practice posts as published."""
    return config.PUBLISHER != "zernio"


def get_publisher() -> Publisher:
    """The publisher for this request. Read on every call, not at import, so a setting
    loaded late (or changed by a test) is seen."""
    global _dryrun
    choice = config.PUBLISHER
    if choice == "zernio":
        import zernio
        if not zernio.is_configured():
            # Refusing is the safe answer: quietly dry-running would show posts as
            # published that never went out.
            raise PublisherUnavailable("PUBLISHER=zernio but ZERNIO_API_KEY isn't set")
        from publishing.zernio import ZernioPublisher
        return ZernioPublisher()
    if choice not in ("", "dryrun"):
        log.warning("PUBLISHER=%r isn't a publisher we know: nothing will be posted (dry run)", choice)
    if _dryrun is None:
        from publishing.dryrun import DryRunPublisher
        _dryrun = DryRunPublisher()
    return _dryrun

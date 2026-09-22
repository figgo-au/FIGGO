"""Picks the publisher: live Zernio when a key exists, dry run otherwise."""

from __future__ import annotations

import config
from publishing.base import Publisher

_publisher: Publisher | None = None


def get_publisher() -> Publisher:
    global _publisher
    if _publisher is None:
        if config.PUBLISHER == "zernio":
            from publishing.zernio import ZernioPublisher
            _publisher = ZernioPublisher()
        else:
            from publishing.dryrun import DryRunPublisher
            _publisher = DryRunPublisher()
    return _publisher


def set_publisher(publisher: Publisher | None) -> None:
    global _publisher
    _publisher = publisher

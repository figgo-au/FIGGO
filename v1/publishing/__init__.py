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


def get_publisher_for(business_id: str | None) -> Publisher:
    """The publisher for one business's posts.

    A business that has linked its own accounts (Settings > Connections) posts to those.
    One that hasn't keeps the original behaviour -- the server's shared Zernio account --
    while ZERNIO_SHARED_ACCOUNT_FALLBACK is on (the default, so nothing changes for
    businesses created before account linking existed)."""
    base = get_publisher()
    if not business_id or getattr(base, "name", "") != "zernio":
        return base
    from crm import connections
    from crm.repo import for_business
    accounts = connections.live_accounts(for_business(business_id))
    if accounts:
        return base.scoped(accounts)
    if config.ZERNIO_SHARED_ACCOUNT_FALLBACK:
        return base
    return base.scoped({})          # nothing linked: every platform is skipped, with a reason


def set_publisher(publisher: Publisher | None) -> None:
    global _publisher
    _publisher = publisher

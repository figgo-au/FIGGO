"""How replies leave CareTide: one Messenger per process, chosen by config.MESSENGER.

"dryrun" records what it would send (the default, and always in tests); "zernio" sends
Instagram/Facebook/WhatsApp replies through Zernio's inbox API. Web chat and test threads
never go through a provider at all: the reply is stored and the visitor's page fetches it.
"""

from __future__ import annotations

import config
from channels.base import Messenger, SendResult

_override: Messenger | None = None
_cached: tuple[str, Messenger] | None = None


def set_messenger(m: Messenger | None) -> None:
    """Tests only."""
    global _override
    _override = m


def get_messenger() -> Messenger:
    global _cached
    if _override is not None:
        return _override
    kind = config.MESSENGER
    if _cached is None or _cached[0] != kind:
        if kind == "zernio":
            from channels.zernio_inbox import ZernioMessenger
            _cached = (kind, ZernioMessenger())
        else:
            from channels.dryrun import DryRunMessenger
            _cached = (kind, DryRunMessenger())
    return _cached[1]


__all__ = ["Messenger", "SendResult", "get_messenger", "set_messenger"]

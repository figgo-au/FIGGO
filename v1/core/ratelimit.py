"""A small in-memory rate limiter for the public endpoints (web chat, lead forms).

Per process, sliding window. Enough to stop a script hammering a public chat (each message
can cost an AI call); a multi-instance deployment would move this to the database.
"""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

_hits: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def allow(key: str, limit: int, window_s: float) -> bool:
    now = time.monotonic()
    with _lock:
        q = _hits[key]
        while q and now - q[0] > window_s:
            q.popleft()
        if len(q) >= limit:
            return False
        q.append(now)
        return True


def reset() -> None:
    """Tests only."""
    with _lock:
        _hits.clear()

"""The CRM's background worker: one thread inside the web process, beside the publishing
scheduler, doing the slow and the periodic so no customer request waits on it.

Sweeps (each on its own interval, each failure contained):
- inbox      pull new Instagram/Facebook/WhatsApp DMs from Zernio      (INBOX_SYNC=1 only)
- followups  nudge customers who went quiet after the AI asked something
- reports    write the AI summary for conversations that have gone idle

Everything it touches it finds through crm/routing.py with worker=True, so a laptop pointed
at the shared database (CRM_WORKER_BUSINESS_PREFIX=ct-overnight-) only ever works on its own
test businesses.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import timedelta

import config
from core import clock
from crm import routing
from crm.repo import for_business
from crm.tables import CONNECTIONS, CONVERSATIONS

log = logging.getLogger(__name__)

IDLE_BEFORE_REPORT = timedelta(minutes=30)


def sweep_inbox() -> int:
    if not config.INBOX_SYNC or not config.ZERNIO_API_KEY:
        return 0
    from channels.zernio_inbox import sync_connection
    done = 0
    for conn in routing.find(CONNECTIONS, {"provider": "zernio", "status": "connected", "mode": "live",
                                           "inbox_enabled": True}, worker=True, limit=500):
        try:
            result = sync_connection(for_business(conn["business_id"]), conn)
            done += result.get("filed", 0)
        except Exception:
            log.exception("inbox sync failed for a connection")
    return done


def sweep_followups() -> int:
    from crm import followups
    n = 0
    due = routing.find(CONVERSATIONS, {"next_followup_at__lte": clock.iso(clock.now_utc())}, worker=True, limit=100,
                       order="next_followup_at")
    for conv in due:
        repo = for_business(conv["business_id"])
        connection = repo.get(CONNECTIONS, conv["connection_id"]) if conv.get("connection_id") else None
        try:
            outcome = followups.run_due(repo, conv, connection)
            n += outcome.startswith("sent")
        except Exception:
            log.exception("follow-up failed")
    return n


def sweep_reports() -> int:
    from channels.ingest import summarise
    cutoff = clock.iso(clock.now_utc() - IDLE_BEFORE_REPORT)
    rows = routing.find(CONVERSATIONS, {"summary__isnull": True, "is_test": False, "last_inbound_at__lte": cutoff,
                                        "status__in": ["ai_active", "needs_human"]}, worker=True, limit=10,
                        order="last_inbound_at")
    n = 0
    for conv in rows:
        if not conv.get("last_outbound_at"):
            continue
        try:
            n += bool(summarise(conv["business_id"], conv["id"]))
        except Exception:
            log.exception("idle report failed")
    return n


def sweep_metrics() -> int:
    """Views, reach and clicks for posts published in the last 30 days (live publishing only)."""
    from publishing import get_publisher
    if not config.ZERNIO_API_KEY or not get_publisher().live:
        return 0
    from insights import metrics
    from integrations.zernio_api import ZernioClient
    from store import worker_store
    client, n = ZernioClient(), 0
    for post in metrics.due_posts(worker_store())[:200]:
        if not routing._allowed(post["business_id"]):
            continue
        try:
            result = metrics.sync_post(for_business(post["business_id"]), post, client)
        except Exception:
            log.exception("metrics sync failed")
            continue
        if "unavailable" in result:
            log.info("post analytics unavailable on this Zernio plan; skipping the rest")
            break
        n += 1
    return n


SWEEPS = [("inbox", sweep_inbox, 60), ("followups", sweep_followups, 120), ("reports", sweep_reports, 300),
          ("metrics", sweep_metrics, 3600)]


class Worker:
    def __init__(self, interval_s: int | None = None) -> None:
        self.interval = interval_s or config.CRM_WORKER_INTERVAL_S
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="crm-worker", daemon=True)
        self._last: dict[str, float] = {}

    def start(self) -> None:
        log.info("CRM worker started (prefix=%r, inbox sync %s)", config.CRM_WORKER_BUSINESS_PREFIX or "all",
                 "on" if config.INBOX_SYNC else "off")
        self._thread.start()

    def tick(self) -> dict:
        ran = {}
        now = time.monotonic()
        for name, fn, every in SWEEPS:
            if now - self._last.get(name, 0) < every:
                continue
            self._last[name] = now
            try:
                ran[name] = fn()
            except Exception:
                log.exception("CRM sweep %s failed", name)
        return ran

    def _run(self) -> None:
        while not self._stop.wait(self.interval):
            self.tick()

    def stop(self) -> None:
        self._stop.set()

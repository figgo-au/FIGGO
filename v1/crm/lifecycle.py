"""What the CRM does when the server starts and stops (called from app.py's lifespan)."""

from __future__ import annotations

import logging

import auth
import config
import db
from business.profile import DEMO_BUSINESS

log = logging.getLogger(__name__)


def start():
    """Seed the open-mode demo, then start the background worker. Returns the worker (or None)."""
    if not db.is_enabled() and not auth.is_enabled():
        # Local open mode: the demo agency is the only business, so give it sample data to
        # show. Never in a real deployment -- real businesses opt in from the app.
        try:
            from crm import repo, seed
            r = repo.for_business(DEMO_BUSINESS["id"])
            if seed.load(r, DEMO_BUSINESS["industry"]).get("loaded"):
                log.info("seeded the demo agency with sample CRM data")
        except Exception:
            log.exception("could not seed demo CRM data")
    # Background work runs in exactly one copy of the app: the one that publishes
    # (SCHEDULER_ENABLED, see docs/DEPLOY.md). A laptop pointed at the shared database has it
    # off, so it never sends follow-ups or rewrites other businesses' conversations.
    if not (config.CRM_WORKER_ENABLED and config.SCHEDULER_ENABLED):
        return None
    try:
        from crm.worker import Worker
    except ImportError:          # the worker arrives with the inbox; nothing to run before that
        return None
    worker = Worker()
    worker.start()
    return worker


def stop(worker) -> None:
    if worker is not None:
        worker.stop()

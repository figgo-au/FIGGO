"""The only cross-tenant lookups in the CRM.

A public page, a webhook or the background worker arrives with no signed-in business. Each
function here answers one narrow question -- "which business owns this public link?",
"which conversations are due a follow-up?" -- and returns business ids or work items, never
a repo that spans tenants. Callers then take `repo.for_business(that_id)` and carry on
inside the usual walls.
"""

from __future__ import annotations

import config
from crm.repo import Unscoped
from crm.tables import SETTINGS


def _allowed(business_id: str) -> bool:
    """A laptop pointed at the shared database must only ever work on its own test
    businesses: CRM_WORKER_BUSINESS_PREFIX limits background work to ids that start with it."""
    prefix = getattr(config, "CRM_WORKER_BUSINESS_PREFIX", "")
    return not prefix or business_id.startswith(prefix)


def business_for_slug(slug: str) -> str | None:
    if not slug:
        return None
    rows = Unscoped.find(SETTINGS, {"public_slug": slug.lower()}, limit=1)
    return rows[0]["business_id"] if rows else None


def page_for_slug(slug: str) -> dict | None:
    """A capture page (reel page or link hub) by its public slug, with its business id."""
    from crm.tables import CAPTURE_PAGES
    if not slug:
        return None
    rows = Unscoped.find(CAPTURE_PAGES, {"slug": slug.lower()}, limit=1)
    return rows[0] if rows else None


def business_for_number(number: str) -> tuple[str, dict] | None:
    """Which business a dialled number rings through to: (business_id, the number's row)."""
    from crm.phone import to_e164
    from crm.tables import PHONE_NUMBERS
    e164 = to_e164(number)
    if not e164:
        return None
    rows = Unscoped.find(PHONE_NUMBERS, {"e164": e164}, limit=1)
    return (rows[0]["business_id"], rows[0]) if rows else None


def find(table, where: dict, *, limit: int = 200, order: str | None = None,
         worker: bool = False) -> list[dict]:
    """Rows matching `where` across businesses. `worker=True` applies the business prefix
    allowlist -- use it for anything that acts (sends, publishes) rather than looks up."""
    rows = Unscoped.find(table, where, limit=limit, order=order)
    return [r for r in rows if _allowed(r["business_id"])] if worker else rows

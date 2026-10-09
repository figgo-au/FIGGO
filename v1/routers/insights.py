"""The client dashboard's numbers: leads, conversations, bookings, calls, post performance."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

import config
from crm.repo import current
from insights import metrics, overview, recovery
from integrations.zernio_api import ZernioClient
from store import get_store

router = APIRouter()


@router.get("/api/insights/overview")
def get_overview(days: int = Query(30, ge=1, le=365)) -> dict:
    return overview.overview(current(), get_store(), days)


@router.get("/api/insights/recovery")
def get_recovery(days: int = Query(30, ge=1, le=365)) -> dict:
    """Enquiries the AI caught when no one else answered, and what they turned into."""
    return recovery.recovery(current(), days)


@router.post("/api/insights/sync-metrics")
def sync_metrics() -> dict:
    """Read views, reach and clicks for this business's recently published posts now."""
    from publishing import get_publisher
    if not config.ZERNIO_API_KEY or not get_publisher().live:
        raise HTTPException(409, "Post insights come from the live publishing account, which isn't connected on this server.")
    repo, client = current(), ZernioClient()
    synced, results = 0, {}
    for post in metrics.due_posts(get_store())[:40]:
        r = metrics.sync_post(repo, post, client)
        if "unavailable" in r:
            raise HTTPException(409, r["unavailable"])
        results[post["id"]] = r
        synced += any(isinstance(v, dict) and not v.get("error") and not v.get("pending") for v in r.values())
    return {"synced": synced, "posts": len(results)}

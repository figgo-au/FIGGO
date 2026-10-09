"""Linked accounts: connect Instagram/Facebook/WhatsApp/Google Business through Zernio, see
what's linked, choose what each is used for, and pull DMs on demand."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

import config
from business.profile import get_profile
from crm import connections
from crm.repo import current
from crm.tables import CONNECTIONS
from integrations.zernio_api import ZernioError
from routers.crm import errors

router = APIRouter()


def _app_url(request: Request) -> str:
    return config.APP_URL or str(request.base_url).rstrip("/")


@router.get("/api/connections")
def list_connections(request: Request) -> dict:
    repo = current()
    slug_page = f"{_app_url(request)}/c/"
    from crm import settings
    return {"platforms": connections.overview(repo), "messenger": config.MESSENGER,
            "inbox_sync": config.INBOX_SYNC, "chat_link": slug_page + settings.get(repo)["public_slug"],
            "twilio": bool(config.TWILIO_AUTH_TOKEN)}


@router.post("/api/connections/{platform}/start")
def start(platform: str, request: Request) -> dict:
    repo = current()
    ok, why = connections.availability("zernio")
    if not ok:
        raise HTTPException(409, why)
    try:
        url = connections.start_link(repo, platform, business_name=get_profile(repo.business_id)["name"],
                                     redirect_url=f"{_app_url(request)}/api/connections/zernio/callback?platform={platform}")
    except ZernioError as exc:
        raise HTTPException(409, exc.message) from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return {"auth_url": url}


@router.get("/api/connections/zernio/callback")
def callback(platform: str = "", error: str | None = None):
    """Where the platform's sign-in sends the owner back (same browser, so signed in)."""
    repo = current()
    if error:
        connections.upsert(repo, "zernio", platform or "instagram", status="error", last_error=error[:200])
        return RedirectResponse(f"/app/settings/connections?error={error[:60]}", status_code=303)
    try:
        connections.refresh(repo)
    except ZernioError as exc:
        return RedirectResponse(f"/app/settings/connections?error={exc.message[:60]}", status_code=303)
    return RedirectResponse(f"/app/settings/connections?connected={platform}", status_code=303)


@router.post("/api/connections/{platform}/test-mode")
def test_mode(platform: str) -> dict:
    if platform not in {c["platform"] for c in connections.CATALOG}:
        raise HTTPException(404, "unknown platform")
    return connections.enable_test_mode(current(), platform)


@router.post("/api/connections/refresh")
def refresh() -> dict:
    repo = current()
    try:
        return {"linked": connections.refresh(repo)}
    except ZernioError as exc:
        raise HTTPException(409, exc.message) from exc


class ConnectionPatch(BaseModel):
    inbox_enabled: bool | None = None
    auto_reply: bool | None = None


@router.patch("/api/connections/{connection_id}")
def patch_connection(connection_id: str, body: ConnectionPatch) -> dict:
    with errors():
        return current().update(CONNECTIONS, connection_id, **body.model_dump(exclude_unset=True))


@router.post("/api/connections/{connection_id}/disconnect")
def disconnect(connection_id: str) -> dict:
    """Stop using the account here. (The link at Zernio is removed from Zernio's own screen.)"""
    with errors():
        return current().update(CONNECTIONS, connection_id, status="disconnected", inbox_enabled=False, auto_reply=False)


@router.post("/api/connections/{connection_id}/sync")
def sync_now(connection_id: str) -> dict:
    repo = current()
    conn = repo.get(CONNECTIONS, connection_id)
    if conn is None:
        raise HTTPException(404, "unknown connection")
    if conn["mode"] != "live" or conn["provider"] != "zernio":
        raise HTTPException(409, "Only a linked (live) account has an inbox to sync.")
    from channels.zernio_inbox import sync_connection
    return sync_connection(repo, conn)

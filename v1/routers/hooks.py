"""Webhooks: providers telling us something happened. Public (no session), so each one proves
who it is before anything is read: Zernio signs the raw body with HMAC-SHA256
(X-Zernio-Signature) using the secret we gave it when registering, and the URL carries a
second shared secret so a guessed path alone gets nowhere.

A Zernio inbox event only tells us *which* conversation changed; we then fetch that
conversation's messages through the documented API and file them through the normal path.
That way the result doesn't depend on the event's exact payload shape, and replays are
harmless (messages are deduplicated on their Zernio id).
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from collections import OrderedDict

from fastapi import APIRouter, HTTPException, Request

import config
from crm import routing
from crm.repo import for_business
from crm.tables import CONNECTIONS
from routers.public import public

log = logging.getLogger(__name__)
router = APIRouter()

_seen: OrderedDict[str, None] = OrderedDict()      # event ids already handled (per process)


def _first(d: dict, *paths: str):
    for path in paths:
        cur = d
        for key in path.split("."):
            cur = cur.get(key) if isinstance(cur, dict) else None
        if cur:
            return cur
    return None


def verify(body: bytes, signature: str | None, secret: str) -> bool:
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    sig = signature.split("=", 1)[1] if signature.startswith("sha256=") else signature
    return hmac.compare_digest(expected, sig.strip())


@router.post(public("/hooks/zernio/{secret}"))
async def zernio_hook(secret: str, request: Request) -> dict:
    if not config.ZERNIO_WEBHOOK_SECRET or not hmac.compare_digest(secret, config.ZERNIO_WEBHOOK_SECRET):
        raise HTTPException(404, "not found")
    body = await request.body()
    if not verify(body, request.headers.get("x-zernio-signature") or request.headers.get("x-late-signature"),
                  config.ZERNIO_WEBHOOK_SECRET):
        raise HTTPException(401, "bad signature")
    try:
        event = json.loads(body)
    except ValueError as exc:
        raise HTTPException(400, "not JSON") from exc
    event_id = event.get("id") or request.headers.get("x-zernio-event-id")
    if event_id in _seen:
        return {"ok": True, "duplicate": True}
    if event_id:
        _seen[event_id] = None
        while len(_seen) > 5000:
            _seen.popitem(last=False)
    kind = event.get("event") or event.get("type") or ""
    if not kind.startswith("message."):
        return {"ok": True, "ignored": kind}
    account_id = _first(event, "account.accountId", "accountId", "message.accountId")
    conversation_id = _first(event, "conversation.id", "conversationId", "message.conversationId", "data.conversationId")
    if not account_id or not conversation_id:
        return {"ok": True, "ignored": "no account or conversation"}
    matches = routing.find(CONNECTIONS, {"provider": "zernio", "external_account_id": str(account_id),
                                         "status": "connected"}, limit=2)
    if len(matches) != 1:
        return {"ok": True, "ignored": "account not linked to exactly one business"}
    conn = matches[0]
    if not conn.get("inbox_enabled"):
        return {"ok": True, "ignored": "inbox off"}
    from channels.zernio_inbox import conversation_for_webhook
    result = conversation_for_webhook(for_business(conn["business_id"]), conn, str(conversation_id))
    return {"ok": True, **result}

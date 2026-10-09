"""Instagram, Facebook and WhatsApp DMs through Zernio's unified inbox.

Reading: `sync_connection` pulls recent conversations for a business's linked account and
files every new message through channels/ingest.py -- the same path as web chat, so the AI,
the CRM and the inbox behave identically whatever the channel. It runs from the background
worker (INBOX_SYNC=1, no public URL needed) and when Zernio's webhook says something arrived.

Sending: `ZernioMessenger` posts the reply into the same Zernio conversation, with an
idempotency key so a retry never sends twice. Only used when MESSENGER=zernio.

Safety: messages older than FRESH_FOR when first seen are filed as history without an AI
reply. Linking an account replays up to 500 old conversations; nobody should get an
automated answer to a DM from last month.
"""

from __future__ import annotations

import logging
from datetime import timedelta

from channels.base import Messenger, SendResult
from core import clock
from crm import conversations
from crm.repo import Repo
from crm.tables import CONNECTIONS, MESSAGES
from integrations.zernio_api import PLATFORM_TO_CHANNEL, ZernioClient, ZernioError

log = logging.getLogger(__name__)

FRESH_FOR = timedelta(minutes=30)
MAX_CONVERSATIONS_PER_SYNC = 50


class ZernioMessenger(Messenger):
    name = "zernio"

    def __init__(self, client: ZernioClient | None = None) -> None:
        self.client = client or ZernioClient()

    def send(self, conversation: dict, text: str, *, connection: dict | None = None) -> SendResult:
        account = (connection or {}).get("external_account_id")
        if not conversation.get("external_id") or not account:
            return SendResult("failed", error="this conversation isn't linked to a Zernio account")
        key = f"ct-{conversation['id']}-{abs(hash(text)) % 10**12}-{conversation.get('last_inbound_at') or ''}"
        try:
            mid = self.client.send_message(conversation["external_id"], account_id=account, text=text, idempotency_key=key[:200])
        except ZernioError as exc:
            return SendResult("failed", error=exc.message)
        return SendResult("sent", external_id=mid)


def _is_fresh(created_at: str | None) -> bool:
    if not created_at:
        return False
    try:
        return clock.now_utc() - clock.parse(created_at) <= FRESH_FOR
    except ValueError:
        return False


def sync_conversation(repo: Repo, connection: dict, client: ZernioClient, zconv: dict) -> int:
    """File any messages in one Zernio conversation we haven't seen. Returns how many."""
    from channels import ingest
    channel = PLATFORM_TO_CHANNEL.get(connection["platform"])
    if channel is None:
        return 0
    account_id = zconv.get("accountId") or connection.get("external_account_id")
    page = client.messages(zconv["id"], account_id=account_id)
    new = 0
    for m in page.items:
        if not m.get("id") or repo.list(MESSAGES, {"external_id": m["id"]}, limit=1):
            continue
        text = (m.get("message") or m.get("text") or "").strip() or "(attachment)"
        if m.get("direction") == "incoming":
            ingest.handle_inbound(
                repo, channel=channel, text=text, external_conversation_id=zconv["id"],
                external_user_id=m.get("senderId") or zconv.get("participantId"),
                display_name=m.get("senderName") or zconv.get("participantName"),
                external_message_id=m["id"], at=m.get("createdAt"), connection=connection,
                allow_ai=_is_fresh(m.get("createdAt")))
            new += 1
        else:
            # Sent from the Instagram/WhatsApp app itself (or an earlier reply of ours we
            # haven't recorded): keep the thread complete, as a team message.
            conv = conversations.find(repo, channel=channel, external_id=zconv["id"])
            if conv is not None:
                conversations.add_outbound(repo, conv, text, author="staff", delivery="sent", external_id=m["id"],
                                           meta={"via": m.get("sentVia") or "app"}, at=m.get("createdAt"))
                new += 1
    return new


def sync_connection(repo: Repo, connection: dict, client: ZernioClient | None = None) -> dict:
    """Pull recent DMs for one linked account. Safe to run often: everything is idempotent."""
    client = client or ZernioClient()
    since = connection.get("last_synced_at")
    started = clock.iso(clock.now_utc())
    filed = scanned = 0
    try:
        page = client.conversations(profile_id=connection.get("external_profile_id"), platform=connection["platform"],
                                    limit=MAX_CONVERSATIONS_PER_SYNC)
        for zc in page.items:
            if zc.get("accountId") and connection.get("external_account_id") and zc["accountId"] != connection["external_account_id"]:
                continue
            updated = zc.get("updatedTime") or zc.get("updatedAt")
            if since and updated and clock.parse(updated) < clock.parse(since) - timedelta(minutes=5):
                continue
            scanned += 1
            filed += sync_conversation(repo, connection, client, zc)
        repo.update(CONNECTIONS, connection["id"], last_synced_at=started, last_error=None)
    except ZernioError as exc:
        repo.update(CONNECTIONS, connection["id"], last_error=exc.message[:300])
        return {"ok": False, "error": exc.message, "filed": filed}
    return {"ok": True, "conversations": scanned, "filed": filed}


def conversation_for_webhook(repo: Repo, connection: dict, conversation_id: str) -> dict:
    """Zernio told us something happened in one conversation: fetch and file just that one."""
    client = ZernioClient()
    filed = sync_conversation(repo, connection, client, {"id": conversation_id,
                                                         "accountId": connection.get("external_account_id")})
    return {"filed": filed}



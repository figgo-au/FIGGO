"""Records replies instead of sending them. The default, so nothing reaches a real inbox
until MESSENGER=zernio is set on purpose."""

from __future__ import annotations

from channels.base import Messenger, SendResult


class DryRunMessenger(Messenger):
    name = "dryrun"

    def __init__(self) -> None:
        self.sent: list[dict] = []

    def send(self, conversation: dict, text: str, *, connection: dict | None = None) -> SendResult:
        self.sent.append({"conversation_id": conversation["id"], "channel": conversation["channel"], "text": text})
        return SendResult("dryrun")

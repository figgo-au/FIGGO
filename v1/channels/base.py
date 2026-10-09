"""The Messenger interface: send one reply into an existing conversation."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class SendResult:
    delivery: str                  # sent | dryrun | failed | not_permitted | stored
    external_id: str | None = None
    error: str | None = None


class Messenger:
    name = "base"

    def send(self, conversation: dict, text: str, *, connection: dict | None = None) -> SendResult:
        raise NotImplementedError

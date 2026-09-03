# contracts.py — SHARED. Changes require a PR approved by both of us.
#
# Transcribed verbatim from EPIC.md §4.2. This file is the seam between Track A
# (voice/) and Track B (agent/): nothing here is invented, and nothing here
# changes without both of us on the PR.
from typing import TypedDict


class Turn(TypedDict):
    role: str          # "caller" | "ai"
    text: str
    at: str             # UTC ISO-8601


class CallReport(TypedDict):
    caller_name: str | None
    caller_contact: str | None
    reason_for_call: str
    key_details: list[str]      # bullet points pulled from the conversation
    guardrail_flags: list[str]  # e.g. "asked for a diagnosis — deflected"
    recommended_next_action: str
    call_duration_turns: int

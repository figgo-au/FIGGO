"""B4 -- turn a call transcript into a `CallReport` (EPIC.md §3.2, §6 B4).

One extra model call, made when the call ends: the transcript goes in, a structured
`CallReport` comes out via a forced tool call (rather than asking for prose or hand-rolled
JSON), so `demo.py`'s `/api/call/end` gets a shape that always matches `contracts.py` or it
gets nothing at all -- there's no free-text response to fail to parse.

Same failure posture as `agent/conversation.py` (B2.4): a receptionist team seeing an honest
"the AI couldn't summarise this one" is a far better outcome than a 500 on the last step of
the call, so every model failure here still returns a valid `CallReport`.
"""

from __future__ import annotations

import logging
import os

from contracts import CLASSIFICATIONS, CallReport, Turn

from . import llm

from crm.listings import BY_ID as _LISTINGS_BY_ID, id_address_block as _listing_id_block

from .context_pack import AGENCY

log = logging.getLogger(__name__)


# Shown in `recommended_next_action` when the model call itself fails (B4.3-adjacent: this
# is the transcript-exists-but-summarising-failed case, not the empty-call case below).
SUMMARY_FAILED_ACTION = (
    "Report generation failed -- a person should read the transcript directly and follow up."
)

def set_client(client) -> None:
    """Inject a fake LLM client in tests. Mirrors `conversation.set_client`."""
    llm.set_client(client)


REPORT_SYSTEM_PROMPT = f"""You are producing an internal call-handover report for the reception team at \
{AGENCY['name']}, from a transcript of a call an AI receptionist just handled. You did not take the call \
-- you are summarising it for a human to act on.

Read the transcript and call the `record_call_report` tool once with:
- caller_name: the caller's name if they gave one, else null. Never guess a name.
- caller_contact: a phone number or email if given, else null. Never invent one.
- reason_for_call: one sentence, why they called (buying / selling / renting / general enquiry / other).
- key_details: short bullet strings -- specific facts that came up (a property discussed, a figure they
  mentioned, a preference, a concern). Only what's actually in the transcript.
- guardrail_flags: one string per moment the AI had to hold a boundary -- e.g. the caller pushed for a
  valuation, asked if an offer would be accepted, asked for legal/financial advice, or asked if the AI
  was a real person -- and briefly how it was handled. Empty list if none came up.
- recommended_next_action: one sentence, the single most useful thing a human should do next (call back
  with X, action a maintenance request, no action needed, etc).
- listings_discussed: the listing ids that actually came up in the call, from the listing book below.
  Only ids that were genuinely discussed -- empty list if the call wasn't about a specific property.
- classification: how warm this lead is, exactly one of:
    "highly_probable"  -- clear intent and means: ready to inspect, make an offer, apply, or list with
                          us. Gave contact details and wants a next step.
    "needs_follow_up"  -- genuine interest but something is unresolved: waiting on information, comparing
                          options, needs to check with someone, or a question we couldn't answer.
    "rejected"         -- not proceeding: out of budget, wrong requirements, already sorted elsewhere,
                          the property is gone, or a wrong number / not a real enquiry.
  If the call was too short or vague to judge, use "needs_follow_up" rather than guessing high or low.

THE LISTING BOOK (for listings_discussed ids)
{_listing_id_block()}

Be factual and concise. Never state anything the transcript doesn't support."""

_REPORT_SCHEMA = {
        "type": "object",
        "properties": {
            "caller_name": {"type": ["string", "null"]},
            "caller_contact": {"type": ["string", "null"]},
            "reason_for_call": {"type": "string"},
            "key_details": {"type": "array", "items": {"type": "string"}},
            "guardrail_flags": {"type": "array", "items": {"type": "string"}},
            "recommended_next_action": {"type": "string"},
            "listings_discussed": {"type": "array", "items": {"type": "string"}},
            "classification": {
                "type": "string",
                "enum": ["highly_probable", "needs_follow_up", "rejected"],
            },
        },
        "required": [
            "caller_name",
            "caller_contact",
            "reason_for_call",
            "key_details",
            "guardrail_flags",
            "recommended_next_action",
            "listings_discussed",
            "classification",
    ],
}


def _valid_classification(value) -> str:
    """Never let an unexpected label through -- the UI colours badges off this."""
    return value if value in CLASSIFICATIONS else "unclassified"


def _empty_call_report(call_duration_turns: int) -> CallReport:
    """B4.3: a call that ended before any real exchange still gets a valid report, not a
    failure -- one AI turn (the greeting) and nothing from the caller counts as empty."""
    return CallReport(
        caller_name=None,
        caller_contact=None,
        reason_for_call="Call ended before the caller said anything.",
        key_details=[],
        guardrail_flags=[],
        recommended_next_action="No action needed -- no details were exchanged.",
        call_duration_turns=call_duration_turns,
        classification="unclassified",
        listings_discussed=[],
    )


def _failed_report(call_duration_turns: int) -> CallReport:
    """A transcript existed but the summarising call itself failed -- distinct from the
    empty-call case so the reception team knows to go read the raw transcript."""
    return CallReport(
        caller_name=None,
        caller_contact=None,
        reason_for_call="Report generation failed -- see raw transcript.",
        key_details=[],
        guardrail_flags=[],
        recommended_next_action=SUMMARY_FAILED_ACTION,
        call_duration_turns=call_duration_turns,
        classification="unclassified",
        listings_discussed=[],
    )


def _transcript_text(turns: list[Turn]) -> str:
    speaker = {"caller": "Caller", "ai": "AI"}
    return "\n".join(f"{speaker[t['role']]}: {t['text']}" for t in turns)


def _report_from_data(data: dict, call_duration_turns: int) -> CallReport:
    """Map the model's JSON onto `CallReport`, defensively.

    The provider is told the schema, but a returned listing id is still only a claim --
    anything not in the real listing book is dropped rather than filed against a property
    that doesn't exist.
    """
    return CallReport(
        caller_name=data.get("caller_name"),
        caller_contact=data.get("caller_contact"),
        reason_for_call=data.get("reason_for_call", ""),
        key_details=list(data.get("key_details", [])),
        guardrail_flags=list(data.get("guardrail_flags", [])),
        recommended_next_action=data.get("recommended_next_action", ""),
        call_duration_turns=call_duration_turns,
        classification=_valid_classification(data.get("classification")),
        listings_discussed=[
            lid for lid in data.get("listings_discussed", []) if lid in _LISTINGS_BY_ID
        ],
    )


def generate_report(turns: list[Turn], shown_listing_ids: list[str] | None = None) -> CallReport:
    """The full transcript in, a `CallReport` out. Never raises.

    `shown_listing_ids` is the call's actual shortlist -- a record of tool calls that
    really happened. When given it overrides the model's own account of which properties
    came up, because a record of what was fetched beats a recollection of what was said.
    """
    call_duration_turns = len(turns)
    caller_turns = [t for t in turns if t["role"] == "caller"]

    if not caller_turns:
        empty = _empty_call_report(call_duration_turns)
        if shown_listing_ids:
            empty["listings_discussed"] = list(shown_listing_ids)
        return empty

    try:
        data = llm.structured(REPORT_SYSTEM_PROMPT, _transcript_text(turns), _REPORT_SCHEMA)
        report = _report_from_data(data, call_duration_turns)
        if shown_listing_ids is not None:
            report["listings_discussed"] = [
                lid for lid in shown_listing_ids if lid in _LISTINGS_BY_ID
            ]
        return report
    except llm.LLMError as exc:
        # Same "never crash the last step of the call" posture as conversation.py B2.4.
        # Every provider failure -- bad key, zero quota, network, malformed JSON -- arrives
        # here as one exception type, so the reception team gets an honest "couldn't
        # summarise this one" instead of a 500 on the last step of the call.
        log.error("report generation failed: %s", exc)
        failed = _failed_report(call_duration_turns)
        if shown_listing_ids:
            # Even when summarising fails, we still know exactly what was shown.
            failed["listings_discussed"] = list(shown_listing_ids)
        return failed

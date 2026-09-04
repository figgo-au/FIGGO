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

import anthropic

from contracts import CLASSIFICATIONS, CallReport, Turn

from crm.listings import BY_ID as _LISTINGS_BY_ID, prompt_block as _listing_prompt_block

from .context_pack import AGENCY

log = logging.getLogger(__name__)

MODEL = os.getenv("CARETIDE_MODEL", "claude-opus-5")
EFFORT = os.getenv("CARETIDE_EFFORT", "low")
MAX_TOKENS = 1024

# Shown in `recommended_next_action` when the model call itself fails (B4.3-adjacent: this
# is the transcript-exists-but-summarising-failed case, not the empty-call case below).
SUMMARY_FAILED_ACTION = (
    "Report generation failed -- a person should read the transcript directly and follow up."
)

_client: anthropic.Anthropic | None = None


def set_client(client) -> None:
    """Inject the Anthropic client (or a fake, in tests). Mirrors `conversation.set_client`."""
    global _client
    _client = client


def _get_client() -> anthropic.Anthropic:
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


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
{_listing_prompt_block()}

Be factual and concise. Never state anything the transcript doesn't support."""

_REPORT_TOOL = {
    "name": "record_call_report",
    "description": "Record the structured summary of a finished call.",
    "input_schema": {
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
    },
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


def _report_from_tool_use(response, call_duration_turns: int) -> CallReport | None:
    for block in response.content:
        if block.type == "tool_use" and block.name == "record_call_report":
            data = block.input
            return CallReport(
                caller_name=data.get("caller_name"),
                caller_contact=data.get("caller_contact"),
                reason_for_call=data.get("reason_for_call", ""),
                key_details=list(data.get("key_details", [])),
                guardrail_flags=list(data.get("guardrail_flags", [])),
                recommended_next_action=data.get("recommended_next_action", ""),
                call_duration_turns=call_duration_turns,
                classification=_valid_classification(data.get("classification")),
                # Drop any id the model invented -- only real listings get filed.
                listings_discussed=[
                    lid for lid in data.get("listings_discussed", []) if lid in _LISTINGS_BY_ID
                ],
            )
    log.warning("model response had no record_call_report tool_use block")
    return None


def generate_report(turns: list[Turn]) -> CallReport:
    """The full transcript in, a `CallReport` out. Never raises."""
    call_duration_turns = len(turns)
    caller_turns = [t for t in turns if t["role"] == "caller"]

    if not caller_turns:
        return _empty_call_report(call_duration_turns)

    try:
        response = _get_client().messages.create(
            model=MODEL,
            max_tokens=MAX_TOKENS,
            output_config={"effort": EFFORT},
            system=REPORT_SYSTEM_PROMPT,
            tools=[_REPORT_TOOL],
            tool_choice={"type": "tool", "name": "record_call_report"},
            messages=[{"role": "user", "content": _transcript_text(turns)}],
        )
        report = _report_from_tool_use(response, call_duration_turns)
        if report is None:
            return _failed_report(call_duration_turns)
        return report
    except (anthropic.APIError, TypeError, ValueError) as exc:
        # Same "never crash the last step of the call" posture as conversation.py B2.4.
        # TypeError/ValueError catch the SDK's pre-flight failures -- notably a missing
        # ANTHROPIC_API_KEY, which raises TypeError while building headers and so is not
        # an APIError at all. Without this, a fresh clone with no .env returns a raw 500.
        log.error("report generation failed (%s): %s", type(exc).__name__, exc)
        return _failed_report(call_duration_turns)

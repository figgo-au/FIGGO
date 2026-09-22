# Progress for Nikhil — Track B (Brain & Report)

**What Track B is:** the half of this demo that makes the AI actually *be* the receptionist — it knows
the business's facts, follows the guardrails that keep it out of legal/compliance trouble, holds up its
end of the conversation across multiple turns, and at the end of the call turns the transcript into the
`CallReport` your UI displays. Your side (`voice/`) never talks to any of this directly — it only ever
sees the three HTTP endpoints and the shapes in `contracts.py`.

**One deliberate change from the EPIC:** the demo has moved from a dental clinic to a fictional real
estate agency. Nothing about the architecture, the endpoints, or `contracts.py` changes — same
conversation loop, same report shape. What changes is the content of the context pack (`agent/`): the
business facts, the tone, and — most importantly — the guardrails, since a real estate agent can't quote
a firm sale price or promise a seller will accept an offer, the same way a dental receptionist can't
diagnose a tooth. `EPIC.md` itself still describes the dental version; it hasn't been rewritten yet since
it's a shared file that needs both of us to sign off on a PR. Treat this doc as the source of truth for
what's actually running on Track B until that PR happens.

---

<!-- Entries below, newest first, added as work lands. -->

## B4 — Summary report generator (2026-09-03)

**What changed:** `agent/report.py` — `generate_report(turns)` takes the full transcript and
returns a real `CallReport` via one extra model call that force-calls a `record_call_report`
tool, so the shape always matches `contracts.py` exactly (no free-text parsing to get wrong).
`/api/call/end` in `demo.py` now calls this instead of returning the placeholder.

**Why:** This is Track B's last story for the current build (EPIC.md §6 B4) — the report is
the one artefact this whole demo produces.

**Behaviour on the edges (B4.3):** a call that ends with no caller turns (just the greeting)
never calls the model — it gets a plain "no details were exchanged" report locally. If the
model call itself fails, or the model replies without calling the tool, the report still
comes back valid with `recommended_next_action` telling a human to read the raw transcript,
same never-crash posture as B2.4 in `conversation.py`.

**Anything you need to know:** `/api/call/end`'s response shape hasn't changed — still exactly
`{ "report": CallReport }` — so your A3 report screen doesn't need any changes now that it's
real data instead of the placeholder.

## B2 + B3 — Conversation loop and guardrail tests (2026-09-03)

**What changed:** `agent/conversation.py` implements the actual turn loop — in-memory
`call_id -> Turn[]`, `start_call()`, `handle_message()` (system prompt is cached, every
Anthropic SDK error type falls back to an apologetic reply instead of crashing the call),
`end_call()`. `demo.py`'s three endpoints are wired to it for real now. `tests/test_agent.py`
covers the loop with a fake client (no API key needed) plus the five cross-question checks
from `EXPECTED_CROSS_QUESTIONS` in `context_pack.py`, gated behind a real `ANTHROPIC_API_KEY`
and skipped without one.

**Why:** This is the whole B2/B3 stories from EPIC.md §6 — the loop, and proof it holds up
under the guardrail cases before building the report generator on top of it.

**What's the same:** Endpoints and `contracts.py` unchanged. `/api/call/end` still returns a
placeholder `CallReport` (real values land in B4, `agent/report.py`).

**Anything you need to know:** Nothing on your side changes. If you want to run the whole
thing end-to-end once `voice/` exists: `cp .env.example .env`, fill in a real key, `pip
install -r requirements.txt`, `uvicorn demo:app --reload`.

## B1 — Context pack & guardrails (2026-09-03)

**What changed:** Added `agent/context_pack.py` — the facts and rules that make the AI sound like a
specific business. It's a fictional Balmain real estate agency (Wren & Co Property), three team members,
one for-sale and one for-rent listing, and five hard guardrails the AI can't cross.

**Why:** This is the real-estate replacement for the earlier dental spike. The guardrails changed from
"no diagnosis, no firm price" to "no valuation, no speaking for the vendor, no legal/financial advice" —
same shape (don't overstep into a professional judgement call), different domain.

**What's the same:** Architecture, endpoints, and `contracts.py` are untouched — still no tool-calling,
still a system prompt + conversation history + one summary call at the end.

**Anything you need to know:** Nothing on your side changes yet — the UI still just calls the three
endpoints. Once `agent/conversation.py` (B2) exists, `/api/call/start`'s greeting will be the real-estate
`DISCLOSURE` line instead of a dental one, so if you've got any hardcoded placeholder text mentioning the
dental clinic, that's the point it'll need updating to match.

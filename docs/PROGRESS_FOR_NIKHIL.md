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

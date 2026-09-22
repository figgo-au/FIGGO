# CareTide CRM — Status Update

**Date:** 4 September 2026
**Team:** Nikhil, Kalam
**Repo:** github.com/nikhils888/CareTideCRM

---

## Summary

We have a working end-to-end demo of an AI receptionist for a real estate agency. A caller can
start a call in the browser, speak to the AI, and the system produces a structured summary of the
call, files the caller as a contact, and logs the call against the property they asked about with a
lead classification.

The application runs. The one remaining unknown is conversational quality, which needs a live API
key to assess.

---

## What we are building

An AI receptionist that answers calls a small business misses, handles the enquiry, captures the
caller's details, and leaves the team a useful record. First vertical: real estate agencies.
Reference competitor is GoHighLevel (US); our angle is depth in one vertical for the Australian market.

---

## Completed

**Project plan and technical spec**
Scope defined and deliberately narrowed to one provable outcome. Shared interface agreed up front so
two people could build separate halves in parallel without rework. Published to GitHub as the single
source of truth. Vertical moved from dental to real estate.

**Voice and call interface** *(Nikhil)*
Browser call UI with start/end call, live transcript, speech-to-text input and spoken replies, plus a
typed fallback that always works. On-screen error handling for microphone and permission failures.

**AI agent and call reporting** *(Kalam)*
Agency context and business rules, multi-turn conversation loop, and compliance guardrails (no
property valuations, no speaking for the vendor, no legal or financial advice, always discloses it is
an AI). End-of-call summary generated in a structured format. 23 automated tests passing.

**Integration and CRM layer** *(Both)*
Both halves merged into one running application, plus:
- A six-property listing book the AI answers from directly
- Automatic capture of caller name and phone number into a contact record
- Lead classification on every call — Highly probable / Needs follow-up / Rejected
- A Listings view where opening a property shows its full incoming and outgoing call history

Also fixed a defect where a missing API key caused a server error instead of a graceful fallback.

---

## In progress

| Item | Owner | Note |
|---|---|---|
| Live conversation testing | Nikhil | Requires an Anthropic API key. All testing so far used simulated responses; the wiring is proven but conversational quality is unverified. |
| Code review of shared interface | Kalam | The shared contract file was extended during integration and needs sign-off before merging to main. |
| Merge to main | Both | Work currently sits on feature branches. |

---

## Next

- Complete live testing and assess conversation quality against real enquiry scenarios
- Merge to main
- Add automated tests for the voice interface (currently only the AI side is covered)

---

## Decisions needed

1. **Build vs configure.** Whether we continue building our own platform or configure an existing one
   long-term. Does not block current work, but determines direction after this demo.
2. **Pilot client.** Which agency, and what systems they currently use. Needed before any real
   booking or diary integration.
3. **Demo scope sign-off.** Confirmation that a call-handling and lead-capture demo is the right
   first milestone, rather than including appointment booking.

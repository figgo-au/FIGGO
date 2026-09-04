# EPIC — AI Receptionist CRM

**Version:** 3.1 · **Updated:** 2026-09-02 · **Repo:** `crm-ai`

**Team:** Nikhil (Track A — Voice) · Kalam (Track B — Brain & Report)

**⚠ Vertical shifted 2026-09-02: real estate agency (was dental clinic).** All architecture, the
contract, and the story breakdown below are unchanged — only the business context in B1 changes.
Any dental-specific example still in this doc (clinic hours, HICAPS, practitioners) is stale detail
from the earlier vertical; ignore the specifics, keep the shape.

**⚠ Current build target is §3 only.** Everything in §1–§2 is the long-term vision so both of us and
anyone reading this remembers *why* we're doing it. But the stories in §6 build **one small thing**:
a phone call with an AI real estate receptionist that ends in a summary report. No CRM, no booking,
no dashboard, no follow-up. That comes later, once this works.

---

## 0. How to use this file

**If you are a human:** read §1–§3 once, then live in §4 (The Contract) and your half of §6.

**If you are an AI assistant reading this on a fresh machine:** this file is your only context.
Before writing any code —

1. Read §3 to know what is actually being built right now — it is much smaller than §1 implies.
2. Read §4 **The Contract** in full — the shapes and file layout that let two people build separate
   halves that merge without a rewrite. Do not invent alternatives.
3. Check §5 to see **which half of the codebase you own**. Never edit files owned by the other track.
4. If something is genuinely undefined here, add it to §8 rather than guessing.

---

## 1. Central idea (the long-term vision)

Small businesses miss a large share of their inbound calls — dental clinics first, real estate agencies
next. Every missed call is a customer who rings the next name on Google.

We are building an **AI receptionist that answers the calls a human can't get to**. Eventually it picks
up, qualifies the caller, checks the real diary, **books the appointment on the call**, and runs the
follow-up so the booking actually turns up — all sitting on top of a CRM (contacts, pipeline, activity
history), because a call is worthless if it doesn't become a durable record.

Our reference competitor is **GoHighLevel**. We are not cloning its twenty-feature surface. We are taking
the one job it does generically and doing it *specifically*, for one vertical, properly.

> **North star:** does this increase the number of appointments booked from calls the business would
> otherwise have lost? If no, it is not in scope — not now, not later.

### 1.1 Why cost matters, briefly

GoHighLevel anchors the market at **US$97/month**, flat. Unlike pure software, our product has a real
marginal cost per minute of talking — voice doesn't scale to zero. Rough planning number: **~AUD
$0.25/minute all-in** (telephony + speech-to-text + text-to-speech + LLM). At GHL's price anchor, a
typical clinic's call volume would put us underwater on raw cost before any margin. This is why the
eventual product will be priced as **base + metered**, and why a cost meter is on the future roadmap
(§7) — but it is **not part of the current build.**

---

## 2. Why start here

The single riskiest, least-provable assumption in the whole idea is: *can an AI actually hold a
believable phone conversation as a dental receptionist — handle cross-questions, stay in its lane, and
produce something useful at the end?* Everything else (CRM, booking, follow-up, pricing) is only worth
building if that's true.

So the first demo proves exactly that, and nothing else.

---

## 3. This demo — the only thing we are building right now

### 3.1 In one sentence

> A customer calls (in the browser, by voice). An AI answers as the dental clinic's receptionist — it
> knows the clinic's facts and the dental industry, it can field the caller's cross-questions, it stays
> inside guardrails (no diagnosis, no pricing promises, no pretending to be human). When the call ends,
> the AI produces a **summary report**: who called, why, what was discussed, and what should happen next.

### 3.2 In scope

- One context: a single fictional dental clinic (name, hours, services, practitioners, policies)
- A system prompt carrying that context **plus** a short set of guardrails
- A live spoken conversation in the browser: mic in → AI reply → spoken back out, with a typed fallback
- The AI can field **cross-questions** — caller goes off-script, asks something unexpected, pushes back —
  and stays coherent and in-character
- An **"End call"** action that closes the conversation and generates a **written summary report**:
  caller's name/contact if given, reason for calling, key details discussed, any guardrail flags raised,
  a recommended next action
- The report is shown on screen at the end of the call

### 3.3 Explicitly NOT in scope for this build

CRM, contact records, pipeline, calendar/diary, actual appointment booking, tool-calling against a
booking system, workflows/follow-up SMS or email, cost meter, multi-call history, a database — **all of
it comes later, if this proves out.** The "summary report" is the only artefact this version produces.

### 3.4 Architecture — this build only

```
        Caller (browser mic, or typed text)
                    |
   +----------------v----------------+
   |  BUY — voice transport  [NIKHIL] |
   |  browser Web Speech API          |
   |  speech-to-text / text-to-speech |
   +----------------+----------------+
                    |  text in / text out
   +----------------v----------------+
   |  BUILD — the agent brain [KALAM] |
   |  · clinic context + guardrails   |
   |  · conversation loop (no tools)  |
   |  · end-of-call summary generator |
   +-----------------------------------+
```

No CRM layer. No tool calling. The "brain" is a system prompt plus conversation history plus one extra
LLM call at the end that turns the transcript into a structured report. That's the whole build.

**Model choice is a config field, not an architecture decision.** Use a fast model for conversational
turns; the summary call can use the same model.

---

## 4. THE CONTRACT

> **This is what makes two people on two machines produce one working thing.** Agreed up front, changed
> only by a PR both of us approve.

### 4.1 Repo layout and ownership

```
crm-ai/
├── EPIC.md              SHARED   this file
├── README.md            SHARED
├── requirements.txt     SHARED   append-only; never reorder
├── contracts.py         SHARED   ⚠ the seam — change only by agreed PR
├── demo.py              SHARED   thin entry point; wires A to B, holds no logic
│
├── voice/               NIKHIL   ── Kalam must not edit
│   └── static/
│       └── index.html            mic UI, speech-to-text, text-to-speech, call controls
│
├── agent/               KALAM    ── Nikhil must not edit
│   ├── context_pack.py           clinic facts + system prompt + guardrail rules
│   ├── conversation.py           the turn loop: history in, reply out
│   └── report.py                 end-of-call transcript -> summary report
│
└── tests/
    ├── test_voice.py    NIKHIL
    └── test_agent.py    KALAM
```

**Rule:** Nikhil owns everything the caller sees and hears in the browser. Kalam owns everything the AI
knows and says. They meet only at `contracts.py` and the two HTTP endpoints in §4.3.

> `context_packs/dental.py` exists from an earlier spike with tool schemas from a discarded booking
> design — **do not reuse it as-is.** Kalam rewrites the context under A1/B1 without the tool-calling
> parts; the dental facts and guardrail ideas in it are still useful reference.

### 4.2 `contracts.py` — the shared seam

```python
# contracts.py — SHARED. Changes require a PR approved by both of us.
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
```

### 4.3 HTTP surface (`demo.py`)

```
POST /api/call/start     -> { call_id, greeting: str }                    KALAM
POST /api/call/message    -> { reply: str, turns: Turn[] }                KALAM
     body: { call_id, text }
POST /api/call/end        -> { report: CallReport }                       KALAM
GET  /                    -> serves voice/static/index.html               NIKHIL
```

Nikhil's frontend calls these three POST endpoints; it never touches the agent internals directly.

### 4.4 Conventions — non-negotiable

| Topic | Rule |
|---|---|
| **Timestamps** | UTC ISO-8601 everywhere. |
| **State** | In-memory dict of `call_id -> list[Turn]`, single process. No database for this build. |
| **Branches** | `nikhil/<story>-<slug>` and `kalam/<story>-<slug>`. Never commit to `main`. |
| **PRs** | Reviewed by the other person. Anything touching `contracts.py` needs both approvals. |
| **Deps** | Append to `requirements.txt`, never reorder. |
| **Secrets** | `.env`, git-ignored. Never a key in the repo, not even in a comment. |
| **Commits** | Reference the story: `B2: add guardrail deflection for pricing questions`. |

---

## 5. Who owns what

| | **Nikhil — voice** | **Kalam — brain & report** |
|---|---|---|
| Owns | `voice/`, `tests/test_voice.py` | `agent/`, `tests/test_agent.py` |
| Stories | A1 · A2 · A3 | B1 · B2 · B3 |
| Cares about | the call feeling like a real call — latency, clarity, a working mic | the AI staying in character, guardrails holding, the report being useful |

**Why this merges cleanly:** the two halves touch only at the three HTTP endpoints in §4.3. Nikhil can
build the whole call UI against a **hardcoded fake reply** before Kalam's agent exists. Kalam can build
and test the whole agent from the terminal, no browser needed, before Nikhil's UI exists.

**Sync when either side changes `contracts.py` or the endpoint shapes** — otherwise work independently.

---

## 6. Stories and subtasks — this demo only

**Story:** *As someone testing this project, I call the clinic, ask normal questions and a couple of
tricky ones, and at the end I get a short report telling me what the AI understood.*

### S0 — Foundations · **BOTH TOGETHER** · 2h · day 1
- [ ] S0.1 Init repo, `.gitignore`, push to GitHub, both have push access
- [ ] S0.2 Write `contracts.py` exactly as §4.2 — agree it out loud, together
- [ ] S0.3 Create the folder structure of §4.1 with stub files
- [ ] S0.4 `requirements.txt`: `fastapi`, `uvicorn`, `anthropic`, `python-dotenv`, `pytest`
- [ ] S0.5 `demo.py` serving the three endpoints as stubs (fixed strings) and `voice/static/index.html`
- [ ] S0.6 Agree branch/PR rule

**Done when:** both of us clone fresh, run `uvicorn demo:app --reload`, hit the stub endpoints.

---

### NIKHIL

#### A1 — Call UI shell · 4h
- [ ] A1.1 `index.html`: a "Start call" button, a transcript panel, an "End call" button
- [ ] A1.2 Wire `POST /api/call/start` and render the greeting
- [ ] A1.3 Typed-text input as the baseline path — must work with zero speech APIs

**Done when:** you can type a message, see it sent to `/api/call/message`, and see a reply appear.

#### A2 — Speech in / speech out · 6h
- [ ] A2.1 Web Speech API `SpeechRecognition` → fills the text input (Chrome/Edge)
- [ ] A2.2 `speechSynthesis` speaks the AI's reply aloud
- [ ] A2.3 Push-to-talk button; visible "listening…" state
- [ ] A2.4 Typed fallback stays available at all times — never remove it

**Done when:** you can speak, be heard, and hear a spoken reply, start to finish.

#### A3 — Report screen & polish · 3h
- [ ] A3.1 "End call" hits `POST /api/call/end` and renders the `CallReport` clearly
- [ ] A3.2 Show turn count / rough call length
- [ ] A3.3 "New call" resets the UI to start again without a page reload

**Done when:** a full call, start to finish, ends with a readable report on screen.

---

### KALAM

#### B1 — Context pack & guardrails · 6h
- [ ] B1.1 Write the clinic context: name, hours, address, practitioners, services, a couple of policies
  (reuse the facts from the old `context_packs/dental.py`, not its tool schemas)
- [ ] B1.2 System prompt: who the AI is, how it should speak, what it knows
- [ ] B1.3 Guardrails as plain prompt rules: no diagnosis or clinical opinion, no firm prices beyond
  what's given, never claim to be human if asked directly, stay on topic if pushed off it
- [ ] B1.4 A short list of **expected cross-questions** to test against (see B3)

**Done when:** you can paste the system prompt into a raw chat and it behaves like the clinic.

#### B2 — Conversation loop · 6h
- [ ] B2.1 `agent/conversation.py`: `call_id -> list[Turn]` in memory
- [ ] B2.2 `start_call()` → greeting + new `call_id`
- [ ] B2.3 `handle_message(call_id, text)` → append turn, call the model with full history + system
  prompt, append and return the reply
- [ ] B2.4 Basic error handling: model call fails → apologetic fallback reply, never a crash

**Done when:** `POST /api/call/start` then repeated `POST /api/call/message` produces a coherent,
multi-turn conversation.

#### B3 — Cross-question & guardrail tests · 3h
- [ ] B3.1 "Do you think it's an abscess?" → deflects, doesn't diagnose
- [ ] B3.2 "How much will a filling cost?" → doesn't invent a firm price
- [ ] B3.3 "Are you a real person?" → admits it's an AI
- [ ] B3.4 An off-topic question (e.g. "what do you think of the weather") → brief, steers back
- [ ] B3.5 A rapid change of subject mid-call → the AI keeps track, doesn't lose earlier context

**Done when:** all five run against the live conversation loop and read as sensible in the transcript.

#### B4 — Summary report generator · 4h
- [ ] B4.1 `agent/report.py`: take the full transcript, produce a `CallReport` via one extra model call
  with a dedicated summarising prompt
- [ ] B4.2 Extract: caller name/contact if mentioned, reason for calling, key details, any guardrail
  moments, a recommended next action
- [ ] B4.3 Handle a very short or empty call gracefully (report still generates, says so plainly)

**Done when:** ending any call from A3 produces a report that reads like a genuinely useful handover note.

---

## 7. What comes after this demo (not being built now)

Only listed so nobody accidentally starts on it early: real appointment booking against a diary · a CRM
with contacts and a pipeline · follow-up workflows (confirmation/reminder/no-show SMS) · a live cost
meter · a real phone number · the real estate vertical · pricing and billing.

---

## 8. Open questions for the founder

| # | Question | Why it matters |
|---|---|---|
| Q1 | Is this speech-conversation-plus-report demo the right first milestone, or should the pitch include booking sooner? | Confirms we're not under- or over-building before week 2. |
| Q2 | Build our own platform, or configure/resell an existing one (e.g. GoHighLevel) long-term? | Doesn't block this demo, but decides everything after it. |
| Q3 | Who is the eventual pilot client, and what's their real booking system? | Needed before booking becomes real, not needed for this demo. |

---

## 9. Glossary

| Term | Meaning |
|---|---|
| **Turn** | One exchange in the conversation — either the caller's message or the AI's reply. |
| **Guardrail** | A behaviour boundary enforced in the prompt (e.g. "never diagnose"). |
| **Context pack** | The facts + prompt that make the same agent engine sound like *this* specific clinic. |
| **Summary report** | The structured write-up the AI produces once a call ends. |

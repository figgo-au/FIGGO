# Current Tasks — CareTide CRM

**Updated:** 6 September 2026 · **Board:** Jira — *CRM - Real estate* · **Repo:** `main`

This is the working task list. `EPIC.md` describes the original small demo and is now
historical for scope; **this document is the current source of truth for what we are building next.**

---

## 0. How to use this document

**Humans:** read §1 to see what already works, then find your task in §3–§5.

**AI assistants (Claude Code, Copilot, Cursor):** this file plus `EPIC.md` is your context for
this repo. Before writing code:

1. Read §1 and §2 — a lot already exists, and most tasks extend it rather than start fresh.
2. Read §2 for the file map and which module owns what.
3. Find the task you're asked to do in §3–§5. Each lists its dependencies — if a dependency
   isn't built yet, say so rather than stubbing around it.
4. Conventions in `EPIC.md` §4.6 still apply: UTC ISO-8601 timestamps, integer cents for money,
   E.164 phone numbers, `.env` for secrets, never commit a key.

---

## 1. Where we are today

**Working end to end, running locally:**

- A caller opens the browser, clicks **Start call**, and speaks (or types) to an AI receptionist
  for a fictional Sydney agency, *Wren & Co Property*.
- The AI knows the agency's facts and a book of 6 listings, and holds guardrails: no property
  valuation, never speaks for the vendor, no legal or financial advice, always admits it is an AI.
- Speech-to-text and text-to-speech run in the browser (Web Speech API), with a typed fallback.
- **End call** produces a structured report: caller name, contact, reason for calling, key details,
  guardrail moments, recommended next action, and a lead classification.
- The caller is saved as a **contact**, and the call is filed against every **listing** discussed.
- A **Listings tab** shows all 6 properties; opening one shows its full incoming/outgoing call
  history, each badged *Highly probable* / *Needs follow-up* / *Rejected*.
- 23 automated tests pass.

**Known limitations — these are what the tasks below fix:**

| Limitation | Fixed by |
|---|---|
| All data is in-memory; a restart wipes everything | Epic 1 |
| The 6 listings are hardcoded in a Python file | Backend-3, Agentic-2 |
| The AI has no tools — it can only talk, not act | Epic 2 |
| Browser speech quality is not production grade | Epic 3 |
| **No working LLM API key**, so live conversation is unverified | §7 Blockers |

---

## 2. Architecture and file map

```
crm-ai/
├── contracts.py           SHARED  data shapes both halves agree on
├── demo.py                SHARED  thin FastAPI wiring, no logic
│
├── agent/                 the AI brain
│   ├── llm.py             provider shim — Gemini or Anthropic, switched by env var
│   ├── context_pack.py    agency facts, system prompt, guardrails
│   ├── conversation.py    the turn loop: history in, reply out
│   └── report.py          transcript -> structured CallReport
│
├── crm/                   the data layer
│   ├── listings.py        the 6-listing book (to be replaced by a DB table)
│   └── store.py           in-memory contacts + call records (to be replaced by Postgres)
│
├── voice/static/
│   └── index.html         call UI, speech in/out, Listings tab
│
└── tests/                 23 passing tests
```

**Provider switching** — `agent/llm.py` means no other module imports a vendor SDK. Change
provider with one line in `.env`:

```
CARETIDE_PROVIDER=gemini      # or: anthropic
```

---

## 3. EPIC 1 — Backend & Data Platform

Turning a demo that forgets everything into a CRM that remembers.

### Backend-1: Set up Postgres database `START HERE`
Replace the in-memory dicts in `crm/store.py` with a real database. Use Supabase or Neon (both
have free tiers). Enable the `pgvector` extension at the same time — Epic 2 needs it.
**Done when:** data survives a server restart. **Blocks:** almost everything else in this epic.

### Backend-2: Contacts table and API
Store every caller: id, name, phone (E.164), email, first_seen, last_seen, agency_id.
**Done when:** a contact created during a call is still there tomorrow. **Needs:** Backend-1.

### Backend-3: Listings table and API
Move the 6 listings out of `crm/listings.py` into the database, keeping every field
(type, status, address, beds/baths/parking, price guide, open home, agent).
**Done when:** listings load from the DB and the Listings tab still works. **Needs:** Backend-1.

### Backend-4: Link calls to contacts and listings
A `calls` table recording who rang, which properties came up, direction, timestamp, duration.
Many-to-many between calls and listings — one call can cover several properties.
**Done when:** a listing's call history reads from the DB. **Needs:** Backend-2, Backend-3.

### Backend-5: Save call summary and classification
Persist the AI's end-of-call report — summary, key details, guardrail flags, next action, and
the *Highly probable / Needs follow-up / Rejected* classification.
**Done when:** you can reopen any past call and read its full report. **Needs:** Backend-4.

### Backend-6: Repeat-caller lookup
Given an incoming phone number, return the matching contact and their history. This is what
makes personalisation possible.
**Done when:** calling twice from the same number finds the existing contact, not a new one.
**Needs:** Backend-2.

### Backend-7: Follow-up alerts
When a call is classified *Needs follow-up*, automatically create a task due in 2–3 days,
assigned to the relevant agent.
**Done when:** ending such a call creates a dated task nobody had to type. **Needs:** Backend-5.

### Backend-8: Alerts and notifications API
One endpoint returning everything the team should action today — overdue follow-ups, hot leads
from yesterday, new enquiries.
**Done when:** `GET /api/alerts` returns a sensible daily worklist. **Needs:** Backend-7.

### Backend-9: Contact timeline API
Everything about one contact in a single response: every call, every listing discussed, every
note, in date order.
**Done when:** one request renders a full customer history. **Needs:** Backend-4.

### Backend-10: Agency login and user accounts `START HERE`
Email/password login for agency staff, with admin and agent roles. Independent of the data
model, so it can be built in parallel with Backend-1.
**Done when:** staff log in and sessions persist.

### Backend-11: Let agencies add and edit their own listings
A form so a client manages their own listing book — add, edit, mark under offer, archive.
This is what makes the product self-serve rather than something we configure by hand.
**Done when:** an agency adds a listing and the AI can discuss it on the next call.
**Needs:** Backend-3, Backend-10.

### Backend-12: Multi-tenant separation
Every table gets an `agency_id`; every query filters on it. An agency must never see another
agency's listings, contacts or calls.
**Done when:** two agencies exist and neither can see the other's data. **Needs:** Backend-10.

### Backend-13: Demo seed and reset `START HERE`
One command that resets to a clean, believable demo state — listings, contacts, call history.
Repeatable demos matter more than they sound.
**Done when:** `POST /api/reset` gives an identical starting state every time.

---

## 4. EPIC 2 — Agentic AI

Today the AI can only talk. This epic gives it the ability to *act*.

> **Framing:** RAG is not separate from the agentic work — it is one of the agent's tools.
> The AI doesn't "have RAG"; it has a `search_listings` tool that uses retrieval underneath.

### Agentic-1: Vector search setup (pgvector) — DONE (KAN-16)
Embeddings and semantic search, built against a seam so it drops onto Backend-1's Postgres
without changing calling code.

- `crm/embeddings.py` — text to vectors. `CARETIDE_EMBEDDER=local|voyage|openai`.
  **Default is `local`** (fastembed/ONNX, ~50MB, no API key) because Anthropic does not sell
  an embeddings API — embeddings are a separate purchase, and retrieval work should not wait
  on procurement.
- `crm/vectors.py` — `MemoryVectorStore` and `PgVectorStore` behind one interface.
  Set `DATABASE_URL` and it switches to pgvector; unset, it runs in memory.
- `crm/migrations/001_vector_store.sql` — schema, HNSW index, ready to apply.
- Namespaces (`listings`, `company_knowledge`) keep corpora apart; `agency_id` scoping is
  already in place for Backend-12.
- 21 tests. Verified: "family home near the water" correctly returns the Birchgrove
  waterfront listing, which shares no keywords with the query.

**⚠ Retrieval-quality finding — read before Agentic-2 and Agentic-3.**
The small local model ranks confidently on *topical* queries (~0.22–0.28 similarity margin)
but barely separates *indirect* phrasing over short documents. Measured: "can I speak to the
person in charge" ranked the commission document above the one naming the principal, by
under 0.01 — noise, not signal. `test_indirect_phrasing_separates_weakly_on_short_documents`
pins this so it stays visible.

Mitigations when it bites, cheapest first:
1. Index richer text per document — one-line documents carry very little signal.
2. Add keyword/BM25 scoring alongside vectors (hybrid search).
3. Move to a larger embedding model (bge-base, or hosted Voyage).

**Handover to Backend:** apply the migration once Postgres exists, then set `DATABASE_URL`.
No application code changes. The vector column is `vector(384)` and is tied to the embedding
model — changing embedder means altering that column and re-embedding.

### Agentic-2: Listings search tool (RAG) — DONE (KAN-17)
The AI no longer knows any listings. It calls tools.

**Hybrid retrieval, not pure vector search.** Embeddings cannot compare numbers: "something
around a million in Balmain" is semantically close to the $8.5m waterfront home, and pure
vector search returns it. So budget, bedrooms, suburb and buy-vs-rent are **exact filters**
a listing either passes or does not; semantic search only ever *reorders* what already
qualified. Two tests pin this — a semantic query for "waterfront home with a jetty" on a
$1.2m budget must not return the $8.5m house.

- `crm/search.py` — filters then semantic ranking. Falls back to price order if embedding
  is unavailable, so search still works without the model.
- `agent/tools.py` — `search_listings` and `lookup_listing`, plus dispatch. Results come
  back as plain text, not JSON.
- `agent/llm.py` — **tool-calling added for both providers.** This was missing entirely;
  `chat()` could only return a string. Every later Epic 2 task (booking, transfer, SMS)
  now has the foundation it needs.
- `agent/conversation.py` — the tool loop, capped at `MAX_TOOL_ROUNDS = 4` so a looping
  model cannot leave a caller in silence.
- Listing book expanded 6 → 26 across 7 Inner West suburbs, with **numeric price fields**
  (`price_min`/`price_max`/`rent_pw`) beside the display strings. Filters only ever touch
  the numbers; the AI quotes the display string verbatim.
- Prompt no longer contains any listings. New hard rule: never state a property detail that
  did not come from a tool call in this conversation.

**Design decisions worth knowing:**
- Default 3 results, with the total count ("7 fit, here are the closest 3") — nobody holds
  six addresses in their head on a phone call.
- Under-offer stock is returned but flagged, so the AI can say "that one's under offer, but
  I've got two similar" rather than dead-ending the lead. Sold and leased are hidden from
  browsing but findable by name.
- A price filter without `listing_type` is **refused as ambiguous**: "$800" means a sale
  price or a weekly rent depending on intent, and guessing would return rentals to a buyer.

**Note for Backend-3:** `crm/search.py` filters a Python list today. When listings move to
Postgres, `_passes()` becomes a WHERE clause and semantic ranking stays as-is — the numeric
price columns are already the right shape for it.

### Agentic-2b: Per-call shortlist — DONE
Fixes a gap found while testing Agentic-2: tool results do not survive the turn that
fetched them, so a caller asking "can you repeat those?" got a re-search at best and an
invention at worst.

`agent/shortlist.py` is the call's working set — what was shown, what they liked, what they
ruled out. Injected into context every turn, so the AI answers from it without searching
again. New `update_listing_interest` tool lets the AI record reactions, and it refuses ids
that were never actually shown.

**It also makes the report honest.** `listings_discussed` used to be the model recalling
its own conversation; it is now a record of tool calls that really happened, and survives
even when report generation fails.

Injected as a message rather than appended to the system prompt — the system prompt is
cached, and per-turn content there would break the cache on every request.

Feeds Agentic-9 (match alerts) and Agentic-12 (personalisation) directly: rejected reasons
are exactly the criteria those need.

### Agentic-3: Company fundamentals knowledge base — DONE (KAN-18)
23 entries covering commission, marketing costs, the sale process, campaign timelines,
auction vs private treaty, contracts, offers, deposits, cooling-off, building and pest,
rental applications, pets, property management, areas covered.

**Not everything is retrieved.** Hours, address, phone, team names stay in the system
prompt: a retrieval miss on "what's your number" would leave the AI with nothing, or worse,
a neighbouring chunk to improvise from. Only the long tail goes through `search_company_info`.

**Fees:** the AI may quote the published commission range but must add that the exact figure
depends on the property and is confirmed in writing by the agent. It may never negotiate a
rate or quote a figure the tool did not return.

**Retrieval accuracy — this needed real work.** Vector search alone got 3 of 6 sample
questions wrong: "do I need a building inspection" returned the open-homes entry, and "how
much are your fees" returned landlord management fees to a seller. Two fixes, both from the
KAN-16 mitigation list:
1. **Title keyword boost** (`TITLE_BOOST = 0.35`) alongside vector similarity — mitigation 2.
2. **Titles rewritten in callers' words.** "Selling commission" became "Selling commission
   rate: what percentage we charge to sell your home". Titles are the strongest retrieval
   signal and must carry the words people actually say.

Result: **14/14 top-1** on the accuracy suite, up from 3/6 wrong. The suite is now a
regression test.

**Off-topic rejection.** Measured separation on this corpus: on-topic questions score
0.73–1.13, off-topic 0.49–0.62. `MIN_KNOWLEDGE_SCORE = 0.68` sits in the gap. Errors are
deliberately asymmetric — a missed on-topic question makes the AI defer to a human, which is
graceful; a false positive has it answering a flight-booking question with the complaints policy.

**Backend seam:** `crm/knowledge.py` stands in for an `agency_knowledge` table
(id, agency_id, category, title, content, updated_at). Only `all_entries()` changes when
that lands. **Worth a Backend ticket** — agencies must be able to edit their own FAQs the
same way they edit listings, or we hand-edit Python every time a client changes a fee.

### Agentic-4: Book a property inspection
Tool that adds the caller to a specific open home. Returns confirmation the AI can read aloud.
**Done when:** a caller books Saturday's open home and the agent sees them on the list.
**Needs:** Backend-4.

### Agentic-5: Schedule a callback with an executive
AI offers genuinely free slots from an agent's calendar and books one.
**Done when:** the AI never offers a time that is already taken. **Needs:** Agentic-6.

### Agentic-6: Calendar integration (Google / Outlook)
Read real availability and write real events, via Google Calendar API or Microsoft Graph.
Needs an OAuth app registered — start that early.
**Done when:** an event booked by the AI appears in the agent's actual calendar.

### Agentic-7: Live transfer to a human executive
Warm-transfer the active call when the caller asks for a person, or when the AI hits something
it can't handle. Must hand over context, not just the line.
**Done when:** a caller says "can I speak to someone" and reaches a human without re-explaining.
**Needs:** Epic 3 telephony (Voice-4).

### Agentic-8: SMS the listing during the call
"I'll text you the link now" — sends property details while the caller is still on the phone.
**Done when:** the SMS arrives before the call ends. **Needs:** Twilio account.

### Agentic-9: Register interest for match alerts
Caller opts in to be notified when a matching property lists. Captures their criteria —
suburb, budget, beds, buy vs rent.
**Done when:** criteria are saved against the contact. **Needs:** Backend-2.

### Agentic-10: Proactive outbound calls on new listings
When a listing goes live, the system finds past callers whose criteria match and rings them
automatically. **This is the differentiator** — it turns the CRM from a record of the past into
something that generates business on its own.
**Done when:** adding a listing triggers a real outbound call to a matching contact.
**Needs:** Agentic-9, Backend-11, Voice-4.

### Agentic-11: Book a seller appraisal
A tool for the selling side of the market — books a free appraisal with an agent. A seller lead
is worth far more than a buyer enquiry, so this is high value for low effort.
**Done when:** a caller saying "what's my place worth" ends up with a booked appraisal rather
than a deflection. **Needs:** Agentic-6.

### Agentic-12: Personalised greeting for repeat callers
"Hi Sarah — calling about Cameron Street again?" Uses the repeat-caller lookup to open the call
with context instead of a cold greeting.
**Done when:** a second call from the same number opens differently to the first.
**Needs:** Backend-6.

### Agentic-13: Write call summary and classification to the CRM
The report generator already exists — upgrade it to save into the real database instead of
in-memory, and to record which listings were discussed.
**Done when:** every ended call produces a persisted, queryable record. **Needs:** Backend-5.

### Agentic-14: Guardrail tests for every new tool
Each new tool is a new way to talk the AI into something it shouldn't do. Every tool added above
needs adversarial tests proving it can't be misused — especially anything touching price,
availability, or commitments on the vendor's behalf.
**Done when:** each tool has passing adversarial tests in CI.

---

## 5. EPIC 3 — Voice Quality & Sales Performance

The AI can only sell as well as it sounds. Browser speech is fine for a demo, not for a client.

### Voice-1: Evaluate and choose an STT provider `START HERE`
Compare Deepgram, AssemblyAI and Whisper on **Australian accents** and property/suburb names.
Test with real recordings, not clean studio audio.
**Done when:** a written recommendation with accuracy numbers.

### Voice-2: Evaluate and choose a TTS voice `START HERE`
Compare ElevenLabs and Cartesia. Pick a natural Australian voice. Cost matters — ElevenLabs is
roughly double Cartesia per minute, so the quality gap has to justify it.
**Done when:** a chosen voice, with samples the team has heard and agreed on.

### Voice-3: Replace browser speech with the chosen providers
Swap the Web Speech API for production STT/TTS. Keep the typed fallback.
**Needs:** Voice-1, Voice-2.

### Voice-4: Move to a real-time voice pipeline
Adopt Vapi, Retell or LiveKit for turn-taking, interruption handling and telephony. **Do not
build this ourselves** — it is weeks of latency tuning for no competitive advantage.
**Done when:** a real phone call reaches the AI. **Blocks:** Agentic-7, Agentic-10.

### Voice-5: Barge-in and interruption handling
The caller can cut the AI off mid-sentence and it stops to listen. Without this it feels like
an IVR, not a person.
**Needs:** Voice-4.

### Voice-6: Latency measurement and budget
Track end-to-end response time. Target under 800ms — over ~600ms callers start talking over the
AI, over 1.5s they hang up.
**Done when:** latency is visible on a dashboard and we know our real number.

### Voice-7: Live sentiment analysis
Detect frustration, hesitation or enthusiasm during the call. Start by asking the LLM to assess
the transcript — nearly free. Only buy a specialist emotion API if that proves too weak.
**Done when:** each call carries a sentiment track.

### Voice-8: Emotion-aware response adaptation
The AI adjusts tone, pace and approach based on detected sentiment — backs off when someone is
irritated, leans in when they're keen.
**Needs:** Voice-7.

### Voice-9: Sales-pitch scoring rubric
A rubric scoring recorded calls — did it qualify, did it capture contact details, did it ask for
the next step, did it hold the guardrails. Makes "the AI is getting better" measurable.
**Done when:** every call gets a score we can trend over time.

### Voice-10: Call recording and storage
Store call audio for QA in S3 or Cloudflare R2. The recording consent line is already in the
greeting, so this is legally covered.
**Done when:** recordings are stored and playable from the call record.

### Voice-11: Australian pronunciation tuning
Suburb and street names the models get wrong — Balmain, Rozelle, Birchgrove, Cammeray. Nothing
destroys credibility faster than mispronouncing the suburb.
**Needs:** Voice-3.

### Voice-12: A/B test voices and scripts
Run variants and measure which converts better on the rubric from Voice-9.
**Needs:** Voice-9.

---

## 6. What to pick up first

Four tasks have **no dependencies** and can start immediately, in parallel:

| Task | Why first |
|---|---|
| **Backend-1** Postgres + pgvector | Blocks most of Epic 1 and all of the RAG work |
| **Backend-10** Login and accounts | Independent of the data model entirely |
| **Voice-1 / Voice-2** STT and TTS evaluation | Pure research, needs no code, informs purchasing decisions |
| **Backend-13** Demo seed and reset | Small, and makes every future demo repeatable |

Rough sequence after that: Backend-1 → Backend-2/3 → Backend-4/5 → Agentic-1 → Agentic-2/3.
Epic 3 runs alongside throughout, since it barely touches the same files.

---

## 7. Infrastructure and credentials needed

### Paid — needs an account and a card

| Service | Purpose | Rough cost |
|---|---|---|
| **Anthropic API** or **Gemini** | The AI brain | Usage-based, ~$50–150/mo in testing |
| **Deepgram** | Speech-to-text | ~US$0.0043/min |
| **ElevenLabs** *or* **Cartesia** | Text-to-speech | ~$0.05–0.08/min vs ~$0.03–0.04/min |
| **Vapi** *or* **Retell** | Real-time voice orchestration | ~US$0.05–0.07/min |
| **Twilio** | Phone numbers and SMS | Number ~US$6.50/mo · SMS ~AUD$0.077 · inbound ~$0.009/min |
| **Supabase** or **Neon** | Postgres + pgvector | Free tier → ~$25/mo |
| **Railway** / **Render** / **Fly.io** | Hosting | ~$20/mo |
| **Cloudflare R2** or **S3** | Call recording storage | ~$5/mo |

### Free, but credentials must be set up

- **Google Calendar API** — OAuth app registration (Agentic-6)
- **Microsoft Graph API** — for agencies on Outlook
- **Sentry** — error monitoring, free tier is sufficient

### Deliberately not buying

- **A separate vector database** — `pgvector` inside our existing Postgres does the job. Saves
  ~$70/month and one less system to operate.
- **A dedicated emotion API** — start with LLM-based sentiment. Only buy if it proves inadequate.

**Estimated pilot cost:** ~US$150–250/month fixed, plus roughly **AUD $0.25 per minute** of call time.

---

## 8. Blockers

Two items are administrative, not engineering, and both have lead time:

1. **No working LLM API key.** The Gemini key we have authenticates but its Google Cloud project
   has a quota of zero, so every request returns 429. Either enable billing on that project, or
   create a fresh key from AI Studio, or provide an Anthropic key. **Nothing can be tested live
   until this is resolved.**
2. **Twilio Australian number verification** takes several days and requires ABN and ID documents.
   Start it before it is needed, not when it is.

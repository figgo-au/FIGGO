# Phase 1 — Build Plan

**For:** Nikhil and Kalam · **Updated:** 18 September 2026

Point to point. Decisions, splits, and what's blocked. Rahman gets a different document — this one
has the hours and the arguments in it.

---

## 1. The four phases, so we're agreed on the boundary

| Phase | Scope |
|---|---|
| **1** | Social posting + monthly content calendar. Facebook, Instagram, Google Business Profile. Owner approves, we publish. |
| **2** | Inbound: replies to DMs and comments, converting enquiries to deals, one shared inbox across all socials, handoff to the human mid-conversation. |
| **3** | The AI receptionist — calls answered, problems solved, leads captured. What we already built, plugged back in. |

**Phase 1 does not include:** any inbound messaging, any DM handling, any call handling, ads, landing
pages. If it involves reading something a customer sent us, it's Phase 2.

---

## 2. Platforms — three destinations, two integrations

- **Facebook Page** — most used platform in Australia, ~80% of social users monthly, and by far the most common channel for Australian SMBs.
- **Instagram** — second by reach, stronger for trades/cafés/salons. **Same Meta app, same review as Facebook** — treat as one integration, not two.
- **Google Business Profile** — not social, but the highest-value destination for a local business and what decides "near me" search.

Out for Phase 1: YouTube, TikTok, LinkedIn. All addable later through an aggregator if a customer demands it.

---

## 3. Build vs buy — we build, and here's the actual reason

Options considered:

| Option | Cost | Own Meta app needed? |
|---|---|---|
| Direct APIs | $0 | Yes — 2–6 weeks review |
| Ayrshare (hosted) | $149–599/mo | No |
| Mixpost (self-host) | $299 once | **Yes** |
| Postiz (self-host) | $0 | **Yes** |

**The distinction that decides it: hosted aggregators skip Meta's approval queue, self-hosted ones
don't.** Mixpost and self-hosted Postiz connect using *our* credentials, so they save money but not
calendar time. Only a hosted service publishing through its own approved app removes the queue.

**Decision: build direct, no aggregator.**

The earlier reasoning for paying Ayrshare during the build was wrong. Ayrshare has zero lead time —
you can sign up and publish within the hour. That makes it a fallback we exercise on demand, not
something we commit to upfront. There's no reason to pay $149–599/month during weeks 1–5 when we have
nothing to publish.

**Fallback, unpurchased:** if Meta rejects us twice, or a paying customer needs publishing before
approval lands, we sign up for Ayrshare that day. Decision point around week 8.

---

## 4. The thing that makes this plan work

**Meta apps in development mode can post to accounts added as testers.** We can build and test the
entire Meta integration against our own Instagram and Facebook with **no app review at all**. Review
only becomes necessary when other people's accounts connect.

So: build the real integration weeks 1–5, test it properly, flip to live the day approval lands.

Google Business Profile is different — quota is zero until approved, so we can't test against it. Build
to the documented shape and mock it.

> **Do this first, before anything else.** One hour: create the Meta app, add our own Instagram as a
> tester, confirm a post actually publishes. This assumption is load-bearing for the whole plan. If it
> doesn't work as described, we want to know in week 1, not week 4.

---

## 5. The dependency chain — why week 1 is paperwork

```
Company name decided
     ↓
Pty Ltd + ABN                    ← blocked on Rahman
     ↓  (.com.au requires an Australian presence — ABN or ACN)
Domain registered
     ↓  (both applications need a live site)
Site deployed + privacy policy published
     ↓  (Meta will not start review without a published privacy policy URL)
     ├──→ Meta business verification  →  app review        (1–4 wks, then 2–6 wks)
     └──→ Google Business Profile created + verified
                ↓
          60-day minimum age        ← immovable
                ↓
          GBP API application  →  14-day review
```

Two clocks run on this phase and they're not the same clock:

- **Engineering: 4–5 weeks.** We control it.
- **Approvals: 8–10 weeks.** We don't. Every day the top of that chain slips, the bottom slips with it.

**The demo needs none of it.** Owner-taps-post means a demo needs zero publishing API. Approvals only
gate *automatic* publishing.

---

## 6. What carries over from the receptionist build

Reusable as-is:
- `crm/db.py` — pooled Postgres, migration runner
- `crm/store.py` — contacts and calls, `MemoryStore`/`PgStore` split
- `agent/llm.py` — provider shim, Gemini or Anthropic by env var
- `agent/context_pack.py` pattern — business facts + hard rules as a prompt. Same shape works for brand voice.
- `crm/vectors.py`, `crm/knowledge.py` — retrieval, if brand/business knowledge outgrows a prompt
- `agency_id` columns already threaded through the schema and vector store
- 159 tests and the fixture setup

Parked, not deleted:
- The receptionist conversation loop and report generator — that's Phase 3
- Everything real-estate specific: `crm/listings.py`, the property search tools, `voice/`

Not built yet: auth. Backend-10 has never been started.

---

## 7. Work split

~200 hours total. At 25 hrs/week each, ~4 weeks, 5 with slippage.

### Kalam — infrastructure and data (~100 hrs)

| Item | Hrs |
|---|---|
| Auth + multi-tenancy (Backend-10, Backend-12) | 30 |
| Business profile schema + onboarding backend | 18 |
| Media upload and storage | 18 |
| Scheduler — worker posting at correct local time | 13 |
| Meta integration, development mode | 15 |
| Deployment + database move to Sydney | 10 |

### Nikhil — content engine and front end (~100 hrs)

| Item | Hrs |
|---|---|
| Calendar + approval UI | 45 |
| Post generation — types, variety, monthly plan | 25 |
| Brand voice capture | 15 |
| Onboarding front end | 15 |

**Logic:** Nikhil already built the voice UI so the frontend isn't new, and keeping generation next to
its display means the person tuning output can see it. Kalam keeps the data layer he's just proven fast
on.

**Watch:** the calendar UI is the single biggest item in the phase. If it runs long, it runs long alone
— nothing else depends on it, so it can slip without blocking Kalam.

---

## 8. The seam — agree this on day one

Our friction so far has been shared files and cross-track edits. `agent/` got edited by Track A three
times; `contracts.py` and `demo.py` changed without review. Not worth repeating.

Before either of us writes code, agree and write down:

1. **The shape of a scheduled post.** Fields, statuses (`draft` / `awaiting_approval` / `scheduled` / `published` / `failed`), what a "month plan" is as an object.
2. **The endpoints between calendar and generator.** What the UI calls to get a month, approve an item, edit one, regenerate one.
3. **The business profile shape.** What onboarding captures, what generation reads.

Same rule as `contracts.py`: one shared file, changes need both of us on the PR. Then neither of us
touches the other's side.

---

## 9. Timezones — flagging early

Scheduled posting at the right local time. Australia has three-and-a-half timezones and half the
country does daylight saving. Store UTC, convert on display and at publish time, never store local.
This will bite if it's sloppy and it's much cheaper to get right first.

---

## 10. Open decisions

- **Company name.** Blocks the domain and the Google Business Profile, which starts the 60-day clock. Most time-critical decision we have. Website still says "Kerb", which the spec flags as a placeholder.
- **Image generation.** Recommend: none. Customers' own photos of the job or the dish are cheaper and better. Revisit if customers won't supply them.
- **Health vertical.** Website lists "Allied health and clinics". Private health providers are covered by the Privacy Act regardless of turnover, and AHPRA restricts testimonial use. Review requests already removed from the pricing tiers; decide whether the vertical stays.

---

## 11. Blocked on Rahman

- **Pty Ltd + ABN.** Top of the dependency chain. Not just an expense — it's directors, shareholding, and who owns the domain and the Meta app. Registration itself is fast; the decision is the bottleneck.
- **Anthropic API credit.** Still unfunded. Has blocked live verification for over two weeks. Every estimate here assumes it's resolved.
- **Domain + hosting + email.** Small, but gated behind the ABN.

---

## 12. Privacy — what applies to us

Checked against OAIC, not blog posts. This area is mid-reform and widely misreported.

- **The $3M small business exemption still stands.** We qualify. Sources online confidently claim it ended in December 2026; the regulator does not say that.
- **Health providers are covered regardless of turnover** — relevant if we keep that vertical.
- **From 10 Dec 2026**, new APP 1.7 requires privacy policies to disclose automated decision-making that significantly affects a person's rights or interests. Writing social posts almost certainly doesn't meet that bar. Phase 2 lead qualification and Phase 3 call handling plausibly do.
- **We can voluntarily opt in to the Privacy Act** via the OAIC register. Costs almost nothing at our size, and it's a sales line — we're asking small businesses to hand us their customers' data.
- **Privacy policy is a hard dependency for Meta app review**, not a launch-day tidy-up.
- **Database is in Mumbai.** Marketing says Australian. Move to Sydney while it still holds nothing real.

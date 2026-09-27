# Phase 2 — from campaign generator to always-on calendar

**Written by:** Nikhil · 27 September 2026 · for Nikhil, Kalam and Rahman

What we have works, and it runs out faster than it looks. This is the shape I think the
product needs next, what that changes in the code, and what realistically lands before the
demo on the 29th.

---

## 1. The problem with what we have

Today the product is: **prompt → campaign → calendar.** The customer has to start every
interaction by typing something.

A real estate agent lists maybe two to four properties a month. But to be visible they need
to post three to five times a week. So **roughly 80% of the posts they need have no event
behind them.** There is no new listing to announce on a wet Tuesday in October.

If the only way to get content is to type a brief, then on the days they have nothing to
say, they post nothing — which is exactly the problem we said we were solving. A tool that
only works when the customer has news is a tool that gets used four times a month and then
forgotten.

**The calendar is the product, not the campaign.** The calendar should always be full. The
customer's job is to approve and to interrupt, not to prompt.

---

## 2. The model: one calendar, two sources

```
                    ┌──────────────────────────────┐
   AI-initiated ───►│                              │
   "baseline"       │       THE CALENDAR           │
   evergreen,       │   always full, 3-5 posts/wk  │◄─── customer approves,
   no prompt needed │                              │     edits, or skips
                    │                              │
   Human-initiated ►│                              │
   "events"         └──────────────────────────────┘
   new listing,
   price drop, sold,
   open home, offer
```

**Baseline** runs on its own. Once a week the system tops the calendar up from the business's
own context — their suburbs, their team, their services, how they talk. No prompt.

**Events** interrupt. A new listing arrives on day 7 of a 14-day plan, the customer says so
in chat, and the campaign goes into the calendar **around what is already there** — not
instead of it, and not on top of it.

That second half is the interesting problem and it is where the agentic part earns its keep.

---

## 3. What this changes in the code

Right now `save_campaign` does two jobs at once: it decides **what to say** and it decides
**when to say it**. That is fine for one campaign in an empty calendar. It breaks the moment
two campaigns share a calendar, because the agent writing campaign B does not own the slots
campaign A is already using.

So split them:

| Component | Owns | Today |
|---|---|---|
| **Writer** (the current agent) | What a post says | Exists, works |
| **Planner** | What goes in which slot, and when | Doesn't exist — dates are chosen by the Writer |
| **Rebalancer** | Merging a new campaign into a calendar that is already full | Doesn't exist |
| **Baseline generator** | Keeping the calendar full with no prompt | Kalam's starters are the seed of this |
| **Scheduler / publisher** | Getting it out on time | Exists, works |

Concretely: the Writer stops emitting fixed dates. It emits a **sequence with preferred
timing** — "seven posts, day 1 is the announcement and must go first, day 4 must land the
morning of the open home, the rest are flexible." The Planner turns that into real slots
against the real calendar.

That one change is what makes everything else in this document possible.

---

## 4. Rebalancing — the rules

When a campaign lands in a calendar that already has content, something has to give. Same
discipline as `rules.py`: **the model proposes, code decides what is legal, the customer sees
a diff.**

**Hard constraints (code, never negotiable):**
- At most 1 post per platform per day by default, 2 absolute maximum
- Minimum 6 hours between posts on the same platform
- Never move a post that is `published` or `publishing`
- Never move a post due within the next 2 hours
- Never move an approved post silently — it gets flagged in the diff

**Judgement (the model proposes):**
- Event content outranks evergreen. An open home post cannot slip; a "meet the team" post can.
- Which evergreen posts to **defer** rather than delete — nothing generated should be thrown away
- Whether a 7-day campaign should compress to 5 to fit around what is booked

**The customer sees a diff, not a surprise:**

> *Adding the 14 Cameron St campaign moves 3 posts and defers 1.*
> `Thu 2 Oct  "Meet Sophie"   →  moved to Thu 9 Oct`
> `Sat 4 Oct  "Weekend open"  →  unchanged (approved)`
> **[Accept] [Let me adjust] [Cancel]**

Silent rescheduling of something a customer already approved is the fastest way to lose their
trust in the calendar.

---

## 5. Content angles, not 200 templates

The suggestion was 150–200 templates. I'd do it slightly differently, for a specific reason:
**200 static templates go stale and all sound the same.** Customer 1 and customer 40 in the
same suburb would post the same thing.

Instead: an **angles library**. An angle is a one-line idea, not finished copy:

```
real_estate / local_knowledge / "What $200k more actually buys you in {suburb}"
real_estate / process        / "The one step sellers always underestimate"
trades      / proof          / "Before and after on a job from this week"
cafe        / people         / "Who's behind the machine this morning"
universal   / seasonal       / "What {month} looks like for us"
```

The Writer expands an angle using the business's real context, so the output is different for
every customer. ~25–30 angles per industry across 9 industries lands in the same 200–270 range
suggested, but they stay fresh because they're prompts, not paragraphs.

**Repetition control is part of this, not an afterthought.** Track `angle_key` and
`last_used_at` per business, and never reuse an angle within ~8 weeks. Without that, always-on
content becomes visibly repetitive by week three, and that is what kills these products.

**Start small:** 10 universal + 20 real estate. Prove the loop end to end, then expand. Writing
270 angles before knowing whether the loop works is the wrong order.

---

## 6. The three tabs

**1 · Calendar** — the home screen, and where the product lives.
Month and week views. Every post, colour-coded by campaign. Click a day to expand, drag to
move. A "needs you" strip at the top: awaiting approval, failed, gaps coming up.

**2 · Chat** — the agent.
Create a campaign, change one, ask questions. Anything created here lands in the calendar and
the customer approves it there.

**3 · Business** — the fuel.
Profile, brand voice, what to avoid, team, listings/services, connected accounts, and
**posting rules**: how often, preferred times, blackout days. This tab is not settings — it is
what the baseline generator and RAG read. The better this is filled in, the better the content,
and the UI should say so.

---

## 7. UI — what "good" means concretely

The current interface is functional and that is all. Specifics worth fixing, in order of how
much they change the feel:

**1. Stream the response.** Right now a campaign takes ~100 seconds and the screen does
nothing. That single fact makes the product feel broken. We already use the streaming API and
throw the stream away. Switching `/api/chat` to server-sent events gives us text appearing as
it is written.

**2. Narrate the work.** Between tool calls, say what is happening:

> *Reading your business profile…*
> *Checking what's already scheduled…*
> *Writing day 4 of 7…*

Dead time becomes visible progress. This matters more than any colour choice.

**3. Format the messages.** Render markdown. Headings, bold, lists. Right now it is one
undifferentiated block of text.

**4. Replace the card wall with a calendar.** Seven stacked cards is not a plan you can see.
A month grid is. Post detail opens in a side drawer, with a platform-accurate preview —
an Instagram-shaped frame with the real caption, not a generic box.

**5. Design pass.** One accent colour, an 8px spacing scale, far fewer borders, more
whitespace, proper type hierarchy. Minimal but warm — these are café owners and tradies, not
developers.

---

## 8. Decisions needed

| # | Decision | My recommendation |
|---|---|---|
| 1 | `business_id` on `Post` | **Accept.** Kalam is right — forcing the filter to be impossible to forget is worth the denormalisation. A forgotten join shows one customer another's content. |
| 2 | Campaign types are real-estate-heavy | **Build the enum per request from the business's industry**, rather than one global list. Universal types (promotion, event, seasonal, behind_the_scenes, new_product, general) plus industry-specific ones. The tool schema is already built per request, so this is cheap. |
| 3 | Who owns the frontend | **One of us, and it should be me.** We have both edited `web/index.html` now, and I am about to rewrite it. Two people in one HTML file is the worst merge surface we have. |
| 4 | `SUPABASE_ANON_KEY` pinned in the test fixture | **Keep it.** A test suite whose result depends on what is in your local `.env` is not a test suite. |

---

## 9. What lands by the 29th — and what doesn't

The demo is Tuesday morning. That is about a day and a half. Being straight about it:

**Will land (demo-critical):**
- Merge Kalam's branch — login, onboarding, tenant isolation, starter campaigns
- Streaming chat with narrated tool activity and formatted messages
- Calendar view, better post detail
- A **"Fill my week"** button: uses the existing agent with a general brief to produce
  evergreen posts with no campaign behind them. It demonstrates the no-prompt idea without
  building the whole baseline engine.

**Will not land, and should not be claimed:**
- The real always-on baseline generator running on a schedule
- The Planner/Rebalancer and the diff approval flow
- The full angles library
- Image generation, RAG personalisation
- Live Instagram posting — still waiting on the Zernio key

**What to say on the 29th:** Phase 1 is complete and working — a customer signs in, is
onboarded, describes what they want, and gets a full approved calendar that publishes itself.
The always-on calendar is what Phase 2 builds on top of it.

---

## 10. Ownership

The split that has worked so far, extended:

| | Nikhil | Kalam |
|---|---|---|
| Owns | Everything that decides **what is said**: the agent, angles, playbooks, rules — and the **entire frontend** | Everything that decides **delivery and data**: store, auth, tenancy, scheduler, publisher, migrations |
| Phase 2 | Streaming chat, calendar UI, angles library, Writer changes | Planner constraints and validation, baseline job runner, posting-rules schema |
| Seam | `contracts.py`, and the Planner: **the agent proposes placement, Kalam's code decides if it is legal** — the same pattern as `save_campaign` | |

The Planner splitting this way matters: it keeps the "model proposes, code validates" rule
that has kept the campaign output trustworthy, and it keeps us out of each other's files.

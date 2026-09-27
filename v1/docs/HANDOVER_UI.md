# Handover to Kalam — UI, analytics, and the first-login calendar

**From:** Nikhil · 28 September 2026
**Everything below is on `main`.** Nothing is sitting on a branch waiting.

Give this whole file to your Claude as context. It is written to be actionable without
asking me anything: current behaviour, desired behaviour, file paths, and how to know when
each piece is done.

---

## 0 · Start here

```bash
git checkout main
git pull origin main          # your kalam/dev work is already merged in
cd v1
pip install -r requirements.txt
```

Run it:

```bash
cd v1
uvicorn app:app --reload      # http://127.0.0.1:8000
```

Run the tests — **both suites**:

```bash
cd v1
python -m pytest              # 160 pass, 29 skip without Postgres/Supabase
cd tests/ui && npm install    # once
node test_ui.mjs              # 41 UI checks
```

**`tests/ui/test_ui.mjs` is new and it matters.** It loads the real page in a headless DOM
and clicks through every nav item, a calendar day, the drawer and the post filters. It
exists because I shipped a completely dead navigation bar last week — the page parsed, the
HTML was valid, the buttons just did nothing, and no Python test could have caught it.
**Run it after any change to `web/index.html`.** If you add a surface, add checks for it.

### What changed since your last push

| Area | What |
|---|---|
| `web/index.html` | Rebuilt as a sidebar dashboard: Dashboard, Calendar, Create, Posts, Brand & style, Accounts. All app classes prefixed `ap-` (see the warning in §7). |
| `core/claude.py` | The agent loop emits progress events; `effort` is no longer sent to models that reject it (your bug report — thank you, it was real). |
| `campaigns/agent.py` | `stream_message()` runs a turn on a worker thread and yields events. It copies the request `contextvars` so `auth.Identity` travels with it. |
| `app.py` | `POST /api/chat/stream` (SSE), `GET /api/stats`, `GET /api/business`, brand asset upload/list/delete. |
| `brand.py` | New. Style references the customer uploads. |
| `docs/PHASE2_APPROACH.md` | The always-on calendar argument. Read it — it is the direction everything below serves. |

**Your three answers:** `business_id` on `Post` — agreed, you were right. The conftest
`SUPABASE_ANON_KEY` pin — keep it, a suite that depends on the local `.env` is not a suite.
`playbooks.py` — see §6.3; the fix is not three more types.

---

## 1 · Blocked on you, and it blocks the most

Nikhil demoed the app and asked why there was no login and no per-company separation. The
honest answer is that **your work is all there and switched off**, because auth and Postgres
enable themselves only when configured, and the root `.env` has only the Anthropic key.

Please add to the repo-root `.env` (git-ignored) and confirm it works:

```
DATABASE_URL=postgresql://postgres.<ref>:<password>@<host>:6543/postgres
SUPABASE_URL=https://<ref>.supabase.co
SUPABASE_ANON_KEY=<the publishable key — never service_role>
```

Then verify end to end and tell us it is done:

- [ ] Create an account, land on onboarding, complete it, reach the dashboard
- [ ] Sign out, sign back in, the same business and campaigns come back
- [ ] **Two accounts, two businesses, neither can see the other's posts** — the one that matters
- [ ] `python -m pytest` still green with the credentials present (that is what the conftest pin protects)
- [ ] Move the project to **Sydney** if it is still `ap-south-1`. We store Australian
      customers' names and phone numbers, our marketing says Australian, and it costs
      nothing to fix while the database holds nothing real.

---

## 2 · A real bug, found in real data

The dashboard said "7 awaiting approval, 3 in the next 7 days". Nikhil thought the numbers
were fake. They were correct — and they exposed something worse:

```
day1  Thu 24 Sep 09:00   awaiting_approval   -3.9 days
day2  Fri 25 Sep 18:30   awaiting_approval   -2.5 days
day3  Sat 26 Sep 09:30   awaiting_approval   -1.8 days
day4  Sun 27 Sep 11:00   awaiting_approval   -0.8 days
day5  Mon 28 Sep 12:30   awaiting_approval   +0.3 days
day6  Tue 29 Sep 18:30   awaiting_approval   +1.5 days
day7  Wed 30 Sep 12:30   awaiting_approval   +2.3 days
```

**Four posts silently expired.** They sat unapproved, their time passed, the scheduler
correctly skipped them (it only publishes `scheduled`), and nothing told anyone. The UI
still counts them as "awaiting approval", but `POST /api/posts/{id}/approve` refuses them
because the time has gone.

This will happen to every customer who doesn't approve within a day.

**Fix:**
- Add an `expired` post status to `contracts.py` (shared file — ping me on the PR, I will approve it fast).
- A sweep in `scheduler.py` moves `awaiting_approval` posts past their time to `expired`.
- The dashboard counts them separately: *"4 posts expired before you approved them."*
- Each offers **Reschedule** (pick a new time, back to `awaiting_approval`) or **Discard**.
- Better still: warn *before* it happens — "3 posts go out in the next 24 hours and still
  need your approval."

**Done when:** a post whose time passes unapproved shows as expired with a working
Reschedule, and the dashboard never counts something as actionable that cannot be actioned.

---

## 3 · The UI — the main job

Nikhil's words: the generated content is "not very readable and not really good", and what
you see after generating in the Create tab "is not very good to see". He is right. The
engine is good; the presentation is the weakest part of the product.

Work in this order — 3.1 has the most impact.

### 3.1 · Post presentation (worst problem)

**Now:** `postHtml()` in `web/index.html` crams the image, caption, hashtags, rationale,
three `<details>` blocks and the action buttons into a 560px drawer at 13.5px. It reads like
a debug dump.

**Should be:** a post preview that looks like the thing it will become.

- **Platform tabs, not collapsibles.** `Instagram · Facebook · Google` across the top of the
  preview; switching swaps the copy. The customer thinks in platforms, not in disclosure widgets.
- **Instagram preview that looks like Instagram**: 4:5 image, the business's handle and avatar
  above it, caption below with a "… more" truncation at two lines, hashtags in link blue.
  Somebody should be able to tell at a glance what it will look like on a phone.
- **Type**: caption at 15px / 1.55 line-height, not 13.5. Generous line length. Real hierarchy —
  angle is a heading, caption is body, rationale is a quiet aside.
- **Character count** against the platform limit while editing (2,200 for Instagram, 1,500 GBP).
- **Make the copy editable in place.** Right now the customer can change the *time* but not a
  single word. That is the most obviously missing thing in the product. A textarea, a Save,
  and a `PATCH /api/posts/{id}` that accepts caption fields — with `campaigns/rules.py`
  re-validating on save, so a hand-edited caption cannot break a platform limit or slip in an
  invented price.
- **Regenerate one post**: "rewrite Tuesday, punchier". Note the constraint from the Zernio
  work — their dedup is a content hash over 24 hours, so a regenerate must genuinely change
  the content, not resubmit the same text.

**Done when:** someone can read a post and know exactly what will appear, edit the words, and
the rules still hold.

### 3.2 · Create tab

**Now:** streams nicely with narrated status, renders markdown. But when the campaign saves
you get a paragraph of prose and a "See it on the calendar" button. The thing you just made
is invisible at the moment you are most interested in it.

**Should be:**
- **Render the campaign inline in the chat** as a compact card: title, goal, then seven rows
  of `Day · date · time · angle · platforms`. Each row expands to the full post. **Approve all**
  right there — do not make them navigate to act on what they just made.
- **A real empty state.** Right now it is a bare box. Large friendly prompt, the example chips
  presented as cards with a line of why each is useful.
- **Bigger composer**, auto-growing, Enter to send with Shift+Enter for newline (Ctrl+Enter is
  a developer's habit, not a business owner's).
- **Keep the status narration** — it is the best thing in the current UI. Consider adding the
  campaign skeleton as rows that fill in one at a time while it writes.
- **Failure states**: what the customer sees when the model refuses, times out, or the API key
  is missing. Currently a red bubble with a raw message.

### 3.3 · Calendar

**Now:** a month grid, three truncated pills per day, click to open a drawer.

**Should be:**
- **Week view** as well as month, toggled. Week is where someone actually works.
- **Drag a post to another day** to reschedule — currently it takes opening the drawer,
  typing a date and clicking Save. This is the single biggest usability win in the calendar.
  Drop calls the existing `PATCH /api/posts/{id}`; refuse drops into the past.
- **Thumbnails in the pills** — a 16px image chip makes the grid scannable.
- **Hover preview** of the caption.
- **Distinguish past from other-month days.** Right now both are just grey.
- **Empty day shows a faint "+"** on hover that starts a post for that day.
- The **"+N more"** should open the day, not just sit there.

### 3.4 · Everywhere

- **A type scale and a spacing scale.** Sizes are currently ad hoc; pick 12/13/15/17/22 and
  a 4px spacing scale and hold to them.
- **Fewer boxes.** Nearly everything is a bordered card inside a bordered card. Use whitespace.
- **Loading states.** Skeletons on the dashboard and lists instead of empty flashes.
- **Mobile.** The sidebar is simply hidden under 860px, which means no navigation at all on a
  phone. Small business owners will open this on a phone. Bottom nav or a drawer.
- **Toasts** are bottom-centre and easy to miss; and destructive actions have no undo.

---

## 4 · Analytics tab

Nikhil wants insights on everything posted, not just reels. Agreed — with one rule.

**Do not invent numbers, and do not show zeroes that look like data.** The dashboard currently
says plainly that engagement is not available, and that honesty has to survive this work.

**What we can show today, from our own data — build this first, it needs no API:**
- Posts published per week/month, and per platform
- Approval rate, and median time from generated to approved
- Expired-before-approval count (§2) — this is genuinely useful to a customer
- Publish success vs failure, with reasons
- Campaigns run, posts per campaign
- Which campaign types the customer actually approves

**What needs platform access — scope after the credentials in §1 are done:**
- **Instagram**: impressions, reach, likes, comments, saves, shares, profile visits, follows,
  per media and per account. Meta Graph API insights.
- **Facebook Page**: post reach, engaged users, clicks.
- **Google Business Profile**: views, searches, direction requests, calls — arguably the most
  valuable of the three for a local business.

**Check Zernio first.** Your own publishing note says their API also covers analytics. If it
does, that is weeks faster than our own Meta app, and it is already the path we publish
through. Find out what metrics they expose, at what granularity, and how far back. Put the
answer in `docs/PUBLISHING.md`.

**Design the tab so it degrades honestly**: our own metrics always; platform metrics appear
per-platform as each connection is made, with an explicit "connect Instagram to see reach and
engagement" state rather than an empty chart.

---

## 5 · The first-login calendar — not built, and Nikhil is right to ask

To be clear about what exists: your `campaigns/starters.py` produces **briefs** — suggested
campaigns the customer clicks to run. Nothing auto-generates anything. A new customer still
finishes onboarding and sees an empty calendar until they act.

**What Nikhil is asking for:** they sign up, and their calendar is already full.

**Spec:**
- On completing onboarding, kick off a background job that writes a **14-day baseline
  calendar** from the business profile, everything `awaiting_approval`.
- It must be **idempotent per business** — exactly once, never twice on a double submit.
- **Cost control**: ~$0.25 per customer at Opus 5 (measured — a 7-day campaign is 78–100s,
  3 model calls, $0.23–0.25). Fourteen days is roughly double. Decide whether signup spends
  that automatically, or whether it is one click — my view: one click labelled
  *"Write my first two weeks"*, because it is honest about the wait and avoids burning money
  on signups that never come back.
- **UI while it runs**: the dashboard shows "We are writing your first two weeks — about a
  minute" with the same narrated status the Create tab uses. Not a spinner.
- **Failure**: if the model fails, the customer sees the starters, not an error.
- **Then make it recurring**: a weekly top-up that keeps the calendar at least N posts ahead.
  That is the always-on model in `docs/PHASE2_APPROACH.md` §2, and it is what makes this a
  product someone keeps paying for rather than a tool they use when they remember.

**One thing to get right:** 14 days of content with no real events must not read as 14 days of
filler. Use the angles idea from `PHASE2_APPROACH.md` §5 — vary the angle every day and track
which angles a business has had, so week three does not repeat week one.

---

## 6 · Other work worth doing

### 6.1 · Things that will break on a second machine
- **Sessions are in memory** (`campaigns/agent.py`). A restart loses every conversation in
  progress, and two web workers will not share them.
- **Media is on local disk** (`media/placeholder.py`, `brand.py`). Needs object storage —
  Supabase Storage is right there.
- **The scheduler runs in-process.** Two instances means every post publishes twice. It needs
  a lock or to be a single worker. This is your area and it is the one that corrupts customer
  data rather than merely annoying someone.

### 6.2 · Security and correctness
- **Rate limit** `/api/chat/stream`. Each call costs us ~$0.25 and there is nothing stopping
  a signed-in user holding down a button.
- **Per-business spend cap** and a visible usage count.
- The brand upload accepts any file the browser labels as an image; sniff the actual bytes.

### 6.3 · The playbooks limit you raised
You were right, and three more types is not the fix. Build the campaign-type enum **per
request from the business's industry** — the tool schema is already constructed per request
in `campaigns/tools.py`, so it costs almost nothing. Universal types (promotion, event,
seasonal, behind_the_scenes, new_product, general) plus industry-specific ones. A café should
never be offered `price_reduction`, and a real estate agent should never lose `just_sold`.

### 6.4 · Still open
- **The Zernio API key** — publishing is still simulated without it. Please add it to `.env`
  alongside the Supabase values.
- **Rotate the Anthropic key** once there is real credit on it; it has been pasted into chat.

---

## 7 · Please do not change these without talking to me

Not precious about the code — these are the bits where a reasonable-looking change breaks
something subtle.

1. **`campaigns/rules.py`.** Every check exists because of a real failure mode: Instagram's
   2,200 limit including hashtags, consecutive days starting today, and above all **no price
   or percentage the customer did not supply**. That last one is misleading conduct under
   Australian Consumer Law and underquoting law in NSW and Victoria. If a rule is in the way,
   the campaign is wrong, not the rule.

2. **`save_campaign` is `strict: true` *and* validates before storing.** The agent cannot save
   a campaign that breaks a rule; it can only fix and resubmit. Do not add a bypass.

3. **Honesty in the UI.** Dry run shows no fake "open post" link, publishing says "simulated",
   and the dashboard says engagement data is not available. Every one of those was a
   deliberate choice. A demo that implies something posted when it did not is how you lose a
   customer's trust in one moment.

4. **`web/index.html` class names.** The sign-in screen and the app share one file. Generic
   names collided once already — `querySelector(".tabs")` bound to the wrong element and the
   whole nav died silently. App classes are prefixed `ap-`. Keep them prefixed.

5. **`contracts.py`** still needs both of us on a PR.

---

## 8 · Suggested order

1. §1 credentials — it unblocks the most and takes an afternoon
2. §2 expired posts — small, and it is actively wrong right now
3. §3.1 post presentation — the biggest visible improvement
4. §3.2 Create tab inline campaign
5. §5 first-login calendar
6. §3.3 calendar interactions
7. §4 analytics — our own metrics first, platform metrics after §1
8. §6 the rest

---

Thanks for the Postgres, auth, onboarding and starter work — the tenant reasoning in
`profile.py` and `store.py` is the right call and I have built on top of it rather than
around it. The `effort` bug you spotted was real and is fixed in both codebases.

Shout if anything here is ambiguous and I will tighten it.

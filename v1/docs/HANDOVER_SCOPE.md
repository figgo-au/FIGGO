# Handover: the agreed-scope build on `kalam/scope`

For Nikhil, from Kalam. Written 13 Oct 2026.

This covers the first 11 commits on `kalam/scope` (`747c99d` to `7360b98`, pushed 9 Oct),
which build most of the 7 Oct agreed scope. Their messages say what was built, but not three
things you need: **which of your files they change, what isn't finished, and what new
settings they add.** This document fills those gaps. The commits after `7360b98` use the
new message format and describe themselves.

Status of all of it: **built, unreviewed.** Nothing here is merged or live. Passing tests is
not production-ready.

## Contents

1. [What changes on Railway the moment this is merged](#1-what-changes-on-railway-the-moment-this-is-merged)
2. [Your files, and shared files, that these commits change](#2-your-files-and-shared-files-that-these-commits-change)
3. [New settings](#3-new-settings)
4. [Database](#4-database)
5. [Your eight sprint features](#5-your-eight-sprint-features)
6. [The rest (Kalam's), where it touches yours](#6-the-rest-kalams-where-it-touches-yours)
7. [Trying it](#7-trying-it)
8. [Open questions for you](#8-open-questions-for-you)

## 1. What changes on Railway the moment this is merged

Nothing is sent to customers by default: every new outgoing path is off until a setting
turns it on. What does change:

- **A second background thread starts** (`crm/worker.py`, started by `crm/lifecycle.py`
  from `app.py`), beside your scheduler and only where `SCHEDULER_ENABLED` is on. Every
  30 seconds it:
  - writes an AI summary of web-chat conversations that went quiet 30 minutes ago (real
    Claude calls, Sonnet 5.5, capped at `ASSISTANT_DAILY_CAP_USD` per business per day);
  - runs follow-ups for quiet conversations. With `MESSENGER=dryrun` (the default) they
    are recorded, not sent;
  - reads post views, reach and clicks from Zernio's analytics (GET only), when the
    publisher is live;
  - pulls DMs from Zernio's inbox, only if `INBOX_SYNC=1` (off by default).
  `CRM_WORKER_ENABLED=0` switches the whole thread off.
- **Publishing picks an account per business** (`publishing.get_publisher_for`). A business
  that has linked its own accounts posts to them. Every business today has none, so it
  falls back to the shared Zernio account, which is exactly today's behaviour
  (`ZERNIO_SHARED_ACCOUNT_FALLBACK=1`, the default).
- **Translated captions** are published if the owner chose a language for a post; with no
  choice, it's the English as before (`scheduler._text_for`).
- **A ready video goes out instead of the picture** on Instagram and Facebook, if the post
  has one; Google Business keeps the picture.
- **New public pages**, no sign-in: `/c/<slug>` (web chat), `/r/<slug>` (reel page with a
  lead pop-up), `/l/<slug>` (link-in-bio), `/pub/...` (their JSON), `/hooks/...`
  (Zernio and Twilio webhooks, each refusing requests without its secret or signature),
  and `/loss-calculator`. Added to `auth.PUBLIC_PREFIXES` / `PUBLIC_PAGES`.
- **The Docker image grows** by the `imageio-ffmpeg` wheel (ffmpeg for reels; no system
  package needed).
- **Migrations:** none run on merge; 009 to 014 are already in the shared database
  (section 4).

## 2. Your files, and shared files, that these commits change

All of these were small inserts, kept to the minimum, so they're quick to check. Each one
needs your yes or no in the review.

| File | Commit | What changed | Why it should be safe |
|---|---|---|---|
| `publishing/__init__.py` | `e8869dd` | New `get_publisher_for(business_id)`: a business's own linked accounts, else the shared account (the fallback setting), else skip with a reason | `get_publisher()` unchanged; fallback on by default |
| `publishing/zernio.py` | `e8869dd`, `4cfccf8` | `scoped(accounts)` returns a copy limited to one business's accounts. `publish()` takes an optional `video` keyword: uploads the MP4 (and cover), sends `type: video`, Reel with `shareToFeed` or Story via `contentType: "story"` | Image and carousel path unchanged. Video payload follows docs.zernio.com but has **only been tested against a mocked Zernio**, never posted for real |
| `publishing/base.py`, `publishing/dryrun.py` | `4cfccf8` | Docstring for the optional `video` keyword; dry-run records it | Passed only when a post has a video, so your existing publishers and test fakes keep working |
| `scheduler.py` | `e8869dd`, `4cfccf8`, `cfbc82f` | `get_publisher()` became `get_publisher_for(post["business_id"])`; text goes through `translate.text_for` (English unless the owner chose a language); a ready video replaces the picture and carousel on Instagram and Facebook | Claiming, retries and status logic untouched |
| `contracts.py` (shared) | `8cc198d` | `CampaignSource` gains `"flash"` | Additive. Joins the pending additions you're already reviewing |
| `campaigns/slots.py` | `8cc198d` | A flash post may share a platform-day with planned posts, never with another flash post | New rule only applies to source `flash` |
| `campaigns/tools.py` | `8cc198d` | `save_campaign` doesn't bump baseline posts for a flash offer (it sits alongside) | One condition, `origin not in ("baseline", "flash")` |
| `core/claude.py` | `2ebee4d` | `run_turn` takes optional `model`, `effort`, `max_tokens`, `log_tool_results`; new `structured()` helper (structured outputs); 5.5 prices | Defaults are the campaign settings, so the campaign agent's calls are unchanged |
| `media/autogen.py` | used by `4cfccf8` | Not changed. `media/reels.py` calls its `_background()` to render in the background | Relies on a private helper of yours: say if you'd rather it had its own |
| `app.py` | several | Router includes at the bottom, worker start and stop, `/loss-calculator` | Inserts only |
| `config.py` | several | The settings in section 3, in one block | Additive |
| `auth.py` | `2ebee4d`, `7360b98` | Public prefixes and the calculator page | New routes are still private unless listed |
| `db.py` | `747c99d` | `apply_migrations` takes an advisory lock so two starters can't both run a new migration | One line |
| `requirements.txt` | `4cfccf8` | `imageio-ffmpeg>=0.5` | |
| `tests/conftest.py` | `747c99d`, `2ebee4d` | Freezes the CRM clock and pins every new outgoing path off (messenger, worker, inbox sync, Twilio, webhooks, Zernio key) whatever `.env` says | Keeps your no-credentials loop safe and quick |
| Front end: `PostEditor.tsx` | `4cfccf8`, `b1cd5bc`, `cfbc82f` | Three panels added under the editor: video, lead link, languages | Each a self-contained component in `components/crm/` |
| Front end: `DashboardPage.tsx`, `AnalyticsPage.tsx`, `PostsPage.tsx`, `lib/types.ts`, `App.tsx`, `AppShell.tsx` | several | A CRM snapshot card on the dashboard; leads section on analytics; a "Flash offers" filter; `'flash'` source type; routes; grouped sidebar | Inserts; your dashboard redesign can move or drop the card |

## 3. New settings

None were in `.env.example`; they are now (same commit as this file). Defaults are the
safe choice.

| Setting | Default | What it does |
|---|---|---|
| `ASSISTANT_MODEL`, `ASSISTANT_EFFORT`, `ASSISTANT_MAX_TOKENS` | `claude-sonnet-5-5`, `low`, `4000` | The front-desk AI (chat, DMs, calls), separate from campaign writing |
| `ASSISTANT_DAILY_CAP_USD` | `3.0` | Front-desk spend per business per day; past it, the customer gets a holding reply and staff are notified to answer |
| `ASSISTANT_GLOBAL_DAILY_CAP_USD` | `40.0` | The same across all businesses |
| `MESSENGER` | `dryrun` | `zernio` sends DM replies for real. Deliberately **not** switched on by having a Zernio key (unlike `PUBLISHER`) |
| `INBOX_SYNC` | `0` | `1` polls Zernio's inbox for new DMs |
| `ZERNIO_WEBHOOK_SECRET` | empty | The secret in `/hooks/zernio/<secret>`; empty means the webhook is off |
| `ZERNIO_ALLOW_PROFILE_CREATE` | `0` | `1` lets "Link account" create a Zernio profile per business (a write to our Zernio account) |
| `ZERNIO_SHARED_ACCOUNT_FALLBACK` | `1` | Businesses with no linked accounts post to the shared account, as today |
| `CRM_WORKER_ENABLED`, `CRM_WORKER_INTERVAL_S` | `1`, `30` | The background thread in section 1 (runs only where `SCHEDULER_ENABLED` is on) |
| `CRM_WORKER_BUSINESS_PREFIX` | empty | Limits the worker to businesses whose id starts with this (for a laptop on the shared database) |
| `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_VOICE` | empty, empty, `Polly.Olivia-Neural` | Real phone calls; without the token, calls are browser test calls only |
| `GOOGLE_ADS_DEVELOPER_TOKEN`, `GOOGLE_OAUTH_CLIENT_ID` | empty | Without both, Google Ads shows "needs configuration" |

## 4. Database

Migrations `009` to `014` add the CRM tables (contacts, team, bookings, conversations,
messages, connections, capture pages and events, post metrics, calls, listings, referrals,
alerts). **They are already applied to the shared Supabase database** (the app applies
migrations at start-up, and the overnight test runs did), so the live app has had them since
9 Oct without using them.

- Additive only: new tables, no change to yours, no drop or rename.
- Every table has `UNIQUE (business_id, id)` and row-level security on with no policies,
  so Supabase's public API can't read them. Links between rows include the business, so
  Postgres refuses a link to another business's row. Exceptions: `capture_pages.post_id`
  and `post_metrics.post_id` point at your `posts` table by id alone, and a few links have
  no foreign key (for example `bookings.conversation_id`), where the code is the only check.
- All CRM reads and writes go through `crm/repo.py`, which is bound to one business. The
  one cross-business reader is `crm/routing.py` (webhooks, public slugs, the worker).
- Test accounts on the shared database: `ct-overnight-salon-a-ec7a80`,
  `ct-overnight-agency-b-7659ea` (delete only with Kalam's OK).

## 5. Your eight sprint features

Most of the code for your Team Brief features was written in these commits. Below, for each:
where it is, what works, what is off or test-only, and what it still needs.

### Social and ads account linking (`e8869dd`)

- **Where:** `crm/connections.py`, `integrations/zernio_api.py`, `routers/connections.py`,
  Settings → Connections (`ConnectionsTab.tsx`). Tests: `test_crm_channels.py`.
- **Works:** the Connections screen lists Instagram, Facebook, WhatsApp, Google Business
  and Google Ads with status; "Link account" gets Zernio's hosted OAuth link
  (`GET /v1/connect/{platform}`) for the business's own Zernio profile; on return the
  linked accounts are read back and stored; "Test mode" lets an owner try a channel in the
  inbox simulator without linking anything.
- **Off or test-only:** creating the per-business Zernio profile is off
  (`ZERNIO_ALLOW_PROFILE_CREATE=0`), so **no real account has been linked end to end yet**.
  Only the read-only Zernio calls have been tried live.
- **Still needs:** a real link on a test business with profile creation on; the Zernio plan
  that allows several profiles (cost, Rahman). **Google Ads is a card only:** no OAuth flow
  is built; it needs a developer token and an OAuth client. What exists is click tracking
  (`gclid` and UTM tags recorded on every CareTide link).

### One-dashboard publishing (`e8869dd`)

- **Where:** `publishing.get_publisher_for`, `ZernioPublisher.scoped`, `scheduler.py`.
- **Works:** each business's posts go to its own linked accounts; without any, the shared
  account as today. Tests cover the choice and the skip-with-reason when nothing is linked.
- **Still needs:** a live post to a business's own linked account, which waits on the
  linking above. Deciding when to switch the shared fallback off.

### Client dashboard (`9939c54`)

- **Where:** `insights/metrics.py`, `insights/overview.py`, `routers/insights.py`,
  `components/crm/Insights.tsx` (the dashboard card and the analytics section). Tests:
  `test_insights.py`.
- **Works:** enquiries by source, conversations, bookings, first-reply time, and per-post
  views, reach and clicks read from Zernio's analytics by the worker. Unknown numbers show
  "—", never 0. A plan without analytics (HTTP 402) is recorded once and shown plainly.
- **Still needs:** analytics read back for real posts on a business's own accounts. Your
  dashboard redesign (from your 29 Sep handover) can move or replace the card.

### Instagram and WhatsApp chatbot (`e8869dd`, on the front desk from `2ebee4d`)

- **Where:** `channels/zernio_inbox.py` (poll and send), `channels/ingest.py` (every inbound
  message, any channel), `routers/hooks.py` (webhook), `crm/followups.py`, and the shared
  front-desk AI in `assistant/`. Inbox screen: `pages/app/inbox/`.
- **Works:** DMs come in by polling or webhook, deduplicated on the message id, matched to
  a contact, answered by the front-desk AI, shown in the Inbox, where staff can take over,
  pause the AI or hand back. STOP and START are honoured. Outside Meta's 24-hour window
  nothing is sent: it's recorded and becomes a task to call. Follow-ups at about 4 and 20
  hours of silence, then a task.
- **Off or test-only:** replies are recorded, not sent (`MESSENGER=dryrun`); polling and the
  webhook are off. Tested with a mocked Zernio, plus live read-only calls to check the
  response shapes.
- **Still needs:** a real linked account and `MESSENGER=zernio` on a test business; a
  Zernio plan that includes the inbox (cost, Rahman); a WhatsApp business number; `APP_URL` and the webhook
  registered in Zernio. **The front desk is shared:** Kalam's website widget and later voice
  run on the same engine, so changes to `assistant/` or `channels/ingest.py` need both of you.

### AI reels from photos and upload your own video (`4cfccf8`)

- **Where:** `media/video.py` (render), `media/reels.py` (on the post, background work),
  `routers/content.py`, `components/crm/PostVideoPanel.tsx`. Tests: `test_media_video.py`.
- **Works:** a 1080×1920 H.264 reel from the business's photos (pan and zoom, caption cards in
  the brand colours, end card), about 10 seconds to render, no AI video model and no per-reel
  cost. Uploads (3 to 90 seconds, up to 250 MB) are re-encoded to H.264. Publish as Reel or
  Story. Stored on the post (`creative.video`), no migration.
- **Still needs:** **one real Reel and one real Story published**, to confirm Zernio's video
  fields (only mocked so far); render time and memory on Railway's machine; whether the
  `/data` volume is big enough for videos (unverified).

### Flash campaign (`8cc198d`)

- **Where:** `content/flash.py`, `FlashOfferPage.tsx`, `POST /api/campaigns/flash`, plus the
  `slots.py`, `tools.py` and `contracts.py` lines in section 2. Tests: `test_flash.py`.
- **Works:** a short form (offer, exact terms, end date within a week, platforms, how to
  claim) becomes a system-written brief for your campaign agent. The owner's terms are
  quoted into the brief, so `rules.py` accepts their figures and refuses any other. One live
  run, US$0.23; another on 13 Oct for the translation review, US$0.22.
- **Still needs:** your review of the brief wording, since it steers your agent.

### Reel pop-up lead capture (`b1cd5bc`)

- **Where:** `crm/capture.py`, `routers/capture.py`, public pages `ReelLeadPage.tsx` and
  `LinkHubPage.tsx`, `PostLeadLink.tsx` in the editor, migration `012`. Tests:
  `test_crm_capture.py`.
- **Works:** Instagram allows nothing over a native Reel, so the post gets its own page
  (`/r/<slug>`), which plays the reel and asks "Interested?" after a few seconds; the lead
  becomes a contact with source "reel pop-up" and the post recorded, and staff get a
  notification. A link-in-bio page (`/l/<slug>`) lists live reels. Spam trap and rate limits.
- **Still needs:** the link actually put in a bio or story on a real account.
  **Not built:** catching leads from comment keywords (it was on the cut list).

## 6. The rest (Kalam's), where it touches yours

- **CRM foundation** (`747c99d`): contacts (one per person across channels), team, timeline,
  bookings with free-slot checks. Not your area, but your features write into it.
- **AI front desk** (`2ebee4d`): see the chatbot above. Web chat at `/c/<slug>` and the
  "Test as a customer" simulator.
- **Multilingual posts** (`cfbc82f`): translation after your rules pass, with every number
  checked; `scheduler._text_for` publishes the chosen language. Now in a native-speaker review.
- **Voice** (`76e9610`): browser test calls work; Twilio webhooks are built and checked against
  Twilio's published signature examples but **not connected to a real number**. Languages
  other than English (Australia) are marked unverified.
- **Real estate** (`b195ea0`) and **revenue recovery and the loss calculator** (`7360b98`):
  self-contained, nothing of yours changed.

## 7. Trying it

A safe local demo, no database and nothing sent, seeded with clearly marked sample data:

```bash
cd v1
DATABASE_URL= SUPABASE_ANON_KEY= ZERNIO_API_KEY= PUBLISHER=dryrun MESSENGER=dryrun \
  ../.venv/Scripts/python.exe -m uvicorn app:app --port 8000
```

Then `/app`: Inbox → "Test as a customer", Settings → Connections (test mode), a post's
video, lead-link and language panels, New → Flash offer, Analytics.

Tests without credentials (your loop): `DATABASE_URL= SUPABASE_ANON_KEY= ZERNIO_API_KEY= ../.venv/Scripts/python.exe -m pytest -q`.
On 13 Oct: 628 passed, 71 skipped.

Against the shared database, a local server must also set `SCHEDULER_ENABLED=0`, and nothing
else should touch the database while the credentialed tests run. Railway's scheduler still
races `test_pg_store` now and then; a separate test database would end that.

## 8. Open questions for you

1. Your yes or no on each change in section 2, especially `publishing/`, `scheduler.py` and
   `contracts.py`.
2. Who owns the publishing code for good (this sprint it's you; `docs/PHASE2_APPROACH.md`
   §10 says Kalam).
3. Whether the CRM data layer is Kalam's (assumed, not agreed with you).
4. Reels using your `media/autogen._background()`: fine, or should it have its own?
5. When to turn `ZERNIO_SHARED_ACCOUNT_FALLBACK` off.

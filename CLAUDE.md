# FIGGO: notes for Claude (and for us)

Claude Code reads this file at the start of every session in this repo, so Nikhil's and
Kalam's Claude start from the same context. People read it too: it is the short version of
what we've learned. Setup and the checks to run are in README.md; this file doesn't repeat
them.

## What FIGGO is

A platform for businesses in Australia that run on enquiries: real estate agencies first,
clinics later. Two layers on one backend:

1. **Content and lead capture.** AI-written posts and reels for Instagram, Facebook and
   Google Business, published from one place; an AI front desk that answers DMs and website
   chat and hands over to staff.
2. **CRM and AI voice.** Contacts, bookings and an AI that answers the phone, qualifies the
   caller and books the job, on the same data.

The scope was agreed on 7 Oct 2026 (Bucket 1: content and lead capture; Bucket 2: shared
backend and CRM; Bucket 3: AI voice). Nikhil owns Bucket 1's first eight features (account
linking to reel pop-up), Kalam the website ones onward.

## The two branches that matter

- **`main`** is the product. It only changes through reviewed pull requests, one per Jira
  ticket (`FIGG-n`), small enough that the interns understand every line.
- **`old`** is the first version (built as "CareTide", 126 commits up to 14 Oct 2026). Almost
  every feature exists there as working prototype code, written fast and only partly
  reviewed. Nobody builds on `old`. It is where a ticket starts: read the code and the commit
  messages for that feature, then bring across only what the ticket needs, adapted to this
  layout, with tests.

```bash
git fetch origin old
git show origin/old:v1/media/video.py              # read one file
git log origin/old --format='%h %s' -- v1/media/   # its history; `git show <hash>` for the why
git restore --source origin/old -- v1/media/video.py   # copy it onto your branch, then move it
```

`old` keeps everything under `v1/` (Python modules at `v1/`, the front end at
`v1/frontend/`). Here, Python goes in `backend/` and the front end in `frontend/`.

## Where things are on `old`

| Feature | Backend (`v1/...`) | Front end (`v1/frontend/src/...`) |
|---|---|---|
| Sign-in, sign-up, password reset, tenants | `auth.py`, `business/` | `pages/auth/`, `pages/onboarding/` |
| Campaign agent (Claude writes a campaign in chat) | `campaigns/agent.py`, `tools.py`, `prompts.py` | `pages/app/CampaignPage.tsx` |
| Content rules (limits, banned claims, no invented figures) | `campaigns/rules.py` | |
| One post per platform per day | `campaigns/slots.py` | `pages/app/CalendarPage.tsx` |
| Post pictures: AI images, layouts, quality check | `media/generator.py`, `compositor.py`, `qa.py`, `autogen.py`, `campaigns/creative.py` | `components/PostEditor.tsx` |
| Brand kit, photo uploads, lighting fix | `brand.py`, `media/uploads.py`, `media/enhance.py` | `pages/app/BusinessPage.tsx` |
| Publishing (Zernio) and the scheduler | `publishing/`, `scheduler.py`, `integrations/zernio_api.py` | |
| New post (own posts, Stories), reels, own video, music | `content/compose.py`, `media/reels.py`, `video.py`, `reel_director.py`, `story.py`, `music.py` | `pages/app/ComposePage.tsx`, `components/crm/PostVideoPanel.tsx` |
| Flash offer | `content/flash.py` | `pages/app/FlashOfferPage.tsx` |
| Translations | `content/translate.py` | `components/crm/PostLanguages.tsx` |
| Account linking | `crm/connections.py`, `routers/connections.py` | `pages/app/settings/` |
| Contacts, bookings, team | `crm/`, `routers/crm.py`, `routers/bookings.py` | `pages/app/contacts/`, `bookings/` |
| AI front desk (DMs, web chat, follow-ups) | `assistant/`, `channels/`, `crm/followups.py` | `pages/app/inbox/` |
| Reel pop-up page, link in bio | `crm/capture.py`, `routers/capture.py` | `pages/public/` |
| Website widget and post feed | `routers/public.py`, `content/site_feed.py`, `site/` | |
| Client dashboard | `insights/` | `pages/app/AnalyticsPage.tsx`, `components/crm/Insights.tsx` |
| AI voice (browser test calls, Twilio) | `voice/`, `routers/voice.py`, `integrations/twilio_voice.py` | `pages/app/calls/` |
| Listings, referrals, alerts | `crm/listings.py`, `referrals.py`, `alerts.py` | `pages/app/listings/` |
| Recovery, loss calculator | `insights/recovery.py` | `pages/marketing/LossCalculatorPage.tsx` |
| Database tables | `migrations/001`-`015` (Supabase Postgres) | |

Longer write-ups on `old`: `v1/docs/HANDOVER_SCOPE.md` (what each feature does and doesn't
do yet), `PUBLISHING.md` (Zernio), `DEPLOY.md` (Railway), `HANDOVER_UI.md`.

## How we work

- One Jira ticket, one branch, one pull request. Keep it small. Say what changed in plain
  words, because the other intern reviews it and has to understand it.
- Commit messages carry the context (the other person's Claude reads them): a subject line,
  then **Why / What changed / Shared code and the other person's areas / Database, settings
  and deploy / How it was checked / Not done yet**. See any commit on `main` or `old`.
- Run the README's checks before every pull request. Lint must show no warnings.
- Say how something was checked and what wasn't. A mocked test is not a live test; write
  which one it was.

## Never

- Commit a secret. Settings live in `backend/.env` (git-ignored). Not the repo-root `.env`:
  on our laptops that one belongs to the live prototype.
- Use the live Supabase project or the live database while developing. The development
  project is `figgo-dev`.
- Let a test reach a real service (Supabase, Claude, OpenAI, Zernio, Twilio). Tests use
  fakes, whatever is in `backend/.env`.
- Post anything to a real social account without the account owner's say-so. The prototype
  on Railway posts for real to Instagram @caretide123.
- Run two schedulers against one database. They race for the same posts.

## Australian rules the product must respect

- **No invented figures.** AI-written copy may only state prices and percentages the
  business gave us (`campaigns/rules.py` on `old` checks this).
- **Real estate underquoting (NSW, VIC).** Only ever show the price text the agency
  published. Never turn a filter number into a quoted price.
- **Australian Consumer Law.** No guarantees, "risk-free", growth predictions or made-up
  urgency.
- **AHPRA (clinics).** No testimonials about clinical care in advertising, so no automatic
  review requests for clinics.
- **Spam Act.** SMS and email need consent, sender identification and a working
  unsubscribe.
- **Do Not Call Register.** Outbound telemarketing calls are checked against it.
- **Privacy Act.** Health information is sensitive. Delete a person's data on request.
- **Calls.** The AI says it is an AI in its first sentence. Recording needs announcing
  (state laws differ).
- **Pictures.**
  - AI images are labelled.
  - An AI image never shows a specific real property, person or named place.
  - Customers' photos are never sent to an image model.

## Lessons from `old` that cost us time

**Claude API (models `claude-opus-5-5`, `claude-sonnet-5-5`)**
- Sonnet 5.5 and Opus 5.5 refuse a forced `tool_choice` and `thinking: {"type": "disabled"}`.
  For "answer in this exact shape", use structured outputs: `output_config.format` with a
  JSON schema (`core/claude.py: structured()` on `old`).
- Strict tools are compiled into one grammar, and the API has a size limit ("the compiled
  grammar is too large"). Keep at most one or two big tools strict, and validate the others
  in code.
- Not every model accepts `effort` (`supports_effort()` on `old`).

**Zernio (publishing; `publishing/zernio.py` on `old`)**
- Upload: presign, then PUT, then `POST /v1/posts` with `publishNow`. Never `scheduledFor`:
  uploads are kept 7 days, and our scheduler holds the calendar.
- A 409 carrying `existingPostId` means it was already published. Treat it as success.
- `accountId` goes in as a string and comes back as an object.
- Stories: `platformSpecificData.contentType = "story"` on Instagram and Facebook, with one
  9:16 item and no caption shown.
- Facebook Reel: `contentType: "reel"`, 3 to 60 seconds.
- Instagram video Story: up to 60 seconds. Reels: up to 90 seconds.
- Carousels: up to 10 items, all shown at the first item's shape.
- Only the read-only calls and image posts have run live; video Reels and Stories haven't.

**Images**
- OpenAI `gpt-image-2.5-flare` at its native 1088x1360. The account allows 5 images a
  minute: retry 429s using Retry-After.
- Every AI image gets a Claude vision check before use. It fails open, so an outage never
  blocks a post.

**Video** (the `imageio-ffmpeg` wheel; no ffprobe)
- Read video details from `ffmpeg -i` output.
- iPhone video is HDR (HLG): tone-map it (`zscale` + `tonemap`, present in the Windows and
  Linux builds) or it comes out grey.
- Portrait clips are stored sideways with a rotation flag, so use the size as shown.
- Instagram accepts 23 to 60 fps.
- Keep captions out of the bottom third: Instagram's own buttons and caption cover it.

**Supabase**
- Email confirmation is on.
- The built-in email sender stopped after 2 emails an hour (18 Oct). It is for trying
  things out only.
- Redirect URLs must list every address the app runs at.
- Tables have row-level security on with no policies, so the public API can't read them.

**Windows laptops**
- Use Git Bash. The `.venv` Python is `.venv/Scripts/python`.
- `MSYS_NO_PATHCONV=1` stops Git Bash rewriting paths like `/data` for the Railway CLI.

**Front end**
- Inputs use `text-base sm:text-sm` so iPhones don't zoom in on typing.
- The shared `Switch` needs `dark:data-checked:bg-brand`, or "on" looks "off" in dark mode.

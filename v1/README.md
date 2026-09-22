# v1 — AI campaign generator

A business owner types what they want to promote. The agent plans a 7-day campaign, writes
every post, and publishes each one at its time once the owner approves it.

```bash
cd v1
pip install -r requirements.txt
uvicorn app:app --reload        # then open http://127.0.0.1:8000
```

Secrets come from the repo-root `.env` (git-ignored). See `.env.example`.

---

## What happens

```
"New listing at 14 Cameron St, guide $2.1m–$2.3m, open Saturday 10am. 7-day campaign."
        │
        ▼
  CAMPAIGN AGENT  (Claude Opus 5, tool calling)
   ├─ missing something essential? → asks, and stops
   ├─ get_business_profile        → who it's writing for
   ├─ get_scheduling_context      → today's date, local time, good times, existing posts
   └─ save_campaign               → validated, then stored
        │                            rejected → the agent fixes it and resubmits
        ▼
  7 posts, each awaiting approval, with a placeholder image
        │
        ▼  owner edits times, approves
  SCHEDULER → publishNow via Zernio at the post's time → live on Instagram
```

Measured on a real run: **~100 seconds and about $0.25 per campaign** with caching on.

## The design rule

A tool exists only for something the model can't do alone — fetch facts, check work against
fixed rules, save. There is no "write caption" or "make hashtags" tool: that would be Claude
calling Claude, paying twice for the same writing. The image model joins as `generate_image`
next, because Claude genuinely can't make images.

`save_campaign` uses `strict: true`, so the API guarantees the campaign matches the schema,
and it runs `campaigns/rules.py` before storing anything. **The agent cannot save a campaign
that breaks a limit or a compliance rule** — it can only keep fixing and resubmitting.

What the rules enforce: Instagram's 2,200-character limit including hashtags, 3–5 hashtags,
Google Business's 1,500, the campaign starting today with consecutive days and no time in
the past, no two captions opening the same way, no guarantees or predicted growth, and —
the important one — **no price or percentage the customer didn't supply**. Inventing "prices
fell 12.4%" is misleading conduct under Australian Consumer Law, and quoting a quide the
customer didn't give risks underquoting law in NSW and Victoria.

## Layout

| Path | What it is |
|---|---|
| `app.py` | FastAPI: chat, campaigns, approve, reschedule, publish now |
| `contracts.py` | **Shared with Kalam.** Post/Campaign shapes and statuses |
| `core/claude.py` | The client and the agent loop (manual, no beta dependency) |
| `campaigns/agent.py` | Sessions — one conversation, ending in a campaign |
| `campaigns/tools.py` | The three tools and the strict campaign schema |
| `campaigns/rules.py` | Every check `save_campaign` runs |
| `campaigns/playbooks.py` | What a good campaign looks like, per type. Add a type here |
| `campaigns/prompts.py` | System prompt. Deliberately stable so it caches |
| `business/profile.py` | ⚠ **Demo data.** Replace when onboarding exists |
| `media/placeholder.py` | Branded card per post until the image model lands |
| `publishing/` | `Publisher` interface → dry run, Zernio, Meta later |
| `scheduler.py` | ⚠ **Demo worker.** Kalam's replaces it |
| `store.py` | JSON-file store standing in for Kalam's posts table |

## Publishing

Dry run by default — nothing reaches a real account. Set `ZERNIO_API_KEY` and it posts for
real; the header in the UI says which mode is running.

Built to Kalam's publishing note (22 Sep):

- **`publishNow` only, never `scheduledFor`.** Zernio keeps media in `/temp/` for 7 days, so
  a month-long calendar would outlive it. Our scheduler holds the calendar and uploads
  seconds before publishing.
- **A 409 carrying `details.existingPostId` is success.** Their documented idempotency
  doesn't behave as documented — a retry is caught by content-hash dedup. Treating that as
  failure would mark live posts failed.
- **All error mapping in `map_error`**, because only some errors carry a stable code and the
  rest have to be matched on message text.
- One `Publisher` interface, same pattern as v0's `agent/llm.py`, so `DirectMetaPublisher`
  drops in when Track 2's Meta app is approved.

## Still temporary

- **Demo business.** Every campaign is written for the fictional Wren & Co Property.
- **Demo worker.** In-process, so a post only goes out if the server is running at its time.
  Overdue posts publish when it comes back. Status is polled, not pushed — webhooks need a
  public URL.
- **Placeholder images**, not real ones.
- **JSON file store**, not Postgres.
- **No auth**, no onboarding, no RAG.

## Tests

```bash
cd v1 && python -m pytest        # 60 tests, no API calls, no cost
```

Rules, the agent loop against a scripted fake Claude, the Zernio publisher against a fake
HTTP server, the scheduler and the API.

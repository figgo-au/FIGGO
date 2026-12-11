# Campaign agent backend: build plan (sudhin05)

**Status, 5 Dec 2026, branch `sudhin/image-video-tools`:** built: A1 (chat layer), A2 (the
agent drafts and edits the listing request), A3 (chat routes and a chat panel on the product
page, one answer per message, not streamed), A5 ("Make them": the owner's go-ahead, a daily
spend cap, pieces made one step per progress ask, files kept with the product), and the image
and video tools. The listing writer and the final prompts use the same chat model (text_ai.py;
no Anthropic key). Migrations 010, 011 and 012 are applied to the shared database.

> **Changed 5 Dec (decided by Sudhindra):** the agent doesn't plan a separate multi-day
> campaign. It fills the product's **listing request**, the same one the Add product pages
> save (pictures for profile, Instagram and Facebook, an offer, a reel), with `save_request`.
> One pipeline: the page and the chat show the same plan, and approval runs the same tools.
> Campaign days and captions can be added on top later. Sections 5 to 7 below still describe
> the older campaign idea where they mention campaigns and items. **Naming:** the code uses the neutral name "agent"
(`backend/agent/`, `agent_*` tables, `/api/agent`); the product name is decided later.
This turns the team's design ([AGENT_DESIGN.md](AGENT_DESIGN.md) and
[AGENT_ARCHITECTURE.md](AGENT_ARCHITECTURE.md)) into backend work. Where this page and the design disagree,
section 1 says why. The UI is built separately (it plugs into the API in section 6).

---

## 1. What changed since the design

| Topic | Design (1 Dec) | Now |
|---|---|---|
| Pictures | GPT Image 2.6 Sunburst (OpenAI) | **OpenAI GPT Image Flare, version 2.5 for now** (2.6 still possible). The version is one setting. |
| Video | Seedance 2.5, provider to confirm | **Seedance 2.5 Flash, through the Runware API** |
| Orchestrator (chat, planning, checks) | Claude Opus 5.5 | **OpenAI**, the final choice. Until it's set up, a free model behind an OpenAI-compatible API; switching is settings only (section 4). |
| Shape of the run | One "Create my listing" run per product | **A conversation.** The agent reads the product, asks what the owner wants, **plans a campaign**, edits it on request, and makes pictures and clips **only after the owner approves**. |

What stays exactly as designed: tools do the work, guardrails are code and not
instructions, the prompt library with LOCKED parts, jobs rather than waits, the agent never
publishes (kept outputs become M6 posts), and every row names its business.

## 2. Where each piece comes from

| Piece | Source | Plan |
|---|---|---|
| Product facts, photos | `products.py`, `photos.py` (admin) | Use as they are, via `get_context` |
| Listing words | `enhance.py` + `copy_rules.py` (admin) | Wrap as `write_listing`. `enhance.py` calls Claude today; it moves behind the same model layer as the orchestrator (section 4) |
| Files | `storage.py` (admin) | Every generated file goes to `figgo-files` |
| Posts, publishing | `posts.py`, `publishing/` (admin, Kalam) | Kept output becomes a draft post with `source_kind = 'generation'` |
| Conversation loop, sessions saved to Postgres | `v1/campaigns/agent.py`, `migrations/002_agent_sessions.sql` (branch `old`) | Port the idea: own loop, history saved after every turn so a restart or second instance carries on |
| A session can't cross businesses | commit `6c99c46` (branch `old`) | Port the rule and its test |
| Campaign rules checked before saving | `v1/campaigns/rules.py` (branch `old`) | Port: caption limits, hashtags, ACL banned claims, figures only from the owner's own words |
| Full rewrite vs one-post edit | `save_campaign` / `edit_post` (branch `old`) | Port: `plan_campaign` rewrites a draft, `edit_item` changes one item and leaves the rest |
| Spend cap and one turn at a time per business | `v1/usage_guard.py` (branch `old`) | Port, extended to count generation cost too |
| Prompt library, LOCKED parts | design §6; Model Lab sheets (`leonardo-testing`) | Build (P1) |
| Model calls | design §7 | One module per provider: `llm`, `openai_images`, `runware` |

## 3. Code layout

`backend/agent/`. Built so far: `llm.py`, `loop.py`, `sessions.py`, `conversation.py`,
`tools/` (A1), and the listing-request flow with the real tools: `pieces.py`, `search.py`,
`final_prompt.py`, `flow.py`, `makers.py`, `maker_openai.py`, `maker_runware.py`
(docs/HANDOVER_IMAGE_VIDEO_TOOLS.md). The rest is planned:

```
backend/agent/
  llm.py            the chat model: one OpenAI-compatible client, model and URL from settings
  loop.py           the conversation loop: one turn = model ↔ tools until a reply; limits
  sessions.py       saved conversations (agent_sessions), per business
  campaigns.py      campaign plan and its items (agent_campaigns, agent_campaign_items)
  rules.py          campaign checks (ported from old) + offer and price rules
  tools/            one file per tool group: context, listing, prompts, campaign, generate, check
  prompts/          the prompt library (*.yaml) and its loader
  maker_openai.py   pictures: GPT Image Flare 2.5 (2.6 is one setting), medium quality
  maker_runware.py  the reel: Seedance 2.5 Flash, 720p, sound on, photos as references
  jobs.py           generation jobs: start, advance on poll, store the file, record cost
  guard.py          spend caps, one turn at a time, approval before any paid job
  system_prompt.md  the agent's instructions (fixed text, so it caches)
backend/migrations/011_agent_sessions.sql (built), later ones for the rest
backend/tests/agent/
```

Every provider module has the same shape as `zernio.py` and `storage.py`: one function makes
the network call, and tests replace it with a fake.

## 4. The chat model: OpenAI-compatible from day one

`llm.py` speaks the OpenAI Chat Completions format with tool calls (the `openai` Python
library), and reads three settings:

```
AGENT_LLM_BASE_URL=   # empty = OpenAI itself
AGENT_LLM_API_KEY=
AGENT_LLM_MODEL=
```

**OpenAI is the target; the free model is a stand-in.** To keep the switch a settings change
and nothing more:

- The code is written against OpenAI's own library and format. Nothing provider-specific:
  no extra request fields, no response quirks handled only for the free model.
- Only features OpenAI supports are used: tool calls with `tool_choice: "auto"`, streaming,
  JSON-schema tool arguments.
- Tool definitions follow OpenAI's strict-schema rules (every field listed, no extra fields),
  so they work unchanged on OpenAI.
- A live check (`python -m agent.smoke`) runs one short tool-calling chat against whichever
  model is configured. Run it after switching to confirm OpenAI works.

The switch to OpenAI is then:

```
AGENT_LLM_BASE_URL=
AGENT_LLM_API_KEY=sk-...        # the OpenAI key
AGENT_LLM_MODEL=<the OpenAI model>
```

Free stand-ins that speak the same format (default: **Gemini**, for its tool calling):

| Option | Notes |
|---|---|
| Google Gemini (free tier, OpenAI-compatible endpoint) | Good tool calling; free-tier rate limits |
| Groq (free tier) | Very fast open models; tool calling is decent, limits per minute |
| OpenRouter `:free` models | Many models, one key; availability changes |
| Ollama (local) | No key, no limits; needs a capable laptop, weaker tool calling |

Free models are weaker at multi-step tool use, so the loop must not rely on the model
behaving: every rule is enforced in code anyway (design §8), and the tests use a scripted
fake model, never a real one.

## 5. A conversation, step by step

1. The owner opens the agent on a product. An `agent_sessions` row is made for that business and product.
2. **Understand.** The agent calls `get_context` (product, photos, business, past campaigns) and
   asks only what's missing: the goal (launch, sale, season, everyday), platforms, how many
   days, any real offer, a look they like.
3. **Plan.** `plan_campaign` saves a draft campaign: items with a day, platform, piece
   (thumbnail, poster, sale poster, reel), caption, and the chosen prompt template with its
   gaps filled. `rules.py` must pass before it saves. **No paid model is called here.**
4. **Edit.** "Make it 5 days", "drop the reel", "warmer light on day 2": `plan_campaign`
   (rewrite) or `edit_item` (one item).
5. **Approve.** The owner approves the whole plan or some items. The API shows the
   estimated cost first. Only approved items can start jobs. That's enforced in
   `generate` tools, not in the prompt.
6. **Generate.** `make_image` / `make_video` start jobs; `check_output` checks each result
   (one redo with the reason); prices and offer words are drawn by `set_text`.
7. **Review.** Keep, redo, or "change it" per output. Kept outputs become draft posts (M6),
   which the owner approves and publishes as today.

### Running on Vercel

There is no always-on worker on Vercel, and a function has a time limit. So:

- A chat turn streams its answer (server-sent events) and does only fast work: model turns
  and database writes.
- Generation jobs are moved forward when the app asks for progress (`GET .../campaign`), the
  way the Model Lab's `tick()` does. A picture finishes within a few polls, and a reel
  within a few minutes of polling.

## 6. API for the UI (draft: agree before building)

All under `/api/agent`, signed in, scoped to the signed-in business.

| Call | What it does |
|---|---|
| `POST /sessions` `{product_id}` | Start a conversation; returns `{session_id}` |
| `GET /sessions/{id}` | The messages so far and the current campaign |
| `POST /sessions/{id}/messages` `{text}` | The owner's message; **streams** events (below) |
| `GET /campaigns/{id}` | The campaign, its items, job progress and output URLs (also advances jobs) |
| `POST /campaigns/{id}/approve` `{item_ids}` | Approve items; starts their jobs. Returns the cost estimate and job ids |
| `POST /outputs/{id}/keep` | Keep an output |
| `POST /outputs/{id}/redo` `{instruction?}` | Redo one output, optionally with "change it" words |
| `POST /outputs/{id}/post` | Make a draft post from a kept output (M6) |

Streamed events on `POST /sessions/{id}/messages`:

| Event | Data |
|---|---|
| `text` | a piece of the agent's reply, to append |
| `status` | what the agent is doing: "Reading your product…", "Planning the campaign…" |
| `question` | The agent needs an answer: `{question, field, options?}` |
| `campaign` | the full campaign after it changed (replace, don't merge) |
| `approval_needed` | `{item_ids, estimated_cost_usd}`: show the approve button |
| `error` | `{message}`, safe to show as it is |
| `done` | the turn ended |

**Campaign** (shape):

```json
{
  "id": "…", "product_id": "…", "status": "draft | approved | generating | ready",
  "goal": "launch", "platforms": ["instagram", "facebook"], "days": 5,
  "items": [{
    "id": "…", "day": 1, "platform": "instagram", "piece": "insta_poster",
    "caption": "…", "hashtags": ["…"], "template_id": "insta_poster.beach.v2",
    "status": "planned | approved | working | ready | failed",
    "output": {"id": "…", "type": "image", "url": "…", "check": "pass", "kept": false}
  }],
  "cost_usd": {"estimated": 1.20, "spent": 0.40}
}
```

Until the backend is real, these calls can return fixed examples, so the UI isn't waiting.

## 7. Data (`figgo` schema; `agent_sessions` is migration 011)

- `agent_sessions`: business, product, messages (jsonb), status, usage, timestamps.
- `agent_campaigns`: business, product, session, goal, platforms, days, status, cost.
- `agent_campaign_items`: campaign, day, platform, piece, caption, template id and version,
  filled prompt, status, approved by and when.
- `agent_outputs`: item, kind, model, provider job id, status, storage path, check result,
  cost, kept.
- `agent_usage`: per business per day: spend and the one-turn-at-a-time lock.

Every query names the business, as `products.py` and `posts.py` do.

## 8. Tests

- **Fake model, scripted.** The loop is tested with a fake chat model that plays a set
  conversation: asks when the photo is missing, never generates before approval, stops at
  its limits, has no publish tool.
- **Tools one by one:** changed LOCKED text refused, a price not in the offer refused, the
  spend cap stops a job, another business's session refused.
- **Tools:** fake OpenAI and Runware answers that return a job and then a file.
- **Quality (live, by hand):** a small set of real products and requests, run against the
  real models now and then, results kept for the team to compare. Never in the normal test
  run.

## 9. Build order

Status as of 9 Dec 2026. "Verified live" means tried for real with the real models and
database, not only in tests.

| Step | What | Done when | Built | Verified live |
|---|---|---|---|---|
| A1 | `llm.py` (OpenAI-compatible) + `loop.py` + `sessions.py`, migration, fake model | A scripted chat runs end to end in tests, saved per business | ✅ | ✅ chats on gpt-5.4-mini |
| A2 | `get_context` (with the saved plan), `save_request`, `rules.py` (the owner's own figures, no unchecked claims) | The agent drafts and edits the listing request; invented offers are refused | ✅ | ✅ plans saved from chat |
| A3 | Chat routes `/api/products/{id}/agent` (one answer per message, no streaming) and the chat panel | The UI can talk to it | ✅ | ✅ |
| A4 | Prompt library P1 (loader, first templates, LOCKED check) | `find_prompts` returns tested templates | ⚠️ partly: loader, search and `check-sheet` built; the fixed rules are added by code after the scene (the LOCKED part) | ❌ the sheet is still 60 **demo** rows; the team's tested prompts aren't in it |
| A5 | Approval ("Make them"), monthly credits (was a daily spend cap), `making.py` + `agent_outputs` | An approved item makes a real picture; unapproved ones can't | ✅ | ✅ pictures made; credits shown and used |
| A6 | `check_output`, `set_text` | A changed product or a misspelt price fails | ❌ not started | — |
| A7 | Reels (`maker_runware.py`), 5/6/8/10 s, 9:16 / 1:1 / 16:9 | An approved reel is made from the product photo | ✅ | ✅ 5 Dec; a reel over 10 MB failed on 7 Dec (fixed 9 Dec, see below) |
| A8 | Keep, redo, "change it", to M6 posts | The full journey | ✅ "Make it again" with a change, "Post it" (every finished file is kept; no separate Keep step) | ✅ 3 generated posts published 5 Dec |

### Tasks from 8 Dec (Sudhindra)

| Task | Tier | State |
|---|---|---|
| Product page slow to open now and then | 1 | ✅ Fixed 9 Dec. Opening the page asked the server to move the making along, which could wait about 40 s on OpenAI's picture call. It now only reads (`GET /outputs?look=true`); the asks every few seconds move it. |
| Reel stuck at 95%, not in storage | 1 | ✅ Cause found 9 Dec. Runware finished the reel ($0.76), but it was 10.6 MB and the `figgo-files` bucket limits files to 10 MB, so saving it was refused, and the code retried for ever. Now a refusal fails the piece (credits back). The bucket limit was raised to 50 MB on 9 Dec, and the stuck reel was saved. |
| Timeout so nobody waits at 95% for ever | 1 | ✅ 9 Dec: pictures give up after 6 min, reels after 15 min (credits back). Past twice the usual time the page says it's taking longer than usual. |
| A picture stuck at 95% in "starting" (found 9 Dec, while testing) | 1 | ✅ 9 Dec. The database's session pooler (port 5432) allows 15 clients in total, and they were all taken, so saving the started job failed. Now a piece still "starting" after 5 minutes fails (credits back) and no longer blocks the queue, and it is never started a second time (no double charge). Local `DATABASE_URL` moved to the transaction pooler (port 6543). **Vercel's `DATABASE_URL` should use 6543 too.** |
| Pictures much less striking than in the Model Lab | 1 | ✅ 9 Dec. The cause was plain "clean, minimal" scenes, not the model, as the test showed. The scene writer now writes bold, specific scenes. See "Picture quality" below. |
| Chat added "(… Australian Consumer Law!)" | 3 | ✅ 9 Dec: told to follow its rules without mentioning laws; checked live. |
| Write-up asked shoppers "If you can share what the product is…" | 1 | ✅ 9 Dec: the write-up is checked in code for words to the owner (`copy_rules.talks_to_the_owner`). It gets one retry; then the owner is asked for details and no draft is shown. Checked live with a name-only product. |
| Product listing heavy refinement: separate spaces, templates to browse | 2 | 🟡 Built 10 Dec, not yet checked signed in. A listing now has four tabs (`/listings/:id`, `/pictures`, `/reels`, `/chat`): Details, Pictures, Reels and Chat with FIGGO. Pictures and Reels each show what was made, the plan with its prompts, and a gallery of looks with search and categories. The catalogue is `backend/agent/templates.json` (50 looks: 6 profile, 32 post, 12 reel), served at `GET /api/templates`. The agent and the prompt writer use the same file, and saved plans are checked against it. Example photos come from Unsplash and reel videos from Pixabay (free; credited; Pexels has stopped giving out new API keys). They are filled in by `python -m agent template-examples` once `UNSPLASH_ACCESS_KEY` and `PIXABAY_API_KEY` are set in `backend/.env`. Until then the cards show drawings. Nothing is generated for them. |

### Picture quality (9 Dec investigation)

The Model Lab's liked pictures and FIGGO's differ in three ways:

1. **The prompts.** The lab's are long and specific: a named place (a Paris balcony at
   sunset, a Middle Eastern courtyard), named props, the light source, and the mood. FIGGO's
   AI-written scenes come out as "clean studio, minimal props, plenty of negative space".
   The references it learns from are the sheet's demo rows, many of them "clean, minimal,
   white"; the team's tested prompts were never loaded.
2. **The model and quality.** The lab used `gpt-image-2.6-flare` at Leonardo's default
   quality. FIGGO uses `gpt-image-2.5-flare` at `medium`.
3. **The fixed rules.** "Show all of it, never crop" and "no people, hands" keep the product
   small and centred. The lab's prompts allowed hands and close crops.

**Test, 9 Dec ($0.24, 6 pictures):** the perfume and the watch, each made 3 ways:
- A: FIGGO's prompt as it was, on 2.5 at medium quality.
- B: the same prompt on 2.6 at high quality.
- C: a lab-style rich scene on 2.5 at medium quality.

B looked almost the same as A at 2.5 times the price ($0.066 against $0.026). C was far
more striking, with the product kept exact, label and dial included. **The scene was the
cause, not the model.**

**Done:** the scene writer (`final_prompt.SYSTEM`) now writes campaign scenes for Instagram,
Facebook and the reel: a named place, a named surface, 3 to 5 props, a named light, the
mood, and photographic terms. Profile pictures stay clean. The model stays 2.5 at medium.

**10 Dec, through the real pipeline ($0.81: 2 pictures and a 5 s reel):** both pictures
now look like the Model Lab's best: a moonlit glasshouse for the perfume, a twilight lounge
for the watch, and the product and label exact. The reel has a steady push-in through mist
and light shafts, with the bottle unchanged in every frame. Two more fixes to the scene writer:
- The place now suits the product, not the business's premises. The test business is a café,
  and it had put a watch beside an espresso cup.
- A reel names one camera move and one slow-motion effect around the product.

**Still to do:** load the team's tested prompt sheet in place of the demo rows (A4).

## 10. To confirm

**Settled (2 Dec):** pictures are OpenAI GPT Image Flare, version 2.5 for now (2.6 still
possible: one setting). Video is Seedance 2.5 Flash through Runware. The chat model is
OpenAI in the end, and a free OpenAI-compatible model until then.

Still open:

1. Live tries of the tools: OpenAI credit on the key's project (the $2 test budget), and the
   Runware key.
2. The product name for the agent. Code uses "agent", so the name can be picked any time.
3. The API in section 6, for the UI.
4. The spending caps per run and per business per month.

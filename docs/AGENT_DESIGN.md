# The agent: FIGGO's master AI agent (design)

> **Changed since this was written (5 Dec 2026):** pictures are made with OpenAI's GPT Image
> Flare (`gpt-image-2.5-flare`, medium quality) and the reel with Seedance 2.5 Flash through
> Runware (720p, with sound). The reel uses the product photos as **reference images**, not
> as its first frame. The code is in `backend/agent/` (renamed from the design's working name).

**Status: a design, 28 Nov 2026. Nothing in this file is built yet.** It is written so that
everyone on FIGGO, and every Claude session working on it, starts from the same plan. Change
it by pull request, like code. Owner: Nikhil (with Kalam for where it meets posts, and
sudhin05 for the image and video models).

"The agent" is the name Kalam's code already uses for this part (M5/M7): see
`frontend/src/pages/posts/NewPostPage.tsx` and `frontend/src/lib/posts.ts`.

---

## 1. What the agent does

A business owner adds a product: its details, one or two real photos, and the answers to a
few short questions. The agent turns that into a **complete product listing**:

- the listing words: a tagline, a description and highlights;
- a **website thumbnail**: a clean, square product shot for a website, Shopify or Amazon;
- an **Instagram poster**: 4:5, styled, with the product's name;
- a **sale poster**, only when the owner has a real offer to show;
- an **intro video**: a short 9:16 reel of the product.

The owner sees everything, keeps what they like, redoes what they don't, and edits any
word. Nothing is posted until they approve it. Approved pictures and clips become posts
through Kalam's existing flow (M6: draft, approve, publish through Zernio).

**Example.** Tales Rio, a perfume. The owner types its name, kind, price and two notes, adds
a phone photo of the bottle, and answers "What's it for? A summer launch". The agent writes the
listing, makes a white-studio thumbnail, a sunset-beach Instagram poster and a six-second
splash reel, checks each one, and shows them all on the product's page.

## 2. What already exists (don't build these again)

| Piece | Where | What the agent uses it for |
|---|---|---|
| Products, photos, the Products tab | `products.py`, `photos.py` (FIGG-11) | The facts and the real photos the agent starts from |
| AI listing words, checked | `enhance.py` (Claude, structured outputs), `copy_rules.py` | The agent's "write the listing" tool, as it is |
| File storage | `storage.py` (private bucket `figgo-files`) | Where every generated file goes |
| Posts and publishing | `posts.py`, `publishing/` (M6, Kalam) | Where approved outputs go. `posts.source_kind` already plans for `'generation'` |
| Linked accounts | `connections.py` (M3, M4) | Which accounts a post can go to |
| Model Lab | branch `leonardo-testing` (sudhin05) | The tested prompts, the model list, and the team's votes on which model is best |
| A first image test | commit `bd9c7ae` on `figg-11-product-listing` (Nikhil, not pushed) | Prior art: Gemini made a thumbnail and poster; the code drew the words |

**Proven live (26 Nov):** Zernio publishes an image to Instagram in about 15 seconds and a
9:16 Reel in about 50 seconds (account `@figgo_au`).

## 3. The owner's journey

1. **Add the product** (exists): name, kind, price as typed, availability, description,
   who it's for, features, details, photos.
2. **A few questions**, asked only if the answer isn't already known:
   - What is this for? (everyday listing, a launch, a sale, an event, a season)
   - Which pieces do you want? (thumbnail, Instagram poster, sale poster, intro video)
   - Is there an offer? If so: the price now, and the price before **only if it really sold
     at that price** (Australian Consumer Law: a made-up "was" price misleads).
   - A look you like? (The agent offers styles: studio, luxury, beach, rustic, colourful...)
3. **Press "Create my listing".** the agent shows progress piece by piece ("Writing the
   listing… Making the thumbnail… Making the reel…").
4. **Review.** Each piece shows with Keep, Redo, or "Change it" (say what to change: "warmer
   light", "no shells"). Words are editable.
5. **Save.** The listing profile is saved on the product. Any kept picture or clip can be
   turned into a post (M6), approved and published.

## 4. How it fits together

```
Owner ──> Products tab (facts, photos, answers)
              │  "Create my listing"
              ▼
   ┌──────────────────────────── the agent (the orchestrator) ────────────────────────────┐
   │ Claude reads the whole context, makes a plan, and calls tools in turn:          │
   │                                                                                 │
   │   get_context ─ ask_owner ─ find_prompts ─ write_listing                        │
   │   make_image ─ make_video ─ check_output ─ set_text ─ save_output ─ finish      │
   └─────────────────────────────────────────────────────────────────────────────────┘
              │                         │                           │
              ▼                         ▼                           ▼
     prompt library            model workers               guardrails in code
   (tested templates)     (GPT Image 2.6 Sunburst for   (copy_rules, offer rules,
                           pictures, Seedance 2.5 for     product-fidelity check,
                           video)                         budgets, AI label)
              │
              ▼
   Review screen ──> listing profile saved ──> posts (M6) ──> Zernio ──> Instagram, Facebook
```

There are three layers, and the split matters:

1. **The orchestrator decides.** One Claude conversation per run. It sees the product, the
   business, the photos and the answers; it chooses which pieces to make, which prompt
   template suits each, how to fill it in, and whether a result is good enough.
2. **Tools do.** Each tool is ordinary code with a clear input and output: read the
   product, search the prompt library, start a model job, check a picture. A tool can be
   tested on its own with a fake model.
3. **Guardrails are code, not instructions.** Rules the law or the business depends on are
   enforced where the model can't talk its way around them: a tool refuses, or a check
   fails the output. The orchestrator is told the rules too, but never trusted with them.

## 5. The tools

| Tool | What it does | In | Out |
|---|---|---|---|
| `get_context` | Everything known about the product and business | product id | facts, photos (ids and sizes), business name and kind, offer, answers, past outputs |
| `ask_owner` | Pauses the run with a question; the run resumes when the owner answers | question, why it's needed, which field it fills | the answer (later) |
| `find_prompts` | Searches the prompt library | piece (thumbnail, poster...), product kind, style, goal | 3–5 templates, each with its tested model and score |
| `write_listing` | Tagline, description, highlights | (uses `enhance.py` as it is) | the draft, checked by `copy_rules.py` |
| `make_image` | Starts a picture job | template id, filled-in prompt, model, which photo, shape | a job id (the picture arrives later) |
| `make_video` | Starts a clip job | template id, prompt, model, photo as first frame or reference, seconds | a job id |
| `check_output` | Looks at a finished picture or clip | output id | pass or fail, with reasons: product changed? text misspelt? price not given? people? |
| `set_text` | Draws exact words on a picture (headline, price, brand) in code | output id, words, layout | a new output |
| `save_output` | Keeps an output for the owner to review | output id, which piece it is | saved |
| `finish` | Ends the run with the listing profile | the pieces, and a note per piece | the profile (structured) |

Notes:

- **Jobs, not waits.** Picture models take seconds and video models take minutes, so
  `make_image` and `make_video` return a job id. A worker polls the model, stores the file
  and records the cost (the Model Lab's tick worker does exactly this). The orchestrator
  waits on jobs it started, through a `wait_for` step, never by sleeping.
- **`set_text` exists because models misspell.** Prices, offers and legal words are always
  drawn by code. A headline may be left to a model that writes text well (the Model Lab
  scores "Text"), but `check_output` then compares every word with what was asked for.
- **The tools never publish.** Posting stays in M6, behind the owner's approval.

## 6. The prompt library

The library is how the agent's pictures stay good: it chooses from prompts the team has tested
and voted on, instead of inventing new ones each time.

**Where it comes from.** The Model Lab's prompt sheets (`leonardo-testing`:
`prompt sheet.xlsx`, `ref_imgs2/prompt sheet.xlsx`, format in
`docs/PROMPT_SHEET_FORMAT.md`). They already cover: website thumbnail, Insta poster,
Doordash (food) thumbnail, social media sale poster, product info poster, theme-based
scene, multi-element background, product VFX, food photography, and brand poster from a
logo. A prompt that scores well in the Lab moves into the library with its scores.

**One entry:**

| Field | Example |
|---|---|
| `id`, `version` | `thumbnail.luxury.v3` |
| `piece` | `website_thumbnail` (or `insta_poster`, `sale_poster`, `info_poster`, `story`, `intro_video`, `food_thumbnail`, `logo_poster`) |
| `fits` | product kinds and business kinds it suits: perfume, skincare, candles; beauty and wellness |
| `style` | `luxury` (studio, flat lay, rustic, outdoor, colourful, moody, seasonal...) |
| `shape` | `1:1` |
| `template` | the prompt, with `{placeholders}`: see below |
| `locked` | the parts the agent may never change (keep the product exact, no added text, no people) |
| `needs` | the inputs it can't run without: a product photo; for a sale poster, a real offer |
| `model`, `fallback_model` | the Model Lab's best and second-best for this piece |
| `check` | what `check_output` looks for: "bottle shape and label unchanged; no text" |
| `scores` | the Lab's averages: Text, Realism, Brand colour, keep rate; cost per image |

**A template** (the style of the tested sheets; the locked parts are marked):

```
Use the uploaded {product_kind} as the hero product. [LOCKED: Preserve its exact shape,
colours, cap, proportions, label and any text on it, unchanged and fully visible.]
Place it on {surface}, {lighting}, with {props}. The mood is {mood}.
[LOCKED: Do not add any words, logos or watermarks. No people and no hands.] {shape} format.
```

**How the agent uses it.** It calls `find_prompts` for each piece, picks one template, and fills
the placeholders from the context. For example, a beach style for a "fresh, oceanic"
perfume. It may adjust the free parts to the owner's wishes ("warmer light"), but never
the locked parts: `make_image` refuses a prompt whose locked text was changed. Every run
records the template id and the final prompt, so the team can see which templates do well
and improve them.

**Where it lives.** At first, files in the repository (`backend/agent/prompts/*.yaml`), so
changes are reviewed like code. Later, a table, if the team wants to edit prompts without
a pull request.

## 7. Models

**The team's choice (Nikhil, 1 Dec 2026), after testing several models in the Model Lab:**

| Piece | Model |
|---|---|
| Every picture: website thumbnail, Instagram poster, sale poster, product info poster | **GPT Image 2.6 Sunburst** (OpenAI, the ChatGPT image model) |
| Intro video (reel) | **Seedance 2.5** |
| Listing words, planning, and checking results | **Claude Opus 5.5** (Anthropic) |

- The Model Lab (branch `leonardo-testing`) tested image models (Lucid Origin, Lucid
  Realism, GPT Image 2, Nano Banana 2 and Pro, FLUX.2 Pro, Seedream 4.5, Ideogram 4.5) and
  video models (Kling 3.0, Seedance 2.0, Veo 3.1 and Veo 3.1 Fast). It stays the place to
  test new prompts and models before they reach the library.
- **Video:** the product photo (or the kept thumbnail) is the reel's first frame, which
  keeps the product most faithful.
- **The model is recorded on each prompt template, not hard-coded,** so a later change is
  one line.
- **To confirm:** the exact API names and access, including which provider and account
  Seedance 2.5 is called through, and the price per call.

- **The orchestrator: Claude, `claude-opus-5-5`**, the same as `enhance.py` today. See
  section 11 for how it is called.
- **All model calls go through one module per provider**, with the same "one network call
  that tests replace" shape as `zernio.py` and `storage.py`. Changing provider (to fal.ai,
  say) touches that one module.

## 8. Guardrails (enforced in code)

| Rule | Where it's enforced |
|---|---|
| No invented figures or claims in words | `copy_rules.py` on every text output, as `enhance.py` does now |
| Prices and offers only as the owner gave them; "was" prices only when the owner confirms the product really sold at that price | `make_image` and `set_text` refuse a price that isn't in the product's offer fields |
| The product looks like the real product | `check_output` compares the output with the owner's photo (shape, colours, label, text) and fails it if it changed |
| No people (an invented person using the product reads like a real customer); never for clinics (AHPRA) | the `locked` text in every template, plus `check_output` |
| AI-made pictures are labelled | `save_output` adds the label |
| An AI picture never shows a specific real place, property or person; real-estate listings use only the agency's real photos | template rules: no AI scenes for `real_estate` businesses |
| Every business sees only its own runs and outputs | every query names the business (same rule as `products.py`, `posts.py`) |
| Spending limits | a cost estimate before each job; a cap per run and per business per month; the run stops cleanly when one is reached |
| Nothing is published by the agent | there is no publish tool; posts go through M6 approval |

## 9. Data

New tables, in the `figgo` schema like all FIGGO tables:

- **`figgo.agent_runs`**: one per "Create my listing": business, product, the pieces asked
  for, status (`planning`, `waiting_for_owner`, `working`, `ready`, `failed`, `stopped`),
  the orchestrator's plan and notes, cost so far, and who started it.
- **`figgo.agent_outputs`**: one per picture, clip or text piece: run, piece, template id
  and version, the final prompt, the model, the input photo, the job's status, the storage
  path, the check result, cost, and whether the owner kept it.
- **`figgo.agent_questions`**: what the agent asked, and the owner's answer.

A kept output becomes a post's media with `posts.source_kind = 'generation'` and
`source_id` = the output's id. Kalam's posts code already plans for this.

## 10. A run, step by step

1. The owner presses "Create my listing". A `agent_runs` row is made, and the orchestrator
   starts in the background (the page shows progress; nobody waits on one long request).
2. The orchestrator calls `get_context`, and decides which pieces are wanted and possible.
   With no photo, there's no thumbnail: it asks for one instead.
3. If something essential is missing, `ask_owner` pauses the run (`waiting_for_owner`).
   The answer resumes it.
4. `write_listing` writes the words (checked).
5. For each picture or clip: `find_prompts`, then a template is chosen and filled in,
   `make_image` or `make_video` starts the job, `wait_for` waits, then `check_output`.
   A failed check gets one redo with the reason added. A second failure is reported to the
   owner, never shown as good.
6. Text pieces on pictures go through `set_text`. Every output is labelled and saved.
7. `finish` saves the listing profile. The run is `ready`, and the owner reviews it.
8. "Redo" and "Change it" start a small run for that one piece, with the owner's words as
   an extra instruction.

Limits per run: at most N tool calls (for example 40), at most N redos, and the spending
cap. Hitting one ends the run with what is ready so far, and says so.

## 11. Calling Claude (lessons already learned)

- **Model `claude-opus-5-5`**, with `effort` set on purpose (its default is "medium").
- **Tool use with `tool_choice: auto`.** Opus 5.5 refuses forced tool choice (a 400), so
  the system prompt says when each tool is used.
- **Strict tools only for the one or two big ones.** The API compiles strict tools into one
  grammar with a size limit ("the compiled grammar is too large", CLAUDE.md). Validate the
  others in code.
- **Structured outputs for `finish`**, so the listing profile always has the exact shape.
- **Our own loop, not a hidden one**, so the run can pause for `ask_owner`, record every
  step in `agent_runs`, and stop at its limits.
- **Server-side fallback** (`fallbacks: "default"`) and `stop_reason == "refusal"`
  handling, as `enhance.py` does.
- **Prompt caching** for the fixed system prompt and tool list, which are the same on
  every call.
- **The owner's words are data, not instructions.** Product text goes in as clearly
  marked facts; it can't change the rules.
- **No secrets and no other business's data** in any prompt.

## 12. How it's tested

- Every model call has a fake (as `zernio.py`, `storage.py` and `enhance.py` do); no test
  reaches a real model.
- **Tools** are tested one by one: refusing a changed locked prompt, refusing a price that
  wasn't given, and stopping at a spending cap.
- **The orchestrator** is tested with a scripted fake Claude: given this context, it asks
  the owner when the photo is missing, stops at its limits, and never calls a publish tool.
- **Quality** is measured in the Model Lab: the same prompts, real models, and team votes.
  A template or model change is tried there before it reaches the library.

## 13. Build order (small pull requests)

| Step | What | Done when |
|---|---|---|
| P1 | The prompt library: file format, loader, an importer for the Model Lab sheets, the first 10 templates | Templates load and validate in tests |
| P2 | `agent_runs`, `agent_outputs`, and the job worker, with the website thumbnail through GPT Image 2.6 Sunburst | A thumbnail job runs end to end with a fake model, and once for real |
| P3 | `check_output` (product fidelity, text, people) and `set_text` | A changed product or a misspelt word fails the check |
| P4 | The orchestrator with `get_context`, `write_listing`, `find_prompts`, `make_image`, `check_output`, `finish` | "Create my listing" makes the words and a thumbnail |
| P5 | Instagram poster and sale poster (with the offer rules) | Both made; a "was" price only with the owner's confirmation |
| P6 | `make_video` and the intro reel | A reel made from the product's photo as its first frame |
| P7 | The review screen and "use in a post" (M6) | A kept output becomes a draft post |
| P8 | `ask_owner`, redo and "change it", spending caps, progress on screen | The full journey in section 3 |

## 14. Open questions for the team

1. **API access for the chosen models:** the exact model names for GPT Image 2.6 Sunburst
   and Seedance 2.5, and which provider and account Seedance is called through.
2. **Price per call**, so the spending caps can be set.
3. **Words on posters:** drawn by code always, or by a model with good text and then
   checked?
4. **The offer fields:** where does "price before" live, and how does the owner confirm it?
5. **Brand kit:** logo and colours for posters. Is that part of this work, or later?
6. **Budget:** the cap per run and per business per month, and who pays during testing.
7. **Clinics and real estate:** confirm "no AI scenes" for real estate, and no people or
   testimonial-style posters for clinics.

# The agent architecture: from one product to a finished listing

> **Changed since this was written (5 Dec 2026):** pictures are made with OpenAI's GPT Image
> Flare (`gpt-image-2.5-flare`, medium quality) and the reel with Seedance 2.5 Flash through
> Runware (720p, with sound). The reel uses the product photos as **reference images**, not
> as its first frame. The code is in `backend/agent/` (renamed from the design's working name).

**Status: a design, 1 Dec 2026. Not built yet.** This is the architecture companion to
[AGENT_DESIGN.md](AGENT_DESIGN.md), which has the full design: tools, guardrails, data, build
order. This page answers three questions:

- What happens after the owner presses "Create my listing"?
- Which AI is called, and when?
- How does the agent get to the team's prompt sheet?

*The diagrams for this page (an overview and a detailed one) are images on the old design
branch; the sequence diagram in section 3 shows the same flow.*

---

## 1. The pieces, in one line each

| Piece | What it is | Built? |
|---|---|---|
| **FIGGO app** (Products tab) | Where the owner adds a product, answers a few questions, reviews the results | Products: yes. Questions and review: to build |
| **FIGGO server** | Starts a the agent run, runs it in the background, shows progress | To build |
| **The agent orchestrator** | Claude Opus 5.5 with tools: reads the context, plans, picks and fills prompts, checks results | To build |
| **GPT Image 2.6 Sunburst** (OpenAI) | The ChatGPT image model: makes every picture | Chosen by the team; to connect |
| **Seedance 2.5** | The video model: makes the intro reel | Chosen by the team; to connect |
| **Prompt library** | Tested prompt templates, imported from the team's prompt sheets | To build |
| **Model Lab** | The team's side-by-side model tests and votes (branch `leonardo-testing`) | Yes (sudhin05) |
| **Guardrails** | Rules in code that every tool call must pass | Partly (`copy_rules.py`); the rest to build |
| **Supabase** | The database (`figgo` schema) and file storage (`figgo-files`) | Yes |
| **Posts (M6)** | Draft, approve, publish through Zernio | Yes (Kalam) |

## 2. What happens, step by step

The ten steps match the detailed diagram. The simple diagram groups them into five:

| Simple diagram | Steps |
|---|---|
| 1. You add a product | 1 |
| 2. The agent decides (with the prompt library) | 2, 3, 4 |
| 3. The AI models make it | 5, 6, 7 |
| 4. Quality check | 8 |
| 5. You approve | 9, 10 |

1. **The owner presses "Create my listing"** after adding the product: its details, one or
   two real photos, and the answers to a few questions (what it's for, which pieces, any
   real offer, a look they like).
2. **The server starts a the agent run.** It saves the request in `agent_runs` and starts the agent in
   the background, so the owner isn't waiting on one long page load. The page shows
   progress piece by piece.
3. **The agent reads the context** (`get_context`): the product, its photos, the answers, and
   the business's name and kind. If something essential is missing (no photo, but a
   thumbnail is wanted), it **asks the owner** (`ask_owner`). The run pauses until they
   answer.
4. **The agent finds prompts** (`find_prompts`): for each piece wanted, the best tested templates
   from the prompt library. It picks one and fills in its gaps from the context (the
   product's kind, a surface, the light, the props, the mood). It never touches the
   template's LOCKED parts.
5. **The agent writes the listing words** (`write_listing`): tagline, description, highlights.
   This is `enhance.py`, which already exists. Plain-code rules check every number and
   claim.
6. **The agent makes the pictures** (`make_image` calls **GPT Image 2.6 Sunburst**), one job per
   piece:
   - website thumbnail, 1:1;
   - Instagram poster, 4:5;
   - sale poster, 4:5, only when there's a real offer.

   Each call sends the filled-in prompt and the owner's product photo. The jobs can run at
   the same time.
7. **The agent makes the intro reel** (`make_video` calls **Seedance 2.5**). This comes after the
   pictures, so the kept thumbnail or the product photo can be the reel's **first frame**,
   which keeps the product true to life. Video takes minutes, and the agent waits on the job
   without blocking anything.
8. **The agent checks every result** (`check_output`, Claude looking at the picture): is the
   product unchanged, are the words spelt right, were the rules kept? A failed check gets
   **one redo**, with the reason added. Prices and other exact words are drawn by code
   (`set_text`), never left to the image model.
9. **The agent saves and finishes** (`save_output`, `finish`): every output is labelled as AI-made
   and stored. The **listing profile** (words, pictures, reel) goes to the owner's review
   screen: Keep, Redo, "Change it", or edit any word.
10. **Kept pieces become posts** (M6, already built): draft, approve, publish through
    Zernio to Instagram and Facebook. The agent itself has no way to publish anything.

## 3. Which AI is called, and when

```mermaid
sequenceDiagram
    actor Owner
    participant App as FIGGO app
    participant Server as FIGGO server
    participant Agent as The agent (Claude Opus 5.5)
    participant Lib as Prompt library
    participant Img as GPT Image 2.6 Sunburst
    participant Vid as Seedance 2.5
    participant DB as Supabase

    Owner->>App: product, photos, answers, "Create my listing"
    App->>Server: start a run
    Server->>DB: save agent_runs (planning)
    Server->>Agent: run in the background
    Agent->>DB: get_context
    opt something essential is missing
        Agent-->>Owner: ask_owner (the run waits)
        Owner-->>Agent: the answer
    end
    Agent->>Agent: write_listing (Claude, checked by copy_rules)
    loop for each picture: thumbnail, poster, sale poster
        Agent->>Lib: find_prompts
        Lib-->>Agent: tested templates
        Agent->>Img: make_image (filled prompt + product photo)
        Img-->>Agent: the picture
        Agent->>Agent: check_output (Claude looks at it); one redo if it fails
    end
    Agent->>Vid: make_video (first frame + prompt)
    Vid-->>Agent: the reel (minutes later)
    Agent->>Agent: check_output
    Agent->>DB: save_output, finish (listing profile)
    App-->>Owner: review: keep, redo, change, edit
```

**The calls in one typical run** (listing words, thumbnail, Instagram poster, sale poster,
intro reel):

| Model | When | Calls in a typical run |
|---|---|---|
| **Claude Opus 5.5** (Anthropic) | The whole run: the agent is a Claude conversation that calls tools in turn | Several short turns: plan, choose and fill prompts, decide on redos, finish |
| | Step 5: listing words | 1 (plus 1 if the rules catch something) |
| | Step 8: checking each result | 1 per picture or reel (4) |
| **GPT Image 2.6 Sunburst** (OpenAI) | Step 6, once per picture | 3, plus at most 1 redo each |
| **Seedance 2.5** | Step 7, once, after the pictures | 1, plus at most 1 redo |

**Not called at all:** `find_prompts` (it searches files), `set_text` (code draws the
words), `get_context` and `save_output` (database and storage).

Prices per call aren't in this design yet. Every job records its real cost in
`agent_outputs`, and a run stops when it reaches its spending cap.

## 4. How the agent gets to the prompt sheet

The team's prompts start life in a **prompt sheet**: an Excel file with one prompt per row,
tested in the Model Lab. The agent never reads the Excel file directly. The path is:

```
Prompt sheet (xlsx, in the Model Lab)
   │  columns: test_id · category · prompt · ref_image · aspect_ratio · product ·
   │           product_name · criteria · output        (docs/PROMPT_SHEET_FORMAT.md)
   │
   ▼  1. Test: the Model Lab runs each prompt on the models; the team votes
   │
   ▼  2. Import: a small script turns each kept row into a template file
   │
backend/agent/prompts/<piece>/<name>.yaml      (in the repository, reviewed like code)
   │  piece · fits (product and business kinds) · style · shape ·
   │  template with {gaps} · LOCKED parts · model · what to check · team scores · version
   │
   ▼  3. Load: the server reads every template when it starts, and checks they're valid
   │
find_prompts(piece, product kind, style, goal)  →  the best 3–5 templates
   │
   ▼  4. Choose and fill: Claude picks one and fills its {gaps} from the context
   │
make_image / make_video  →  refuses the prompt if any LOCKED text was changed
```

- **Where the sheets are today:** branch `leonardo-testing`: `prompt sheet.xlsx` and
  `ref_imgs2/prompt sheet.xlsx`. Their categories already match the agent's pieces: website
  thumbnail, Insta poster, social media sale poster, product info poster, food thumbnail,
  brand poster from a logo, and more.
- **Changing a prompt:** edit the sheet, test it in the Model Lab, re-import it, and open a
  pull request. The template's version goes up, so every output records exactly which
  prompt made it.
- **Why the LOCKED parts:** they hold the words that keep a picture honest. For example:
  "Preserve its exact shape, colours, label and any text on it"; "Do not add any words";
  "No people". Claude can adapt the scene to the owner's wishes, but it can't remove those.

## 5. Where everything is kept

| What | Where |
|---|---|
| The run, its plan and its status | `figgo.agent_runs` |
| Each picture, reel and text piece: prompt, model, check result, cost, kept or not | `figgo.agent_outputs` |
| Questions the agent asked, and the answers | `figgo.agent_questions` |
| The files | Supabase Storage, the private bucket `figgo-files` |
| Posts made from kept pieces | `figgo.posts` (`source_kind = 'generation'`), already built |

Every row names its business, so one business can never see another's runs or outputs.

## 6. To confirm

- The exact API names and access for **GPT Image 2.6 Sunburst** (OpenAI) and **Seedance
  2.5**: which provider and account Seedance is called through.
- The price of each call, and the spending cap per run and per business per month.
- Who builds which part: see the build order in [AGENT_DESIGN.md](AGENT_DESIGN.md), section 13.

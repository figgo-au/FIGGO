# The agent: from the owner's choices to the prompt for the model

*4 Dec 2026. Code: `backend/agent/`. Branch `nikhil/prompt-retrieval`.*

When an owner adds a product, the Add product steps save what they want made: pictures for
the profile, Instagram and Facebook (a template or two each, a note, the logo), the offer for
a sale post, and a product reel. This code turns those choices into **one final prompt per
picture or video**, ready for the image and video models.

It does this by finding the **top 5 prompts** in the team's **prompt sheet** that best fit the
piece, and using them as examples to write the final prompt.

> **The prompt sheet in the repository is a DEMO.** Kalam is making the real sheet of tested
> prompts. Until then, `backend/agent/prompt_sheet.csv` holds 60 demo rows (some adapted from the
> Model Lab sheets, none tested for FIGGO). How to put the real sheet in its place:
> [HANDOVER_PROMPT_SHEET.md](HANDOVER_PROMPT_SHEET.md).

Who does what next:

| Work | Who | Where |
|---|---|---|
| The real prompt sheet | Kalam | [HANDOVER_PROMPT_SHEET.md](HANDOVER_PROMPT_SHEET.md), parts A to C |
| The real templates owners choose from, built from the sheet | Claude, with Kalam's sheet | [HANDOVER_PROMPT_SHEET.md](HANDOVER_PROMPT_SHEET.md), part D |
| The image and video tools that call the models | The Model Lab owner (sudhin05) | [HANDOVER_IMAGE_VIDEO_TOOLS.md](HANDOVER_IMAGE_VIDEO_TOOLS.md) |

---

## 1. The flow

```mermaid
flowchart TD
    A["Owner: Add product steps<br/>(pictures, templates, note, offer, reel)"] -->|saved| B[("figgo.listing_requests<br/>status 'waiting'")]
    B --> C["pieces.py<br/>one piece per picture or video<br/>(profile, instagram-1, instagram-2, reel)"]
    C --> D["pieces.want_for<br/>what to look for: the job, the product, the look"]
    S[("prompt_sheet.csv<br/>the team's prompts")] --> E
    D --> E["search.find_prompts<br/>the top 5 rows, any industry"]
    E --> F["final_prompt.compose<br/>Claude writes the scene;<br/>code adds FIGGO's rules and the exact words"]
    F --> G["flow.prepare<br/>a MakeJob per piece"]
    G --> H["flow.start → makers.py<br/>image tool / video tool"]
    H --> I["GPT Image 2.5 Flare / Seedance 2.5 Flash<br/>(agent/maker_openai.py, maker_runware.py)"]

    classDef todo stroke-dasharray: 5 5
    class I todo
```

| Step | File | What it does |
|---|---|---|
| 1 | `agent/pieces.py` | Turns the saved choices into **pieces**. Each template the owner ticked is one picture. Facebook can reuse Instagram's pictures, so nothing extra is made. The offer goes only on a sale post. The reel is 6 seconds, 9:16. |
| 2 | `agent/pieces.py` `want_for` | Says what to look for: the **job** (place plus template, e.g. "instagram post poster… hero poster"), the **product** (name, category, the start of the description, features, the kind of business; never the price) and the **look** (the owner's note). |
| 3 | `agent/search.py` | Finds the **top 5 rows** of the sheet for the piece (section 2). |
| 4 | `agent/final_prompt.py` | Writes the **final prompt** (section 3). |
| 5 | `agent/flow.py` | `prepare()` builds a `MakeJob` per piece; `start()` hands each to the tool for its output. |
| 6 | `agent/makers.py` | The contract with the image and video tools. Only `DryRunMaker` exists so far (it makes nothing). |

Nothing in this code saves anything, spends money on a model, or publishes.

---

## 2. How the top 5 are found

**The industry is never a filter.** A perfume's hero poster can learn from a skincare hero
poster, and a candle's light-sweep reel from a jewellery one. Only two things filter:

- **The output.** A picture uses picture prompts; a reel uses video prompts.
- **Real estate** uses only prompts about property. An AI scene must never invent a property,
  so a perfume's prompt is no example for a house.

Every other row is **scored** on three fits, then small extras:

| Part | Weight | Compares | With |
|---|---|---|---|
| Fit for the **job** | 0.40 | the place and the template | the row's category and templates (70%), its prompt (30%) |
| Fit for the **product** | 0.35 | the product and the kind of business | the row's industry (60%), style (15%), prompt (25%) |
| Fit for the **look** | 0.15 | the owner's note ("warm evening light") | the row's style and prompt. No note: its share goes to the other two |
| The template the owner chose is in the row's `templates` | +0.15 | | |
| Same shape (aspect ratio) | +0.04 | | |
| The team's score (1 to 5) | −0.05 to +0.05 | | |
| A sale prompt, but no offer | −0.15 | | |
| It shows people, faces or hands | −0.05 | FIGGO's pictures leave them out | |

Then the five are picked:

- **Variety.** Each next pick is the best row that is least like the ones already picked, so
  the five aren't one idea five times.
- **The product's own slot.** The row that fits the *product* best is always among the five
  (when it fits at all), so Claude sees how the team shoots this kind of product even when
  the template pulls the other four from other industries.

**Words are matched as words and as ideas.** "perfume", "parfum" and "scent" all count as the
idea *fragrance*; "flat lay" and "flat-lay" are one idea; "no people" doesn't count as people;
"face cream" is skincare but "a cream background" isn't. The ideas are the `CONCEPTS` list in
`search.py`. **When a good row is missed, add its word to `CONCEPTS`.**

Each column is compared on its own (TF-IDF and cosine similarity), so a long prompt can't
drown out a one-word industry.

**Why no AI or embeddings here?** It's free, instant, gives the same answer every time, is
tested, and `why` says exactly what matched. With a sheet of a few hundred rows that's
enough. If the real sheet shows misses that words and ideas can't fix, embeddings can be
added as a fourth fit without changing anything around it.

### What it found for the demo serum

`python -m agent try agent/examples/serum.json` (the demo sheet):

```
instagram-1: image 4:5, template hero_poster, also used for facebook
  1. SKC-02     0.427  Skincare · Product VFX
     matched: golden, ≈warm, ≈skincare, warm, amber, beauty, ≈beauty, skincare (+template, shape)
  2. FRG-07     0.423  Fragrance · Hero product
  3. MKP-01     0.353  Makeup · Hero product
  4. EVT-01     0.327  Events and party · Hero product
  5. SKC-08     0.123  Skincare · Close-up          ← the product's own slot

reel: video 9:16, 6 seconds, template slow_push_in
  1. V-FRG-01   0.537  Fragrance · Reel - product reveal
  2. V-CAF-01   0.379  Café · Product hero          ← another industry, the same camera move
  3. V-FSH-01   0.376  Fashion · Product hero
  4. V-SKC-01   0.209  Skincare · Product hero
  5. V-SKC-02   0.206  Skincare · Feed - product 360
```

(`≈` marks an idea; a word without it matched as itself.)

---

## 3. The final prompt

The final prompt has two parts, always in this order:

1. **The scene**, written by **Claude** (Opus 5.5) from the five examples, the product and
   its photo, and the owner's note. Claude learns from the examples' ideas (light, setting,
   props, camera) but never copies their product names, prices, words or claims.
2. **FIGGO's rules**, added by **code**, never by Claude:
   - keep the product exactly as it is in the photo; add no other products, people, hands,
     logos or badges;
   - the kind of business's own rules: **real estate** (keep every room, wall, window and
     fitting; only light, colour and sharpness may change) and **health and fitness** (no
     before-and-after);
   - **the exact words**, or "no words": the offer (sale post only), the product name (posts,
     when Claude says it suits) and the business name (when the owner ticked the logo). The
     code chooses them, so a model never invents a price, a claim or a misspelling;
   - video: the photos are the product's reference, one continuous shot, ambient sound and music
     only (no speech), ends on the business name;
   - the shape: "Vertical 4:5 frame, with the whole product inside it."

**The scene is checked** before it's used: no quoted words, no money or percentages, no
number the owner didn't give (camera numbers like 360-degree, 50mm or 4:5 are fine), no
banned claim (the same list as captions, `copy_rules.py`), 25 to 220 words. If it fails,
Claude gets one more try with the problems listed. If that fails too, or Claude isn't
reachable, or there's no key, **the rules write the scene** from the job, the template, the
style words of the two best references that fit the product, and the owner's note. A prompt
is always made.

The sale post for the demo serum, written by the rules:

```
An eye-catching social media picture with the product as the hero, styled in a setting that
suits it, with considered light and a clean composition. Style: sale post. It should feel like
a sale, with clear space for the offer as the headline. Look and feel: festive, gold,
celebration, clean, editorial, cream, calm. The owner asks for: warm, golden morning light.

Use the uploaded photo for the product. Keep the product exactly as it is in the photo: the
same shape, colours, materials, label, printed text and proportions. Show all of it, sharp and
in focus; never crop, warp or redesign it. Don't add other products, people, faces, hands,
logos, watermarks or badges. Words: show only the offer “20% off until Sunday” as the main
headline; the product name “Hydrating Serum”; the business name “Saltbush Skin Co”, small and
neat in a corner. Spell every word exactly as written here. No other words, letters or numbers
anywhere, apart from what is printed on the product itself. Vertical 4:5 frame, with the whole
product inside it.
```

---

## 4. Try it

From `backend/` (Mac: `.venv/bin/python`):

```bash
# Check a prompt sheet: every problem with its row number, and what's in it
.venv/Scripts/python -m agent check-sheet

# The top 5 for one piece, and why each was picked
.venv/Scripts/python -m agent search --product "Rose Oud, fragrance" --kind beauty_wellness --template hero_poster
.venv/Scripts/python -m agent search --product "Linen throw, homewares" --place reel --template light_sweep

# A whole listing request: every piece, its top 5 and its final prompt (free: the rules write it)
.venv/Scripts/python -m agent try agent/examples/serum.json

# The same, with Claude writing the scenes (needs ANTHROPIC_API_KEY in backend/.env; a few cents a piece)
.venv/Scripts/python -m agent try agent/examples/serum.json --ai --photo path/to/serum.jpg
```

The examples are `agent/examples/serum.json`, `candle.json`, `latte.json` and `house.json`.
Each holds the business, the product and the choices exactly as the Add product steps save
them (a test checks that).

Tests: `tests/test_agent_sheet.py`, `test_agent_search.py`, `test_agent_pieces.py`,
`test_agent_final_prompt.py`, `test_agent_flow.py`. None calls a real service: Claude is a fake
(`final_prompt._send`), and the tools are `DryRunMaker`.

---

## 5. What changed from the architecture plan

`docs/AGENT_ARCHITECTURE.md` planned for the agent to **pick one** tested
prompt template (YAML files in `backend/agent/prompts/`) and fill in its gaps. This code does it
differently, as Nikhil asked on 4 Dec:

| Plan (1 Dec) | Now |
|---|---|
| One YAML file per prompt template | **One CSV file**, the sheet itself: Kalam exports it from Excel or Google Sheets and replaces the file. One diff in the pull request shows every changed row. |
| Pick one template, fill its gaps | **Find the top 5** from any industry, and **write a new prompt** from them |
| The prompt library's categories match the pieces | The sheet's `category` and `templates` columns are matched as words, so any categories work |

The rest of the plan stands: the models, `agent_runs` and `agent_outputs`, the quality check with
one redo, the owner's approval before anything is posted.

---

## 6. Not done yet

- **The real prompt sheet** (Kalam). The weights and `CONCEPTS` were tuned on the demo sheet;
  tune them again on the real one ([HANDOVER_PROMPT_SHEET.md](HANDOVER_PROMPT_SHEET.md), part C).
- **The real templates** the owners choose from (part D of the same handover). The ones on the
  Add product steps today are placeholders.
- **Claude's scenes haven't been tried live.** The `ANTHROPIC_API_KEY` in Nikhil's
  `backend/.env` is refused (401), so every live try fell back to the rules. With a working key:
  `python -m agent try agent/examples/serum.json --ai`.
- **The image and video tools**, and everything after them: a run record (`agent_runs`,
  `agent_outputs`), a worker that checks jobs until done, storing the files, the quality check,
  the owner's approval ([HANDOVER_IMAGE_VIDEO_TOOLS.md](HANDOVER_IMAGE_VIDEO_TOOLS.md)).
- **Nothing calls this code from the app yet.** A waiting listing request stays waiting.

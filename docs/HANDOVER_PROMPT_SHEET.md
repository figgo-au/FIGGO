# Handover: the prompt sheet and the templates

*For Kalam. 4 Dec 2026. Read [PROMPT_SEARCH.md](PROMPT_SEARCH.md) first (10 minutes): it shows
how the sheet is used.*

Your sheet of tested prompts is what the agent learns from. For every picture and reel an owner
asks for, the agent finds the **5 rows of the sheet** that fit best (from any industry), and Claude
writes the final prompt from them. So the better the sheet, the better every picture.

This handover has four parts:

- **A.** Making the sheet: the columns, and how to write a row the search finds.
- **B.** Putting it in the code, so it runs.
- **C.** Checking and tuning the search on your sheet.
- **D.** The templates: what Claude will build from your sheet, and what it needs from you.

Today `backend/agent/prompt_sheet.csv` holds a **demo** sheet: 60 rows I wrote or adapted from the
Model Lab sheets, none tested for FIGGO. Your sheet replaces it completely.

---

## A. Making the sheet

One row per prompt. The first row is the column names. **Only `test_id` and `prompt` are
required**; the rest make the search better. The Model Lab's own columns (`product_name`,
`criteria`, `ref_image`, and older names like "Tag" and "Standardized Test Prompt") are read
too, so a Model Lab sheet works as it is, and you can add FIGGO's columns to it.

| Column | Required | What to put in it | Example |
|---|---|---|---|
| `test_id` | **yes** | A short id, unique in the sheet. Every picture records which rows it was made from, so **never reuse an id** for a different prompt. | `SKC-04` |
| `prompt` | **yes** | The prompt, as tested. | `Use the uploaded product…` |
| `industry` | strongly | The big category: the kind of product or business, in plain words. Any words work; keep to one set. | `Skincare`, `Fragrance`, `Café`, `Real estate`, `D2C brand` |
| `category` | strongly | What the prompt **makes**. | `Hero product`, `Website thumbnail`, `Insta sale poster`, `Reel - product reveal` |
| `templates` | strongly | The template ids this row is a good example for, comma-separated. **The strongest link** between what the owner picks and your rows (see part D). Leave empty if unsure. | `hero_poster, lifestyle` |
| `style` | yes, please | 3 to 7 words for the look. Matched against the owner's note ("warm evening light"). No words about text (typography, headline): the code decides the words. | `warm, golden, marble, soft light` |
| `output` | if video | `image` (the default) or `video`. | `video` |
| `aspect_ratio` | if known | The shape it was tested in: `1:1`, `4:5`, `9:16`, `16:9`, `2:3`, `3:2`, `3:4` or `4:3`. A small plus when it matches. | `4:5` |
| `video_input` | video | `first_frame` (the photo starts the video), `reference` or `text`. FIGGO uses `reference`. | `reference` |
| `duration` | video | Seconds. | `6` |
| `score` | if tested | The team's score, 1 to 5 (decimals fine), from the Model Lab votes. 5 lifts a row a little, 1 lowers it. | `4.5` |
| `status` | | `use` (the default), `demo` (an untested example) or `off` (kept in the sheet, never used). | `use` |
| `model` | | The model it was tested on. | `GPT Image 2.6 Sunburst` |
| `example` | for part D | Where the best output of this prompt is (a Model Lab link, or a file path). This is how templates get their example pictures. | `modellab/outputs/123.png` |
| `notes` | | Anything for the team. Not used by the code. | `Team favourite` |

Columns the code doesn't know are ignored, with a warning when you check the sheet.

### How to write rows the search finds

- **Fill `industry`, `category`, `templates` and `style` on every row.** They count much more
  than the prompt text, and the search compares each column separately.
- **Plain, everyday words.** The search knows that "perfume", "parfum", "scent" and "oud" are
  all *fragrance*, that "flat lay" is one idea, and that "serum" is skincare. If your sheet
  uses a word it doesn't know, add it (part C).
- **Mark sale prompts** with "sale" or "offer" in `category` (`Insta sale poster`). They are
  held back when the owner has no real offer.
- **Real estate rows need "Real estate" (or "property") in `industry`.** A property's
  pictures are made only from property rows, and those rows should only improve light,
  colour and sharpness: an AI must never invent or change a property.
- **Avoid people.** FIGGO's pictures leave out people, faces and hands, so rows that show
  them rank a little lower. A "no people" in the prompt is understood.
- **Brand names, prices and on-picture words in a tested prompt are fine.** Claude is told
  never to copy them, and the code checks: the only words in a FIGGO picture are the offer,
  the product name and the business name, which the code adds itself.
- **Mix industries in each category.** Because the industry is never a filter, a strong
  "Hero product" row for jewellery helps a candle too.

---

## B. Putting it in the code

1. **Start a branch** from `main` once `nikhil/prompt-retrieval` is merged (until then, from
   `nikhil/prompt-retrieval`): `git checkout -b kalam/prompt-sheet`.
2. **Save the sheet as CSV UTF-8.**
   - Excel: File → Save As → **CSV UTF-8 (Comma delimited) (\*.csv)**. Not plain "CSV": that
     breaks accents like *café* (the check tells you if it happens).
   - Google Sheets: File → Download → Comma-separated values (it's UTF-8 already).
3. **Replace** `backend/agent/prompt_sheet.csv` with it, under the same name. Keep your Excel
   file wherever the team keeps it; the CSV in the repository is the copy the app uses.
4. **Check it** (from `backend/`; Mac: `.venv/bin/python`):

   ```bash
   .venv/Scripts/python -m agent check-sheet
   ```

   It lists every problem with its row number (a missing id, an id used twice, a score of 7,
   an unknown aspect ratio…), and then what's in the sheet: how many rows per output,
   industry, category and template. Fix the rows in the spreadsheet, save again, check again.
   You can check a file anywhere first: `python -m agent check-sheet path/to/sheet.csv`.
5. **Run the tests:** `.venv/Scripts/python -m pytest`. One test loads the sheet in the
   repository and needs at least one `image` row and one `video` row.
6. **Try it** (part C), then commit and open a pull request. In the pull request, say how
   many rows, how they were tested, and paste the `check-sheet` output.

The app reads the sheet when it's first needed and again whenever the file changes, so a new
sheet goes live with the next deploy. No database, no migration, no settings.

To change the sheet later: edit the spreadsheet, export, replace, check, pull request. The
diff shows exactly which rows changed. To retire a row, set `status` to `off` rather than
deleting it, so pictures made from it still say where they came from.

---

## C. Checking and tuning the search on your sheet

The weights and the word list were tuned on the demo sheet. Check them on yours:

```bash
# The 4 example requests: every piece, its top 5, and the final prompt
.venv/Scripts/python -m agent try agent/examples/serum.json
.venv/Scripts/python -m agent try agent/examples/candle.json
.venv/Scripts/python -m agent try agent/examples/latte.json
.venv/Scripts/python -m agent try agent/examples/house.json

# One piece at a time, for any product you like
.venv/Scripts/python -m agent search --product "Rose Oud, fragrance" --kind beauty_wellness --template hero_poster
.venv/Scripts/python -m agent search --product "Sourdough loaf, bakery" --kind cafes_restaurants --place profile
.venv/Scripts/python -m agent search --product "Linen throw, homewares" --place reel --template light_sweep --note "warm evening light"
```

`--kind` is the kind of business: `cafes_restaurants`, `beauty_wellness`, `home_living`,
`events_party`, `health_fitness`, `fashion_accessories`, `real_estate` or `other`. `--place`
is `profile`, `instagram`, `facebook` or `reel`.

Try 15 to 20 products across your industries. For each, ask: **would I have picked these
5?** Each row shows what matched (`≈` means an idea, not the exact word).

| What you see | What to change (in `backend/agent/search.py`) |
|---|---|
| A good row is missing because it uses a different word ("tincture" for a serum) | Add the word to the right idea in **`CONCEPTS`**, singular and lower case: `"skincare": "skincare skin serum … tincture"`. Two-word names go in **`PHRASES`**. |
| A row comes up for the wrong reason (a word with two meanings, like "cream") | Take the word out of `CONCEPTS`, or add a two-word phrase for the meaning you want (`("face", "cream")`). |
| Rows of the right *kind of picture* lose to rows of the right *product* (or the reverse) | `W_JOB` / `W_PRODUCT` (now 0.40 / 0.35). Move them 0.05 at a time. |
| The template the owner picked decides too much (or too little) | `B_TEMPLATE` (now 0.15). |
| The five look too alike | `VARIETY` (now 0.25), up. |
| Weak rows fill the five when the sheet has little for a product | `MIN_RELEVANCE` (now 0.08), up. |

After any change, run `pytest`. `tests/test_agent_search.py` uses its own small sheet, so it
checks the rules (other industries allowed, real estate only property, sale only with an
offer…), not your sheet's rows. Add a test there for each case you fix, so it stays fixed.

---

## D. The templates

### Why

When an owner adds a product, they choose a template for each picture: today *Clean studio,
In a setting, Flat lay, Close-up* for the profile image; *Hero poster, Sale post, Lifestyle,
Product info, New arrival* for posts; and six camera moves for the reel. These are
**placeholders**, guessed before any prompt was tested. They have no example pictures (the
cards show sketches), their names don't promise a specific look, and nothing guarantees FIGGO
can make each one well. Nikhil, 4 Dec: they are "nowhere close" to what we need.

The goal: **when an owner picks a template, we know exactly what they want**, and we can
make it well because the sheet has tested prompts for it. One template = one clear look,
shown with a real example picture, linked to the rows of the sheet that make it.

### What Claude will do once your sheet is in

1. **Read the sheet** and group the rows by what they make (`category`), the look (`style`)
   and the scores. Find the looks that score well (4 or more) **across several industries**:
   those are the templates. A look tested on one product only isn't one yet.
2. **Propose the templates** per place: 4 to 6 for the profile image, 4 to 6 for posts, 4 to 6
   for the reel. For each:
   - an **id** (`marble_luxe`), a **name** in the owner's words, and a one-line **blurb**
     saying what they'll get;
   - the **example picture** (or video), from the `example` column of its best row;
   - the **places** and shape it suits, and whether it **needs an offer**;
   - the **kinds of business** it suits best (to show those first, later);
   - the **sheet rows** it links to (they go in the `templates` column).
3. **You and Nikhil review** the list: a table in the pull request, and the example pictures
   side by side.
4. **Then the code**, in one pull request:
   - `frontend/src/lib/listingChoices.ts`: `PROFILE_TEMPLATES`, `POST_TEMPLATES` and
     `REEL_TEMPLATES` (id, name, blurb, `example` / `video` and `poster`, `needsOffer`). The
     example files go in the front end (suggestion: `frontend/public/templates/`, small WebP,
     under 200 KB each). It's your area, so the change follows `frontend/DESIGN.md`.
   - The sheet's `templates` column: the new ids on the rows that make each template.
   - `backend/agent/pieces.py`: `NEEDS_OFFER` lists the templates that show the offer (it must
     match `needsOffer` in the front end).
   - The tests and `agent/examples/*.json` that use the old ids.
5. **Later**, so templates can change without a front-end release: the templates move to a
   file next to the sheet, the server serves them (`GET /api/listing-templates`) and checks
   the ids it's sent (today `app.py` checks only their shape), and the cards are ordered by
   the kind of business.

Requests already saved with an old id still work: the search reads an unknown id as words
("hero poster"), it just loses the template bonus.

### What Claude needs from you

- The sheet in the repository (parts A and B), with **`score`** from the Model Lab votes on
  every tested row.
- The **`example`** column filled for the best rows: where their best output is. Without
  example pictures there are no template cards.
- In `templates`, your own suggestions where you have them (today's ids or new ones). Claude
  will propose the rest.
- Anything the team already knows: looks owners asked for, looks that never work on a model.

Then ask Claude: *"Read docs/HANDOVER_PROMPT_SHEET.md part D and backend/agent/prompt_sheet.csv,
and propose the templates."*

### What makes a good template (the strategy)

- **Start from what the owner wants to achieve**, not from the camera. The first set could
  cover: *show it clearly* (profile, listings), *make it look premium* (hero), *show it in a
  home or a scene* (lifestyle, no people), *sell now* (sale, needs a real offer), *announce
  it* (new arrival, seasonal), *explain it* (product info), *build the brand*.
- **Only what's tested.** No tested rows scoring 4 or more in at least two industries, no
  template.
- **Each one clearly different.** If two example pictures look alike to an owner, merge them.
- **Few.** 4 to 6 per place. "FIGGO chooses" stays for owners who don't want to pick.
- **Owner's words.** "Marble and gold" beats "Luxury editorial". The example picture does
  most of the explaining.
- **Inside FIGGO's rules**, which the code adds to every prompt anyway:
  - no people, faces or hands;
  - the only words in a picture are the offer, the product name and the business name.
    A *Product info* template that shows the product's features needs a code change first
    (`final_prompt.choose_words`), using only the features the owner wrote: no claims we
    can't back (Australian Consumer Law);
  - sale templates show only a real offer the owner confirmed;
  - **real estate**: only templates that improve light, colour and sharpness. Nothing
    added, removed or invented;
  - **health and fitness**: no before-and-after.
- **Seasonal templates** (Christmas, EOFY, Mother's Day) can come and go: their rows go `off`
  after the season.

# Tasks: Kalam and Sudhindra Pai

*4 Dec 2026, from Nikhil. Branch `nikhil/prompt-retrieval`. Pick up your part and tick it off.*

## Kalam: the prompt sheet

Full guide: [HANDOVER_PROMPT_SHEET.md](HANDOVER_PROMPT_SHEET.md)

- [ ] Make the sheet of tested prompts (columns: part A of the guide). Fill `industry`,
      `category`, `templates`, `style`, `score` and `example` on every row.
- [ ] Export it as **CSV UTF-8** and replace `backend/pai/prompt_sheet.csv` (it's a demo now).
- [ ] Run `python -m pai check-sheet` and `pytest`; fix any rows it names.
- [ ] Try the search on 15 to 20 products (`python -m pai search` / `try`) and tune it
      (part C).
- [ ] Open a pull request. Then Claude builds the real templates from the sheet (part D).

**Key to add:** the `ANTHROPIC_API_KEY` in `backend/.env` is **refused (401)**. Put in a
working key, then try `python -m pai try pai/examples/serum.json --ai` to see Claude's
scenes (they've never run live).

**Blockers:**
- A working Anthropic key (above).
- `nikhil/product-listing-input` must be merged first (this branch is built on it).
- Migration `010_listing_requests.sql` is not applied to the database yet.
- No `example` pictures in the sheet means no template cards.

## Sudhindra Pai (sudhin05): the image and video tools

Full guide: [HANDOVER_IMAGE_VIDEO_TOOLS.md](HANDOVER_IMAGE_VIDEO_TOOLS.md)

- [ ] Build the image tool (GPT Image 2.6 Sunburst) and the video tool (Seedance 2.5) as
      `Maker`s in `backend/pai/` (the contract is in `makers.py`; section 3 of the guide).
- [ ] Add `PAI_IMAGE_TOOL` / `PAI_VIDEO_TOOL` settings (default `dryrun`) and `get_makers()`.
- [ ] Tests with a fake `_send`; add your `_send` to `tests/conftest.py` (no real calls).
- [ ] Try one real picture on a real product (section 5), note the cost, ask Nikhil first.
- [ ] Open a pull request.

**Keys to add:** none of the model keys are in `backend/.env` yet (`OPENAI_API_KEY`,
`LEONARDO_API_KEY`, `SEEDANCE_API_KEY` or whichever the provider is). Add the real key to
`backend/.env` (never commit it) and the empty name to `backend/.env.example` in the same PR.

**Blockers:**
- Which provider and account GPT Image 2.6 Sunburst and Seedance 2.5 go through (OpenAI
  directly, Leonardo, or another), and their exact API names: confirm with Nikhil.
- The model keys (above).
- A spending limit for real tries: agree with Nikhil.
- After the tools: the run tables (`pai_runs`, `pai_outputs`), the worker, saving files, the
  quality check and owner approval still need an owner (guide section 6).

# Tasks: Kalam and Sudhindra Pai

*4 Dec 2026, from Nikhil. Branch `nikhil/prompt-retrieval`. Pick up your part and tick it off.*

## Kalam: the prompt sheet

Full guide: [HANDOVER_PROMPT_SHEET.md](HANDOVER_PROMPT_SHEET.md)

- [ ] Make the sheet of tested prompts (columns: part A of the guide). Fill `industry`,
      `category`, `templates`, `style`, `score` and `example` on every row.
- [ ] Export it as **CSV UTF-8** and replace `backend/agent/prompt_sheet.csv` (it's a demo now).
- [ ] Run `python -m agent check-sheet` and `pytest`; fix any rows it names.
- [ ] Try the search on 15 to 20 products (`python -m agent search` / `try`) and tune it
      (part C).
- [ ] Open a pull request. Then Claude builds the real templates from the sheet (part D).

**Key to add:** the `ANTHROPIC_API_KEY` in `backend/.env` is **refused (401)**. Put in a
working key, then try `python -m agent try agent/examples/serum.json --ai` to see Claude's
scenes (they've never run live).

**Blockers:**
- A working Anthropic key (above).
- `nikhil/product-listing-input` must be merged first (this branch is built on it).
- Migration `010_listing_requests.sql` is not applied to the database yet.
- No `example` pictures in the sheet means no template cards.

## Sudhindra Pai (sudhin05): the image and video tools

Full guide: [HANDOVER_IMAGE_VIDEO_TOOLS.md](HANDOVER_IMAGE_VIDEO_TOOLS.md). Sudhindra now runs
the project (from 5 Dec 2026).

- [x] The image tool, `agent/maker_openai.py`: GPT Image 2.5 Flare through OpenAI (2.6 Flare
      is the `OPENAI_IMAGE_MODEL` setting), medium quality.
- [x] The video tool, `agent/maker_runware.py`: Seedance 2.5 Flash through Runware, 720p,
      with sound, the product photos as reference images.
- [x] `AGENT_IMAGE_TOOL` / `AGENT_VIDEO_TOOL` settings (default `dryrun`) and `get_makers()`.
- [x] Tests with fake `_send`s, refused in `tests/conftest.py`.
- [ ] One real picture on a real product (section 5). OpenAI test budget: $2, so about one
      picture per try (roughly $0.05 each at medium).
- [ ] One real reel, once the Runware key arrives (about $0.91 for 6 seconds).
- [ ] Open a pull request.

**Keys:** `OPENAI_API_KEY` and `RUNWARE_API_KEY` in `backend/.env` (never committed).

**Still to build** (guide section 6): the run tables (`agent_runs`, `agent_outputs`), the
worker that checks jobs, saving files, the quality check and the owner's approval.

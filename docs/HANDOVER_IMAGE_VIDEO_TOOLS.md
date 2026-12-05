# Handover: connecting the image and video tools

*For Sudhindra Pai (sudhin05), who builds the tools that call the image and video models (he built the Model
Lab, which already calls them). 4 Dec 2026. Read [PROMPT_SEARCH.md](PROMPT_SEARCH.md) first:
it shows everything that happens before your tool is called.*

The agent now turns an owner's choices into **ready jobs**: one per picture or reel, each with the
final prompt, the shape and the owner's photos. Your tools take a job, make the picture or
video with the model (**GPT Image 2.5 Flare** through OpenAI for pictures, **Seedance 2.5
Flash** through Runware for video,
the team's choices), and hand back the file and what it cost.

The contract is already in the code (`backend/agent/makers.py`). Today only `DryRunMaker`
implements it: it makes nothing and records what it was asked. Your job is a real one.

---

## 1. Where your tool sits

```mermaid
sequenceDiagram
    autonumber
    actor Owner
    participant App as FIGGO server
    participant Agent as The agent (backend/agent)
    participant Tool as Your tool (a Maker)
    participant Model as GPT Image 2.5 Flare / Seedance 2.5 Flash
    participant Store as figgo-files (storage)

    Owner->>App: Add product: pictures, templates, offer, reel
    App->>App: save figgo.listing_requests ('waiting')
    App->>Agent: flow.prepare(choices, product, business, photos)
    Agent->>Agent: pieces → top 5 prompts → final prompt
    Agent-->>App: a MakeJob per piece
    App->>Tool: flow.start(ready, makers) → maker.start(job)
    Tool->>Store: storage.download(job.photos[0])
    Tool->>Model: the photo + job.prompt + the shape
    Model-->>Tool: the provider's job id
    Tool-->>App: job id (returns at once, no waiting)
    loop every few seconds (a worker: to build)
        App->>Tool: maker.check(job_id)
        Tool->>Model: status?
        Model-->>Tool: working / done (file) / failed
        Tool-->>App: Made(status, data, model, cost_usd, error)
    end
    App->>Store: save the file (to build)
    App->>Owner: approve before anything is posted (to build)
```

Steps 1 to 6 exist. Steps 7 to 12 are your tool. The rest (the worker, saving the file, the
quality check, the owner's approval) is section 6.

---

## 2. The contract

```python
@dataclass(frozen=True)
class MakeJob:                       # what your tool is given (built by flow.prepare)
    business_id: str
    product_id: str
    piece_id: str                    # "profile", "instagram-1", "instagram-2", "reel"...
    output: str                      # "image" or "video"
    prompt: str                      # the final prompt: send it exactly as it is
    aspect_ratio: str                # "1:1" (profile), "4:5" (Instagram, Facebook), "9:16" (reel)
    photos: tuple[str, ...]          # the owner's photos: paths in figgo-files, main first
    seconds: int | None = None       # video: how long (6)
    video_input: str | None = None   # video: "reference" (the photos guide the product)
    words: tuple[str, ...] = ()      # the exact words the picture should show (for checking)
    references: tuple[str, ...] = () # the prompt sheet rows the prompt was written from

@dataclass(frozen=True)
class Made:                          # what your tool reports
    status: str                      # "working", "done" or "failed"
    job_id: str                      # the provider's id for the job
    model: str = ""                  # the exact model that made it
    data: bytes | None = None        # done: the file
    content_type: str = ""           # done: image/png, image/jpeg, video/mp4...
    cost_usd: float | None = None    # what it cost, as the provider reports it
    error: str = ""                  # failed: why, in plain words

class Maker(Protocol):
    name: str
    outputs: tuple[str, ...]         # ("image",), ("video",) or both
    def start(self, job: MakeJob) -> str: ...      # returns the provider's job id
    def check(self, job_id: str) -> Made: ...
```

The rules:

- **Send `job.prompt` exactly as it is.** It already holds FIGGO's rules (keep the product
  exactly as photographed, no people, only the given words, the real-estate and health
  rules). Never shorten or rewrite it. If a model has a prompt limit, tell us and we'll fit
  the prompt to it in `final_prompt.py`.
- **The owner's main photo is the product.** For pictures, pass `job.photos[0]` as the
  model's reference image (the edit or reference input, not a style hint). For video, the
  photos (main first) are the **reference images**. Get the bytes with `storage.download(path)` (the `figgo-files` bucket,
  private). Paths look like `<business_id>/<product_id>/<photo_id>.jpg`.
- **`start` returns at once** with the provider's job id. A picture takes seconds and a video
  minutes; no request may wait that long (the server runs on Vercel).
- **`check` is cheap and safe to call again and again.** When the job is done, it downloads
  the file and returns it in `data`.
- **Failures are reported, not retried.** One `start` is one paid generation. If the provider
  refuses or errors, `check` returns `failed` with the reason in plain words ("the model
  refused the prompt", "the provider timed out"). Whether to try again is the caller's
  decision (the quality check allows one redo).
- **Report the cost** in `cost_usd`, from the provider's answer (Model Lab reads it from the
  create response). `None` only when the provider really doesn't say.
- **Nothing else.** A tool never publishes, never writes to the database, never changes the
  prompt and never logs keys or the owner's photos. Log ids only.

---

## 3. Building a tool

One file per provider, next to `makers.py`: for example `backend/agent/maker_openai.py`,
`backend/agent/maker_seedance.py`, or a single `backend/agent/maker_leonardo.py` if both models
go through Leonardo as they do in the Model Lab. A class that implements `Maker`, and **one
function, `_send`, that is the only network call in the file**, like `zernio._send`,
`storage._send` and `final_prompt._send`. Tests replace `_send`; nothing else in the file
touches the network.

```python
"""Pictures (and videos) through <provider>: docs/HANDOVER_IMAGE_VIDEO_TOOLS.md."""

from __future__ import annotations

import httpx

import config
import storage
from agent.makers import DONE, FAILED, WORKING, Made, MakeJob

BASE = "https://..."                       # the provider's API
MODEL = "..."                              # the exact model id
SIZES = {"1:1": ..., "4:5": ..., "9:16": ...}   # the provider's size for each shape


def _send(method: str, url: str, **kwargs) -> httpx.Response:
    """The only network call in this file. Tests replace it."""
    return httpx.request(method, url, timeout=60,
                         headers={"Authorization": f"Bearer {config.PROVIDER_API_KEY}"}, **kwargs)


class ProviderMaker:
    name = "provider"
    outputs = ("image",)

    def start(self, job: MakeJob) -> str:
        photo = storage.download(job.photos[0])
        # 1. give the provider the photo (upload it, or send it inline)
        # 2. start the generation: MODEL, job.prompt (unchanged), SIZES[job.aspect_ratio];
        #    for video also job.seconds, with the photo as the first frame
        # 3. return the provider's job id
        ...

    def check(self, job_id: str) -> Made:
        # ask the provider about job_id, then:
        #   still going -> Made(WORKING, job_id)
        #   finished    -> download the file -> Made(DONE, job_id, model=MODEL, data=...,
        #                  content_type=..., cost_usd=...)
        #   failed      -> Made(FAILED, job_id, error="... in plain words")
        ...
```

**Shapes.** FIGGO uses three: `1:1`, `4:5` and `9:16`. If a model has no exact size for one,
use the nearest larger size the model has (the Model Lab's `models.ts` already picks these)
and say so in the pull request; we'll crop to the exact shape when the file is saved.

**Settings.** Each key goes in `backend/.env` (never committed, never on GitHub) and its name,
with an empty value, in `backend/.env.example` in the **same pull request**, plus a line in
`backend/config.py` that reads it. Live and dev share one set of keys. Two more settings say
which tool to use, both `dryrun` by default so nothing spends money by accident (like
`PUBLISHER`):

```
AGENT_IMAGE_TOOL=dryrun      # or openai, leonardo...
AGENT_VIDEO_TOOL=dryrun      # or seedance, leonardo...
```

with a small `get_makers()` in `makers.py` that reads them, like `publishing.get_publisher()`
does. If a setting names a tool whose key is missing, refuse with a clear error; never fall
back to dry run quietly.

**Tests** (`backend/tests/test_agent_maker_<provider>.py`). No test may call the real provider.
Add your `_send` to `tests/conftest.py`, refused like the others (see `no_real_claude`), and
in your tests replace it with a fake that records requests and returns canned answers. Test:

- the prompt is sent unchanged, with the right model and size for each shape;
- the main photo is sent as the reference (pictures), and the photos as reference images (video);
- `check` maps the provider's states to `working`, `done` (with the file, the type and the
  cost) and `failed` (with a plain reason);
- an HTTP error, a timeout and a refusal each become `failed`, never an exception that stops
  a run;
- a missing key is refused before any call.

The README checks before the pull request: `pytest` in `backend/`, and in `frontend/`
`npm test`, `npm run lint` (no warnings) and `npm run build`.

---

## 4. From the Model Lab to FIGGO

The Model Lab (branch `leonardo-testing`, TypeScript) already does most of this through
Leonardo. The same ideas, in FIGGO's shape:

| Model Lab | FIGGO |
|---|---|
| `src/lib/leonardo.ts` `createGeneration(body)` | `Maker.start(job)` returns the generation id |
| `getGeneration(id)`: `PENDING` / `COMPLETE` / `FAILED` | `Maker.check(job_id)`: `working` / `done` / `failed` |
| `uploadImage(data)` (the init image) | inside `start`: the bytes of `job.photos[0]` from `storage.download` |
| `src/lib/models.ts`: model key, sizes, how the reference image is passed, video first frame | constants in your maker: `MODEL`, `SIZES`, how the photo is passed |
| `src/lib/worker.ts`: submit, poll, cost from the create response (or the balance drop) | your maker reports `cost_usd`; the polling worker is the caller's (section 6) |
| `isMock()` / `mockSvg` | `DryRunMaker`, and the fake `_send` in tests |
| `getBalance()` | worth keeping: a check before a run that the account has credit |

Still to confirm (the architecture's open question): **which provider and account** GPT Image
2.5 Flare and Seedance 2.5 Flash are called through (settled: OpenAI and Runware), and
their exact API names.

---

## 5. Trying it for real

Use a product you added yourself on the dev app: its photos' paths are in
`figgo.product_photos.storage_path` (the first is the main photo). Then, from `backend/`:

```python
import json
from agent import flow
from agent.maker_provider import ProviderMaker          # your tool

ex = json.load(open("agent/examples/serum.json", encoding="utf-8"))
ready = flow.prepare(ex["choices"], ex["product"], ex["business"],
                     photos=["<business_id>/<product_id>/<photo_id>.jpg"], use_ai=False)
one = [r for r in ready if r.piece.id == "instagram-1"]   # one picture, not four
print(one[0].job.prompt)
job_ids = flow.start(one, [ProviderMaker()])
```

Then call `check` until it's done, and save `data` to a file to look at.

**Every real call costs money. Ask Nikhil before spending**, start with one picture, and note
what each one cost in the pull request.

---

## 6. After the tools (to design, in their own pull requests)

These are the next steps of the architecture (`docs/AGENT_ARCHITECTURE.md`). Who does each is still to agree.

1. **The run record.** `figgo.agent_runs` (one per listing request: status, spending cap) and
   `figgo.agent_outputs` (one per job: the piece, the prompt, the references, the model, the
   provider's job id, the status, the cost, the file's path, kept or not). Tables only in the
   `figgo` schema, never `public`; the migration adds, never removes.
2. **The worker.** Something that calls `check` for every working job until it's done. On
   Vercel a request can't wait minutes: a cron route that runs every minute, or a queue.
3. **Saving the file** in `figgo-files`, at `<business_id>/<product_id>/generated/<output_id>.<ext>`,
   with `storage.upload`.
4. **The quality check**: the product unchanged, the words exactly `job.words`, the shape
   right, nothing the rules forbid. At most one redo.
5. **The owner's approval** before anything is posted.

---

## 7. Things to keep in mind

- **Privacy.** Sending an owner's photo to a model provider is a disclosure, often overseas.
  The privacy policy must say so, and the provider must not train on the photos. Check the
  provider's terms and note them in the pull request.
- **Spending.** One `start` is one paid generation, and a video costs far more than a
  picture. No loops that start jobs without a cap.
- **The prompt's rules are there for the law** (Australian Consumer Law, real-estate rules,
  health advertising): another reason never to edit the prompt in a tool.

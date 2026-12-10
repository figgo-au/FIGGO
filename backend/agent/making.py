"""Making what the owner approved: from the product's listing request to finished pictures
and a reel, kept with the product.

    write_prompts()     step 1, free: the final prompt for every piece of the waiting request
                        is written (by the AI; by the rules without it) and kept as a draft,
                        for the owner to read. Nothing is made.
    rewrite()           free: one piece's prompt written again, with what the owner wants
                        changed. From a draft, or from a finished picture or reel ("make it
                        again"), so the owner can redo one piece without redoing the rest.
    make()              step 2, the owner's go-ahead on the prompts they chose: exactly those
                        drafts are queued, and their credits used (credits.py). Refused if
                        the choices changed after the prompts were written, or if the month's
                        credits don't cover them. The drafts not chosen stay drafts.
    advance()           called whenever the page asks for progress: starts at most ONE queued
                        piece, checks every piece being made, keeps each finished file, and
                        marks the request 'made' when nothing is left to make.

Why one start per call: OpenAI's picture call waits for the picture (about 15 seconds), and a
server function on Vercel has a time limit. One start, plus quick checks, keeps every request
short, and no worker is needed: the page asks every few seconds while anything is unfinished.
Two servers asking at once can't start a piece twice (outputs.claim).

Spending guards, in code: nothing is made without the owner seeing the prompt and pressing
"Make" (an API call made by a signed-in person of the business, never by the agent), and
each business has monthly credits (credits.py). A piece that fails gets its credits back.

Files are kept in figgo-files at <business>/<product>/generated/<output id>.<png|mp4>.
"""

from __future__ import annotations

import dataclasses
import logging
from datetime import datetime, timezone

import listing_requests
import photos
import products
import storage
from agent import credits, flow, maker_openai, maker_runware, makers, outputs
from agent.makers import MakeJob, Maker
from agent.pieces import Piece, pieces_from

log = logging.getLogger(__name__)

EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "video/mp4": "mp4"}


class MakingError(Exception):
    """Why making couldn't start. `kind`: nothing_waiting, no_photo, no_credits, busy,
    stale (the prompts the owner saw are out of date), not_found, not_configured. The
    message is safe to show the owner."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


# --- Cost and credits ---------------------------------------------------------------------

def piece_estimate(piece: Piece) -> float:
    """Roughly what a piece costs us, in US dollars (kept with it; the owner sees credits)."""
    if piece.output == "video":
        return maker_runware.estimate_usd(piece.seconds)
    return maker_openai.ESTIMATE_USD


def credits_for(choices: dict) -> dict:
    """The credits making a request's pieces would use: {pictures, reel_seconds}."""
    need = credits.needed([(p.output, p.seconds) for p in pieces_from(choices)])
    return {"pictures": need[credits.IMAGE], "reel_seconds": need[credits.VIDEO]}


def _units(output: dict) -> int:
    return credits.units_of(output["kind"], output["job"].get("seconds"))


# --- Jobs as JSON ------------------------------------------------------------------------------

def job_to_json(job: MakeJob) -> dict:
    return {k: list(v) if isinstance(v, tuple) else v for k, v in dataclasses.asdict(job).items()}


def job_from_json(data: dict) -> MakeJob:
    fields = {f.name for f in dataclasses.fields(MakeJob)}
    data = {k: v for k, v in data.items() if k in fields}
    for name in ("photos", "words", "references"):
        if name in data and data[name] is not None:
            data[name] = tuple(data[name])
    return MakeJob(**data)


# --- Make ----------------------------------------------------------------------------------------

def _waiting(business_id: str, product_id: str) -> dict | None:
    return next((r for r in listing_requests.list_for(business_id, product_id)
                 if r["status"] == listing_requests.WAITING), None)


def _request(business_id: str, product_id: str, request_id: str) -> dict | None:
    return next((r for r in listing_requests.list_for(business_id, product_id)
                 if r["id"] == request_id), None)


def _ready_to_make(business: dict, product_id: str) -> tuple[dict, list[str]]:
    """The product and its photo paths, if making can go ahead. Raises MakingError."""
    business_id = business["id"]
    product = products.get(business_id, product_id)
    if product is None:
        raise MakingError("nothing_waiting", "There's nothing waiting to be made for this product.")
    if not storage.is_configured():
        raise MakingError("not_configured", "File storage isn't set up on this server yet.")
    paths = photos.paths_for(business_id, product_id)
    if not paths:
        raise MakingError("no_photo", "Add a photo of the product first: everything is made from it.")
    try:
        makers.get_makers()
    except makers.MakerUnavailable as exc:
        log.error("making refused: %s", exc)
        raise MakingError("not_configured", "Making pictures isn't set up on this server yet.") from exc
    return product, paths


def _checked(business: dict, product_id: str) -> tuple[dict, dict, list[str]]:
    """The waiting request, the product and its photo paths. Raises MakingError."""
    product, paths = _ready_to_make(business, product_id)
    request = _waiting(business["id"], product_id)
    if request is None:
        raise MakingError("nothing_waiting", "There's nothing waiting to be made for this product.")
    return request, product, paths


def _fingerprints(request: dict) -> dict[str, dict]:
    """Each piece of a request, by id, as plain data: what a prompt was written for. A
    prompt is out of date when its piece's fingerprint changed (the owner edited that
    picture), so editing one picture leaves the others' prompts as they are."""
    return {p.id: {k: list(v) if isinstance(v, tuple) else v for k, v in dataclasses.asdict(p).items()}
            for p in pieces_from(request["choices"])}


def _draft_rows(business: dict, request: dict, product: dict, paths: list[str], *,
                only: set[str] | None = None, change: str = "") -> list[dict]:
    main_photo = storage.download(paths[0])
    ready = flow.prepare(request["choices"], product, business, photos=paths,
                         photo_data=[main_photo], use_ai=True, only=only, change=change)
    fingerprints = _fingerprints(request)
    return [{
        "piece_id": p.piece.id, "kind": p.job.output,
        # The scene alone too, so the page can show the part that changes per product; the
        # piece it was written for, to tell when it's out of date; and what the owner asked
        # to change, if this is a prompt written again.
        "job": {**job_to_json(p.job), "scene": p.final.scene, "piece": fingerprints[p.piece.id],
                "change": change.strip() or None},
        "prompt_by": p.final.written_by, "estimate_usd": piece_estimate(p.piece),
    } for p in ready]


def write_prompts(business: dict, product_id: str, piece_id: str | None = None,
                  everything: bool = False) -> dict:
    """Step 1, free: write the final prompts of the waiting request, and keep them as drafts
    for the owner to check. Nothing is made or charged. Returns progress(). Raises
    MakingError.

    Which: `piece_id`, just that one; `everything`, all of them again; otherwise every piece
    without an up-to-date prompt (new, or edited since), keeping the rest."""
    business_id = business["id"]
    request, product, paths = _checked(business, product_id)
    current = _fingerprints(request)
    drafts = [o for o in outputs.for_request(business_id, request["id"]) if o["status"] == outputs.DRAFT]
    if piece_id is not None:
        if piece_id not in current:
            raise MakingError("not_found", "That picture isn't in your choices any more.")
        wanted = {piece_id}
    elif everything:
        wanted = set(current)
    else:
        fresh = {d["piece_id"] for d in drafts if not _stale(request, d)}
        wanted = set(current) - fresh
    if wanted:
        rows = _draft_rows(business, request, product, paths, only=wanted)
        for piece in wanted:
            outputs.discard_drafts(business_id, request["id"], piece_id=piece)
        outputs.add(business_id, product_id, request["id"], rows, status=outputs.DRAFT)
    # Prompts for pictures the owner removed from the choices go too.
    for d in drafts:
        if d["piece_id"] not in current:
            outputs.discard_drafts(business_id, request["id"], piece_id=d["piece_id"])
    return progress(business_id, product_id)


def rewrite(business: dict, product_id: str, output_id: str, change: str = "") -> dict:
    """Free: write one piece's prompt again, with what the owner wants changed. `output_id`
    is a draft (its prompt is replaced) or a finished picture or reel (a new draft to make it
    again; the finished one is kept). Returns progress(). Raises MakingError."""
    business_id = business["id"]
    source = outputs.get(business_id, product_id, output_id)
    if source is None or source["status"] not in (outputs.DRAFT, *outputs.FINISHED):
        raise MakingError("not_found", "That picture or reel doesn't exist, or is still being made.")
    request = _request(business_id, product_id, source["request_id"])
    if request is None:
        raise MakingError("not_found", "That picture or reel doesn't exist, or is still being made.")
    if _stale(request, source):
        raise MakingError("stale", "You changed this picture since its prompt was written. "
                                   "Write its prompt again first.")
    product, paths = _ready_to_make(business, product_id)
    rows = _draft_rows(business, request, product, paths, only={source["piece_id"]}, change=change)
    # One draft per piece: the new one replaces any written before.
    outputs.discard_drafts(business_id, request["id"], piece_id=source["piece_id"])
    outputs.add(business_id, product_id, request["id"], rows, status=outputs.DRAFT)
    return progress(business_id, product_id)


def _stale(request: dict, draft: dict) -> bool:
    """The owner changed (or removed) this prompt's picture after it was written (a waiting
    request only: an approved one can't change)."""
    return (request["status"] == listing_requests.WAITING
            and draft["job"].get("piece") != _fingerprints(request).get(draft["piece_id"]))


def make(business: dict, product_id: str, draft_ids: list[str]) -> dict:
    """Step 2, the owner's go-ahead on the prompts they chose (`draft_ids`, all of one
    request): use their credits and queue exactly those to be made. Returns progress().
    Raises MakingError."""
    business_id = business["id"]
    _ready_to_make(business, product_id)
    drafts = [outputs.get(business_id, product_id, i) for i in dict.fromkeys(draft_ids)]
    gone = MakingError("stale", "These prompts are out of date. Write them again and check them first.")
    if not drafts or any(d is None or d["status"] != outputs.DRAFT for d in drafts):
        raise gone
    if len({d["request_id"] for d in drafts}) != 1:
        raise gone
    request = _request(business_id, product_id, drafts[0]["request_id"])
    if request is None or any(_stale(request, d) for d in drafts):
        raise MakingError("stale", "These prompts are out of date: your choices changed. "
                                   "Write the prompts again and check them first.")

    try:
        credits.use(business_id, [{"output_id": d["id"], "kind": d["kind"], "units": _units(d)}
                                  for d in drafts])
    except credits.NotEnoughCredits as exc:
        raise MakingError("no_credits", str(exc)) from exc

    if request["status"] != listing_requests.MAKING:
        listing_requests.set_status(business_id, request["id"], request["status"], listing_requests.MAKING)
    queued = outputs.queue_drafts(business_id, request["id"], [d["id"] for d in drafts])
    if queued == 0:
        raise MakingError("busy", "These are already being made.")
    log.info("making %d piece(s) for %s/%s", queued, business_id, product_id)
    return progress(business_id, product_id)


# --- Advance ------------------------------------------------------------------------------------

def _maker_for(kind: str, name: str | None = None) -> Maker:
    for maker in makers.get_makers():
        if kind in maker.outputs and (name is None or maker.name == name):
            return maker
    raise makers.MakerUnavailable(f"no {name or ''} tool makes {kind} on this server")


def _keep(business_id: str, output: dict, made: makers.Made) -> dict:
    """Save a finished file with the product, and record it."""
    if made.data is None:                          # the dry run makes no file
        return outputs.update(business_id, output["id"], status=outputs.DONE, cost_usd=made.cost_usd,
                              error="dry run: no file was made")
    extension = EXTENSIONS.get(made.content_type or "", "bin")
    path = f"{business_id}/{output['product_id']}/generated/{output['id']}.{extension}"
    storage.upload(path, made.data, made.content_type or "application/octet-stream")
    if output["maker"] == "openai":                # its temporary copy (maker_openai.py)
        for leftover in (f"{output['maker_job_id']}.png", f"{output['maker_job_id']}.json"):
            try:
                storage.remove(leftover)
            except storage.StorageError as exc:
                log.warning("couldn't remove %s: %s", leftover, exc)
    return outputs.update(business_id, output["id"], status=outputs.DONE, storage_path=path,
                          content_type=made.content_type, cost_usd=made.cost_usd)


def _failed(business_id: str, output_id: str, error: str, cost_usd: float | None = None) -> dict:
    """A piece that couldn't be made: say why, and give its credits back."""
    credits.refund(business_id, output_id)
    return outputs.update(business_id, output_id, status=outputs.FAILED, error=error, cost_usd=cost_usd)


def _start(business_id: str, output: dict) -> dict:
    claimed = outputs.claim(business_id, output["id"])
    if claimed is None:
        return output                              # another server is starting it
    try:
        maker = _maker_for(claimed["kind"])
        job_id = maker.start(job_from_json(claimed["job"]))
    except Exception as exc:
        log.exception("starting %s failed", claimed["id"])
        return _failed(business_id, claimed["id"], f"it couldn't be started ({type(exc).__name__})")
    return outputs.update(business_id, claimed["id"], status=outputs.WORKING, maker=maker.name,
                          maker_job_id=job_id)


def _passing(exc: storage.StorageError) -> bool:
    """A storage failure worth trying again (no answer, too busy, its own problem), rather
    than a refusal that will happen every time (such as a file over the bucket's limit)."""
    return exc.status in (0, 408, 429) or exc.status >= 500


def _not_kept_words(exc: storage.StorageError, made: makers.Made) -> str:
    if "413" in str(exc) or "too large" in str(exc).lower():
        size = len(made.data or b"") / (1024 * 1024)
        return f"the finished file ({size:.1f} MB) was too big to save"
    return "the finished file couldn't be saved"


def _check(business_id: str, output: dict) -> dict:
    try:
        made = _maker_for(output["kind"], output["maker"]).check(output["maker_job_id"])
    except makers.MakerUnavailable as exc:
        return _failed(business_id, output["id"], str(exc))
    if made.status == makers.FAILED:
        return _failed(business_id, output["id"], made.error or "it couldn't be made", made.cost_usd)
    if made.status == makers.DONE:
        try:
            return _keep(business_id, output, made)
        except storage.StorageError as exc:
            if not _passing(exc):
                log.error("keeping %s refused: %s", output["id"], exc)
                return _failed(business_id, output["id"], _not_kept_words(exc, made), made.cost_usd)
            log.warning("keeping %s failed, trying again next time: %s", output["id"], exc)
    # Still being made (or its file not kept yet). Past the time limit, stop waiting.
    if (_elapsed(output) or 0) > give_up_after(output["kind"], output["job"].get("seconds")):
        log.warning("%s gave up after %s seconds", output["id"], _elapsed(output))
        return _failed(business_id, output["id"], "it took far longer than usual, so we stopped "
                                                   "waiting (your credits are back; try again)")
    return output


def _approved(business_id: str, product_id: str) -> list[dict]:
    """The product's approved requests (making or made), newest first."""
    return [r for r in listing_requests.list_for(business_id, product_id)
            if r["status"] in (listing_requests.MAKING, listing_requests.MADE)]


def advance(business_id: str, product_id: str) -> dict:
    """Move the product's making along one step, and return progress(). At most one piece
    is started per call, across all its requests being made."""
    started = False
    for request in _approved(business_id, product_id):
        if request["status"] != listing_requests.MAKING:
            continue
        rows = outputs.for_request(business_id, request["id"])
        for output in rows:
            # Starting takes at most the tool's own time limit (OpenAI's 4 minutes). Still
            # 'starting' well after that: the server stopped, or couldn't save the job.
            if output["status"] == outputs.STARTING and (_elapsed(output) or 0) > START_GIVE_UP_SECONDS:
                log.warning("%s stuck starting for %s seconds", output["id"], _elapsed(output))
                _failed(business_id, output["id"], "it couldn't be started properly, so we "
                                                   "stopped waiting (your credits are back; try again)")
        # Only queued ones: one 'starting' is in another server's hands right now.
        queued = [o for o in rows if o["status"] == outputs.QUEUED]
        if queued and not started:
            _start(business_id, queued[0])
            started = True
        for output in outputs.for_request(business_id, request["id"]):
            if output["status"] == outputs.WORKING:
                _check(business_id, output)
        if all(o["status"] in (*outputs.FINISHED, outputs.DRAFT)
               for o in outputs.for_request(business_id, request["id"])):
            listing_requests.set_status(business_id, request["id"], listing_requests.MAKING,
                                        listing_requests.MADE)
    return progress(business_id, product_id)


# --- What the page shows ----------------------------------------------------------------------

# Roughly how long making takes once started, in seconds: what the page's progress bar is
# based on, since neither tool reports progress. From real runs (5 Dec 2026): a picture 30 to
# 55 seconds; a 6-second reel about 75. The bar stops short of 100% until the file is in.
PICTURE_SECONDS = 40
REEL_SECONDS_PER_SECOND = 13


def expected_seconds(kind: str, seconds: int | None) -> int:
    return PICTURE_SECONDS if kind != "video" else max(60, (seconds or 6) * REEL_SECONDS_PER_SECOND)


# A piece still not finished this long after it started is given up on (a lost or stuck
# job, or a file that can't be kept), so the owner isn't left waiting at 95% for ever: it
# fails, its credits come back, and it can be made again. Far past the usual times above.
GIVE_UP_PICTURE_SECONDS = 6 * 60
GIVE_UP_REEL_SECONDS = 15 * 60
START_GIVE_UP_SECONDS = 5 * 60


def give_up_after(kind: str, seconds: int | None) -> int:
    if kind != "video":
        return GIVE_UP_PICTURE_SECONDS
    return max(GIVE_UP_REEL_SECONDS, 5 * expected_seconds(kind, seconds))


def _elapsed(output: dict) -> int | None:
    started = output.get("started_at")
    if started is None or output["status"] not in (outputs.STARTING, outputs.WORKING):
        return None
    if isinstance(started, str):
        started = datetime.fromisoformat(started)
    return max(0, int((datetime.now(timezone.utc) - started).total_seconds()))


def _shown(product_id: str, output: dict) -> dict:
    job = output["job"]
    return {
        "id": output["id"], "piece_id": output["piece_id"], "kind": output["kind"],
        "status": "working" if output["status"] in (outputs.QUEUED, outputs.STARTING) else output["status"],
        "url": (f"/api/products/{product_id}/outputs/{output['id']}/file"
                if output["storage_path"] else None),
        "error": output["error"], "aspect_ratio": job.get("aspect_ratio"),
        "seconds": job.get("seconds"), "scene": job.get("scene"), "change": job.get("change"),
        "prompt_by": output["prompt_by"],
        # For the progress bar: how long it has been making (None while waiting its turn),
        # and about how long it takes.
        "elapsed_seconds": _elapsed(output),
        "expected_seconds": expected_seconds(output["kind"], job.get("seconds")),
    }


def _draft_shown(request: dict, draft: dict) -> dict:
    job = draft["job"]
    return {
        "id": draft["id"], "request_id": request["id"], "piece_id": draft["piece_id"],
        "kind": draft["kind"], "aspect_ratio": job.get("aspect_ratio"), "seconds": job.get("seconds"),
        "scene": job.get("scene"), "prompt": job.get("prompt"), "change": job.get("change"),
        "prompt_by": draft["prompt_by"], "stale": _stale(request, draft), "credits": _units(draft),
    }


def _latest(business_id: str, product_id: str) -> dict | None:
    """The newest request that was approved (making or made)."""
    return next((r for r in listing_requests.list_for(business_id, product_id)
                 if r["status"] in (listing_requests.MAKING, listing_requests.MADE)), None)


def progress(business_id: str, product_id: str) -> dict:
    """What the Pictures and reel panel shows: {request: the approved request being made, or
    else the newest approved one, {id, status, choices} | None; outputs: every picture and
    reel made (or being made) for the product, newest plan first, not drafts; drafts: the
    prompts waiting for the owner's go-ahead, of the waiting request and of approved ones
    (written again, or not chosen yet); credits: credits.summary()}."""
    waiting, approved = _waiting(business_id, product_id), _approved(business_id, product_id)
    drafts, rows = [], []
    for r in filter(None, (waiting, *approved)):
        found = outputs.for_request(business_id, r["id"])
        drafts += [_draft_shown(r, o) for o in found if o["status"] == outputs.DRAFT]
        if r is not waiting:
            rows += [o for o in found if o["status"] != outputs.DRAFT]
    request = next((r for r in approved if r["status"] == listing_requests.MAKING), approved[0] if approved else None)
    return {
        "request": request and {"id": request["id"], "status": request["status"], "choices": request["choices"]},
        "outputs": [_shown(product_id, o) for o in rows],
        "drafts": drafts,
        "credits": credits.summary(business_id),
    }

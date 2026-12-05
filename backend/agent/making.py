"""Making what the owner approved: from the product's waiting listing request to finished
pictures and a reel, kept with the product.

    estimate(choices)   what making them would cost, roughly, shown before the owner approves
    make()              the owner approved: the final prompts are written (the AI, free on
                        Gemini; the rules without it), one output per piece is queued, and
                        the request becomes 'making'. Nothing is started yet.
    advance()           called whenever the page asks for progress: starts at most ONE queued
                        piece, checks every piece being made, keeps each finished file, and
                        marks the request 'made' when every piece has finished.

Why one start per call: OpenAI's picture call waits for the picture (about 15 seconds), and a
server function on Vercel has a time limit. One start, plus quick checks, keeps every request
short, and no worker is needed: the page asks every few seconds while anything is unfinished.
Two servers asking at once can't start a piece twice (outputs.claim).

Spending guards, in code: nothing is made without the owner's "Make them" (an API call made
by a signed-in person of the business, never by the agent), and make() is refused when the
estimate would take the business past AGENT_DAILY_SPEND_USD today.

Files are kept in figgo-files at <business>/<product>/generated/<output id>.<png|mp4>.
"""

from __future__ import annotations

import dataclasses
import logging

import config
import listing_requests
import photos
import products
import storage
from agent import flow, maker_openai, maker_runware, makers, outputs
from agent.makers import MakeJob, Maker
from agent.pieces import Piece, pieces_from

log = logging.getLogger(__name__)

EXTENSIONS = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp", "video/mp4": "mp4"}


class MakingError(Exception):
    """Why making couldn't start. `kind`: nothing_waiting, no_photo, over_budget, busy,
    not_configured. The message is safe to show the owner."""

    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind


# --- Cost ------------------------------------------------------------------------------------

def piece_estimate(piece: Piece) -> float:
    if piece.output == "video":
        return maker_runware.estimate_usd(piece.seconds)
    return maker_openai.ESTIMATE_USD


def estimate(choices: dict) -> float:
    """Roughly what making a request's pieces costs, in US dollars."""
    return round(sum(piece_estimate(p) for p in pieces_from(choices)), 2)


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


def make(business: dict, product_id: str) -> dict:
    """The owner approved making the product's waiting request. Returns progress() of it.
    Raises MakingError."""
    business_id = business["id"]
    request = _waiting(business_id, product_id)
    product = products.get(business_id, product_id)
    if request is None or product is None:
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

    cost = estimate(request["choices"])
    spent = outputs.spent_today(business_id)
    if spent + cost > config.AGENT_DAILY_SPEND_USD:
        raise MakingError("over_budget", (
            f"This would cost about ${cost:.2f}, and today's limit for making is "
            f"${config.AGENT_DAILY_SPEND_USD:.2f} (${spent:.2f} used). Try again tomorrow, "
            "or choose fewer pictures."))

    # Claimed first, so a double click can't make it twice.
    if listing_requests.set_status(business_id, request["id"], listing_requests.WAITING,
                                   listing_requests.MAKING) is None:
        raise MakingError("busy", "These are already being made.")
    try:
        main_photo = storage.download(paths[0])
        ready = flow.prepare(request["choices"], product, business, photos=paths,
                             photo_data=[main_photo], use_ai=True)
        outputs.add(business_id, product_id, request["id"], [{
            "piece_id": p.piece.id, "kind": p.job.output, "job": job_to_json(p.job),
            "prompt_by": p.final.written_by, "estimate_usd": piece_estimate(p.piece),
        } for p in ready])
    except BaseException:
        # Nothing was queued: the request goes back to waiting, so the owner can try again.
        listing_requests.set_status(business_id, request["id"], listing_requests.MAKING,
                                    listing_requests.WAITING)
        raise
    log.info("making %d piece(s) for %s/%s, about $%.2f", len(ready), business_id, product_id, cost)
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


def _start(business_id: str, output: dict) -> dict:
    claimed = outputs.claim(business_id, output["id"])
    if claimed is None:
        return output                              # another server is starting it
    try:
        maker = _maker_for(claimed["kind"])
        job_id = maker.start(job_from_json(claimed["job"]))
    except Exception as exc:
        log.exception("starting %s failed", claimed["id"])
        return outputs.update(business_id, claimed["id"], status=outputs.FAILED,
                              error=f"it couldn't be started ({type(exc).__name__})")
    return outputs.update(business_id, claimed["id"], status=outputs.WORKING, maker=maker.name,
                          maker_job_id=job_id)


def _check(business_id: str, output: dict) -> dict:
    try:
        made = _maker_for(output["kind"], output["maker"]).check(output["maker_job_id"])
    except makers.MakerUnavailable as exc:
        return outputs.update(business_id, output["id"], status=outputs.FAILED, error=str(exc))
    if made.status == makers.WORKING:
        return output
    if made.status == makers.FAILED:
        return outputs.update(business_id, output["id"], status=outputs.FAILED,
                              error=made.error or "it couldn't be made", cost_usd=made.cost_usd)
    try:
        return _keep(business_id, output, made)
    except storage.StorageError as exc:
        log.error("keeping %s failed: %s", output["id"], exc)
        return output                              # kept next time: the tool still has it


def _latest(business_id: str, product_id: str) -> dict | None:
    """The newest request that was approved (making or made)."""
    return next((r for r in listing_requests.list_for(business_id, product_id)
                 if r["status"] in (listing_requests.MAKING, listing_requests.MADE)), None)


def advance(business_id: str, product_id: str) -> dict:
    """Move the product's making along one step, and return progress()."""
    request = _latest(business_id, product_id)
    if request is None or request["status"] != listing_requests.MAKING:
        return progress(business_id, product_id)
    rows = outputs.for_request(business_id, request["id"])
    queued = [o for o in rows if o["status"] in (outputs.QUEUED, outputs.STARTING)]
    if queued:
        _start(business_id, queued[0])
    for output in outputs.for_request(business_id, request["id"]):
        if output["status"] == outputs.WORKING:
            _check(business_id, output)
    if all(o["status"] in outputs.FINISHED for o in outputs.for_request(business_id, request["id"])):
        listing_requests.set_status(business_id, request["id"], listing_requests.MAKING,
                                    listing_requests.MADE)
    return progress(business_id, product_id)


# --- What the page shows ----------------------------------------------------------------------

def _shown(product_id: str, output: dict) -> dict:
    return {
        "id": output["id"], "piece_id": output["piece_id"], "kind": output["kind"],
        "status": "working" if output["status"] in (outputs.QUEUED, outputs.STARTING) else output["status"],
        "url": (f"/api/products/{product_id}/outputs/{output['id']}/file"
                if output["storage_path"] else None),
        "error": output["error"], "cost_usd": output["cost_usd"],
        "aspect_ratio": output["job"].get("aspect_ratio"), "prompt_by": output["prompt_by"],
    }


def progress(business_id: str, product_id: str) -> dict:
    """The newest approved request and its outputs: {request: {id, status, choices} | None,
    outputs: [...], spent_usd}."""
    request = _latest(business_id, product_id)
    if request is None:
        return {"request": None, "outputs": [], "spent_usd": 0.0}
    rows = outputs.for_request(business_id, request["id"])
    return {
        "request": {"id": request["id"], "status": request["status"], "choices": request["choices"]},
        "outputs": [_shown(product_id, o) for o in rows],
        "spent_usd": round(sum(o["cost_usd"] or 0 for o in rows), 4),
    }

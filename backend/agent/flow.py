"""The whole request flow, from a saved listing request to started jobs.

    prepare(): for each piece the owner asked for
        pieces.want_for     what to search for
        search.find_prompts the top 5 prompts from the sheet
        final_prompt.compose the final prompt (the text AI, or the rules)
        -> a MakeJob
    start(): hand each job to the tool that makes its output (makers.py)

Nothing here stores anything or waits for a model. The next steps (a run record, a worker
that checks jobs until they're done, storing the files, checking each result) are in
docs/HANDOVER_IMAGE_VIDEO_TOOLS.md.
"""

from __future__ import annotations

import dataclasses

from collections.abc import Collection
from dataclasses import dataclass

from agent import sheet as sheets
from agent.final_prompt import FinalPrompt, compose
from agent.makers import MakeJob, Maker
from agent.pieces import Piece, pieces_from, want_for
from agent.search import TOP, Found, Index, Want, find_prompts


@dataclass(frozen=True)
class Prepared:
    piece: Piece
    want: Want
    found: list[Found]
    final: FinalPrompt
    job: MakeJob


_index: tuple[int, Index] | None = None


def default_index() -> Index:
    """The search index for the current prompt sheet, rebuilt when the sheet changes."""
    global _index
    current = sheets.current()
    if _index is None or _index[0] != id(current):
        _index = (id(current), Index(current))
    return _index[1]


def prepare(choices: dict, product: dict, business: dict, *, photos: list[str],
            photo_data: list[bytes] | None = None, index: Index | None = None,
            use_ai: bool = True, k: int = TOP, only: Collection[str] | None = None,
            change: str = "") -> list[Prepared]:
    """A ready job for every piece in `choices` (a saved listing request's choices).

    `photos` are the product's photos as storage paths, main first (the tools send them to
    the model). `photo_data` is the main photo's bytes, if at hand, so the text AI can see the
    product when it writes the scene. `only`: just these pieces (by id).
    `change`: what the owner wants different this time, added to the piece's note."""
    index = index or default_index()
    ready: list[Prepared] = []
    for piece in pieces_from(choices):
        if only is not None and piece.id not in only:
            continue
        if change.strip():
            piece = dataclasses.replace(piece, note=" ".join(filter(None, [piece.note, change.strip()])))
        want = want_for(piece, product, business)
        found = find_prompts(index, want, k=k)
        final = compose(piece, product, business, found, use_ai=use_ai, photos=photo_data)
        job = MakeJob(
            business_id=business["id"], product_id=product["id"], piece_id=piece.id,
            output=piece.output, prompt=final.prompt, aspect_ratio=piece.aspect_ratio,
            photos=tuple(photos), seconds=piece.seconds,
            video_input="reference" if piece.output == "video" else None,
            words=final.words, references=final.references)
        ready.append(Prepared(piece=piece, want=want, found=found, final=final, job=job))
    return ready


def start(ready: list[Prepared], makers: list[Maker]) -> dict[str, str]:
    """Start every job on the tool that makes its output. Returns {piece id: the tool's job
    id}. Raises LookupError, before starting anything, if no tool makes one of the outputs."""
    by_output = {}
    for maker in makers:
        for output in maker.outputs:
            by_output.setdefault(output, maker)
    missing = sorted({p.job.output for p in ready} - by_output.keys())
    if missing:
        raise LookupError(f"no tool makes {', '.join(missing)}")
    return {p.piece.id: by_output[p.job.output].start(p.job) for p in ready}

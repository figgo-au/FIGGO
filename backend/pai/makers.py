"""The image and video tools: what they are given and what they give back.

This is the contract between Pai and the tools that call the models (the team's choices,
docs/PAI_AGENT.md section 7: GPT Image 2.6 Sunburst for pictures, Seedance 2.5 for video).
The real tools are still to build: docs/HANDOVER_IMAGE_VIDEO_TOOLS.md says how. Until then,
DryRunMaker makes nothing and records what it was asked, like publishing/dryrun.py.

A tool starts a job and is asked about it later, because a picture takes seconds and a video
takes minutes:

    job_id = maker.start(job)          # send it to the model; returns the model's job id
    made = maker.check(job_id)         # "working", "done" (with the file) or "failed"

A tool never publishes, never saves to the database and never changes the prompt: it makes
the file and reports what it cost. Storing the file and the record is the caller's job.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Protocol

log = logging.getLogger(__name__)

WORKING, DONE, FAILED = "working", "done", "failed"


@dataclass(frozen=True)
class MakeJob:
    """Everything a tool needs to make one piece. Built by flow.prepare()."""
    business_id: str
    product_id: str
    piece_id: str                    # "profile", "instagram-1", "reel"...
    output: str                      # image or video
    prompt: str                      # final_prompt.FinalPrompt.prompt, sent exactly as it is
    aspect_ratio: str                # 1:1, 4:5 or 9:16
    photos: tuple[str, ...]          # the owner's photos: storage paths in figgo-files, main first
    seconds: int | None = None       # video: how long
    video_input: str | None = None   # video: "first_frame" (the main photo starts the video)
    words: tuple[str, ...] = ()      # the exact words it should show (for checking afterwards)
    references: tuple[str, ...] = () # the prompt sheet ids the prompt was written from


@dataclass(frozen=True)
class Made:
    """What a tool reports about a job."""
    status: str                      # WORKING, DONE or FAILED
    job_id: str                      # the model provider's id for the job
    model: str = ""                  # the exact model that made it
    data: bytes | None = None        # DONE: the file
    content_type: str = ""           # DONE: image/png, image/jpeg, video/mp4...
    cost_usd: float | None = None    # what it cost, as the provider reports it
    error: str = ""                  # FAILED: why, in plain words


class Maker(Protocol):
    """An image or video tool. `outputs` says which it makes."""
    name: str
    outputs: tuple[str, ...]

    def start(self, job: MakeJob) -> str: ...

    def check(self, job_id: str) -> Made: ...


@dataclass
class DryRunMaker:
    """Makes nothing: records each job and says it's done, with no file. The default until
    the real tools exist, so nothing can spend money by accident."""
    name: str = "dryrun"
    outputs: tuple[str, ...] = ("image", "video")
    jobs: list[MakeJob] = field(default_factory=list)

    def start(self, job: MakeJob) -> str:
        self.jobs.append(job)
        log.info("[dry run] would make %s %s for %s", job.output, job.piece_id, job.product_id)
        return f"dry-{len(self.jobs)}"

    def check(self, job_id: str) -> Made:
        return Made(status=DONE, job_id=job_id, model="dryrun")

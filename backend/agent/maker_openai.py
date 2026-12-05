"""Pictures through OpenAI's image models (GPT Image Flare): docs/HANDOVER_IMAGE_VIDEO_TOOLS.md.

The owner's main photo goes to OpenAI's edits endpoint as the reference image, with the
job's final prompt exactly as it is, at the size for the job's shape. Model and quality are
a setting (config.OPENAI_IMAGE_MODEL, default gpt-image-2.5-flare), so 2.6 Flare is a one-line
change. Quality is always medium (QUALITY).

**OpenAI answers synchronously.** Its image API has no job to check later: one call returns
the finished picture after some seconds. Since `check` may run on another server instance
(Vercel), `start` waits for the picture, keeps it in figgo-files under a temporary path,
and returns that path as the job id; `check` reads it back. Two files per job:

    <business>/<product>/generated/tmp/<id>.png     the picture
    <business>/<product>/generated/tmp/<id>.json    model, cost, type

The caller saves the picture where it belongs and may delete these. This is the one
exception to "a tool never saves anything" (handover, section 2), agreed 5 Dec 2026.

**Cost** is worked out from the token counts OpenAI reports (`usage`) at the model's listed
prices (PRICES; OpenAI's pricing page, 5 Dec 2026). A model not in PRICES reports no cost.

`_send` is the only network call in this file. Tests replace it.
"""

from __future__ import annotations

import base64
import json
import logging
import uuid

import httpx

import config
import storage
from agent.makers import DONE, FAILED, WORKING, Made, MakeJob, failed_job, failure_of

log = logging.getLogger(__name__)

URL = "https://api.openai.com/v1/images/edits"
TIMEOUT_SECONDS = 240.0              # a high-quality picture can take a while

# Each shape as a size the model accepts: both sides divisible by 16, ratio within 1:3 to
# 3:1, between about 0.65 and 8.3 million pixels (OpenAI's size rules for GPT Image 2.5).
SIZES = {"1:1": "1024x1024", "4:5": "1024x1280", "9:16": "864x1536"}

# US dollars per million tokens: text in, image in, image out (pricing page, 5 Dec 2026).
PRICES = {
    "gpt-image-2.5-flare": (5.00, 8.00, 30.00),
    "gpt-image-2.6-flare": (5.00, 8.00, 30.00),
}

# A rough price for one medium picture, shown to the owner before they approve a request.
# About 1,000 to 1,600 image tokens out and one photo in; the real cost comes from `usage`.
ESTIMATE_USD = 0.06

TMP = "generated/tmp"
QUALITY = "medium"                   # fixed: the team's choice for cost and look


def is_configured() -> bool:
    return bool(config.OPENAI_API_KEY)


def _send(method: str, url: str, **kwargs) -> httpx.Response:
    """The only network call in this file. Tests replace it."""
    return httpx.request(method, url, timeout=TIMEOUT_SECONDS,
                         headers={"Authorization": f"Bearer {config.OPENAI_API_KEY}"}, **kwargs)


def cost_usd(model: str, usage: dict | None) -> float | None:
    """What a call cost, from the tokens OpenAI reports. None if the model's price isn't
    known or OpenAI sent no counts."""
    price = PRICES.get(model)
    if price is None or not usage:
        return None
    text_in_rate, image_in_rate, image_out_rate = price
    details = usage.get("input_tokens_details") or {}
    image_in = int(details.get("image_tokens") or 0)
    text_in = int(details.get("text_tokens") or max(int(usage.get("input_tokens") or 0) - image_in, 0))
    out = int(usage.get("output_tokens") or 0)
    return round((text_in * text_in_rate + image_in * image_in_rate + out * image_out_rate)
                 / 1_000_000, 6)


def _refusal(response: httpx.Response) -> str:
    """OpenAI's answer to a failed call, in plain words."""
    try:
        error = (response.json() or {}).get("error") or {}
    except ValueError:
        error = {}
    code = str(error.get("code") or "")
    message = str(error.get("message") or "")[:200]
    status = response.status_code
    if code == "moderation_blocked" or "safety" in message.lower():
        return "OpenAI refused the prompt or the photo (its content rules)"
    if status in (401, 403):
        return "OpenAI refused the API key (or the organisation isn't verified for image models)"
    if status == 429:
        return f"OpenAI's rate or spending limit was reached ({code or 'rate limit'})"
    if status >= 500:
        return f"OpenAI had a problem on its side ({status})"
    return f"OpenAI refused the request ({status}{': ' + message if message else ''})"


def _paths(job_id: str) -> tuple[str, str]:
    return f"{job_id}.png", f"{job_id}.json"


class OpenAIImageMaker:
    name = "openai"
    outputs = ("image",)

    def start(self, job: MakeJob) -> str:
        if not is_configured():
            raise RuntimeError("OPENAI_API_KEY isn't set")
        if job.output != "image":
            return failed_job(f"the OpenAI tool makes pictures, not {job.output}")
        size = SIZES.get(job.aspect_ratio)
        if size is None:
            return failed_job(f"no picture size for the shape {job.aspect_ratio}")
        if not job.photos:
            return failed_job("the product has no photo to start from")

        photo = storage.download(job.photos[0])
        model = config.OPENAI_IMAGE_MODEL
        try:
            response = _send("POST", URL,
                             data={"model": model, "prompt": job.prompt, "size": size,
                                   "quality": QUALITY, "n": "1",
                                   "output_format": "png"},
                             files=[("image[]", ("product.jpg", photo, "image/jpeg"))])
        except httpx.TimeoutException:
            return failed_job("OpenAI took too long to answer")
        except httpx.HTTPError as exc:
            log.warning("OpenAI picture for %s/%s: network error %s", job.product_id,
                        job.piece_id, type(exc).__name__)
            return failed_job("OpenAI couldn't be reached")

        if response.status_code >= 400:
            reason = _refusal(response)
            log.warning("OpenAI picture for %s/%s refused: %s", job.product_id, job.piece_id, reason)
            return failed_job(reason)
        try:
            body = response.json()
            picture = base64.b64decode(body["data"][0]["b64_json"])
        except (ValueError, KeyError, IndexError, TypeError):
            return failed_job("OpenAI's answer had no picture in it")

        job_id = f"{job.business_id}/{job.product_id}/{TMP}/{uuid.uuid4()}"
        picture_path, about_path = _paths(job_id)
        about = {"model": body.get("model") or model, "content_type": "image/png",
                 "cost_usd": cost_usd(model, body.get("usage"))}
        storage.upload(picture_path, picture, "image/png")
        storage.upload(about_path, json.dumps(about).encode(), "application/json")
        log.info("OpenAI picture made for %s/%s: %s ($%s)", job.product_id, job.piece_id,
                 job_id, about["cost_usd"])
        return job_id

    def check(self, job_id: str) -> Made:
        reason = failure_of(job_id)
        if reason is not None:
            return Made(status=FAILED, job_id=job_id, error=reason)
        picture_path, about_path = _paths(job_id)
        try:
            about = json.loads(storage.download(about_path))
            picture = storage.download(picture_path)
        except storage.StorageError as exc:
            if exc.status in (0, 429) or exc.status >= 500:
                return Made(status=WORKING, job_id=job_id)    # storage hiccup: ask again later
            return Made(status=FAILED, job_id=job_id, error="the finished picture couldn't be found")
        return Made(status=DONE, job_id=job_id, model=about.get("model", ""), data=picture,
                    content_type=about.get("content_type", "image/png"),
                    cost_usd=about.get("cost_usd"))

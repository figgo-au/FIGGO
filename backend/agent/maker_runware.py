"""The product reel through Runware, with Seedance 2.5 Flash: docs/HANDOVER_IMAGE_VIDEO_TOOLS.md.

Runware's video jobs are asynchronous, which fits the Maker contract as it is:

    start   one videoInference task, deliveryMethod "async": returns at once; our own
            task UUID is the job id
    check   one getResponse task for that UUID: processing, success (with the video's
            address and its cost in US dollars), or an error

The owner's photos (main first, up to 10) go as **reference images**: they show the model
the real product, and the prompt names them (@Image1 is the main photo). The reel is always
720p, at the exact size for its shape (720x1280 for 9:16).

Sound is on. The prompt asks for ambient sound and music only, no speech (final_prompt.SOUND).
Price (Runware's model page, 5 Dec 2026): about $0.152 a second at 720p, so a 6-second reel is
about $0.91; Runware's docs show no extra charge for sound. The cost reported is Runware's own.

`_send` is the only network call in this file. Tests replace it.
"""

from __future__ import annotations

import base64
import logging
import uuid

import httpx

import config
import storage
from agent.makers import DONE, FAILED, WORKING, Made, MakeJob, failed_job, failure_of

log = logging.getLogger(__name__)

URL = "https://api.runware.ai/v1"
MODEL = "bytedance:seedance@2.5-flash"
TIMEOUT_SECONDS = 60.0
DEFAULT_SECONDS = 6
MIN_SECONDS, MAX_SECONDS = 4, 30                    # what Seedance 2.5 Flash accepts
MAX_REFERENCES = 10                                  # Seedance takes 1 to 10 reference images
# Each shape at Seedance's 720p size for it. 4:5 isn't one of Seedance's sizes.
SIZES = {"9:16": (720, 1280), "1:1": (960, 960), "16:9": (1280, 720)}
PRICE_PER_SECOND_USD = 0.15246                       # 720p, Runware's model page, 5 Dec 2026


def estimate_usd(seconds: int | None) -> float:
    """A reel's price before it's made, shown to the owner before they approve a request."""
    return round((seconds or DEFAULT_SECONDS) * PRICE_PER_SECOND_USD, 2)


def is_configured() -> bool:
    return bool(config.RUNWARE_API_KEY)


def _send(method: str, url: str, **kwargs) -> httpx.Response:
    """The only network call in this file. Tests replace it. Runware's own address gets the
    key; the finished video's address (a plain download) doesn't."""
    headers = {"Authorization": f"Bearer {config.RUNWARE_API_KEY}"} if url == URL else {}
    return httpx.request(method, url, timeout=TIMEOUT_SECONDS, headers=headers, **kwargs)


def _data_uri(path: str, data: bytes) -> str:
    """A photo as a data URI. Product photos are stored as JPEG; PNG and WebP are named so."""
    kind = {"png": "png", "webp": "webp"}.get(path.rsplit(".", 1)[-1].lower(), "jpeg")
    return f"data:image/{kind};base64," + base64.b64encode(data).decode()


def _post(tasks: list[dict]) -> httpx.Response:
    return _send("POST", URL, json=tasks)


def _error_text(error: dict) -> str:
    """One of Runware's errors, in plain words."""
    code = str(error.get("code") or "")
    message = str(error.get("message") or "")[:200]
    if code in ("sensitiveContentDetected", "invalidProviderContent"):
        # ByteDance says why in responseContent ("the output audio may be related to
        # copyright restrictions"): kept, without its request id, so a refusal can be fixed.
        why = str(error.get("responseContent") or "").split(" Request id")[0].strip()[:200]
        return ("the video model refused the prompt, the photo or its own output (its content "
                "rules)" + (f": {why}" if why else ""))
    if code in ("invalidApiKey", "http401", "http403"):
        return "Runware refused the API key"
    if code in ("insufficientCredits", "http402") or "balance" in message.lower():
        return "the Runware account has no credit left"
    if code.startswith("timeout"):
        return "the video model took too long and gave up"
    return f"Runware refused the job ({code or 'error'}{': ' + message if message else ''})"


def _for_task(body: dict, task_uuid: str) -> tuple[dict | None, dict | None]:
    """This task's entry in Runware's answer, and its error if it has one."""
    found = next((d for d in body.get("data") or [] if d.get("taskUUID") == task_uuid), None)
    error = next((e for e in body.get("errors") or [] if e.get("taskUUID") in (task_uuid, None)), None)
    return found, error


class RunwareVideoMaker:
    name = "runware"
    outputs = ("video",)

    def start(self, job: MakeJob) -> str:
        if not is_configured():
            raise RuntimeError("RUNWARE_API_KEY isn't set")
        if job.output != "video":
            return failed_job(f"the Runware tool makes videos, not {job.output}")
        if job.aspect_ratio not in SIZES:
            return failed_job(f"no video shape for {job.aspect_ratio} "
                              f"(Seedance makes {', '.join(SIZES)})")
        seconds = job.seconds or DEFAULT_SECONDS
        if not MIN_SECONDS <= seconds <= MAX_SECONDS:
            return failed_job(f"Seedance makes {MIN_SECONDS} to {MAX_SECONDS} seconds, not {seconds}")
        if not job.photos:
            return failed_job("the product has no photo for the reel")

        references = [_data_uri(path, storage.download(path)) for path in job.photos[:MAX_REFERENCES]]
        width, height = SIZES[job.aspect_ratio]
        task_uuid = str(uuid.uuid4())
        task = {
            "taskType": "videoInference", "taskUUID": task_uuid, "model": MODEL,
            "positivePrompt": job.prompt, "duration": seconds,
            "width": width, "height": height,          # 720p at the exact shape
            "inputs": {"referenceImages": references},
            "settings": {"operation": "reference", "audio": True},
            "outputType": "URL", "outputFormat": "MP4",
            "deliveryMethod": "async", "includeCost": True,
        }
        try:
            response = _post([task])
        except httpx.TimeoutException:
            return failed_job("Runware took too long to answer")
        except httpx.HTTPError as exc:
            log.warning("Runware reel for %s/%s: network error %s", job.product_id,
                        job.piece_id, type(exc).__name__)
            return failed_job("Runware couldn't be reached")
        try:
            body = response.json()
        except ValueError:
            body = {}
        _, error = _for_task(body, task_uuid)
        if response.status_code >= 400 or error:
            reason = _error_text(error or {"code": f"http{response.status_code}"})
            log.warning("Runware reel for %s/%s refused: %s", job.product_id, job.piece_id, reason)
            return failed_job(reason)
        log.info("Runware reel started for %s/%s: %s", job.product_id, job.piece_id, task_uuid)
        return task_uuid

    def check(self, job_id: str) -> Made:
        reason = failure_of(job_id)
        if reason is not None:
            return Made(status=FAILED, job_id=job_id, error=reason)
        try:
            response = _post([{"taskType": "getResponse", "taskUUID": job_id}])
            body = response.json()
        except (httpx.HTTPError, ValueError) as exc:
            # Asking failed, not the job: it's still being made (and paid for). Ask again later.
            log.warning("Runware check of %s failed: %s", job_id, type(exc).__name__)
            return Made(status=WORKING, job_id=job_id)
        if response.status_code == 429 or response.status_code >= 500:
            return Made(status=WORKING, job_id=job_id)

        found, error = _for_task(body, job_id)
        if error:
            return Made(status=FAILED, job_id=job_id, model=MODEL, error=_error_text(error))
        if response.status_code >= 400:
            return Made(status=FAILED, job_id=job_id, model=MODEL,
                        error=_error_text({"code": f"http{response.status_code}"}))
        if not found or found.get("status") == "processing":
            return Made(status=WORKING, job_id=job_id, model=MODEL)
        if found.get("status") != "success" or not found.get("videoURL"):
            return Made(status=FAILED, job_id=job_id, model=MODEL,
                        error=f"Runware ended the job without a video ({found.get('status')})")

        try:
            video = _send("GET", found["videoURL"])
        except httpx.HTTPError:
            return Made(status=WORKING, job_id=job_id, model=MODEL)   # made; fetch it next time
        if video.status_code >= 400:
            return Made(status=FAILED, job_id=job_id, model=MODEL,
                        error="the finished video couldn't be downloaded (its link may have expired)")
        cost = found.get("cost")
        return Made(status=DONE, job_id=job_id, model=MODEL, data=video.content,
                    content_type="video/mp4", cost_usd=float(cost) if cost is not None else None)

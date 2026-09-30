"""An AI-generated background image -- the one part of a post's picture that costs money
and needs a real creative decision, kept separate on purpose from media/compositor.py's
deterministic text/branding pass. See that module's docstring for why the split matters:
it's what makes "keep the photo, just move the logo" a free, instant recompose instead of
another paid generation.

Off by default. Without GEMINI_API_KEY configured, generate_background() returns None and
callers fall back to the flat-colour placeholder card -- the same graceful-degrades-to-off
shape as publishing/dryrun.py standing in for a real publisher when ZERNIO_API_KEY is unset.
Once a key exists, this calls Google's Imagen model over its plain REST endpoint (httpx, no
new SDK dependency, matching how publishing/zernio.py calls out).

**Not yet verified against the real API.** This project has never had a working
GEMINI_API_KEY to test with. The request/response shape below matches Google's documented
Imagen REST contract, and the plumbing around it -- config, the tool that calls it, the
compositor handoff, the real-photo-required guard -- is exercised end to end against a fake
HTTP server (tests/test_media_generator.py) and passes. What that can't prove is that
Google's API actually accepts this exact request today. Run one real generation and look at
the image it returns before this is trusted in front of a customer.
"""

from __future__ import annotations

import base64
import io
import logging

import httpx
from PIL import Image, UnidentifiedImageError

import config

log = logging.getLogger(__name__)

_BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GenerationError(Exception):
    """The provider was reachable but declined or failed. Safe to log; the message may
    quote the provider's own text, so a caller decides whether it's fit for a customer."""


def is_enabled() -> bool:
    return bool(config.GEMINI_API_KEY)


def generate_background(brief: str, *, http: httpx.Client | None = None) -> Image.Image | None:
    """One AI-generated image for `brief`, or None if image generation isn't configured at
    all -- the normal, expected state until a key is added, not an error.

    Raises GenerationError if it's configured but the call itself fails, so a caller can
    decide whether that's worth surfacing to the customer or worth quietly falling back to
    the placeholder for this one post.
    """
    if not is_enabled():
        return None

    client = http or httpx.Client(timeout=60.0)
    url = f"{_BASE_URL}/models/{config.GEMINI_IMAGE_MODEL}:predict"
    body = {
        "instances": [{"prompt": brief}],
        # 4:5 up front so the provider's own crop, not ours, picks what stays in frame --
        # media/rules.normalize() still runs on whatever comes back, so an unexpected
        # shape is never trusted either way.
        "parameters": {"sampleCount": 1, "aspectRatio": "4:5"},
    }
    try:
        resp = client.post(url, json=body, params={"key": config.GEMINI_API_KEY})
    except httpx.HTTPError as exc:
        raise GenerationError(f"couldn't reach the image model: {exc}") from exc

    if resp.status_code != 200:
        raise GenerationError(f"image model returned HTTP {resp.status_code}: {resp.text[:300]}")

    try:
        data = resp.json()
    except ValueError as exc:
        raise GenerationError(f"image model returned a non-JSON response: {resp.text[:300]}") from exc

    predictions = data.get("predictions") or []
    if not predictions or "bytesBase64Encoded" not in predictions[0]:
        raise GenerationError(f"image model returned no image: {str(data)[:300]}")

    try:
        image_bytes = base64.b64decode(predictions[0]["bytesBase64Encoded"])
        return Image.open(io.BytesIO(image_bytes))
    except (ValueError, UnidentifiedImageError) as exc:
        raise GenerationError(f"image model's response wasn't a decodable image: {exc}") from exc

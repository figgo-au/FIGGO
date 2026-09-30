"""An AI-generated background image -- the one part of a post's picture that costs money
and needs a real creative decision, kept separate on purpose from media/compositor.py's
deterministic text/branding pass. See that module's docstring for why the split matters:
it's what makes "keep the photo, just move the logo" a free, instant recompose instead of
another paid generation.

Off by default. Without GEMINI_API_KEY configured, generate_background() returns None and
callers fall back to the flat-colour placeholder card -- the same graceful-degrades-to-off
shape as publishing/dryrun.py standing in for a real publisher when ZERNIO_API_KEY is unset.
Once a key exists, this calls one of Gemini's native image-generation models (the
`gemini-*-image` family, e.g. `gemini-3.1-flash-image`) over its plain REST endpoint (httpx,
no new SDK dependency, matching how publishing/zernio.py calls out). This is Gemini's
`generateContent` contract, not Imagen's separate Vertex-style `:predict` endpoint -- the
two are easy to conflate and take a different request/response shape; confirmed by listing
this project's actual available models rather than assumed.

**Verified against the real API** (2026-09-30): a live call with the account's real
GEMINI_API_KEY returned a genuine decodable image. The exact model name is read from
config.GEMINI_IMAGE_MODEL, since Google's available model names shift over time and differ
per account/key -- if this ever 404s again, list models at
GET https://generativelanguage.googleapis.com/v1beta/models?key=... and pick a current
`*-image` one.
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
    url = f"{_BASE_URL}/models/{config.GEMINI_IMAGE_MODEL}:generateContent"
    # 4:5 asked for directly in the prompt -- these models don't take a separate aspect-
    # ratio parameter the way Imagen's :predict endpoint does. media/rules.normalize()
    # still runs on whatever comes back either way, so an unexpected shape is never trusted.
    body = {"contents": [{"parts": [{"text": f"{brief}. Vertical 4:5 portrait image."}]}]}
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

    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    image_b64 = next((p["inlineData"]["data"] for p in parts if "inlineData" in p), None)
    if image_b64 is None:
        raise GenerationError(f"image model returned no image: {str(data)[:300]}")

    try:
        image_bytes = base64.b64decode(image_b64)
        return Image.open(io.BytesIO(image_bytes))
    except (ValueError, UnidentifiedImageError) as exc:
        raise GenerationError(f"image model's response wasn't a decodable image: {exc}") from exc

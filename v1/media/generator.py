"""An AI-generated background image -- the one part of a post's picture that costs money
and needs a real creative decision, kept separate on purpose from media/compositor.py's
deterministic text/branding pass. See that module's docstring for why the split matters:
it's what makes "keep the photo, just move the logo" a free, instant recompose instead of
another paid generation.

Off until a key exists. With no provider configured, generate_background() returns None and
callers keep the designed text card -- the same graceful-degrades-to-off shape as
publishing/dryrun.py standing in for a real publisher when ZERNIO_API_KEY is unset.

Two providers, one function, chosen by config (OpenAI wins if both keys are set;
IMAGE_PROVIDER overrides). Both are called over plain REST with httpx -- no SDK dependency
added for one endpoint each, matching how publishing/zernio.py calls out.

- **Gemini** (`gemini-*-image` models, Gemini's `generateContent` contract -- not Imagen's
  separate `:predict` endpoint, which this account doesn't have; confirmed by listing the
  account's real models). Verified live on 2026-09-30 only as far as Google accepting the
  request and rejecting it on quota: the project behind the key had zero quota
  (`quota_limit_value: "0"`, billing not enabled), so no real image has come back yet.
- **OpenAI** (`/v1/images/generations`, `gpt-image-1` by default). Verified live on
  2026-09-30: a real 1024x1536 RGB image back in ~27s at quality "medium", and it composed
  cleanly under a headline. This is the provider actually in use.

Both are tested end to end against fake HTTP servers (tests/test_media_generator.py).
"""

from __future__ import annotations

import base64
import io
import logging
import re
import time

import httpx
from PIL import Image, UnidentifiedImageError

import config

log = logging.getLogger(__name__)

_GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
_OPENAI_URL = "https://api.openai.com/v1"


class GenerationError(Exception):
    """The provider was reachable but declined or failed. Safe to log; the message may
    quote the provider's own text, so a caller decides whether it's fit for a customer."""


def provider() -> str | None:
    """Which provider will be used, or None if image generation is off."""
    forced = config.IMAGE_PROVIDER.strip().lower()
    if forced == "openai" and config.OPENAI_API_KEY:
        return "openai"
    if forced == "gemini" and config.GEMINI_API_KEY:
        return "gemini"
    if config.OPENAI_API_KEY:
        return "openai"
    if config.GEMINI_API_KEY:
        return "gemini"
    return None


def is_enabled() -> bool:
    return provider() is not None


# The house style every generated background shares. The compositor draws the headline,
# business name and date on top, so the image itself must carry no text of its own; and a
# realistic face presented as "our team" would be a person who doesn't exist.
# Seen live: briefs the agent writes as notes to the owner ("your own team photo...", "the
# shopfront with contact details") got posed, invented staff and a fake phone number and
# email painted onto a sign. "No faces" alone didn't stop that, so the substitution is spelled
# out: when a brief asks for the business's people or details, picture the place instead.
_STYLE = ("Photorealistic, natural light, Australian setting, suitable as the background of "
          "an Instagram post. Vertical 4:5 composition. No text anywhere in the image: no "
          "words, letters, numbers, signs, shopfront names, phone numbers, email addresses, "
          "logos or watermarks. If the description asks for a business's staff, team, agents, "
          "office or contact details, show the place instead -- the street, the rooms, the "
          "neighbourhood -- never invented people standing in for a real business's staff. "
          "Any people are incidental: small in the frame, at a distance or from behind, never "
          "posing and never identifiable.")


def prompt_for(brief: str) -> str:
    """Turn a post's image_brief into a generation prompt.

    The campaign agent writes briefs as notes to the owner ("Your own photo of a terrace
    row..."), because its instructions prefer the customer's real photos. That framing is
    stripped here -- the subject is what matters to an image model.
    """
    text = " ".join((brief or "").split())
    text = re.sub(r"^(your own|use your own|a real)\s+", "", text, flags=re.I)
    return f"{text.rstrip('.')}. {_STYLE}" if text else _STYLE


def lifestyle_prompt(suburb: str, state: str = "") -> str:
    """For a listing-type post with no uploaded photo: the neighbourhood, never the house.
    An AI image standing in for a specific real property would mislead a buyer; the suburb's
    streets and cafés don't."""
    place = ", ".join(x for x in (suburb, state) if x) or "an inner-city Australian suburb"
    return (f"A lifestyle photograph of {place}: tree-lined streets, local cafés, parks or "
            f"water. A neighbourhood scene only -- not a specific house or property. {_STYLE}")


def generate_background(brief: str, *, http: httpx.Client | None = None,
                        raw_prompt: bool = False) -> Image.Image | None:
    """One AI-generated image, or None if image generation isn't configured at all -- the
    normal, expected state until a key is added, not an error.

    `brief` goes through prompt_for() unless `raw_prompt` is set (callers that already built
    a full prompt, e.g. lifestyle_prompt()). Raises GenerationError if a provider is
    configured but the call fails, so a caller can decide whether to surface it or keep the
    text card for this one post.
    """
    which = provider()
    if which is None:
        return None
    prompt = brief if raw_prompt else prompt_for(brief)
    client = http or httpx.Client(timeout=120.0)
    if which == "openai":
        return _openai(prompt, client)
    return _gemini(prompt, client)


# Rate limits are the normal case, not an edge case: the OpenAI account in use allows 5
# images a minute, and one saved campaign asks for up to 14. A 429 is retried after the wait
# the provider asks for, so a post lands a little later instead of falling back to its card.
RATE_LIMIT_RETRIES = 6
_MAX_WAIT = 30.0
_sleep = time.sleep   # tests stub this


def _retry_after(resp: httpx.Response) -> float:
    """Seconds to wait before retrying a 429: the Retry-After header, else the "try again in
    12s" / "in 850ms" that OpenAI writes into the message, else 15s."""
    try:
        return min(_MAX_WAIT, float(resp.headers["retry-after"]) + 1)
    except (KeyError, ValueError):
        pass
    m = re.search(r"try again in ([\d.]+)\s*(ms|s)\b", resp.text)
    if m:
        seconds = float(m.group(1)) / (1000 if m.group(2) == "ms" else 1)
        return min(_MAX_WAIT, seconds + 1)
    return 15.0


def _post(client: httpx.Client, url: str, **kw) -> dict:
    for attempt in range(RATE_LIMIT_RETRIES + 1):
        try:
            resp = client.post(url, **kw)
        except httpx.HTTPError as exc:
            raise GenerationError(f"couldn't reach the image model: {exc}") from exc
        if resp.status_code != 429 or attempt == RATE_LIMIT_RETRIES:
            break
        wait = _retry_after(resp)
        log.info("image model rate-limited; retrying in %.0fs", wait)
        _sleep(wait)
    if resp.status_code != 200:
        raise GenerationError(f"image model returned HTTP {resp.status_code}: {resp.text[:300]}")
    try:
        return resp.json()
    except ValueError as exc:
        raise GenerationError(f"image model returned a non-JSON response: {resp.text[:300]}") from exc


def _decode(image_b64: str | None, data) -> Image.Image:
    if not image_b64:
        raise GenerationError(f"image model returned no image: {str(data)[:300]}")
    try:
        img = Image.open(io.BytesIO(base64.b64decode(image_b64)))
        img.load()
        return img
    except (ValueError, OSError, UnidentifiedImageError) as exc:
        raise GenerationError(f"image model's response wasn't a decodable image: {exc}") from exc


def _gemini(prompt: str, client: httpx.Client) -> Image.Image:
    data = _post(client, f"{_GEMINI_URL}/models/{config.GEMINI_IMAGE_MODEL}:generateContent",
                 json={"contents": [{"parts": [{"text": prompt}]}]},
                 params={"key": config.GEMINI_API_KEY})
    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    return _decode(next((p["inlineData"]["data"] for p in parts if "inlineData" in p), None), data)


def _openai(prompt: str, client: httpx.Client) -> Image.Image:
    # gpt-image-1 always answers in base64 (it takes no response_format parameter), and
    # 1024x1536 is its portrait size; media/rules.normalize() crops that to 4:5 afterwards.
    data = _post(client, f"{_OPENAI_URL}/images/generations",
                 json={"model": config.OPENAI_IMAGE_MODEL, "prompt": prompt,
                       "size": "1024x1536", "quality": "medium", "n": 1},
                 headers={"Authorization": f"Bearer {config.OPENAI_API_KEY}"})
    return _decode(((data.get("data") or [{}])[0]).get("b64_json"), data)

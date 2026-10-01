"""An AI-generated background image -- the one part of a post's picture that costs money
and needs a real creative decision, kept separate on purpose from media/compositor.py's
deterministic type and branding. "Keep the photo, just change the headline" is a free,
instant recompose, never another paid generation.

Off until a key exists. With no provider configured, generate() returns None and the post
stays a brand graphic -- the same graceful-degrades-to-off shape as publishing/dryrun.py.

What goes to the model (playbook section 8 and Appendix A): a fixed house prompt -- premium,
believable, Australian, no text or signage of any kind, no identifiable or representative
people, nothing implying a specific real property or place -- then the post's own
machine-facing scene (`image_prompt`, written by the agent, never the owner-facing note),
then a composition hint for where its layout will set the headline. Which posts may have an
AI image at all is decided before this module is ever called: campaigns/creative.py.

Two providers, one function, chosen by config (OpenAI wins if both keys are set;
IMAGE_PROVIDER overrides), both over plain REST with httpx.

- **OpenAI** (`/v1/images/generations`). gpt-image-2.5-flare by default -- OpenAI's fast
  everyday model, the playbook's primary pick, on this account's model list since
  2026-09-08. The 2.x models take custom sizes (multiples of 16), so posts come back at
  native 4:5 (1088x1360) instead of being cropped out of 2:3 -- which used to cut off the
  very space left for the headline. Earlier models get 1024x1536 and are cropped.
- **Gemini** (`generateContent`, `gemini-*-image`). Wired and tested against fakes; the
  Google project behind the current key has zero image quota, so it is a fallback only.

Rate limits are the normal case: the OpenAI account allows 5 images a minute. A 429 is
retried after the wait the provider asks for.
"""

from __future__ import annotations

import base64
import io
import logging
import re
import time
from dataclasses import dataclass, field

import httpx
from PIL import Image, UnidentifiedImageError

import config

log = logging.getLogger(__name__)

_GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta"
_OPENAI_URL = "https://api.openai.com/v1"

NATIVE_SIZE = "1088x1360"     # 4:5 in multiples of 16; normalised to 1080x1350 afterwards
LEGACY_SIZE = "1024x1536"


class GenerationError(Exception):
    """The provider was reachable but declined or failed. Safe to log; the message may
    quote the provider's own text, so a caller decides whether it's fit for a customer."""


@dataclass
class Generated:
    image: Image.Image
    provider: str
    model: str
    seconds: float
    usage: dict = field(default_factory=dict)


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


def model_name() -> str:
    return config.OPENAI_IMAGE_MODEL if provider() == "openai" else config.GEMINI_IMAGE_MODEL


# --- prompts ---------------------------------------------------------------------------------


def house_prompt(industry: str = "real_estate") -> str:
    """The fixed layer every generation starts with (playbook Appendix A), adapted so a cafe
    gets editorial food photography rather than a property magazine."""
    if industry == "real_estate":
        subject = "an Australian real-estate social-media campaign"
        look = "sophisticated property-magazine photography"
        facts = "a specific property, agency, address, phone number, staff member, client or seller"
    else:
        from business.profile import industry_label
        subject = f"an Australian {industry_label(industry)}'s social-media campaign"
        look = "sophisticated editorial lifestyle photography"
        facts = "a specific business, product, address, phone number, staff member or customer"
    return (
        f"Create a premium editorial image for {subject}. Treat the request as visual art "
        f"direction, not as an advertisement. Do not invent factual details about {facts}. "
        "Use realistic Australian architecture, materials, light and landscape. Aim for "
        f"{look}: natural light, a restrained colour grade, subtle real-world imperfections, "
        "premium but believable. Vertical 4:5 composition. Unless the scene explicitly calls "
        "for incidental people, include no people; never create an identifiable person, and "
        "never people presented as a business's staff, agents, clients or customers -- any "
        "incidental people are small, distant or seen from behind. Never include words, "
        "letters, numbers, signs, shopfront names, street signs, addresses, phone numbers, "
        "email addresses, logos or watermarks anywhere in the image. Do not make the image "
        "imply that a specific named property or an exact real local scene is being shown."
    )


def build_prompt(scene: str, *, industry: str = "real_estate", composition: str = "",
                 feedback: str = "") -> str:
    """House prompt, then this post's scene, then where the type will go -- and, on a retry,
    what was wrong with the last attempt."""
    parts = [house_prompt(industry), f"Scene: {' '.join(scene.split()).rstrip('.')}."]
    if composition:
        parts.append(f"Composition: {composition}")
    if feedback:
        parts.append(f"A previous attempt was rejected because: {feedback} Avoid that.")
    return "\n\n".join(parts)


# Kept for briefs written before the creative spec existed: they were notes to the owner
# ("Your own photo of a terrace row...") and that framing is stripped before use.
_STYLE = house_prompt()


def prompt_for(brief: str) -> str:
    text = " ".join((brief or "").split())
    text = re.sub(r"^(your own|use your own|a real)\s+", "", text, flags=re.I)
    return build_prompt(text) if text else _STYLE


# --- generation ------------------------------------------------------------------------------


def generate(prompt: str, *, http: httpx.Client | None = None) -> Generated | None:
    """One AI-generated image for a complete prompt (see build_prompt), or None if image
    generation isn't configured at all -- the normal state until a key is added, not an
    error. Raises GenerationError if a provider is configured but the call fails."""
    which = provider()
    if which is None:
        return None
    client = http or httpx.Client(timeout=180.0)
    started = time.monotonic()
    if which == "openai":
        img, usage = _openai(prompt, client)
    else:
        img, usage = _gemini(prompt, client)
    return Generated(image=img, provider=which, model=model_name(),
                     seconds=round(time.monotonic() - started, 1), usage=usage)


def generate_background(brief: str, *, http: httpx.Client | None = None,
                        raw_prompt: bool = False) -> Image.Image | None:
    """The image alone, for callers that don't need provenance. `brief` goes through
    prompt_for() unless `raw_prompt` is set."""
    result = generate(brief if raw_prompt else prompt_for(brief), http=http)
    return result.image if result else None


# Rate limits are the normal case, not an edge case: the OpenAI account in use allows 5
# images a minute, and one saved campaign can ask for several at once. A 429 is retried
# after the wait the provider asks for, so a post lands a little later instead of falling
# back to its graphic.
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


def _gemini(prompt: str, client: httpx.Client) -> tuple[Image.Image, dict]:
    data = _post(client, f"{_GEMINI_URL}/models/{config.GEMINI_IMAGE_MODEL}:generateContent",
                 json={"contents": [{"parts": [{"text": prompt}]}]},
                 params={"key": config.GEMINI_API_KEY})
    parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
    img = _decode(next((p["inlineData"]["data"] for p in parts if "inlineData" in p), None), data)
    return img, data.get("usageMetadata") or {}


def _openai(prompt: str, client: httpx.Client) -> tuple[Image.Image, dict]:
    model = config.OPENAI_IMAGE_MODEL
    # The GPT Image models answer in base64 (they take no response_format). JPEG comes back
    # faster than PNG, per OpenAI's own guide, and gets re-encoded by the compositor anyway.
    body = {"model": model, "prompt": prompt, "n": 1,
            "size": NATIVE_SIZE if model.startswith("gpt-image-2") else LEGACY_SIZE,
            "quality": config.OPENAI_IMAGE_QUALITY,
            "output_format": "jpeg"}
    data = _post(client, f"{_OPENAI_URL}/images/generations", json=body,
                 headers={"Authorization": f"Bearer {config.OPENAI_API_KEY}"})
    img = _decode(((data.get("data") or [{}])[0]).get("b64_json"), data)
    return img, data.get("usage") or {}

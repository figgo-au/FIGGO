"""A vision check on every AI-generated image before it is used (playbook section 19).

The house prompt asks the image model for no text, no identifiable people and a calm area
for the headline -- and image models still paint a street sign, a face or a melted chair
some of the time. A second model looks at every generated image and reports, as structured
fields rather than prose, what the generator was told to avoid. media/autogen.py retries
once with the reason as feedback, then falls back to a brand graphic: a post never goes out
with an image that failed.

Customer and business photos are never checked here -- they are real, and not ours to
second-guess. Skipped entirely when IMAGE_QA is off or there is no Anthropic key, in which
case images are used as generated (and the provenance record says the check didn't run).
"""

from __future__ import annotations

import base64
import io
import logging
import os
from dataclasses import asdict, dataclass

from PIL import Image

import config

log = logging.getLogger(__name__)

_CHECK_TOOL = {
    "name": "report_image_check",
    "description": "Report what this image contains. Call it exactly once.",
    "strict": True,
    "input_schema": {
        "type": "object",
        "properties": {
            "text_detected": {
                "type": "boolean",
                "description": "True if ANY words, letters, numbers, pseudo-text, signage, "
                               "house numbers, shopfront names, logos or watermarks are "
                               "visible anywhere, even small or blurred."},
            "identifiable_person": {
                "type": "boolean",
                "description": "True if any person's face is clear enough to recognise, or a "
                               "person is posed as the subject. Small, distant or "
                               "from-behind figures are fine."},
            "single_house_hero": {
                "type": "boolean",
                "description": "True if the main subject is one specific house or building "
                               "facade, framed the way a property listing photo would be."},
            "visible_artefacts": {
                "type": "boolean",
                "description": "True if there are obvious generation errors: warped or "
                               "impossible geometry, melted objects, extra limbs, garbled "
                               "details a viewer would notice."},
            "calm_zone_ok": {
                "type": "boolean",
                "description": "True if the region named in the request is calm and low in "
                               "detail enough for large overlaid headline text. True if no "
                               "region was named."},
            "reason": {
                "type": "string",
                "description": "One short sentence naming the main problem, or 'ok'."},
        },
        "required": ["text_detected", "identifiable_person", "single_house_hero",
                     "visible_artefacts", "calm_zone_ok", "reason"],
        "additionalProperties": False,
    },
}

_SYSTEM = ("You check AI-generated images before they are published on a small Australian "
           "business's Instagram. Be strict about text and about people: those are the "
           "failures that make a post misleading or embarrassing. Be practical about "
           "composition. Report only what is actually visible.")

ZONES = {"photo_lower": "the lower third of the image",
         "photo_upper": "the upper third of the image"}


@dataclass
class Verdict:
    passed: bool
    text_detected: bool = False
    identifiable_person: bool = False
    single_house_hero: bool = False
    visible_artefacts: bool = False
    calm_zone_ok: bool = True
    reason: str = "ok"
    model: str = ""
    ran: bool = True

    def as_dict(self) -> dict:
        return asdict(self)


def enabled() -> bool:
    return config.IMAGE_QA and bool(os.getenv("ANTHROPIC_API_KEY"))


def _jpeg_b64(img: Image.Image) -> str:
    small = img.convert("RGB")
    small.thumbnail((1024, 1024), Image.LANCZOS)
    buf = io.BytesIO()
    small.save(buf, "JPEG", quality=86)
    return base64.b64encode(buf.getvalue()).decode()


def check(img: Image.Image, *, layout: str = "", industry: str = "real_estate") -> Verdict:
    """The verdict on one generated image. Never raises: if the checker itself can't run,
    the image is passed with `ran=False` rather than blocking a post on our own outage."""
    if not enabled():
        return Verdict(passed=True, ran=False, reason="check not run")
    from core import claude

    zone = ZONES.get(layout)
    ask = (f"The headline will be set over {zone}: report whether that region is calm enough."
           if zone else "No text region needs checking; report calm_zone_ok as true.")
    try:
        resp = claude.client().messages.create(
            model=config.IMAGE_QA_MODEL,
            max_tokens=400,
            system=_SYSTEM,
            thinking={"type": "disabled"},
            tools=[_CHECK_TOOL],
            tool_choice={"type": "tool", "name": "report_image_check"},
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                             "data": _jpeg_b64(img)}},
                {"type": "text", "text": ask},
            ]}],
        )
        found = next(b.input for b in resp.content if getattr(b, "type", None) == "tool_use")
    except Exception as exc:   # an outage of the checker must not take posting down with it
        log.warning("image check unavailable: %s", exc)
        return Verdict(passed=True, ran=False, reason=f"check not run: {exc}"[:200])

    v = Verdict(passed=True, model=config.IMAGE_QA_MODEL,
                **{k: found.get(k, d) for k, d in (
                    ("text_detected", False), ("identifiable_person", False),
                    ("single_house_hero", False), ("visible_artefacts", False),
                    ("calm_zone_ok", True), ("reason", "ok"))})
    # A lone facade "framed like a listing" only matters for an agency: anywhere else it is
    # just a building, but on a real-estate feed a viewer reads it as one for sale.
    v.passed = not (v.text_detected or v.identifiable_person or v.visible_artefacts
                    or (zone and not v.calm_zone_ok)
                    or (industry == "real_estate" and v.single_house_hero))
    return v

"""The AI director for a reel made from photos: which photos, in what order, where each
one's subject is, how the camera moves, and the few words on screen.

One Claude vision call (structured output) looks at small copies of the candidate photos
next to the post's own words. It picks the strongest few, opens on the most striking one
(the first second decides whether anyone keeps watching), places the camera on each
photo's subject, and writes a hook, short captions and a call to action.

The words are held to the same rules as a post (campaigns/rules.py): no figure that isn't
in the post or the business's details, and none of the banned claims. A caption that
breaks one is dropped, not posted. If the call can't run -- no key, an outage, a refusal --
the reel is made the plain way (photos in order, the post's own headline and points) and
the reason is recorded, so a reel never fails because the director was unavailable.

Customer photos are only looked at, never changed or sent to an image model.
"""

from __future__ import annotations

import base64
import io
import logging
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PIL import Image, ImageOps

import config
from campaigns import rules

log = logging.getLogger(__name__)

MAX_LOOK = 10              # photos shown to the director
THUMB = 640                # longest side of each copy it sees
CAPTION_MAX_CHARS = 48
END_LINE_MAX_CHARS = 40
MOVES = ("zoom_in", "zoom_out", "pan_left", "pan_right")

SCHEMA = {
    "type": "object",
    "properties": {
        "scenes": {
            "type": "array",
            "description": "The reel's scenes in order, the strongest photo first.",
            "items": {
                "type": "object",
                "properties": {
                    "photo": {"type": "integer", "description": "The photo's number, as labelled."},
                    "subject_x": {"type": "number", "description": "Where the main subject is, 0 (left edge) to 1 (right edge)."},
                    "subject_y": {"type": "number", "description": "Where the main subject is, 0 (top) to 1 (bottom)."},
                    "move": {"type": "string", "enum": list(MOVES)},
                    "caption": {"type": "string", "description": "2 to 7 words on screen, or empty."},
                },
                "required": ["photo", "subject_x", "subject_y", "move", "caption"],
                "additionalProperties": False,
            },
        },
        "end_line": {"type": "string", "description": "The call to action on the closing card, 2 to 6 words."},
    },
    "required": ["scenes", "end_line"],
    "additionalProperties": False,
}

SYSTEM = """You direct short vertical videos (Instagram Reels and Stories) for businesses in Australia, made only from the business's own photos. Each chosen photo becomes one scene of about three seconds, with slow camera movement and a few words on screen.

Choosing and ordering:
- Use {min_scenes} to {max_scenes} photos. Leave out blurry, dark, near-duplicate or off-topic ones.
- Open on the most striking photo: the first second decides whether people keep watching. Then tell the story in a sensible order (for a property: outside or the best room first, then living areas, kitchen, bedrooms, outdoor spaces; for a shop or clinic: the place, the people or work, the result).
- Photos marked "designed" already carry words. Use at most one, never first unless nothing else suits, and leave its caption empty.

Each scene:
- subject_x, subject_y: where the main subject sits in that photo, so the camera moves toward it.
- move: pan_left or pan_right across wide rooms, streetscapes and views; zoom_in toward a detail or a person; zoom_out to reveal a space. Vary it.
- caption: 2 to 7 words a viewer reads in a second. The first is the hook. Plain, specific, natural case, no hashtags, no emoji, no full stop. Leave some empty when the photo speaks for itself.

end_line: a short call to action for the closing card, such as "Book an inspection" or "Message us to book". No phone numbers or links: those are added separately.

Use only facts in the post and business details below. Never write a number, price, percentage, date or time that isn't there. No promises or certainty claims (guaranteed, risk-free, best, won't last). Never describe people in a photo as customers or say anything about who they are."""


@dataclass
class Direction:
    scenes: list[dict] = field(default_factory=list)   # {"index", "focus": (x, y), "move", "caption"}
    end_line: str = ""
    ran: bool = False
    reason: str = ""
    model: str = ""
    cost_usd: float = 0.0
    dropped: list[str] = field(default_factory=list)   # captions refused by the rules

    def summary(self) -> dict:
        d = asdict(self)
        d.pop("scenes")
        return d


def enabled() -> bool:
    return bool(os.getenv("ANTHROPIC_API_KEY"))


def _thumb(path: Path) -> str:
    with Image.open(path) as raw:
        im = ImageOps.exif_transpose(raw).convert("RGB")
    im.thumbnail((THUMB, THUMB), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=82)
    return base64.b64encode(buf.getvalue()).decode()


def _problems(text: str, source: str) -> list[str]:
    out = rules._banned(text)
    out += rules.unverified_figures(text, rules.source_numbers(source))
    return out


def _clean(text: str, limit: int) -> str:
    text = " ".join((text or "").replace("#", "").split()).strip().rstrip(".")
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(",;:-")


def direct(photos: list[dict], *, post_text: str, business: str, source_text: str,
           min_scenes: int = 3, max_scenes: int = 6, story: bool = False) -> Direction:
    """Direct a reel from `photos` ({"path", "kind": "photo" | "design"}). Never raises: a
    Direction with ran=False means "make it the plain way", with the reason."""
    if not enabled():
        return Direction(reason="no Anthropic key on this server")
    photos = photos[:MAX_LOOK]
    if not photos:
        return Direction(reason="no photos")
    from core import claude
    max_scenes = max(1, min(max_scenes, len(photos)))
    min_scenes = max(1, min(min_scenes, max_scenes))
    content: list[dict] = []
    for i, p in enumerate(photos, start=1):
        content.append({"type": "text", "text": f"Photo {i}" + (" (designed: already has words on it)" if p.get("kind") == "design" else "")})
        content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": _thumb(Path(p["path"]))}})
    content.append({"type": "text", "text": (
        f"This is for a {'Story' if story else 'Reel'}.\n\n<post>\n{post_text.strip()}\n</post>\n\n"
        f"<business>\n{business.strip()}\n</business>")})
    model = config.IMAGE_QA_MODEL          # the vision model that also checks generated pictures
    try:
        found, usage = claude.structured(
            system=SYSTEM.format(min_scenes=min_scenes, max_scenes=max_scenes), content=content,
            schema=SCHEMA, model=model, effort="low", max_tokens=3000)
    except Exception as exc:     # the director being down must never stop a reel
        log.warning("reel director unavailable: %s", exc)
        return Direction(reason=f"director not run: {exc}"[:200])

    direction = Direction(ran=True, model=model, cost_usd=round(usage.cost_usd(model), 4), reason="ok")
    source = f"{post_text}\n{business}\n{source_text}"
    seen: set[int] = set()
    for s in found.get("scenes") or []:
        idx = s.get("photo")
        if not isinstance(idx, int) or not 1 <= idx <= len(photos) or idx in seen:
            continue
        seen.add(idx)
        caption = "" if photos[idx - 1].get("kind") == "design" else _clean(s.get("caption", ""), CAPTION_MAX_CHARS)
        if caption and _problems(caption, source):
            direction.dropped.append(caption)
            caption = ""
        direction.scenes.append({
            "index": idx - 1,
            "focus": (min(1.0, max(0.0, float(s.get("subject_x", 0.5)))), min(1.0, max(0.0, float(s.get("subject_y", 0.5))))),
            "move": s.get("move") if s.get("move") in MOVES else "auto",
            "caption": caption,
        })
        if len(direction.scenes) >= max_scenes:
            break
    end_line = _clean(found.get("end_line", ""), END_LINE_MAX_CHARS)
    if end_line and _problems(end_line, source):
        direction.dropped.append(end_line)
        end_line = ""
    direction.end_line = end_line
    if not direction.scenes:
        return Direction(reason="the director chose no usable photos", model=model, cost_usd=direction.cost_usd)
    log.info("reel directed: %d scenes, $%.4f, dropped %s", len(direction.scenes), direction.cost_usd, direction.dropped)
    return direction

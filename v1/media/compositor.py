"""Draws the finished card for a post: the background, then the text and branding on top.

Two layers, deliberately kept apart -- this is the whole point of the design:

- The **background** is either a real photo the customer uploaded, an AI-generated image
  (once media/generator.py is wired to a real provider), or -- until either exists -- a
  flat brand colour, exactly as this module drew every card before. Getting a new
  background costs money and takes a few seconds; it is the only part of a post's image
  that a real regenerate touches.
- The **composition** -- headline, day badge, date, footer -- is drawn here with Pillow,
  deterministically, for free, in milliseconds. A customer who says "keep the photo, just
  move the logo" or "make the headline bigger" never needs a new background: this function
  runs again with the same background and different text/layout, nothing else changes.

Every background this function is handed -- generated or uploaded, any size or ratio --
goes through media/rules.normalize() first, so the final file is always the one
platform-safe shape regardless of source.
"""

from __future__ import annotations

import textwrap
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import config
from media import rules

W, H = rules.TARGET_W, rules.TARGET_H   # 4:5 -- see media/rules.py for why

# Rotating flat backgrounds for when there is no photo yet -- consecutive days stay visibly
# different in the grid, and Zernio rejects identical content to the same account within 24
# hours, so seven identical cards could trip its duplicate check.
PALETTE = ["#1F6F5C", "#14181F", "#2B4C7E", "#7A3E2E", "#3D5A3B", "#4A3F6B", "#1F4F5C"]
ACCENT = "#E87A3C"
INK_LIGHT = "#FBFAF7"

_FONT_DIRS = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu"),
              Path("/Library/Fonts"), Path("/System/Library/Fonts")]
_BOLD = ["arialbd.ttf", "segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"]
_REGULAR = ["arial.ttf", "segoeui.ttf", "DejaVuSans.ttf", "Arial.ttf"]


def _font(names: list[str], size: int) -> ImageFont.ImageFont:
    for d in _FONT_DIRS:
        for n in names:
            if (d / n).exists():
                return ImageFont.truetype(str(d / n), size)
    return ImageFont.load_default(size=size)


def _scrim(img: Image.Image) -> None:
    """Darken a real photo enough that white text reads anywhere on it.

    The text isn't only at the bottom -- the business name sits at the top and the headline
    fills the middle -- so a bottom-only gradient left most of it unreadable over a bright
    sky or a white kitchen. A steady base darkening everywhere, deeper at the top (name,
    day badge) and the bottom (date). A flat brand colour was chosen for contrast already
    and never needs this.
    """
    gradient = Image.new("L", (1, H), 0)
    for y in range(H):
        top = 110 * max(0.0, 1 - y / 520)                  # fades out by the headline
        bottom = 110 * max(0.0, (y - (H - 420)) / 420)     # fades in toward the date
        gradient.putpixel((0, y), int(min(215, 105 + max(top, bottom))))
    mask = gradient.resize((W, H))
    black = Image.new("RGB", (W, H), "#0E1116")
    img.paste(Image.composite(black, img, mask), (0, 0))


def _gradient_card(day: int) -> Image.Image:
    """A designed graphic card, not a flat rectangle with a label on it -- a top-to-bottom
    tint over the day's palette colour, plus a large soft accent ring for visual interest.
    This is what every post looks like until it has a real photo or an AI background behind
    it; it needs to read as an intentional brand graphic (a legitimate Instagram format on
    its own), not as an unfinished placeholder -- so nothing on it should say "test" or
    "placeholder". It's still honestly what it is: a text card, never pretending to be a
    photo of anything.
    """
    base = PALETTE[(day - 1) % len(PALETTE)]
    img = Image.new("RGB", (W, H), base)

    # Subtle vertical tint: a touch darker at the top, a touch lighter toward the bottom,
    # so the flat colour reads as a deliberate gradient rather than a solid block.
    r0, g0, b0 = Image.new("RGB", (1, 1), base).getpixel((0, 0))
    overlay = Image.new("L", (1, H), 0)
    for y in range(H):
        t = y / H
        overlay.putpixel((0, y), int(28 * (0.5 - t)))   # +14 near the top, -14 near the bottom
    shade = Image.new("RGB", (1, H), (r0, g0, b0))
    px = shade.load()
    for y in range(H):
        adj = overlay.getpixel((0, y))
        px[0, y] = (max(0, min(255, r0 + adj)), max(0, min(255, g0 + adj)), max(0, min(255, b0 + adj)))
    img.paste(shade.resize((W, H)), (0, 0))

    # One large, soft accent ring, off-canvas at the bottom right -- a common real graphic-
    # design move for exactly this kind of text card, and it fills what would otherwise be
    # a large empty middle with something that looks composed rather than unfinished.
    ring = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse([W - 520, H - 900, W + 420, H - 40], outline=(255, 255, 255, 26), width=46)
    img.paste(Image.alpha_composite(img.convert("RGBA"), ring).convert("RGB"), (0, 0))
    return img


def render(*, post: dict, business_name: str, total_days: int, local_dt: datetime,
           background: Image.Image | None = None, name: str | None = None) -> Path:
    """Draw the card for `post` and return where it was saved.

    `background`: a real photo or an AI-generated image, already opened. Left as None, this
    draws a designed graphic card instead (see _gradient_card) -- still no real photo, but
    presented as an intentional brand graphic, not an unfinished placeholder. Passed a
    background, it's normalized to the platform-safe shape (media/rules.py) and a
    legibility scrim is added behind the text.

    `name`: the file name (without extension) to save as; defaults to the post id. A
    replacement image should pass a fresh name so its URL changes -- browsers hold on to
    an image whose address hasn't, whatever the cache headers say.
    """
    if background is not None:
        img, _ = rules.normalize(background)
        _scrim(img)
    else:
        img = _gradient_card(post["day"])

    draw = ImageDraw.Draw(img)
    pad = 90

    draw.text((pad, 110), business_name.upper(), font=_font(_BOLD, 34), fill=INK_LIGHT)
    draw.rectangle([pad, 170, pad + 110, 178], fill=ACCENT)

    draw.text((pad, 250), f"DAY {post['day']} OF {total_days}", font=_font(_BOLD, 40), fill=ACCENT)
    draw.text((pad, 310), post["angle"].upper()[:40], font=_font(_REGULAR, 38), fill=INK_LIGHT)

    headline_font = _font(_BOLD, 92)
    y = 470
    for line in textwrap.wrap(post["image_headline"], width=16)[:5]:
        draw.text((pad, y), line, font=headline_font, fill=INK_LIGHT)
        y += 108

    # Day number built by hand: strftime's no-padding flag differs between Windows and Unix.
    when = f"{local_dt.strftime('%A')} {local_dt.day} {local_dt.strftime('%B')}"
    draw.text((pad, H - 150), when, font=_font(_REGULAR, 38), fill=INK_LIGHT)

    config.MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    path = config.MEDIA_DIR / f"{name or post['id']}.jpg"
    img.save(path, "JPEG", quality=90)
    return path

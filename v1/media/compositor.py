"""Draws the finished post: the picture, then the type and branding on top.

Two layers, deliberately kept apart:

- The **background** is a real photo (the customer's, or the business's own), an AI
  illustration, or nothing -- in which case the post is a designed brand graphic. Getting a
  new background can cost money; it is the only part a real regenerate touches.
- The **composition** -- micro label, headline, brand mark, disclosure -- is drawn here with
  Pillow, deterministically, for free, in milliseconds. Every word on a published image
  comes from this code, never from an image model: a model that is good at typography can
  still invent a price, a date or a phone number, and on a property ad that is the expensive
  mistake (playbook section 12).

Design rules, from the Real Estate Social Creative Playbook (Oct 2026):

- One idea per image: a small micro label, a 2-6 word headline, a small brand mark. No
  campaign metadata ("Day 3 of 14") and no automatic date -- those belong in the CRM and the
  caption, and they competed with the photograph.
- Seven layouts, chosen per post by campaigns/creative.layout_for so consecutive posts never
  share one: photo_lower, photo_upper, photo_band, photo_frame for pictures;
  graphic_statement, graphic_paper and graphic_points when there's no picture it may use.
- Brand colours and logo from the business's brand kit (brand.py), with a restrained default
  palette until the owner sets one.
- Type is bundled (media/fonts, both SIL Open Font Licence) so a post looks the same on any
  server: Montserrat for labels and headlines, Playfair Display for the editorial frame.

Every background goes through media/rules.normalize() first, so the output is always the one
platform-safe 1080x1350 shape whatever the source.
"""

from __future__ import annotations

import threading
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

import config
from campaigns import creative as creative_policy
from media import rules

W, H = rules.TARGET_W, rules.TARGET_H   # 4:5 -- see media/rules.py for why
M = 84                                    # outer margin

FONT_DIR = Path(__file__).parent / "fonts"
_FONT_FILES = {"sans": FONT_DIR / "Montserrat-VF.ttf", "serif": FONT_DIR / "PlayfairDisplay-VF.ttf"}

# A restrained default -- deep teal, warm orange, warm paper -- until the owner sets their own.
DEFAULT_STYLE = {
    "primary": "#1C3D44",
    "accent": "#E07A3F",
    "paper": "#F4EFE7",
    "ink": "#16191D",
    "light": "#FBFAF7",
}
SHADE = (10, 13, 18)   # the near-black behind type on photos

# --- colour --------------------------------------------------------------------------------


def _rgb(hex_colour: str) -> tuple[int, int, int]:
    h = hex_colour.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#{:02X}{:02X}{:02X}".format(*(max(0, min(255, int(c))) for c in rgb))


def luminance(hex_colour: str) -> float:
    """WCAG relative luminance, 0 (black) to 1 (white)."""
    def lin(c: float) -> float:
        c /= 255
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = _rgb(hex_colour)
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def darken_to(hex_colour: str, max_lum: float) -> str:
    """The colour, darkened just enough that its luminance is at most `max_lum`."""
    rgb = _rgb(hex_colour)
    for _ in range(40):
        if luminance(_hex(rgb)) <= max_lum:
            break
        rgb = tuple(c * 0.92 for c in rgb)
    return _hex(rgb)


def _mix(a: str, b: str, t: float) -> str:
    ra, rb = _rgb(a), _rgb(b)
    return _hex(tuple(x + (y - x) * t for x, y in zip(ra, rb)))


def resolve_style(style: dict | None) -> dict:
    """Fill in defaults and derive the variants each surface needs. White type on `primary`
    needs it dark (a large bold headline wants 3:1 contrast, so luminance <= 0.30); the
    accent on cream paper needs a darker variant than the accent on a dark photo."""
    s = {**DEFAULT_STYLE, **{k: v for k, v in (style or {}).items() if v}}
    s["primary"] = darken_to(s["primary"], 0.28)
    s["accent_on_light"] = darken_to(s["accent"], 0.22)
    s["primary_soft"] = _mix(s["primary"], "#FFFFFF", 0.07)
    return s


# --- type ----------------------------------------------------------------------------------

_fonts = threading.local()   # FreeType faces aren't safe to share between render threads


def _font(family: str, weight: str, size: int) -> ImageFont.FreeTypeFont:
    cache = getattr(_fonts, "cache", None)
    if cache is None:
        cache = _fonts.cache = {}
    key = (family, weight, size)
    if key not in cache:
        path = _FONT_FILES[family]
        if path.exists():
            font = ImageFont.truetype(str(path), size)
            font.set_variation_by_name(weight)
        else:                                    # never crash a post over a missing font
            font = ImageFont.load_default(size=size)
        cache[key] = font
    return cache[key]


def _cap_height(font) -> int:
    return int(font.size * 0.72)


def _tracked_width(text: str, font, tracking: float) -> float:
    return sum(font.getlength(ch) for ch in text) + tracking * font.size * max(0, len(text) - 1)


def _draw_tracked(draw, x: float, baseline: float, text: str, font, fill, tracking: float = 0.0,
                  align: str = "left", shadow: bool = False) -> None:
    """Letter-spaced small caps for labels -- Pillow has no tracking of its own. `shadow`
    lays a soft dark copy underneath, for a small coloured label over a busy photo."""
    if align == "right":
        x -= _tracked_width(text, font, tracking)
    for ch in text:
        if shadow:
            draw.text((x + 1, baseline + 2), ch, font=font, fill=SHADE, anchor="ls")
        draw.text((x, baseline), ch, font=font, fill=fill, anchor="ls")
        x += font.getlength(ch) + tracking * font.size


def _wrap(text: str, font, max_width: float) -> list[str]:
    words, lines, line = text.split(), [], ""
    for word in words:
        trial = f"{line} {word}".strip()
        if font.getlength(trial) <= max_width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    if line:
        lines.append(line)
    return lines


def _balance(text: str, font, max_width: float, lines: list[str]) -> list[str]:
    """Re-wrap at the narrowest width that still gives the same number of lines, so a
    two-line headline splits evenly instead of leaving one word stranded on the second line
    (what CSS calls text-wrap: balance)."""
    if len(lines) < 2:
        return lines
    best, width = lines, max_width
    while width > max_width * 0.45:
        width -= 12
        trial = _wrap(text, font, width)
        if len(trial) != len(lines) or any(font.getlength(ln) > width for ln in trial):
            break
        best = trial
    return best


def _fit(text: str, family: str, weight: str, max_width: float, max_lines: int,
         start: int, stop: int):
    """The size and lines for `text`, balanced. Fewer lines win while the type stays large
    (at least ~80% of `start`): "YOUR SATURDAY, / SORTED" reads better than "YOUR /
    SATURDAY, / SORTED" a size up. Otherwise the largest size that fits `max_lines`; at the
    smallest size, whatever doesn't fit is cut at a word with an ellipsis."""
    floor = max(stop, int(start * 0.8))
    for target in range(1, max_lines):
        for size in range(start, floor - 1, -4):
            font = _font(family, weight, size)
            lines = _wrap(text, font, max_width)
            if len(lines) <= target and all(font.getlength(ln) <= max_width for ln in lines):
                return font, _balance(text, font, max_width, lines)
    for size in range(start, stop - 1, -4):
        font = _font(family, weight, size)
        lines = _wrap(text, font, max_width)
        if len(lines) <= max_lines and all(font.getlength(ln) <= max_width for ln in lines):
            return font, _balance(text, font, max_width, lines)
    font = _font(family, weight, stop)
    lines = _wrap(text, font, max_width)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,;:") + "…"
    return font, lines


# --- surfaces --------------------------------------------------------------------------------


def _shade(img: Image.Image, y0: int, y1: int, a0: int, a1: int, ease: float = 1.4) -> None:
    """A vertical darkening from opacity a0 at y0 to a1 at y1 (0-255), eased, so type over a
    photo stays legible without a hard-edged box."""
    h = max(1, y1 - y0)
    lut = [int(a0 + (a1 - a0) * ((i / 255) ** ease)) for i in range(256)]
    mask = Image.linear_gradient("L").resize((W, h)).point(lut)
    region = img.crop((0, y0, W, y0 + h))
    img.paste(Image.composite(Image.new("RGB", (W, h), SHADE), region, mask), (0, y0))


def _logo(path: str, *, on_dark: bool, max_w: int, max_h: int) -> Image.Image | None:
    try:
        im = Image.open(path).convert("RGBA")
    except (OSError, ValueError):
        return None
    im.thumbnail((max_w, max_h), Image.LANCZOS)
    alpha = im.getchannel("A")
    transparent = alpha.getextrema()[0] < 250
    if transparent and on_dark:
        # A dark logo on a dark photo disappears; a transparent logo turns into a white
        # silhouette of itself, the standard "reverse" treatment.
        white = Image.new("RGBA", im.size, (255, 255, 255, 0))
        white.putalpha(alpha)
        return white
    if not transparent:
        # A logo saved with its own background (a JPG, usually) sits on a small paper chip.
        pad = 14
        chip = Image.new("RGBA", (im.width + 2 * pad, im.height + 2 * pad), (0, 0, 0, 0))
        ImageDraw.Draw(chip).rounded_rectangle([0, 0, chip.width - 1, chip.height - 1], 12,
                                               fill=(255, 255, 255, 235))
        chip.alpha_composite(im, (pad, pad))
        return chip
    return im


def _brand_mark(img: Image.Image, style: dict, x: int, baseline: int, *, on_dark: bool,
                align: str = "left", scale: float = 1.0) -> None:
    """The logo if there is one, otherwise the business name as a small spaced wordmark.
    Small and consistent: the playbook's "logo should never be the largest element"."""
    colour = style["light"] if on_dark else style["primary"]
    logo = _logo(style["logo_path"], on_dark=on_dark, max_w=int(260 * scale),
                 max_h=int(64 * scale)) if style.get("logo_path") else None
    if logo is not None:
        lx = x - logo.width if align == "right" else x
        top = baseline - logo.height + int(6 * scale)
        base = img.convert("RGBA")
        base.alpha_composite(logo, (int(lx), int(top)))
        img.paste(base.convert("RGB"))
        return
    name = (style.get("name") or "").upper()
    if name:
        _draw_tracked(ImageDraw.Draw(img), x, baseline, name, _font("sans", "SemiBold", int(24 * scale)),
                      colour, tracking=0.16, align=align)


def _disclosure(img: Image.Image, labels: list[str], x_right: int, baseline: int, *,
                on_dark: bool) -> None:
    if not labels:
        return
    draw = ImageDraw.Draw(img)
    text = " · ".join(labels)
    font = _font("sans", "Medium", 19)
    if on_dark:
        draw.text((x_right + 1, baseline + 1), text, font=font, fill=(0, 0, 0), anchor="rs")
        draw.text((x_right, baseline), text, font=font, fill=(236, 236, 236), anchor="rs")
    else:
        draw.text((x_right, baseline), text, font=font, fill=(104, 108, 114), anchor="rs")


def _headline_lines(draw, x: int, first_baseline: int, lines: list[str], font, fill,
                    leading: float = 1.06) -> int:
    lh = int(font.size * leading)
    for i, line in enumerate(lines):
        draw.text((x, first_baseline + i * lh), line, font=font, fill=fill, anchor="ls")
    return first_baseline + (len(lines) - 1) * lh   # last baseline


# --- layouts ---------------------------------------------------------------------------------


def _photo_lower(bg, t, s, labels):
    img = bg.copy()
    font, lines = _fit(t["headline"].upper(), "sans", "ExtraBold", W - 2 * M, 3, 100, 60)
    lh = int(font.size * 1.06)
    last = H - 122
    first = last - (len(lines) - 1) * lh
    micro_base = first - _cap_height(font) - 30
    text_top = (micro_base - 30) if t["micro"] else first - _cap_height(font)
    # The darkening follows the text block, so it's deepest exactly where the type sits
    # however many lines the headline took -- a fixed band left a short headline's label
    # floating over a bright table.
    _shade(img, 0, 250, 150, 0)
    _shade(img, max(0, text_top - 300), text_top, 0, 170, ease=1.2)
    _shade(img, text_top, H, 170, 238, ease=1.0)
    draw = ImageDraw.Draw(img)
    if t["micro"]:
        _draw_tracked(draw, M, micro_base, t["micro"].upper(),
                      _font("sans", "SemiBold", 27), s["accent"], tracking=0.2, shadow=True)
    _headline_lines(draw, M, first, lines, font, s["light"])
    _brand_mark(img, s, M, 104, on_dark=True)
    _disclosure(img, labels, W - M, H - 52, on_dark=True)
    return img


def _photo_upper(bg, t, s, labels):
    img = bg.copy()
    _shade(img, 0, int(H * 0.58), 232, 0, ease=0.9)
    _shade(img, H - 250, H, 0, 160)
    draw = ImageDraw.Draw(img)
    micro_base = 132
    font, lines = _fit(t["headline"].upper(), "sans", "ExtraBold", W - 2 * M, 3, 100, 60)
    first = (micro_base + 34 + _cap_height(font)) if t["micro"] else 120 + _cap_height(font)
    if t["micro"]:
        _draw_tracked(draw, M, micro_base, t["micro"].upper(), _font("sans", "SemiBold", 27),
                      s["accent"], tracking=0.2, shadow=True)
    _headline_lines(draw, M, first, lines, font, s["light"])
    _brand_mark(img, s, M, H - 66, on_dark=True)
    _disclosure(img, labels, W - M, H - 66, on_dark=True)
    return img


BAND_H = 400


def _photo_band(bg, t, s, labels):
    img = Image.new("RGB", (W, H), s["primary"])
    img.paste(ImageOps.fit(bg, (W, H - BAND_H), Image.LANCZOS, centering=(0.5, 0.5)), (0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, H - BAND_H, W, H - BAND_H + 7], fill=s["accent"])
    top = H - BAND_H
    micro_base = top + 92
    font, lines = _fit(t["headline"].upper(), "sans", "ExtraBold", W - 2 * M, 2, 84, 52)
    first = (micro_base + 30 + _cap_height(font)) if t["micro"] else top + 80 + _cap_height(font)
    if t["micro"]:
        _draw_tracked(draw, M, micro_base, t["micro"].upper(), _font("sans", "SemiBold", 26),
                      s["accent"], tracking=0.2)
    _headline_lines(draw, M, first, lines, font, s["light"])
    _brand_mark(img, s, M, H - 56, on_dark=True, scale=0.9)
    _disclosure(img, labels, W - M, top - 22, on_dark=True)
    return img


FRAME = (60, 60, W - 60, 60 + 840)   # the photo window: 960 x 840


def _photo_frame(bg, t, s, labels):
    img = Image.new("RGB", (W, H), s["paper"])
    x0, y0, x1, y1 = FRAME
    img.paste(ImageOps.fit(bg, (x1 - x0, y1 - y0), Image.LANCZOS, centering=(0.5, 0.5)), (x0, y0))
    draw = ImageDraw.Draw(img)
    micro_base = y1 + 82
    font, lines = _fit(t["headline"], "serif", "Bold", W - 2 * M, 2, 80, 50)
    first = (micro_base + 26 + int(font.size * 0.74)) if t["micro"] else y1 + 64 + int(font.size * 0.74)
    if t["micro"]:
        _draw_tracked(draw, M, micro_base, t["micro"].upper(), _font("sans", "SemiBold", 25),
                      s["accent_on_light"], tracking=0.2)
    _headline_lines(draw, M, first, lines, font, s["ink"], leading=1.12)
    _brand_mark(img, s, M, H - 54, on_dark=False, scale=0.85)
    _disclosure(img, labels, x1, y1 + 34, on_dark=False)
    return img


def _graphic_statement(t, s, labels):
    img = Image.new("RGB", (W, H), s["primary"])
    draw = ImageDraw.Draw(img)
    # One large soft disc, mostly off-canvas: structure without decoration for its own sake.
    draw.ellipse([W - 470, -360, W + 430, 540], fill=s["primary_soft"])
    font, lines = _fit(t["headline"].upper(), "sans", "ExtraBold", W - 2 * M, 5, 124, 64)
    lh = int(font.size * 1.04)
    block = _cap_height(font) + (len(lines) - 1) * lh
    first = int((H - block) / 2) + _cap_height(font) + 20
    rule_y = first - _cap_height(font) - (110 if t["micro"] else 64)
    draw.rectangle([M, rule_y, M + 120, rule_y + 9], fill=s["accent"])
    if t["micro"]:
        _draw_tracked(draw, M, rule_y + 66, t["micro"].upper(), _font("sans", "SemiBold", 28),
                      s["accent"], tracking=0.2)
    _headline_lines(draw, M, first, lines, font, s["light"], leading=1.04)
    _brand_mark(img, s, M, H - 92, on_dark=True)
    _disclosure(img, labels, W - M, H - 92, on_dark=True)
    return img


def _graphic_paper(t, s, labels):
    img = Image.new("RGB", (W, H), s["paper"])
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W, 26], fill=s["primary"])
    draw.ellipse([W - 300, H - 330, W + 260, H + 230], fill=_mix(s["paper"], s["accent"], 0.22))
    font, lines = _fit(t["headline"], "serif", "Bold", W - 2 * M, 5, 112, 60)
    lh = int(font.size * 1.1)
    block = int(font.size * 0.74) + (len(lines) - 1) * lh
    first = int((H - block) / 2) + int(font.size * 0.74)
    if t["micro"]:
        _draw_tracked(draw, M, first - int(font.size * 0.74) - 56, t["micro"].upper(),
                      _font("sans", "SemiBold", 28), s["accent_on_light"], tracking=0.2)
    _headline_lines(draw, M, first, lines, font, s["primary"], leading=1.1)
    _brand_mark(img, s, M, H - 92, on_dark=False)
    _disclosure(img, labels, W - M, H - 92, on_dark=False)
    return img


def _graphic_points(t, s, labels):
    img = Image.new("RGB", (W, H), s["primary"])
    draw = ImageDraw.Draw(img)
    draw.ellipse([W - 300, -260, W + 260, 300], fill=s["primary_soft"])
    font, lines = _fit(t["headline"].upper(), "sans", "ExtraBold", W - 2 * M, 3, 92, 56)
    lh = int(font.size * 1.06)
    num_font = _font("sans", "Bold", 44)
    text_font = _font("sans", "Medium", 41)
    text_x = M + 100
    points = [_wrap(pt, text_font, W - M - text_x)[:2] for pt in t["points"][:creative_policy.KEY_POINTS_MAX]]
    # Measure the whole block first, then centre it: a short list shouldn't leave the lower
    # half of the post empty.
    micro_h = 46 if t["micro"] else 0
    head_h = _cap_height(font) + (len(lines) - 1) * lh
    points_h = sum(56 * len(pl) + 52 for pl in points)
    top = max(150, (H - 120 - (micro_h + head_h + 96 + points_h)) // 2)
    y = top
    if t["micro"]:
        _draw_tracked(draw, M, y, t["micro"].upper(), _font("sans", "SemiBold", 28), s["accent"],
                      tracking=0.2)
        y += micro_h
    last = _headline_lines(draw, M, y + _cap_height(font), lines, font, s["light"])
    y = last + 110
    for i, p_lines in enumerate(points):
        draw.text((M, y), f"{i + 1:02d}", font=num_font, fill=s["accent"], anchor="ls")
        for j, ln in enumerate(p_lines):
            draw.text((text_x, y + j * 56), ln, font=text_font, fill=s["light"], anchor="ls")
        y += 56 * len(p_lines) + 52
        if i < len(points) - 1:
            draw.line([text_x, y - 34, W - M, y - 34], fill=s["primary_soft"], width=2)
    _brand_mark(img, s, M, H - 84, on_dark=True)
    _disclosure(img, labels, W - M, H - 84, on_dark=True)
    return img


def _graphic_frame(t, s, labels):
    """A centred statement inside a brand-coloured frame -- the one centred layout, so a run
    of graphics never reads as the same left-aligned stack."""
    img = Image.new("RGB", (W, H), s["paper"])
    draw = ImageDraw.Draw(img)
    inset, stroke = 46, 14
    draw.rectangle([inset, inset, W - inset, H - inset], outline=s["primary"], width=stroke)
    font, lines = _fit(t["headline"], "serif", "Bold", W - 2 * M - 60, 4, 104, 60)
    lh = int(font.size * 1.12)
    cap = int(font.size * 0.74)
    block = cap + (len(lines) - 1) * lh
    first = int((H - block) / 2) + cap - 10
    if t["micro"]:
        micro = t["micro"].upper()
        mfont = _font("sans", "SemiBold", 28)
        _draw_tracked(draw, W / 2 - _tracked_width(micro, mfont, 0.2) / 2, first - cap - 62,
                      micro, mfont, s["accent_on_light"], tracking=0.2)
    for i, line in enumerate(lines):
        draw.text((W / 2, first + i * lh), line, font=font, fill=s["primary"], anchor="ms")
    rule_y = first + (len(lines) - 1) * lh + 58
    draw.rectangle([W / 2 - 50, rule_y, W / 2 + 50, rule_y + 7], fill=s["accent"])
    name = (s.get("name") or "").upper()
    if s.get("logo_path") or not name:
        _brand_mark(img, s, int(W / 2 - 80), H - 104, on_dark=False, scale=0.9)
    else:
        nfont = _font("sans", "SemiBold", 22)
        _draw_tracked(draw, W / 2 - _tracked_width(name, nfont, 0.16) / 2, H - 104, name, nfont,
                      s["primary"], tracking=0.16)
    _disclosure(img, labels, W - M, H - 70, on_dark=False)
    return img


# --- carousel slides ---------------------------------------------------------------------------
# The cover is the post's own image; these are the slides after it. Each carries its place in
# the set ("02 / 05") and, until the last, a swipe arrow.


def _slide_counter(draw, x: int, baseline: int, index: int, total: int, colour) -> None:
    _draw_tracked(draw, x, baseline, f"{index:02d} / {total:02d}", _font("sans", "SemiBold", 26),
                  colour, tracking=0.12)


def _swipe_arrow(draw, x_right: int, y: int, colour) -> None:
    draw.line([x_right - 74, y, x_right - 8, y], fill=colour, width=5)
    draw.polygon([(x_right, y), (x_right - 24, y - 15), (x_right - 24, y + 15)], fill=colour)


def _slide_text(t, s, labels, index, total):
    img = Image.new("RGB", (W, H), s["paper"])
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, W, 14], fill=s["primary"])
    font, lines = _fit(t["title"].upper(), "sans", "ExtraBold", W - 2 * M, 3, 88, 56)
    body_font = _font("sans", "Medium", 44)
    body = _wrap(t["body"], body_font, W - 2 * M)[:7]
    # Centre the whole block: a short slide shouldn't leave the lower half empty.
    lh = int(font.size * 1.06)
    block = 74 + _cap_height(font) + (len(lines) - 1) * lh + (104 + 62 * (len(body) - 1) if body else 0)
    counter = max(160, (H - 110 - block) // 2)
    _slide_counter(draw, M, counter, index, total, s["accent_on_light"])
    last = _headline_lines(draw, M, counter + 74 + _cap_height(font), lines, font, s["primary"])
    y = last + 104
    for line in body:
        draw.text((M, y), line, font=body_font, fill=s["ink"], anchor="ls")
        y += 62
    _brand_mark(img, s, M, H - 84, on_dark=False, scale=0.9)
    if index < total:
        _swipe_arrow(draw, W - M, H - 92, s["accent_on_light"])
    return img


SLIDE_BAND = 440


def _slide_photo(bg, t, s, labels, index, total):
    img = Image.new("RGB", (W, H), s["primary"])
    top = H - SLIDE_BAND
    img.paste(ImageOps.fit(bg, (W, top), Image.LANCZOS, centering=(0.5, 0.5)), (0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, top, W, top + 7], fill=s["accent"])
    _slide_counter(draw, M, top + 80, index, total, s["accent"])
    font, lines = _fit(t["title"].upper(), "sans", "ExtraBold", W - 2 * M, 2, 72, 48)
    last = _headline_lines(draw, M, top + 80 + 36 + _cap_height(font), lines, font, s["light"])
    body_font = _font("sans", "Medium", 33)
    y = last + 64
    for line in _wrap(t["body"], body_font, W - 2 * M - 90)[:3]:
        draw.text((M, y), line, font=body_font, fill=s["light"], anchor="ls")
        y += 46
    if index < total:
        _swipe_arrow(draw, W - M, H - 62, s["accent"])
    _disclosure(img, labels, W - M, top - 22, on_dark=True)
    return img


def compose_slide(*, slide: dict, index: int, total: int, style: dict | None,
                  background: Image.Image | None = None,
                  labels: list[str] | tuple[str, ...] = ()) -> Image.Image:
    """One carousel slide after the cover: `index` is its place counting the cover as 1."""
    s = resolve_style(style)
    t = {"title": " ".join((slide.get("title") or "").split()),
         "body": " ".join((slide.get("body") or "").split())}
    if background is not None:
        bg, _ = rules.normalize(background)
        return _slide_photo(bg, t, s, list(labels), index, total)
    return _slide_text(t, s, list(labels), index, total)


def render_slide(*, slide: dict, index: int, total: int, style: dict | None, name: str,
                 background: Image.Image | None = None,
                 labels: list[str] | tuple[str, ...] = ()) -> Path:
    img = compose_slide(slide=slide, index=index, total=total, style=style,
                        background=background, labels=labels)
    config.MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    path = config.MEDIA_DIR / f"{name}.jpg"
    img.save(path, "JPEG", quality=91, optimize=True)
    return path


_PHOTO = {"photo_lower": _photo_lower, "photo_upper": _photo_upper,
          "photo_band": _photo_band, "photo_frame": _photo_frame}
_GRAPHIC = {"graphic_statement": _graphic_statement, "graphic_paper": _graphic_paper,
            "graphic_frame": _graphic_frame, "graphic_points": _graphic_points}
LAYOUTS = tuple(_PHOTO) + tuple(_GRAPHIC)


def compose(*, post: dict, style: dict | None, background: Image.Image | None = None,
            layout: str | None = None, labels: list[str] | tuple[str, ...] = ()) -> Image.Image:
    """The finished image for `post`, in memory. `background` is any photo (normalised here);
    None means a brand graphic. `layout` defaults to the post's own, or one chosen for it."""
    s = resolve_style(style)
    creative = post.get("creative") or {}
    text = {
        "headline": " ".join((post.get("image_headline") or "").split()),
        "micro": " ".join((creative.get("micro_label") or "").split()),
        "points": [" ".join(p.split()) for p in (creative.get("key_points") or []) if p.strip()],
    }
    labels = list(labels)
    if background is not None:
        bg, _ = rules.normalize(background)
        name = layout if layout in _PHOTO else creative_policy.layout_for(post, photo=True)
        return _PHOTO[name](bg, text, s, labels)
    name = layout if layout in _GRAPHIC else creative_policy.layout_for(post, photo=False)
    if name == creative_policy.POINTS_LAYOUT and not text["points"]:
        name = "graphic_statement"
    return _GRAPHIC[name](text, s, labels)


def render(*, post: dict, style: dict | None, background: Image.Image | None = None,
           layout: str | None = None, labels: list[str] | tuple[str, ...] = (),
           name: str | None = None) -> Path:
    """Compose the post and save it; returns the path.

    `name`: the file name (without extension); defaults to the post id. A replacement image
    should pass a fresh name so its URL changes -- browsers hold on to an image whose
    address hasn't, whatever the cache headers say.
    """
    img = compose(post=post, style=style, background=background, layout=layout, labels=labels)
    config.MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    path = config.MEDIA_DIR / f"{name or post['id']}.jpg"
    img.save(path, "JPEG", quality=91, optimize=True)
    return path

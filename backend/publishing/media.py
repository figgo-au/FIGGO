"""A post's picture, made ready for each platform before it is uploaded (prototype M6).

- Always a JPEG: Zernio's Instagram page lists JPEG and PNG only, and M5's generated
  pictures can be WebP. Product photos are already JPEG (photos.py), at most 2000 px.
- Instagram: a feed picture's shape must be between 4:5 (tall) and 1.91:1 (wide), from
  Instagram's own API rules (Zernio's docs don't say; to be confirmed by the live run). One
  outside that is PADDED onto white, never cropped, so no part of the product is cut off.
- Facebook takes the picture as it is.

A clip (video) is passed through untouched: M5 makes 9:16 MP4s, which both platforms take.
"""

from __future__ import annotations

import io
import math

from PIL import Image

TALLEST = 4 / 5            # width / height
WIDEST = 1.91
QUALITY = 90


def for_platform(data: bytes, platform: str) -> bytes:
    """The picture as a JPEG, padded to a shape the platform takes."""
    with Image.open(io.BytesIO(data)) as source:
        picture = _on_white(source)
    if platform == "instagram":
        picture = _within(picture, TALLEST, WIDEST)
    out = io.BytesIO()
    picture.save(out, "JPEG", quality=QUALITY, optimize=True)
    return out.getvalue()


def _on_white(picture: Image.Image) -> Image.Image:
    """RGB, with any transparency laid on white (a JPEG has none)."""
    if picture.mode in ("RGBA", "LA") or (picture.mode == "P" and "transparency" in picture.info):
        rgba = picture.convert("RGBA")
        canvas = Image.new("RGB", rgba.size, (255, 255, 255))
        canvas.paste(rgba, mask=rgba.getchannel("A"))
        return canvas
    return picture.convert("RGB")


def _within(picture: Image.Image, tallest: float, widest: float) -> Image.Image:
    """The picture, padded with white to the nearest allowed shape if it is outside."""
    width, height = picture.size
    ratio = width / height
    if ratio < tallest:                                   # too tall: widen with white sides
        size = (math.ceil(height * tallest), height)      # up, so never still too tall
    elif ratio > widest:                                  # too wide: add white above and below
        size = (width, math.ceil(width / widest))
    else:
        return picture
    canvas = Image.new("RGB", size, (255, 255, 255))
    canvas.paste(picture, ((size[0] - width) // 2, (size[1] - height) // 2))
    return canvas

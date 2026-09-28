"""Deterministic image constraints -- the same discipline campaigns/rules.py applies to
text, applied to pictures. A generated or uploaded image is normalised to one fixed, known
platform-safe shape before it is ever composited or published: never trusted as-is, whatever
size an AI model or a customer's phone camera happened to produce.
"""

from __future__ import annotations

from PIL import Image, ImageOps

# One canonical shape, reused across every platform this app posts to.
#
# Instagram's feed accepts a range from 1.91:1 (landscape) to 4:5 (portrait) -- 4:5 is
# Instagram's own recommended shape, because it is the tallest a single image is shown
# uncropped in the feed and grid. (3:4 is sometimes assumed to be "the portrait ratio", but
# it is actually taller than 4:5 -- 0.75 versus 0.8 -- and outside Instagram's accepted
# range; a 3:4 image gets center-cropped on the way in.) Facebook displays 4:5 without
# complaint, and Google Business Profile's own preference (closer to 4:3, nearer square)
# tolerates a 4:5 crop fine. One shape for everything keeps the pipeline simple; a genuine
# per-platform crop is a real option later if quality ever demands it, not a v1 problem.
TARGET_W, TARGET_H = 1080, 1350            # 4:5 -- matches what placeholder.py already used
ASPECT = TARGET_W / TARGET_H               # 0.8

MAX_BYTES = 8 * 1024 * 1024                # Instagram's own photo cap; GBP's (5MB) is
                                            # smaller but a well-compressed 1080x1350 JPEG
                                            # never gets close to either
MIN_CROPPED_DIM = 720                      # below this, upscaling to TARGET_* looks visibly
                                            # soft -- a warning, not a hard rule: a real
                                            # listing photo almost always clears this easily


def normalize(img: Image.Image) -> tuple[Image.Image, bool]:
    """Crop and resize any image -- AI-generated, customer-uploaded, any size or ratio -- to
    the one canonical shape every post is published at.

    Center-crops to the target aspect ratio first (never stretches or distorts a photo),
    then resizes. Returns (image, was_upscaled) -- was_upscaled is True when the source was
    small enough that reaching TARGET_W/TARGET_H required enlarging it, which is worth
    warning about (a slightly soft image) but never worth refusing outright.
    """
    img = ImageOps.exif_transpose(img)     # phone photos carry rotation in EXIF, not pixels
    img = img.convert("RGB")
    w, h = img.size
    src_aspect = w / h

    if src_aspect > ASPECT:                # wider than the target -- crop the sides
        crop_w = round(h * ASPECT)
        x0 = (w - crop_w) // 2
        img = img.crop((x0, 0, x0 + crop_w, h))
    elif src_aspect < ASPECT:              # taller than the target -- crop top/bottom
        crop_h = round(w / ASPECT)
        y0 = (h - crop_h) // 2
        img = img.crop((0, y0, w, y0 + crop_h))

    was_upscaled = img.size[0] < MIN_CROPPED_DIM
    return img.resize((TARGET_W, TARGET_H), Image.LANCZOS), was_upscaled


def fits_platform_limits(path) -> bool:
    """The last check before a file is handed to the publisher: real platform file-size
    caps, checked on disk rather than assumed from how the file was built."""
    from pathlib import Path
    return Path(path).stat().st_size <= MAX_BYTES

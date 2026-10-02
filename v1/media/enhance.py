"""Lighting-only correction for real photos the customer uploads.

NSW Fair Trading's guidance for property agents: a photo must not be altered so it no longer
truthfully represents the property -- nothing added, nothing removed -- but "adjusting the
lighting effects only to compensate for poor lighting may be acceptable". So this does
exactly that and nothing else, deterministically, with plain arithmetic on the pixels:

- a gentle white balance (a grey-world correction capped at 5% per channel, so a warm
  sunset stays warm and only an obvious colour cast is pulled back),
- an exposure correction when even the photo's highlights are grey (scaled so they sit
  near white again, capped), then a brightness lift if it is still dark (a gamma curve,
  capped),
- a small contrast lift around the photo's own average, only when it looks flat, capped
  so shadows are never crushed -- a full auto-contrast stretch was tried first and made a
  dim, flat photo *darker* by pushing most of it to black.

No geometry, no content, no AI. An AI editor (gpt-image-2.5-sunburst, which the playbook
suggests) re-draws every pixel, and could quietly move a crack, a power line or a fence --
precisely the alteration the guidance forbids. The original upload is always kept; only the
rendered post uses the corrected version, and its provenance says so.
"""

from __future__ import annotations

import math

from PIL import Image, ImageOps, ImageStat

WB_LIMIT = 0.05          # at most +/-5% per channel
DARK = 0.40              # mean luminance below this counts as under-exposed
TARGET = 0.46            # where a dark photo's mean is lifted towards
MIN_GAMMA = 0.65         # the strongest brightening allowed
UNDEREXPOSED_TOP = 215   # highlights below this mean the whole photo was shot too dark
MAX_EXPOSURE_GAIN = 1.6
FLAT_SPAN = 200          # a luminance range narrower than this counts as flat
MAX_GAIN = 1.15          # the most contrast is ever increased


def _percentile(hist: list[int], q: float) -> int:
    target, seen = sum(hist) * q, 0
    for value, count in enumerate(hist):
        seen += count
        if seen >= target:
            return value
    return 255


def lighting(img: Image.Image) -> Image.Image:
    img = ImageOps.exif_transpose(img).convert("RGB")

    r, g, b = ImageStat.Stat(img).mean
    grey = (r + g + b) / 3
    if min(r, g, b) > 1:
        gains = [max(1 - WB_LIMIT, min(1 + WB_LIMIT, grey / c)) for c in (r, g, b)]
        img = Image.merge("RGB", [ch.point(lambda v, k=k: min(255, int(v * k + 0.5)))
                                  for ch, k in zip(img.split(), gains)])

    # Exposure: when even the brightest parts of the photo are grey, it was simply shot too
    # dark -- scale it up so its highlights sit near white again, like an exposure slider.
    top = _percentile(img.convert("L").histogram(), 0.995)
    if 0 < top < UNDEREXPOSED_TOP:
        gain = min(MAX_EXPOSURE_GAIN, 245 / top)
        img = img.point([min(255, int(i * gain + 0.5)) for i in range(256)] * 3)

    lum = ImageStat.Stat(img.convert("L")).mean[0] / 255
    if 0.02 < lum < DARK:
        gamma = max(MIN_GAMMA, min(1.0, math.log(TARGET) / math.log(lum)))
        img = img.point([min(255, int(255 * (i / 255) ** gamma + 0.5)) for i in range(256)] * 3)

    grey_img = img.convert("L")
    hist = grey_img.histogram()
    span = _percentile(hist, 0.995) - _percentile(hist, 0.005)
    if span < FLAT_SPAN:
        gain = min(MAX_GAIN, 230 / max(span, 1))
        mean = ImageStat.Stat(grey_img).mean[0]
        img = img.point([max(0, min(255, int(mean + (i - mean) * gain + 0.5))) for i in range(256)] * 3)
    return img

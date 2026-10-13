"""A post's picture as an Instagram or Facebook Story: one 1080x1920 (9:16) JPEG.

Stories are a separate placement from the feed (docs.zernio.com/platforms/instagram and
/facebook: `platformSpecificData.contentType = "story"`, one image, 9:16, JPEG under 4 MB
for Facebook and 8 MB for Instagram). They show no caption, so the picture has to carry
the post on its own -- which our designed post images already do, headline and all.

A designed 4:5 post image is never cropped: cropping would cut its headline or its
disclosure label. It sits whole in the middle of the frame over a blurred, darkened copy
of itself. A picture that is already tall (a phone photo, close to 9:16) fills the frame.

The file is made when the post publishes (and for the editor's preview), from whatever the
post's picture is at that moment, and remade whenever the picture is newer than it.
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps

import config

W, H = 1080, 1920
TALL_ENOUGH = 0.62          # width / height at or below this fills the frame (9:16 = 0.5625)


def _cover(im: Image.Image, w: int, h: int) -> Image.Image:
    scale = max(w / im.width, h / im.height)
    resized = im.resize((math.ceil(im.width * scale), math.ceil(im.height * scale)), Image.LANCZOS)
    x, y = (resized.width - w) // 2, (resized.height - h) // 2
    return resized.crop((x, y, x + w, y + h))


def compose(picture: Image.Image) -> Image.Image:
    """The 9:16 frame for one picture."""
    im = ImageOps.exif_transpose(picture).convert("RGB")
    if im.width / im.height <= TALL_ENOUGH:
        return _cover(im, W, H)
    backdrop = _cover(im, W, H).filter(ImageFilter.GaussianBlur(48))
    backdrop = Image.blend(backdrop, Image.new("RGB", (W, H), (8, 10, 16)), 0.4)
    scale = min(W / im.width, (H * 0.8) / im.height)
    sharp = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
    backdrop.paste(sharp, ((W - sharp.width) // 2, (H - sharp.height) // 2))
    return backdrop


def path_for(post_id: str) -> Path:
    return Path(config.MEDIA_DIR) / "story" / f"{post_id}.jpg"


def for_post(post: dict) -> Path | None:
    """The post's Story picture, made (or remade) from its current picture. None if the post
    has no picture on disk."""
    src = Path(post["media_path"]) if post.get("media_path") else None
    if src is None or not src.exists():
        return None
    out = path_for(post["id"])
    if out.exists() and out.stat().st_mtime >= src.stat().st_mtime:
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        frame = compose(im)
    tmp = out.with_suffix(".part.jpg")
    frame.save(tmp, "JPEG", quality=88, optimize=True)
    tmp.replace(out)
    return out

"""Reels from photos: a 9:16 video made from a business's own pictures, with no AI video model.

Each photo gets a few seconds of slow Ken Burns movement (a gentle zoom and drift) over a
blurred fill of itself, so a 4:5 post photo sits naturally in a 9:16 frame without cropping
anyone's head off. Short caption cards ride on the lower third in the brand's colours, and
a closing card carries the logo or name and the call to action. Crossfades between photos.

Encoded H.264 / yuv420p / 30 fps with +faststart, the format Instagram Reels, Stories,
Facebook and Zernio all accept (docs.zernio.com/platforms/instagram: 1080x1920, 3-90 s).
ffmpeg comes with the imageio-ffmpeg wheel, so nothing extra is installed on the server.

Rendering ~15 seconds takes a few seconds of CPU; callers run it in the background.
"""

from __future__ import annotations

import logging
import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

from media import compositor

log = logging.getLogger(__name__)

W, H = 1080, 1920
FPS = 30
MIN_SECONDS, MAX_SECONDS = 3, 90          # Instagram Reels limits


@dataclass
class ReelSpec:
    photos: list[Path]
    captions: list[str] = field(default_factory=list)     # one per photo, may be shorter
    end_title: str = ""                                    # usually the business name
    end_line: str = ""                                     # the call to action
    style: dict | None = None                              # brand colours / logo (brand.py settings)
    seconds_per_photo: float = 3.2
    fade_seconds: float = 0.5
    end_seconds: float = 2.6
    size: tuple[int, int] = (W, H)
    fps: int = FPS

    @property
    def duration(self) -> float:
        n = len(self.photos)
        return n * self.seconds_per_photo - max(0, n - 1) * self.fade_seconds + self.end_seconds


def _cover(im: Image.Image, w: int, h: int) -> Image.Image:
    scale = max(w / im.width, h / im.height)
    resized = im.resize((math.ceil(im.width * scale), math.ceil(im.height * scale)), Image.LANCZOS)
    x, y = (resized.width - w) // 2, (resized.height - h) // 2
    return resized.crop((x, y, x + w, y + h))


def _contain(im: Image.Image, w: int, h: int) -> Image.Image:
    scale = min(w / im.width, h / im.height)
    return im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.LANCZOS)


def _base_frame(photo: Image.Image, w: int, h: int) -> tuple[Image.Image, Image.Image]:
    """The blurred backdrop and the sharp photo sized to sit in the frame (slightly larger
    than it, so the slow zoom never shows an edge)."""
    backdrop = _cover(photo, w, h).filter(ImageFilter.GaussianBlur(40))
    backdrop = Image.blend(backdrop, Image.new("RGB", (w, h), (8, 10, 20)), 0.35)
    sharp = _contain(photo, int(w * 1.0), int(h * 0.78))
    if sharp.width < w * 0.98:            # landscape or square: let it fill the width
        sharp = _contain(photo, w, int(h * 0.62))
    return backdrop, sharp


def _ken_burns(backdrop: Image.Image, sharp: Image.Image, t: float, index: int, w: int, h: int) -> Image.Image:
    """t in [0,1]: zoom 1.00 -> 1.08 with a small drift, direction alternating per photo."""
    zoom = 1.0 + 0.08 * t
    sw, sh = int(sharp.width * zoom), int(sharp.height * zoom)
    moving = sharp.resize((sw, sh), Image.BILINEAR)
    drift = (1 if index % 2 == 0 else -1) * int(30 * (t - 0.5))
    frame = backdrop.copy()
    frame.paste(moving, ((w - sw) // 2 + drift, int(h * 0.42 - sh / 2)))
    return frame


def _caption_layer(text: str, style: dict, w: int, h: int) -> Image.Image | None:
    if not text.strip():
        return None
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    font, lines = compositor._fit(text.strip(), "sans", "Bold", w - 200, 3, 74, 44)
    line_h = int(font.size * 1.18)
    box_h = line_h * len(lines) + 70
    y0 = int(h * 0.80) - box_h
    r, g, b = compositor._rgb(style["primary"])
    draw.rounded_rectangle([60, y0, w - 60, y0 + box_h], 28, fill=(r, g, b, 228))
    y = y0 + 35 + int(font.size * 0.95)
    for ln in lines:
        draw.text((w // 2, y), ln, font=font, fill=(255, 255, 255, 255), anchor="ms")
        y += line_h
    ar, ag, ab = compositor._rgb(style["accent"])
    draw.rounded_rectangle([w // 2 - 50, y0 - 18, w // 2 + 50, y0 - 8], 5, fill=(ar, ag, ab, 255))
    return layer


def _end_card(spec: ReelSpec, style: dict, w: int, h: int) -> Image.Image:
    card = Image.new("RGB", (w, h), compositor._rgb(style["primary"]))
    draw = ImageDraw.Draw(card)
    y = int(h * 0.36)
    logo = compositor._logo(style["logo_path"], on_dark=True, max_w=520, max_h=260) if style.get("logo_path") else None
    if logo is not None:
        card.paste(logo, ((w - logo.width) // 2, y - logo.height), logo)
        y += 60
    elif spec.end_title:
        font, lines = compositor._fit(spec.end_title, "serif", "Bold", w - 200, 2, 110, 64)
        for ln in lines:
            draw.text((w // 2, y), ln, font=font, fill=(255, 255, 255), anchor="ms")
            y += int(font.size * 1.15)
        y += 20
    ar, ag, ab = compositor._rgb(style["accent"])
    draw.rounded_rectangle([w // 2 - 70, y, w // 2 + 70, y + 12], 6, fill=(ar, ag, ab))
    y += 120
    if spec.end_line:
        font, lines = compositor._fit(spec.end_line, "sans", "SemiBold", w - 220, 3, 62, 40)
        for ln in lines:
            draw.text((w // 2, y), ln, font=font, fill=(255, 255, 255), anchor="ms")
            y += int(font.size * 1.25)
    return card


def frames(spec: ReelSpec):
    """Every frame of the reel, as RGB bytes, in order."""
    w, h = spec.size
    style = compositor.resolve_style(spec.style)
    per = max(1, int(spec.seconds_per_photo * spec.fps))
    fade = min(per // 2, max(0, int(spec.fade_seconds * spec.fps)))
    bases, captions = [], []
    for i, p in enumerate(spec.photos):
        with Image.open(p) as im:
            bases.append(_base_frame(im.convert("RGB"), w, h))
        captions.append(_caption_layer(spec.captions[i] if i < len(spec.captions) else "", style, w, h))

    def photo_frame(i: int, k: int) -> Image.Image:
        backdrop, sharp = bases[i]
        frame = _ken_burns(backdrop, sharp, k / max(1, per - 1), i, w, h)
        if captions[i] is not None:
            frame = frame.convert("RGBA")
            frame.alpha_composite(captions[i])
            frame = frame.convert("RGB")
        return frame

    n = len(bases)
    for i in range(n):
        start = fade if i > 0 else 0
        end = per - (fade if i < n - 1 else 0)
        for k in range(start, end):
            yield photo_frame(i, k).tobytes()
        if i < n - 1:
            for j in range(fade):                        # crossfade into the next photo
                a = photo_frame(i, per - fade + j)
                b = photo_frame(i + 1, j)
                yield Image.blend(a, b, (j + 1) / (fade + 1)).tobytes()
    end = _end_card(spec, style, w, h)
    last = photo_frame(n - 1, per - 1) if n else end
    for j in range(fade):
        yield Image.blend(last, end, (j + 1) / (fade + 1)).tobytes()
    for _ in range(max(1, int(spec.end_seconds * spec.fps) - fade)):
        yield end.tobytes()


def render(spec: ReelSpec, out_path: Path) -> dict:
    """Write the reel to `out_path` (.mp4) and a cover image beside it. Returns metadata."""
    import imageio_ffmpeg
    if not spec.photos:
        raise ValueError("a reel needs at least one photo")
    if not MIN_SECONDS <= spec.duration <= MAX_SECONDS:
        raise ValueError(f"a reel must run {MIN_SECONDS}-{MAX_SECONDS} seconds; this one would be {spec.duration:.1f}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".part.mp4")
    writer = imageio_ffmpeg.write_frames(
        str(tmp), spec.size, fps=spec.fps, codec="libx264", pix_fmt_out="yuv420p", quality=7,
        macro_block_size=8, output_params=["-movflags", "+faststart", "-preset", "veryfast"])
    writer.send(None)
    count = 0
    for frame in frames(spec):
        writer.send(frame)
        count += 1
    writer.close()
    tmp.replace(out_path)
    poster = out_path.with_suffix(".jpg")
    with Image.open(spec.photos[0]) as im:
        backdrop, sharp = _base_frame(im.convert("RGB"), *spec.size)
        _ken_burns(backdrop, sharp, 0.0, 0, *spec.size).save(poster, "JPEG", quality=88)
    return {"path": str(out_path), "poster": str(poster), "frames": count, "duration": round(count / spec.fps, 2),
            "width": spec.size[0], "height": spec.size[1]}


def probe(path: Path) -> dict:
    """Width, height, duration and codec of a video file, via ffmpeg (there is no ffprobe in
    the imageio-ffmpeg wheel). Raises ValueError for something that isn't a readable video."""
    import imageio_ffmpeg
    try:
        reader = imageio_ffmpeg.read_frames(str(path))
        meta = next(reader)
        reader.close()
    except Exception as exc:
        raise ValueError("That file isn't a video we can read.") from exc
    w, h = meta.get("size") or (0, 0)
    return {"width": int(w), "height": int(h), "duration": float(meta.get("duration") or 0),
            "fps": float(meta.get("fps") or 0), "codec": str(meta.get("codec") or "")}


def normalise_upload(src: Path, out_path: Path) -> dict:
    """Make an uploaded video publishable everywhere: H.264, yuv420p, AAC audio kept, at most
    1080 wide, +faststart. iPhones record HEVC, which Instagram's API rejects."""
    import imageio_ffmpeg
    info = probe(src)
    if info["duration"] and not MIN_SECONDS <= info["duration"] <= MAX_SECONDS:
        raise ValueError(f"Videos need to be between {MIN_SECONDS} and {MAX_SECONDS} seconds long "
                         f"(this one is {info['duration']:.0f}s).")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-i", str(src), "-vf", "scale='min(1080,iw)':-2",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out_path)]
    done = subprocess.run(cmd, capture_output=True, timeout=600)
    if done.returncode != 0:
        raise ValueError("We couldn't process that video. Try exporting it again as an MP4.")
    poster = out_path.with_suffix(".jpg")
    subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-ss", "0.5", "-i", str(out_path), "-frames:v", "1",
                    "-q:v", "3", str(poster)], capture_output=True, timeout=120)
    return {**probe(out_path), "path": str(out_path), "poster": str(poster) if poster.exists() else None}

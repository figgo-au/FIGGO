"""Reels from photos: a 9:16 video made from a business's own pictures, with no AI video model.

Each picture is one scene of a few seconds:

- A real photo fills the whole frame and moves: a slow zoom in or out, or a pan across a
  wide photo, eased so it never starts or stops with a jolt, and drawn at sub-pixel
  positions so it glides instead of stepping a pixel at a time. The move heads for the
  photo's subject (`focus`), which the AI director (media/reel_director.py) reads off the
  photo; without it, the middle.
- A designed picture -- a post image or carousel slide with words on it -- is never
  cropped: it sits whole over a blurred fill of itself and only drifts slightly closer.

A short caption rides on the lower third in the brand's colours and rises into place as
its scene starts (the first one is already there on frame one: the hook has to land
before a thumb moves on). Scenes crossfade. A closing card carries the logo or name and
the call to action. The cover image is the first scene with its caption showing.

Music is optional and only ever the business's own (media/music.py): looped or trimmed to
the reel and faded in and out. A reel without music still carries a silent audio track,
which every platform accepts.

Encoded H.264 / yuv420p / 30 fps with +faststart, the format Instagram Reels, Stories,
Facebook and Zernio all accept (docs.zernio.com/platforms/instagram: 1080x1920, 3-90 s).
ffmpeg comes with the imageio-ffmpeg wheel, so nothing extra is installed on the server.

Rendering ~20 seconds takes 20-40 seconds of CPU; callers run it in the background.
"""

from __future__ import annotations

import logging
import math
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageOps

from media import compositor

log = logging.getLogger(__name__)

W, H = 1080, 1920
FPS = 30
MIN_SECONDS, MAX_SECONDS = 3, 90          # Instagram Reels limits
MOVES = ("zoom_in", "zoom_out", "pan_left", "pan_right")

ZOOM = 0.84               # a zoom scene's tightest frame, as a share of the widest
PAN_SCALE = 0.94          # a pan scene's frame, as a share of the widest (room to travel)
PAN_TRAVEL = 0.6          # how far a pan moves, as a share of the frame's width
FIT_ZOOM = 0.955          # a designed picture only drifts this much closer
CAPTION_BOTTOM = 0.64     # a caption box ends here (share of the height): Instagram's own
                          # caption, buttons and progress bar cover roughly the bottom third
CAPTION_WIDTH = 0.72      # ...and is at most this wide, centred, clear of the like/share column
CAPTION_IN = 0.35         # seconds for a caption to rise into place
CAPTION_DELAY = 0.15      # ...after its scene starts (not the first scene's)
CAPTION_RISE = 0.025      # ...from this far below, as a share of the frame height


@dataclass
class Scene:
    photo: Path
    caption: str = ""
    fit: bool = False                       # words on the picture: show it whole, never crop
    focus: tuple[float, float] = (0.5, 0.5)  # the subject, as fractions of width and height
    move: str = "auto"                      # one of MOVES, or "auto"


@dataclass
class ReelSpec:
    photos: list[Path] = field(default_factory=list)
    captions: list[str] = field(default_factory=list)     # one per photo, may be shorter
    end_title: str = ""                                    # usually the business name
    end_line: str = ""                                     # the call to action
    style: dict | None = None                              # brand colours / logo (brand.py settings)
    seconds_per_photo: float = 3.2
    fade_seconds: float = 0.5
    end_seconds: float = 2.6
    size: tuple[int, int] = (W, H)
    fps: int = FPS
    scenes: list[Scene] | None = None    # with these, `photos` and `captions` are ignored
    music: Path | None = None            # the business's own track (media/music.py)

    def resolved_scenes(self) -> list[Scene]:
        """The scenes to render. Given only photos, each is shown whole (`fit`): with nothing
        saying which pictures carry words, none is cropped."""
        if self.scenes is not None:
            return list(self.scenes)
        return [Scene(photo=p, caption=self.captions[i] if i < len(self.captions) else "", fit=True)
                for i, p in enumerate(self.photos)]

    @property
    def duration(self) -> float:
        n = len(self.resolved_scenes())
        return n * self.seconds_per_photo - max(0, n - 1) * self.fade_seconds + self.end_seconds


# --- geometry ----------------------------------------------------------------------------

def _ease(t: float) -> float:
    """Mostly steady, softened at both ends: a pure ease-in-out stalls during the crossfades,
    a straight line starts and stops with a jolt."""
    t = min(1.0, max(0.0, t))
    return 0.7 * t + 0.3 * (0.5 - 0.5 * math.cos(math.pi * t))


def _ease_out(t: float) -> float:
    t = min(1.0, max(0.0, t))
    return 1 - (1 - t) ** 3


def _cover(im: Image.Image, w: int, h: int) -> Image.Image:
    scale = max(w / im.width, h / im.height)
    resized = im.resize((math.ceil(im.width * scale), math.ceil(im.height * scale)), Image.LANCZOS)
    x, y = (resized.width - w) // 2, (resized.height - h) // 2
    return resized.crop((x, y, x + w, y + h))


def _contain(im: Image.Image, w: int, h: int) -> Image.Image:
    scale = min(w / im.width, h / im.height)
    return im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))), Image.LANCZOS)


def _clamp_centre(c: float, half: float, limit: float) -> float:
    return min(max(c, half), limit - half)


def auto_move(scene: Scene, index: int, aspect: float, frame_aspect: float) -> str:
    """Pan across a photo much wider than the frame; zoom into anything else, alternating
    direction scene by scene so the reel doesn't pump the same way every time."""
    if scene.move in MOVES:
        return scene.move
    if aspect > frame_aspect * 1.6:
        return "pan_right" if index % 2 == 0 else "pan_left"
    return "zoom_in" if index % 2 == 0 else "zoom_out"


class _Shot:
    """One scene's moving picture: frame(t) for t in [0, 1]."""

    def __init__(self, scene: Scene, index: int, w: int, h: int) -> None:
        self.w, self.h = w, h
        with Image.open(scene.photo) as raw:
            im = ImageOps.exif_transpose(raw).convert("RGB")
        if scene.fit:
            self._init_fit(im)
        else:
            self._init_fill(im, scene, index)

    # A designed picture: whole, over a blurred fill, drifting slightly closer.
    def _init_fit(self, im: Image.Image) -> None:
        w, h = self.w, self.h
        card = _cover(im, w, h).filter(ImageFilter.GaussianBlur(max(2, w // 27)))
        card = Image.blend(card, Image.new("RGB", (w, h), (8, 10, 20)), 0.35)
        sharp = _contain(im, w, int(h * 0.80))
        card.paste(sharp, ((w - sharp.width) // 2, int(h * 0.44 - sharp.height / 2)))
        self.src = card
        self.boxes = (self._box(w / 2, h / 2, w, h), self._box(w / 2, h / 2, w * FIT_ZOOM, h * FIT_ZOOM))

    # A real photo: the whole frame, moving toward its subject.
    def _init_fill(self, im: Image.Image, scene: Scene, index: int) -> None:
        w, h = self.w, self.h
        frame_aspect = w / h
        move = auto_move(scene, index, im.width / im.height, frame_aspect)
        # A very large photo is brought down once, so that every frame after is a small
        # resample; a small one is left alone (each frame scales up from it directly).
        max_h = im.height if im.width / im.height > frame_aspect else im.width / frame_aspect
        if max_h > h * 1.6:
            scale = h * 1.25 / max_h
            im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
        self.src = im
        sw, sh = im.size
        mh = min(sh, sw / frame_aspect)
        mw = mh * frame_aspect
        fx, fy = scene.focus[0] * sw, scene.focus[1] * sh
        if move.startswith("zoom"):
            wide = self._box(_clamp_centre(fx, mw / 2, sw), _clamp_centre(fy, mh / 2, sh), mw, mh)
            zw, zh = mw * ZOOM, mh * ZOOM
            close = self._box(_clamp_centre(fx, zw / 2, sw), _clamp_centre(fy, zh / 2, sh), zw, zh)
            self.boxes = (wide, close) if move == "zoom_in" else (close, wide)
        else:
            pw, ph = mw * PAN_SCALE, mh * PAN_SCALE
            travel = min(sw - pw, PAN_TRAVEL * pw)
            cy = _clamp_centre(fy, ph / 2, sh)
            a = _clamp_centre(fx - travel / 2, pw / 2, sw)
            b = _clamp_centre(a + travel, pw / 2, sw)
            a = _clamp_centre(b - travel, pw / 2, sw)
            left, right = self._box(a, cy, pw, ph), self._box(b, cy, pw, ph)
            self.boxes = (left, right) if move == "pan_right" else (right, left)

    @staticmethod
    def _box(cx: float, cy: float, bw: float, bh: float) -> tuple[float, float, float, float]:
        return (cx - bw / 2, cy - bh / 2, cx + bw / 2, cy + bh / 2)

    def frame(self, t: float) -> Image.Image:
        e = _ease(t)
        a, b = self.boxes
        sw, sh = self.src.size
        x0, y0, x1, y1 = (a[i] + (b[i] - a[i]) * e for i in range(4))
        # resize() with a fractional box: sub-pixel exact, and three times faster than a
        # transform at this size.
        box = (max(0.0, x0), max(0.0, y0), min(float(sw), x1), min(float(sh), y1))
        return self.src.resize((self.w, self.h), Image.BICUBIC, box=box)


# --- captions and the end card -----------------------------------------------------------

class _Caption:
    """A caption box, cut to its own size, with its rise-in frames worked out once."""

    def __init__(self, text: str, style: dict, w: int, h: int, fps: int) -> None:
        layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        draw = ImageDraw.Draw(layer)
        k = w / W
        inner = int(w * CAPTION_WIDTH) - 2 * int(44 * k)
        font, lines = compositor._fit(text.strip(), "sans", "Bold", inner, 3,
                                      max(10, int(70 * k)), max(8, int(44 * k)))
        line_h = int(font.size * 1.18)
        pad = int(35 * k)
        box_h = line_h * len(lines) + 2 * pad
        text_w = max(compositor._tracked_width(ln, font, 0) for ln in lines)
        box_w = min(int(w * CAPTION_WIDTH), int(text_w) + 2 * int(44 * k))
        y0 = int(h * CAPTION_BOTTOM) - box_h
        r, g, b = compositor._rgb(style["primary"])
        draw.rounded_rectangle([(w - box_w) // 2, y0, (w + box_w) // 2, y0 + box_h], max(2, int(28 * k)),
                               fill=(r, g, b, 228))
        y = y0 + pad + int(font.size * 0.95)
        for ln in lines:
            draw.text((w // 2, y), ln, font=font, fill=(255, 255, 255, 255), anchor="ms")
            y += line_h
        ar, ag, ab = compositor._rgb(style["accent"])
        draw.rounded_rectangle([w // 2 - int(50 * k), y0 - int(18 * k), w // 2 + int(50 * k), y0 - int(8 * k)],
                               max(1, int(5 * k)), fill=(ar, ag, ab, 255))
        bbox = layer.getbbox() or (0, 0, 1, 1)
        self.x, self.y = bbox[0], bbox[1]
        crop = layer.crop(bbox)
        self.rgb, self.alpha = crop.convert("RGB"), crop.getchannel("A")
        self.rise = max(1, int(h * CAPTION_RISE))
        n = max(1, int(CAPTION_IN * fps))
        self.steps = [(self.alpha.point(lambda v, f=_ease_out((i + 1) / n): int(v * f)),
                       int(self.rise * (1 - _ease_out((i + 1) / n)))) for i in range(n)]

    def draw_on(self, frame: Image.Image, since: float, fps: int) -> None:
        """Paste onto `frame`, `since` seconds after the caption started to appear."""
        if since < 0:
            return
        i = int(since * fps)
        mask, dy = self.steps[i] if i < len(self.steps) else (self.alpha, 0)
        frame.paste(self.rgb, (self.x, self.y + dy), mask)


def _end_card(spec: ReelSpec, style: dict, w: int, h: int) -> Image.Image:
    card = Image.new("RGB", (w, h), compositor._rgb(style["primary"]))
    draw = ImageDraw.Draw(card)
    k = w / W
    y = int(h * 0.36)
    logo = compositor._logo(style["logo_path"], on_dark=True, max_w=int(520 * k), max_h=int(260 * k)) if style.get("logo_path") else None
    if logo is not None:
        card.paste(logo, ((w - logo.width) // 2, y - logo.height), logo)
        y += int(60 * k)
    elif spec.end_title:
        font, lines = compositor._fit(spec.end_title, "serif", "Bold", w - int(200 * k), 2,
                                      max(10, int(110 * k)), max(8, int(64 * k)))
        for ln in lines:
            draw.text((w // 2, y), ln, font=font, fill=(255, 255, 255), anchor="ms")
            y += int(font.size * 1.15)
        y += int(20 * k)
    ar, ag, ab = compositor._rgb(style["accent"])
    draw.rounded_rectangle([w // 2 - int(70 * k), y, w // 2 + int(70 * k), y + max(2, int(12 * k))],
                           max(1, int(6 * k)), fill=(ar, ag, ab))
    y += int(120 * k)
    # "Message us to book · 02 9555 8100": the call to action, then the contact on its own line.
    cta, _, contact = (spec.end_line or "").partition(" · ")
    if cta:
        font, lines = compositor._fit(cta, "sans", "SemiBold", w - int(220 * k), 3,
                                      max(10, int(62 * k)), max(8, int(40 * k)))
        for ln in lines:
            draw.text((w // 2, y), ln, font=font, fill=(255, 255, 255), anchor="ms")
            y += int(font.size * 1.25)
    if contact:
        y += int(18 * k)
        font, lines = compositor._fit(contact, "sans", "Medium", w - int(220 * k), 2,
                                      max(10, int(50 * k)), max(8, int(34 * k)))
        for ln in lines:
            draw.text((w // 2, y), ln, font=font, fill=(255, 255, 255, 215), anchor="ms")
            y += int(font.size * 1.25)
    return card


# --- the reel ----------------------------------------------------------------------------

def frames(spec: ReelSpec):
    """Every frame of the reel, as RGB images, in order."""
    w, h = spec.size
    fps = spec.fps
    style = compositor.resolve_style(spec.style)
    scenes = spec.resolved_scenes()
    per = max(1, int(spec.seconds_per_photo * fps))
    fade = min(per // 2, max(0, int(spec.fade_seconds * fps)))
    shots = [_Shot(s, i, w, h) for i, s in enumerate(scenes)]
    captions = [_Caption(s.caption, style, w, h, fps) if s.caption.strip() else None for s in scenes]

    def scene_frame(i: int, k: int) -> Image.Image:
        """Frame k (0 .. per-1) of scene i."""
        frame = shots[i].frame(k / max(1, per - 1))
        cap = captions[i]
        if cap is not None:
            # The first caption is there from the start; the rest rise in once their scene
            # has come through the crossfade.
            start = 0 if i == 0 else fade + int(CAPTION_DELAY * fps)
            cap.draw_on(frame, (k - start) / fps if i else CAPTION_IN, fps)
        return frame

    n = len(shots)
    for i in range(n):
        start = fade if i > 0 else 0
        end = per - (fade if i < n - 1 else 0)
        for k in range(start, end):
            yield scene_frame(i, k)
        if i < n - 1:
            for j in range(fade):                        # crossfade into the next scene
                a = scene_frame(i, per - fade + j)
                b = scene_frame(i + 1, j)
                yield Image.blend(a, b, _ease((j + 1) / (fade + 1)))
    end_card = _end_card(spec, style, w, h)
    last = scene_frame(n - 1, per - 1) if n else end_card
    for j in range(fade):
        yield Image.blend(last, end_card, _ease((j + 1) / (fade + 1)))
    for _ in range(max(1, int(spec.end_seconds * fps) - fade)):
        yield end_card


def _ffmpeg() -> str:
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def _add_audio(silent: Path, out: Path, music: Path | None, seconds: float) -> None:
    """Put an audio track on the video: the business's music, looped or trimmed to length
    and faded in and out, or silence. The picture is copied, not re-encoded."""
    if music is not None:
        fade_out = min(1.5, seconds / 3)
        audio_in = ["-stream_loop", "-1", "-i", str(music)]
        audio_filter = ["-af", f"afade=t=in:st=0:d=0.6,afade=t=out:st={max(0.0, seconds - fade_out):.2f}:d={fade_out:.2f}"]
    else:
        audio_in = ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
        audio_filter = []
    cmd = [_ffmpeg(), "-y", "-i", str(silent), *audio_in, "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
           *audio_filter, "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-t", f"{seconds:.3f}",
           "-movflags", "+faststart", str(out)]
    done = subprocess.run(cmd, capture_output=True, timeout=300)
    if done.returncode != 0:
        tail = done.stderr.decode("utf-8", "replace").strip().splitlines()[-1:] or [""]
        if music is not None:
            raise ValueError(f"We couldn't add that music to the reel ({tail[0][:120]}).")
        log.warning("couldn't add a silent track, keeping the video without audio: %s", tail[0][:200])
        silent.replace(out)


def render(spec: ReelSpec, out_path: Path) -> dict:
    """Write the reel to `out_path` (.mp4) and a cover image beside it. Returns metadata."""
    import imageio_ffmpeg
    scenes = spec.resolved_scenes()
    if not scenes:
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
    cover = None
    cover_at = min(int(0.6 * spec.fps), max(0, int(spec.seconds_per_photo * spec.fps) - 1))
    for frame in frames(spec):
        if count == cover_at:
            cover = frame.copy()
        writer.send(frame.tobytes())
        count += 1
    writer.close()
    seconds = count / spec.fps
    try:
        _add_audio(tmp, out_path, Path(spec.music) if spec.music else None, seconds)
    finally:
        tmp.unlink(missing_ok=True)
    poster = out_path.with_suffix(".jpg")
    (cover or Image.new("RGB", spec.size)).save(poster, "JPEG", quality=88)
    return {"path": str(out_path), "poster": str(poster), "frames": count, "duration": round(seconds, 2),
            "width": spec.size[0], "height": spec.size[1], "music": bool(spec.music)}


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


def has_audio(path: Path) -> bool:
    done = subprocess.run([_ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, timeout=60)
    return "Audio:" in done.stderr.decode("utf-8", "replace")


# --- the owner's own finished video ------------------------------------------------------

VERTICAL = 0.62           # width / height at or below this already fills a phone screen
FPS_RANGE = (23, 60)      # Instagram's accepted frame rates; anything else becomes 30
MAX_RATE = "8M"           # keeps a 60 s Story under Instagram's 100 MB and every platform's caps
HDR_TRANSFERS = ("arib-std-b67", "smpte2084")   # HLG (iPhone) and PQ
# HDR to ordinary (SDR) video. Without it an iPhone's HDR clip comes out grey and flat.
TONEMAP = ("zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=tonemap=hable:desat=0,"
           "zscale=t=bt709:m=bt709:r=tv")
_filters: set[str] | None = None


def _has_filter(name: str) -> bool:
    global _filters
    if _filters is None:
        done = subprocess.run([_ffmpeg(), "-hide_banner", "-filters"], capture_output=True, timeout=60)
        _filters = {ln.split()[1] for ln in done.stdout.decode("utf-8", "replace").splitlines()
                    if len(ln.split()) > 2 and ln.startswith(" ")}
    return name in _filters


def stream_info(path: Path) -> dict:
    """What a video file is, read from ffmpeg's own description of it (the imageio-ffmpeg
    wheel has no ffprobe): the size it is *shown* at (phones store portrait video sideways
    with a rotation flag), duration, frame rate, codec, whether it's HDR and has sound.
    Raises ValueError for anything that isn't a readable video."""
    import re
    done = subprocess.run([_ffmpeg(), "-hide_banner", "-i", str(path)], capture_output=True, timeout=120)
    err = done.stderr.decode("utf-8", "replace")
    line = next((ln for ln in err.splitlines() if ": Video:" in ln), None)
    size = re.search(r", (\d{2,5})x(\d{2,5})[ ,\[]", line or "")
    if not line or not size:
        raise ValueError("That file isn't a video we can read.")
    w, h = int(size.group(1)), int(size.group(2))
    rotation = re.search(r"rotation of (-?[\d.]+) degrees", err)
    if rotation and round(abs(float(rotation.group(1)))) % 180 == 90:
        w, h = h, w
    dur = re.search(r"Duration: (\d+):(\d+):([\d.]+)", err)
    fps = re.search(r"([\d.]+) fps", line)
    # The pixel format and its colour description: "yuv420p10le(tv, bt2020nc/bt2020/arib-std-b67)".
    colour = re.search(r"(?:yuv|yuvj|p01|nv|gbr)\w*\(([^()]*)\)", line)
    transfer = colour.group(1).split("/")[-1].split(",")[0].strip() if colour else ""
    return {"width": w, "height": h,
            "duration": int(dur.group(1)) * 3600 + int(dur.group(2)) * 60 + float(dur.group(3)) if dur else 0.0,
            "fps": float(fps.group(1)) if fps else 0.0, "codec": line.split(": Video:")[1].split()[0].strip(","),
            "hdr": transfer in HDR_TRANSFERS, "has_audio": ": Audio:" in err}


def frame_at(path: Path, seconds: float, out: Path, *, hdr: bool = False) -> Path:
    """One frame of a video as a JPEG (upright; tone-mapped when it's HDR)."""
    out.parent.mkdir(parents=True, exist_ok=True)
    vf = [TONEMAP] if hdr and _has_filter("zscale") else []
    vf.append("scale='min(1080,iw)':-2")
    done = subprocess.run([_ffmpeg(), "-y", "-ss", f"{max(0.0, seconds):.2f}", "-i", str(path), "-frames:v", "1",
                           "-vf", ",".join(vf), "-q:v", "3", str(out)], capture_output=True, timeout=120)
    if done.returncode != 0 or not out.exists():
        raise ValueError("We couldn't read a frame from that video.")
    return out


def check_length(seconds: float, *, story: bool = False) -> None:
    longest = 60 if story else MAX_SECONDS
    if not MIN_SECONDS <= seconds <= longest:
        what = "A Story video" if story else "Videos"
        raise ValueError(f"{what} need to be between {MIN_SECONDS} and {longest} seconds long "
                         f"(this one is {seconds:.0f}s).")


def normalise_upload(src: Path, out_path: Path, *, fit: str = "fill") -> dict:
    """Make an owner's finished video publishable everywhere, changing as little as possible:
    H.264 / yuv420p / AAC, at most 1080 wide, constant 23-60 fps, under 8 Mbps, +faststart.

    - iPhones record HEVC (which Instagram's API rejects) and, by default, HDR, which comes
      out grey unless it's tone-mapped -- done here when the clip says it's HDR.
    - Portrait clips stored sideways are turned upright (ffmpeg applies the rotation flag).
    - fit="fill": a landscape or square clip is placed whole on a 1080x1920 frame over a soft,
      darkened blur of itself, instead of the black bars Reels and Stories would add.
      fit="original" keeps its own shape. An already-vertical clip is the same either way.
    - A clip with no sound gets a silent track, like every reel we make."""
    info = stream_info(src)
    if info["duration"]:
        check_length(info["duration"])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pre = []
    if info["hdr"]:
        if _has_filter("zscale"):
            pre.append(TONEMAP)
        else:
            log.warning("HDR video but this ffmpeg has no zscale; colours may look flat")
    if info["fps"] and not FPS_RANGE[0] <= info["fps"] <= FPS_RANGE[1]:
        pre.append("fps=30")
    head = ",".join(pre + [""]) if pre else ""
    vertical = info["width"] / max(1, info["height"]) <= VERTICAL
    if fit == "fill" and not vertical:
        graph = (f"[0:v]{head}split=2[a][b];"
                 f"[a]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,boxblur=12:2,"
                 f"scale={W}:{H},eq=brightness=-0.06[bg];"
                 f"[b]scale={W}:-2[fg];[bg][fg]overlay=(W-w)/2:(H-h)/2,format=yuv420p[v]")
    else:
        graph = f"[0:v]{head}scale='min({W},iw)':-2,format=yuv420p[v]"
    audio_in = [] if info["has_audio"] else ["-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000"]
    audio_map = ["-map", "0:a:0"] if info["has_audio"] else ["-map", "1:a:0", "-shortest"]
    cmd = [_ffmpeg(), "-y", "-i", str(src), *audio_in, "-filter_complex", graph, "-map", "[v]", *audio_map,
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", "-maxrate", MAX_RATE, "-bufsize", "16M",
           "-profile:v", "high", "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709",
           "-color_trc", "bt709", "-c:a", "aac", "-b:a", "128k", "-ac", "2", "-movflags", "+faststart", str(out_path)]
    done = subprocess.run(cmd, capture_output=True, timeout=900)
    if done.returncode != 0:
        log.warning("ffmpeg refused an upload: %s", done.stderr.decode("utf-8", "replace")[-400:])
        raise ValueError("We couldn't process that video. Try exporting it again as an MP4.")
    poster = frame_at(out_path, min(0.5, info["duration"] / 2 if info["duration"] else 0.5), out_path.with_suffix(".jpg"))
    after = stream_info(out_path)
    return {**after, "path": str(out_path), "poster": str(poster),
            "source": {k: info[k] for k in ("width", "height", "fps", "codec", "hdr", "has_audio")},
            "filled": fit == "fill" and not vertical}

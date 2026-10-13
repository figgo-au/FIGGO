"""Music for reels: tracks the business uploads, which it owns or is licensed to use.

There is no built-in music. Instagram's own music library can't be attached through the API
(Zernio's `audioConfiguration` needs a Facebook-login connection and a catalogue id, and is
refused on Stories), and putting a track we don't hold a licence for under a client's post
is a copyright strike on their account. So a reel is silent unless the owner supplies a
track and ticks that they have the right to use it -- the same rule as their photos.

Stored beside the brand kit, per business: DATA_DIR/music/<business>/ with an index.json.
The reel renderer (media/video.py) loops or trims the track to the reel's length and fades
it in and out.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

import config

ALLOWED = {"audio/mpeg": ".mp3", "audio/mp3": ".mp3", "audio/mp4": ".m4a", "audio/x-m4a": ".m4a",
           "audio/m4a": ".m4a", "audio/aac": ".aac", "audio/wav": ".wav", "audio/x-wav": ".wav",
           "audio/wave": ".wav"}
MAX_BYTES = 20 * 1024 * 1024
MAX_TRACKS = 20
MIN_SECONDS = 3
RIGHTS_TEXT = ("I own this music, or have a licence to use it in my business's social media "
               "videos.")

_lock = threading.Lock()


class MusicError(Exception):
    """Something the owner should be told about their upload."""


def _dir(business_id: str) -> Path:
    safe = "".join(c for c in business_id if c.isalnum() or c in "-_")
    if not safe:
        raise MusicError("bad business id")
    return config.DATA_DIR / "music" / safe


def _load(business_id: str) -> dict:
    path = _dir(business_id) / "index.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _save(business_id: str, data: dict) -> None:
    path = _dir(business_id) / "index.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def duration_of(path: Path) -> float:
    """Seconds of audio in a file, read with ffmpeg. Raises MusicError if it isn't audio."""
    import re
    import subprocess

    import imageio_ffmpeg
    done = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-i", str(path)],
                          capture_output=True, timeout=60)
    err = done.stderr.decode("utf-8", "replace")
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", err)
    if not m or "Audio:" not in err:
        raise MusicError("That doesn't look like a music file we can read. Try an MP3 or M4A.")
    h, mnt, s = m.groups()
    return int(h) * 3600 + int(mnt) * 60 + float(s)


def list_tracks(business_id: str) -> list[dict]:
    with _lock:
        data = _load(business_id)
    return sorted(data.values(), key=lambda t: t["uploaded_at"], reverse=True)


def get_track(business_id: str, track_id: str) -> dict | None:
    with _lock:
        track = _load(business_id).get(track_id)
    return track if track and Path(track["path"]).exists() else None


def save_track(business_id: str, filename: str, content_type: str, blob: bytes, *, rights: bool) -> dict:
    if not rights:
        raise MusicError("Please confirm you have the right to use this music first.")
    ext = ALLOWED.get(content_type) or {".mp3": ".mp3", ".m4a": ".m4a", ".aac": ".aac", ".wav": ".wav"}.get(
        Path(filename or "").suffix.lower())
    if not ext:
        raise MusicError("Music only: MP3, M4A, AAC or WAV.")
    if len(blob) > MAX_BYTES:
        raise MusicError(f"That file is {len(blob) // 1024 // 1024}MB. The limit is 20MB.")
    if not blob:
        raise MusicError("That file is empty.")
    with _lock:
        data = _load(business_id)
        if len(data) >= MAX_TRACKS:
            raise MusicError(f"You can keep {MAX_TRACKS} tracks. Remove one first.")
        track_id = f"track_{uuid.uuid4().hex[:10]}"
        path = _dir(business_id) / f"{track_id}{ext}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        try:
            seconds = duration_of(path)
        except MusicError:
            path.unlink(missing_ok=True)
            raise
        if seconds < MIN_SECONDS:
            path.unlink(missing_ok=True)
            raise MusicError(f"That track is under {MIN_SECONDS} seconds long.")
        track = {"id": track_id, "name": Path(filename or "music").stem[:80] or "Music", "path": str(path),
                 "duration": round(seconds, 1), "rights_confirmed": True,
                 "uploaded_at": datetime.now(timezone.utc).isoformat()}
        data[track_id] = track
        _save(business_id, data)
    return track


def delete_track(business_id: str, track_id: str) -> bool:
    with _lock:
        data = _load(business_id)
        track = data.pop(track_id, None)
        if track is None:
            return False
        Path(track["path"]).unlink(missing_ok=True)
        _save(business_id, data)
    return True


def public(track: dict) -> dict:
    return {k: track[k] for k in ("id", "name", "duration", "uploaded_at")}

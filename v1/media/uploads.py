"""Real photos for a specific campaign -- a listing's actual rooms, a shop's actual
counter -- not a style reference and not the finished post image.

This is deliberately a separate surface from brand.py's style references. Style references
exist only to show the AI a *look* to imitate; they are never posted. These are the opposite:
never shown to an image model, never altered in a way that changes what they depict --
normalized (cropped/resized, see media/rules.py) at compose time, nothing more -- and used
directly as a post's background. They are the only pictures an "offer" or "proof" post may
ever show (campaigns/creative.py): an AI image never stands in for a specific real property
or product. With none uploaded, those posts are brand graphics that say what to upload, and
adding photos here re-picks them straight away (app.py's upload endpoint).

Same storage shape and API as brand.py, scoped by campaign_id instead of business_id.
"""

from __future__ import annotations

import io
import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, UnidentifiedImageError

import config
from media import rules

ALLOWED = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp"}
MAX_BYTES = 12 * 1024 * 1024   # real camera photos run larger than brand references
MAX_PHOTOS = 20

_lock = threading.Lock()


class UploadError(Exception):
    """Something the customer should be told about their upload."""


def _dir(campaign_id: str) -> Path:
    safe = "".join(c for c in campaign_id if c.isalnum() or c in "-_")
    if not safe:
        raise UploadError("bad campaign id")
    return config.MEDIA_DIR / "campaign_photos" / safe


def _index_path(campaign_id: str) -> Path:
    return _dir(campaign_id) / "index.json"


def _load(campaign_id: str) -> dict:
    path = _index_path(campaign_id)
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def _save(campaign_id: str, data: dict) -> None:
    path = _index_path(campaign_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def list_photos(campaign_id: str) -> list[dict]:
    with _lock:
        data = _load(campaign_id)
    return sorted(data.values(), key=lambda p: p["uploaded_at"])


def save_photo(campaign_id: str, filename: str, content_type: str, blob: bytes,
               post_id: str = "") -> dict:
    """Store a real photo for this campaign. With `post_id`, it answers that one post's photo
    request and only that post uses it; without, it's one of the listing's own photos, which
    every property post in the campaign draws from."""
    if content_type not in ALLOWED:
        raise UploadError("Photos only -- JPG, PNG or WebP.")
    if len(blob) > MAX_BYTES:
        raise UploadError(f"That file is {len(blob) // 1024 // 1024}MB. The limit is 12MB.")

    try:
        with Image.open(io.BytesIO(blob)) as probe:
            probe.verify()   # catches a truncated or fake-extension file before it's stored
        with Image.open(io.BytesIO(blob)) as probe:
            _, upscaled = rules.normalize(probe)
    except UnidentifiedImageError:
        raise UploadError("That doesn't look like a real image file.")

    with _lock:
        data = _load(campaign_id)
        if len(data) >= MAX_PHOTOS:
            raise UploadError(f"You can attach {MAX_PHOTOS} photos to one campaign. Remove one first.")

        photo_id = f"photo_{uuid.uuid4().hex[:10]}"
        path = _dir(campaign_id) / f"{photo_id}{ALLOWED[content_type]}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)

        photo = {
            "id": photo_id,
            "filename": filename[:120],
            "content_type": content_type,
            "path": str(path),
            "low_res": upscaled,   # a real, non-blocking warning -- see media/rules.py
            "post_id": post_id,
            "uploaded_at": datetime.now(timezone.utc).isoformat(),
        }
        data[photo_id] = photo
        _save(campaign_id, data)
    return photo


def get_photo(campaign_id: str, photo_id: str) -> dict | None:
    with _lock:
        return _load(campaign_id).get(photo_id)


def delete_photo(campaign_id: str, photo_id: str) -> bool:
    with _lock:
        data = _load(campaign_id)
        photo = data.pop(photo_id, None)
        if photo is None:
            return False
        Path(photo["path"]).unlink(missing_ok=True)
        _save(campaign_id, data)
    return True

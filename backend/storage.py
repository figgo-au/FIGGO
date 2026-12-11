"""File storage: the only code that talks to Supabase Storage.

FIGGO keeps its files (product photos, so far) in ONE private bucket of the shared
Supabase project, "figgo-files". The prototype's buckets are never touched. Private means
nobody can fetch a file by its address: the server reads it with the secret key and hands
it only to the business it belongs to (app.py).

To create the bucket once (safe to run again):

    cd backend && .venv/Scripts/python -m storage      (Windows; Mac: .venv/bin/python)
"""

from __future__ import annotations

import logging
from urllib.parse import quote

import httpx

import config

log = logging.getLogger(__name__)

BUCKET = "figgo-files"
TIMEOUT_SECONDS = 30


class StorageError(Exception):
    """Storage refused or failed. `status` is its HTTP status, or 0 for no usable answer."""

    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status


def is_configured() -> bool:
    return bool(config.SUPABASE_URL and config.SUPABASE_SERVICE_ROLE_KEY)


def _send(method: str, url: str, *, content: bytes | None = None, json: dict | None = None,
          headers: dict | None = None) -> httpx.Response:
    """The one network call. Tests replace this with a fake Storage."""
    key = config.SUPABASE_SERVICE_ROLE_KEY
    return httpx.request(method, url, content=content, json=json, timeout=TIMEOUT_SECONDS,
                         headers={"apikey": key, "Authorization": f"Bearer {key}", **(headers or {})})


def _call(method: str, path: str, **kwargs) -> httpx.Response:
    if not is_configured():
        raise StorageError(0, "file storage is not set up on this server (SUPABASE_SERVICE_ROLE_KEY)")
    try:
        response = _send(method, f"{config.SUPABASE_URL}/storage/v1{path}", **kwargs)
    except httpx.HTTPError as exc:
        raise StorageError(0, f"could not reach file storage: {exc}") from exc
    if response.status_code >= 400:
        log.warning("storage %s %s answered %s: %s", method, path, response.status_code, response.text[:300])
        raise StorageError(response.status_code, f"file storage answered {response.status_code}")
    return response


def _object(path: str) -> str:
    # Our own paths ("<business>/<product>/<photo>.jpg"). A part that is empty, "." or ".."
    # could step outside the bucket, so it is refused; every other part is quoted.
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"not a file path inside the bucket: {path!r}")
    return f"/object/{BUCKET}/" + "/".join(quote(part, safe="") for part in parts)


def upload(path: str, data: bytes, content_type: str) -> None:
    """Store a new file. Never overwrites: a path is used once."""
    _call("POST", _object(path), content=data,
          headers={"Content-Type": content_type, "x-upsert": "false"})


def download(path: str) -> bytes:
    return _call("GET", _object(path)).content


def signed_url(path: str, seconds: int = 3600) -> str:
    """A link to one file that works without a key, for `seconds`. For files too big to pass
    through the server (a reel: Vercel answers at most about 4.5 MB). Only ever given to the
    business the file belongs to (app.py)."""
    answer = _call("POST", _object(path).replace("/object/", "/object/sign/", 1),
                   json={"expiresIn": seconds}).json()
    link = answer.get("signedURL") or answer.get("signedUrl")
    if not link:
        raise StorageError(0, "file storage gave no signed link")
    return f"{config.SUPABASE_URL}/storage/v1{link}"


def remove(path: str) -> None:
    _call("DELETE", _object(path))


def ensure_bucket() -> str:
    """Create FIGGO's private bucket if it isn't there yet. Returns what happened."""
    try:
        _call("POST", "/bucket", json={"id": BUCKET, "name": BUCKET, "public": False,
                                       "file_size_limit": 50 * 1024 * 1024})   # a 720p reel can pass 10 MB
        return f"created the private bucket {BUCKET}"
    except StorageError as exc:
        if exc.status in (400, 409):          # Supabase's answer when it already exists
            return f"the bucket {BUCKET} is already there"
        raise


if __name__ == "__main__":
    print(ensure_bucket())

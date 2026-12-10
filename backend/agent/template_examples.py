"""Find each template's example on Pexels (free stock photos and videos), once, by hand:

    .venv/Scripts/python -m agent template-examples [--all] [--only ID ...] [--pick N]

For every template without an example (--all: every template), it searches Pexels with the
template's `search` words, in the shape the template is used at (portrait for posts and
reels, square for the profile image), and writes the first result not already used by
another template into templates.json: the picture (or the video and its still), its size,
the photographer and the Pexels page. Then look at the gallery and fix any that don't show
the look: change the template's `search` and run it again with --only ID (or --pick 2 for
the second result).

It needs PEXELS_API_KEY in backend/.env (free: https://www.pexels.com/api/). Pexels' licence
lets FIGGO show the photos and videos free; the gallery credits each photographer and links
to Pexels, as Pexels asks.
"""

from __future__ import annotations

import json

import httpx

import config
from agent import templates

PHOTOS = "https://api.pexels.com/v1/search"
VIDEOS = "https://api.pexels.com/videos/search"
PER_PAGE = 15


def _get(url: str, params: dict) -> dict:
    """The only network call in this file. Tests replace it."""
    response = httpx.get(url, params=params, headers={"Authorization": config.PEXELS_API_KEY}, timeout=30)
    response.raise_for_status()
    return response.json()


def _orientation(template: dict) -> str:
    return "square" if template["use"] == "profile" else "portrait"


def _photo_example(photo: dict) -> dict:
    src = photo["src"]
    return {"type": "photo", "src": src.get("large") or src["original"], "thumb": src.get("medium"),
            "width": photo.get("width"), "height": photo.get("height"),
            "alt": photo.get("alt") or "", "credit": photo["photographer"],
            "credit_url": photo.get("photographer_url"), "source_url": photo["url"]}


def _video_example(video: dict) -> dict | None:
    # The smallest MP4 at least 540 wide: enough for a gallery card, light to load.
    files = sorted((f for f in video.get("video_files") or []
                    if f.get("file_type") == "video/mp4" and (f.get("width") or 0) >= 540),
                   key=lambda f: f.get("width") or 0)
    if not files:
        return None
    return {"type": "video", "src": files[0]["link"], "poster": video.get("image"),
            "width": files[0].get("width"), "height": files[0].get("height"),
            "alt": "", "credit": (video.get("user") or {}).get("name") or "Pexels",
            "credit_url": (video.get("user") or {}).get("url"), "source_url": video["url"]}


def find(template: dict, used: set[str], pick: int = 1) -> dict | None:
    """The template's example: the `pick`th result not already used by another template."""
    params = {"query": template["search"], "orientation": _orientation(template), "per_page": PER_PAGE}
    if template["use"] == "reel":
        found = [_video_example(v) for v in _get(VIDEOS, {**params, "size": "medium"}).get("videos") or []]
    else:
        found = [_photo_example(p) for p in _get(PHOTOS, params).get("photos") or []]
    fresh = [e for e in found if e and e["source_url"] not in used]
    return fresh[pick - 1] if len(fresh) >= pick else None


def run(*, everything: bool = False, only: list[str] | None = None, pick: int = 1) -> list[str]:
    """Fill the examples in templates.json. Returns what happened, one line per template."""
    if not config.PEXELS_API_KEY:
        raise SystemExit("PEXELS_API_KEY isn't set in backend/.env (free: https://www.pexels.com/api/)")
    data = json.loads(templates.FILE.read_text(encoding="utf-8"))
    used = {t["example"]["source_url"] for t in data["templates"] if t.get("example")}
    report = []
    for t in data["templates"]:
        wanted = t["id"] in only if only else (everything or t.get("example") is None)
        if not wanted:
            continue
        if t.get("example"):
            used.discard(t["example"]["source_url"])
        example = find(t, used, pick)
        if example is None:
            report.append(f"{t['id']}: nothing found for {t['search']!r}; change its search words")
            continue
        t["example"] = example
        used.add(example["source_url"])
        report.append(f"{t['id']}: {example['type']} by {example['credit']}, {example['source_url']}")
    templates.check(data)
    templates.FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    templates.catalogue.cache_clear()
    return report

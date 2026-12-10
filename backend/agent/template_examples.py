"""Find each template's example, once, by hand: a free stock photo from Unsplash (pictures)
or a free stock video from Pixabay (reels).

    .venv/Scripts/python -m agent template-examples [--all] [--only ID ...] [--pick N]

For every template without an example (--all: every template), it searches with the
template's `search` words, in the shape the template is used at (square for the profile
image, portrait for posts and reels), and writes the first result not already used by
another template into templates.json: the photo (or the video and its still), its size, who
made it and its page. Then look at the gallery and fix any that don't show the look: change
the template's `search` and run it again with --only ID (or --pick 2 for the second result).

Keys (free; in backend/.env, never in the repo):
- UNSPLASH_ACCESS_KEY, for photos: https://unsplash.com/developers ("Your apps", New
  Application; the Access Key). Demo mode allows 50 searches an hour, enough for this.
- PIXABAY_API_KEY, for reel videos: https://pixabay.com/api/docs/ (shown once signed in).

The sites' rules, which the gallery follows:
- Unsplash: show the photo from Unsplash's own address (as returned, `ixid` kept), and credit
  the photographer and Unsplash with links back (with utm_source and utm_medium=referral).
  The photos are examples to look at only: never sent to an image or AI model.
- Pixabay: videos may be shown from Pixabay's address; say where they're from. (Pixabay's
  photos can't be linked for good, which is why photos come from Unsplash.)
"""

from __future__ import annotations

import json
from urllib.parse import urlencode

import httpx

import config
from agent import templates

UNSPLASH = "https://api.unsplash.com/search/photos"
PIXABAY_VIDEOS = "https://pixabay.com/api/videos/"
PER_PAGE = 15
# Unsplash asks every link back to it to say which app sent the visitor.
REFERRAL = urlencode({"utm_source": "figgo", "utm_medium": "referral"})


def _get(url: str, params: dict, headers: dict | None = None) -> dict:
    """The only network call in this file. Tests replace it."""
    response = httpx.get(url, params=params, headers=headers or {}, timeout=30)
    response.raise_for_status()
    return response.json()


def _referred(url: str | None) -> str | None:
    return f"{url}{'&' if '?' in url else '?'}{REFERRAL}" if url else None


def _photo_example(photo: dict) -> dict:
    urls, user = photo["urls"], photo.get("user") or {}
    return {"type": "photo", "site": "Unsplash", "src": urls["regular"], "thumb": urls.get("small"),
            "width": photo.get("width"), "height": photo.get("height"),
            "alt": photo.get("alt_description") or photo.get("description") or "",
            "credit": user.get("name") or "Unsplash", "credit_url": _referred((user.get("links") or {}).get("html")),
            "source_url": _referred(photo["links"]["html"])}


def _video_example(hit: dict) -> dict | None:
    # The smallest rendition at least 540 wide: enough for a gallery card, light to load.
    files = sorted((v for v in (hit.get("videos") or {}).values()
                    if v.get("url") and (v.get("width") or 0) >= 540), key=lambda v: v["width"])
    if not files:
        return None
    chosen = files[0]
    user = hit.get("user") or "Pixabay"
    return {"type": "video", "site": "Pixabay", "src": chosen["url"], "poster": chosen.get("thumbnail"),
            "width": chosen.get("width"), "height": chosen.get("height"), "alt": hit.get("tags") or "",
            "credit": user, "credit_url": f"https://pixabay.com/users/{user}-{hit['user_id']}/" if hit.get("user_id") else None,
            "source_url": hit["pageURL"]}


def _upright(example: dict) -> bool:
    return (example.get("height") or 0) > (example.get("width") or 0)


def find(template: dict, used: set[str], pick: int = 1) -> dict | None:
    """The template's example: the `pick`th result not already used by another template."""
    if template["use"] == "reel":
        hits = _get(PIXABAY_VIDEOS, {"key": config.PIXABAY_API_KEY, "q": template["search"][:100],
                                     "per_page": PER_PAGE, "safesearch": "true"}).get("hits") or []
        found = [e for e in map(_video_example, hits) if e]
        # Pixabay can't search by shape: upright videos first, as reels are upright.
        found.sort(key=lambda e: not _upright(e))
    else:
        params = {"query": template["search"], "per_page": PER_PAGE, "content_filter": "high",
                  "orientation": "squarish" if template["use"] == "profile" else "portrait"}
        results = _get(UNSPLASH, params, {"Authorization": f"Client-ID {config.UNSPLASH_ACCESS_KEY}",
                                          "Accept-Version": "v1"}).get("results") or []
        found = [_photo_example(p) for p in results]
    fresh = [e for e in found if e["source_url"] not in used]
    return fresh[pick - 1] if len(fresh) >= pick else None


def _missing_keys(wanted: list[dict]) -> list[str]:
    missing = []
    if any(t["use"] != "reel" for t in wanted) and not config.UNSPLASH_ACCESS_KEY:
        missing.append("UNSPLASH_ACCESS_KEY (free: https://unsplash.com/developers)")
    if any(t["use"] == "reel" for t in wanted) and not config.PIXABAY_API_KEY:
        missing.append("PIXABAY_API_KEY (free: https://pixabay.com/api/docs/)")
    return missing


def run(*, everything: bool = False, only: list[str] | None = None, pick: int = 1) -> list[str]:
    """Fill the examples in templates.json. Returns what happened, one line per template."""
    data = json.loads(templates.FILE.read_text(encoding="utf-8"))
    wanted = [t for t in data["templates"]
              if (t["id"] in only if only else (everything or t.get("example") is None))]
    if missing := _missing_keys(wanted):
        raise SystemExit("Set in backend/.env: " + "; ".join(missing))
    used = {t["example"]["source_url"] for t in data["templates"] if t.get("example")}
    report = []
    for t in wanted:
        if t.get("example"):
            used.discard(t["example"]["source_url"])
        example = find(t, used, pick)
        if example is None:
            report.append(f"{t['id']}: nothing found for {t['search']!r}; change its search words")
            continue
        t["example"] = example
        used.add(example["source_url"])
        report.append(f"{t['id']}: {example['type']} by {example['credit']} on {example['site']}, {example['source_url']}")
    templates.check(data)
    templates.FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    templates.catalogue.cache_clear()
    return report

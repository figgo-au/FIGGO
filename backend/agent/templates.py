"""FIGGO's templates: the looks an owner browses and chooses for a picture or a reel
(templates.json, next to this file).

Each template has a `look` (what the prompt writer follows), the place it's for (`use`:
profile, post or reel), the categories it suits, and an `example`: a free stock photo
(Unsplash) or video (Pixabay) showing the kind of result, with its maker's credit. The page
shows them as a gallery (GET /api/templates); the agent offers them in `save_request`; the
prompt writer turns the chosen one's look into the scene. The examples are only shown to the
owner: never sent to a model.

The examples are found once, by `python -m agent template-examples` (it needs
UNSPLASH_ACCESS_KEY and PIXABAY_API_KEY), and reviewed before the file is committed: a person
checks each one shows the look.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

FILE = Path(__file__).with_name("templates.json")
USES = ("profile", "post", "reel")


def catalogue() -> dict:
    # Read again whenever the file changes (say, `template-examples` just filled the
    # examples), so a running server shows the new file without a restart.
    return _read(FILE, FILE.stat().st_mtime_ns)


@lru_cache(maxsize=1)
def _read(path: Path, _changed: int) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    check(data)
    return data


catalogue.cache_clear = _read.cache_clear  # type: ignore[attr-defined]


def all_templates() -> list[dict]:
    return catalogue()["templates"]


def get(template_id: str | None) -> dict | None:
    return next((t for t in all_templates() if t["id"] == template_id), None)


def for_use(use: str) -> list[dict]:
    """The templates for the profile image, posts (Instagram and Facebook) or the reel."""
    return [t for t in all_templates() if t["use"] == use]


def use_of(place: str) -> str:
    """The template group for a place: profile, post (Instagram, Facebook) or reel."""
    return place if place in ("profile", "reel") else "post"


def needs_offer() -> frozenset[str]:
    """The templates that show the owner's offer (a sale post)."""
    return frozenset(t["id"] for t in all_templates() if t.get("needs_offer"))


def words(template_id: str | None) -> str:
    """The chosen template for the prompt writer: its name and its look."""
    t = get(template_id)
    if t is None:
        return (template_id or "").replace("_", " ")
    return f"{t['name']}: {t['look']}"


def shown() -> dict:
    """What the page's gallery needs."""
    keep = ("id", "kind", "use", "name", "blurb", "categories", "needs_offer", "sketch", "motion", "example")
    data = catalogue()
    return {"categories": data["categories"],
            "templates": [{k: t.get(k) for k in keep} for t in data["templates"]]}


def check(data: dict) -> None:
    """Refuse a broken file (raised at start-up and in the tests, not on an owner's page)."""
    ids = [t["id"] for t in data["templates"]]
    if len(ids) != len(set(ids)):
        raise ValueError("templates.json: an id is listed twice")
    for t in data["templates"]:
        for field in ("id", "kind", "use", "name", "blurb", "look", "search"):
            if not t.get(field):
                raise ValueError(f"templates.json: {t.get('id')} has no {field}")
        if t["use"] not in USES or t["kind"] != ("reel" if t["use"] == "reel" else "picture"):
            raise ValueError(f"templates.json: {t['id']} has a wrong use or kind")
        unknown = set(t.get("categories") or []) - set(data["categories"])
        if unknown:
            raise ValueError(f"templates.json: {t['id']} has unknown categories {sorted(unknown)}")
        example = t.get("example")
        if example is not None and not all(example.get(k) for k in ("type", "site", "src", "credit", "source_url")):
            raise ValueError(f"templates.json: {t['id']}'s example needs type, site, src, credit and source_url")

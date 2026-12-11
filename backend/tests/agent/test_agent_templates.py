"""agent/templates.py (the catalogue the gallery, the agent and the prompt writer share) and
agent/template_examples.py (finding each one's example on Unsplash and Pixabay), with both FAKED."""

from __future__ import annotations

import json
import os

import pytest

import config
from agent import pieces, template_examples, templates
from agent.tools import request as request_tool

OLD_IDS = {"clean_studio", "natural_setting", "flat_lay", "close_up", "hero_poster", "sale_post",
           "lifestyle", "product_info", "new_arrival", "slow_push_in", "gentle_turn", "light_sweep",
           "soft_reveal", "float", "scene_pan"}


def test_the_catalogue_is_valid_and_keeps_every_id_saved_plans_use():
    data = templates.catalogue()
    templates.check(data)
    ids = {t["id"] for t in data["templates"]}
    assert OLD_IDS <= ids
    assert {t["use"] for t in data["templates"]} == {"profile", "post", "reel"}
    assert len(templates.for_use("post")) >= 20 and len(templates.for_use("reel")) >= 10


def test_sale_templates_carry_the_offer():
    assert {"sale_post", "big_sale"} <= templates.needs_offer() == pieces.NEEDS_OFFER


def test_the_prompt_writer_gets_the_templates_look():
    assert templates.words("water_splash").startswith("Water splash: ")
    assert "splash of clear water" in templates.words("water_splash")
    assert templates.words("not_listed_any_more") == "not listed any more"


def test_the_agent_offers_the_catalogues_styles():
    assert set(request_tool.POST_STYLES) == {t["id"] for t in templates.for_use("post")}
    assert set(request_tool.REEL_STYLES) == {t["id"] for t in templates.for_use("reel")}
    assert "needs a real offer" in request_tool.POST_STYLES["big_sale"]


def test_the_gallery_gets_no_prompt_text():
    shown = templates.shown()
    assert shown["categories"]["food"] == "Food and drink"
    assert all("look" not in t and "search" not in t for t in shown["templates"])


@pytest.mark.parametrize("broken, why", [
    ({"id": "x", "kind": "picture", "use": "post", "name": "X", "blurb": "b", "look": "l", "search": "s",
      "categories": ["cars"]}, "unknown categories"),
    ({"id": "x", "kind": "picture", "use": "reel", "name": "X", "blurb": "b", "look": "l", "search": "s"}, "wrong use"),
    ({"id": "x", "kind": "picture", "use": "post", "name": "X", "blurb": "b", "look": "", "search": "s"}, "no look"),
    ({"id": "x", "kind": "picture", "use": "post", "name": "X", "blurb": "b", "look": "l", "search": "s",
      "example": {"type": "photo", "src": "https://x"}}, "needs type, site, src, credit"),
])
def test_a_broken_catalogue_is_refused(broken, why):
    with pytest.raises(ValueError, match=why):
        templates.check({"categories": {"food": "Food"}, "templates": [broken]})


# --- Finding the examples (Unsplash photos, Pixabay videos) -------------------------------

def photo(n):
    return {"id": f"p{n}", "width": 3000, "height": 4000, "alt_description": f"photo {n}",
            "urls": {"raw": f"https://images.unsplash.com/{n}?ixid=x", "regular": f"https://images.unsplash.com/{n}?ixid=x&w=1080",
                     "small": f"https://images.unsplash.com/{n}?ixid=x&w=400"},
            "links": {"html": f"https://unsplash.com/photos/p{n}", "download_location": f"https://api.unsplash.com/photos/p{n}/download"},
            "user": {"name": f"Person {n}", "links": {"html": f"https://unsplash.com/@p{n}"}}}


def video(n, width=1080, height=1920):
    small = (width * 2 // 3, height * 2 // 3)
    tiny = (width // 3, height // 3)
    return {"id": n, "pageURL": f"https://pixabay.com/videos/v-{n}/", "tags": "flowers, slow", "user": f"filmer{n}", "user_id": 40 + n,
            "videos": {"large": {"url": f"https://cdn.pixabay.com/{n}-large.mp4", "width": width, "height": height, "thumbnail": f"https://cdn.pixabay.com/{n}-l.jpg"},
                       "small": {"url": f"https://cdn.pixabay.com/{n}-small.mp4", "width": small[0], "height": small[1], "thumbnail": f"https://cdn.pixabay.com/{n}-s.jpg"},
                       "tiny": {"url": f"https://cdn.pixabay.com/{n}-tiny.mp4", "width": tiny[0], "height": tiny[1], "thumbnail": f"https://cdn.pixabay.com/{n}-t.jpg"}}}


@pytest.fixture
def stock(monkeypatch, tmp_path):
    """A copy of the catalogue to write to, a fake Unsplash that returns photos 1 to 4 for
    every search, and a fake Pixabay that returns a wide video, then an upright one."""
    copy = tmp_path / "templates.json"
    data = json.loads(templates.FILE.read_text(encoding="utf-8"))
    data["templates"] = [t for t in data["templates"] if t["id"] in ("hero_poster", "lifestyle", "clean_studio", "orbit")]
    for t in data["templates"]:
        t["example"] = None
    copy.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(templates, "FILE", copy)
    templates.catalogue.cache_clear()
    asked = []

    def fake_get(url, params, headers=None):
        asked.append((url, params, headers or {}))
        if url == template_examples.PIXABAY_VIDEOS:
            return {"hits": [video(1, 1920, 1080), video(2)]}
        assert url == template_examples.UNSPLASH
        return {"results": [photo(1), photo(2), photo(3), photo(4)]}

    monkeypatch.setattr(template_examples, "_get", fake_get)
    monkeypatch.setattr(config, "UNSPLASH_ACCESS_KEY", "unsplash-key")
    monkeypatch.setattr(config, "PIXABAY_API_KEY", "pixabay-key")
    yield {"file": copy, "asked": asked}
    templates.catalogue.cache_clear()


def examples(path):
    return {t["id"]: t["example"] for t in json.loads(path.read_text(encoding="utf-8"))["templates"]}


def test_each_picture_template_gets_its_own_unsplash_photo_in_its_shape(stock):
    report = template_examples.run()
    found = examples(stock["file"])
    photos_used = [found[i]["source_url"] for i in ("clean_studio", "hero_poster", "lifestyle")]
    assert len(set(photos_used)) == 3                      # never the same photo twice
    hero = found["hero_poster"]
    assert hero["type"] == "photo" and hero["site"] == "Unsplash" and hero["credit"].startswith("Person")
    assert "ixid=x" in hero["src"]                          # Unsplash's own address, as given
    assert hero["source_url"].endswith("?utm_source=figgo&utm_medium=referral")
    assert hero["credit_url"].endswith("?utm_source=figgo&utm_medium=referral")
    photo_asks = [(p, h) for u, p, h in stock["asked"] if u == template_examples.UNSPLASH]
    shapes = {p["query"]: p["orientation"] for p, _ in photo_asks}
    assert shapes[templates.get("clean_studio")["search"]] == "squarish"
    assert shapes[templates.get("hero_poster")["search"]] == "portrait"
    assert all(h["Authorization"] == "Client-ID unsplash-key" for _, h in photo_asks)
    assert len(report) == 4


def test_a_reel_template_gets_an_upright_pixabay_video(stock):
    template_examples.run(only=["orbit"])
    reel = examples(stock["file"])["orbit"]
    assert reel["type"] == "video" and reel["site"] == "Pixabay"
    assert reel["src"] == "https://cdn.pixabay.com/2-small.mp4"   # the upright one, smallest >= 540 wide
    assert reel["poster"] and reel["credit"] == "filmer2"
    assert reel["credit_url"] == "https://pixabay.com/users/filmer2-42/"
    (url, params, _), = stock["asked"]
    assert url == template_examples.PIXABAY_VIDEOS and params["key"] == "pixabay-key"


def test_run_again_it_leaves_found_examples_alone_unless_asked(stock):
    template_examples.run()
    first = examples(stock["file"])
    stock["asked"].clear()
    template_examples.run()
    assert stock["asked"] == [] and examples(stock["file"]) == first
    template_examples.run(only=["hero_poster"], pick=2)
    after = examples(stock["file"])
    assert after["hero_poster"] != first["hero_poster"] and after["lifestyle"] == first["lifestyle"]


def test_without_a_key_it_says_where_to_get_it(stock, monkeypatch):
    monkeypatch.setattr(config, "UNSPLASH_ACCESS_KEY", "")
    with pytest.raises(SystemExit, match="unsplash.com/developers"):
        template_examples.run()
    template_examples.run(only=["orbit"])                    # a reel only needs Pixabay's
    monkeypatch.setattr(config, "PIXABAY_API_KEY", "")
    with pytest.raises(SystemExit, match="pixabay.com/api"):
        template_examples.run(only=["orbit"])
    assert all(url != template_examples.UNSPLASH for url, _, _ in stock["asked"])


def test_a_running_server_sees_the_file_once_changed(stock):
    # The server reads the catalogue when it starts; a later change to the file must show
    # without a restart (no cache_clear here, as a running server wouldn't have one).
    assert templates.get("hero_poster")["name"] == "Hero poster"
    data = json.loads(stock["file"].read_text(encoding="utf-8"))
    next(t for t in data["templates"] if t["id"] == "hero_poster")["name"] = "Hero poster, changed"
    stock["file"].write_text(json.dumps(data), encoding="utf-8")
    later = stock["file"].stat().st_mtime_ns + 1_000_000_000
    os.utime(stock["file"], ns=(later, later))
    assert templates.get("hero_poster")["name"] == "Hero poster, changed"

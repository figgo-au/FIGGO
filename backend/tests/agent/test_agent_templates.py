"""agent/templates.py (the catalogue the gallery, the agent and the prompt writer share) and
agent/template_examples.py (finding each one's example on Pexels), with Pexels FAKED."""

from __future__ import annotations

import json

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
      "example": {"type": "photo", "src": "https://x"}}, "needs type, src, credit"),
])
def test_a_broken_catalogue_is_refused(broken, why):
    with pytest.raises(ValueError, match=why):
        templates.check({"categories": {"food": "Food"}, "templates": [broken]})


# --- Finding the examples on Pexels -------------------------------------------------------

def photo(n):
    return {"id": n, "width": 3000, "height": 4000, "alt": f"photo {n}", "url": f"https://www.pexels.com/photo/{n}/",
            "photographer": f"Person {n}", "photographer_url": f"https://www.pexels.com/@p{n}",
            "src": {"original": f"https://images.pexels.com/{n}.jpeg", "large": f"https://images.pexels.com/{n}-large.jpeg",
                    "medium": f"https://images.pexels.com/{n}-medium.jpeg"}}


def video(n):
    return {"id": n, "url": f"https://www.pexels.com/video/{n}/", "image": f"https://images.pexels.com/v{n}.jpg",
            "user": {"name": f"Filmer {n}", "url": f"https://www.pexels.com/@f{n}"},
            "video_files": [{"file_type": "video/mp4", "width": 360, "height": 640, "link": f"https://videos.pexels.com/{n}-360.mp4"},
                            {"file_type": "video/mp4", "width": 1080, "height": 1920, "link": f"https://videos.pexels.com/{n}-1080.mp4"},
                            {"file_type": "video/mp4", "width": 720, "height": 1280, "link": f"https://videos.pexels.com/{n}-720.mp4"}]}


@pytest.fixture
def pexels(monkeypatch, tmp_path):
    """A copy of the catalogue to write to, and a fake Pexels that returns photos 1 to 4
    (or videos) for every search."""
    copy = tmp_path / "templates.json"
    data = json.loads(templates.FILE.read_text(encoding="utf-8"))
    data["templates"] = [t for t in data["templates"] if t["id"] in ("hero_poster", "lifestyle", "clean_studio", "orbit")]
    for t in data["templates"]:
        t["example"] = None
    copy.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(templates, "FILE", copy)
    templates.catalogue.cache_clear()
    asked = []

    def fake_get(url, params):
        asked.append((url, params))
        if url == template_examples.VIDEOS:
            return {"videos": [video(1), video(2)]}
        return {"photos": [photo(1), photo(2), photo(3), photo(4)]}

    monkeypatch.setattr(template_examples, "_get", fake_get)
    monkeypatch.setattr(config, "PEXELS_API_KEY", "test-key")
    yield {"file": copy, "asked": asked}
    templates.catalogue.cache_clear()


def examples(path):
    return {t["id"]: t["example"] for t in json.loads(path.read_text(encoding="utf-8"))["templates"]}


def test_each_template_gets_its_own_example_in_its_shape(pexels):
    report = template_examples.run()
    found = examples(pexels["file"])
    photos_used = [found[i]["source_url"] for i in ("clean_studio", "hero_poster", "lifestyle")]
    assert len(set(photos_used)) == 3                      # never the same photo twice
    assert found["hero_poster"]["credit"].startswith("Person") and found["hero_poster"]["type"] == "photo"
    reel = found["orbit"]
    assert reel["type"] == "video" and reel["src"].endswith("-720.mp4") and reel["poster"]   # the smallest >= 540 wide
    shapes = {p["query"]: p["orientation"] for _, p in pexels["asked"]}
    assert shapes[templates.get("clean_studio")["search"]] == "square"
    assert shapes[templates.get("orbit")["search"]] == "portrait"
    assert len(report) == 4


def test_run_again_it_leaves_found_examples_alone_unless_asked(pexels):
    template_examples.run()
    first = examples(pexels["file"])
    pexels["asked"].clear()
    template_examples.run()
    assert pexels["asked"] == [] and examples(pexels["file"]) == first
    template_examples.run(only=["hero_poster"], pick=2)
    after = examples(pexels["file"])
    assert after["hero_poster"] != first["hero_poster"] and after["lifestyle"] == first["lifestyle"]


def test_without_a_key_it_says_where_to_get_one(pexels, monkeypatch):
    monkeypatch.setattr(config, "PEXELS_API_KEY", "")
    with pytest.raises(SystemExit, match="pexels.com/api"):
        template_examples.run()

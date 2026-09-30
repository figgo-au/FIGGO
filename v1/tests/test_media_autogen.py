"""media.autogen: which picture goes behind each post, and the whole-campaign pass that runs
after a save. The image model is always stubbed -- nothing here reaches a provider."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image

import config
from business.profile import DEMO_BUSINESS
from campaigns import agent
from core import claude
from media import autogen, generator, uploads
from tests.conftest import BRIEF, FakeClaude, make_campaign, make_post, response, text, tool_use

BID = DEMO_BUSINESS["id"]


@pytest.fixture(autouse=True)
def _fresh_sessions():
    agent._sessions.clear()
    yield
    claude.set_client(None)


@pytest.fixture
def model(monkeypatch):
    """A working image provider that records every prompt it's asked for."""
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")
    calls: list[tuple[str, dict]] = []

    def fake(prompt, **kw):
        calls.append((prompt, kw))
        return Image.new("RGB", (900, 1200), (30, 80, 120))

    monkeypatch.setattr(generator, "generate_background", fake)
    return calls


def save(campaign: dict) -> dict:
    claude.set_client(FakeClaude(
        response(tool_use("save_campaign", campaign, "t1"), stop="tool_use"),
        response(text("Saved.")),
    ))
    return agent.handle_message(BRIEF)["campaign"]


def _jpeg() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (1600, 1200), (200, 180, 150)).save(buf, "JPEG")
    return buf.getvalue()


def test_every_open_post_of_a_generic_campaign_gets_an_image_from_its_own_brief(isolated, model):
    c = save(make_campaign(n=3, campaign_type="promotion",
                           posts=[make_post(d, image_brief=f"Brief {d}") for d in (1, 2, 3)]))
    before = {p["id"]: p["media_path"] for p in c["posts"]}

    assert autogen.generate_for_campaign(BID, c["id"]) == 3
    # generate_background() itself applies prompt_for(); the stub sees the brief as passed.
    assert sorted(p for p, _ in model) == ["Brief 1", "Brief 2", "Brief 3"]
    assert all(not kw.get("raw_prompt") for _, kw in model)
    for pid, old in before.items():
        new = isolated.store.get_post(pid)["media_path"]
        assert new != old and Path(new).exists()
        assert not Path(old).exists()   # the text card it replaced is cleaned up


def test_a_listing_post_with_no_photo_gets_a_neighbourhood_shot_never_the_house(isolated, model):
    c = save(make_campaign(n=2))   # new_listing; make_post's brief is "The front of the house."
    assert autogen.generate_for_campaign(BID, c["id"]) == 2
    for prompt, kw in model:
        assert "front of the house" not in prompt
        assert "Balmain" in prompt and "not a specific house" in prompt
        assert kw.get("raw_prompt") is True


def test_a_listing_post_uses_the_uploaded_photos_in_turn_and_never_calls_the_model(isolated, model):
    c = save(make_campaign(n=3))
    uploads.save_photo(c["id"], "a.jpg", "image/jpeg", _jpeg())
    uploads.save_photo(c["id"], "b.jpg", "image/jpeg", _jpeg())
    photos = uploads.list_photos(c["id"])
    post = isolated.store.get_post(c["posts"][2]["id"])       # day 3 -> the first photo again

    img = autogen.background_for(post, isolated.store.get_campaign(c["id"]), DEMO_BUSINESS)
    assert Path(img.filename) == Path(photos[0]["path"])
    assert autogen.generate_for_campaign(BID, c["id"]) == 3
    assert model == []


def test_with_lifestyle_off_a_listing_post_keeps_its_card(isolated, model, monkeypatch):
    monkeypatch.setattr(config, "AI_LIFESTYLE_FOR_PROPERTY_POSTS", False)
    c = save(make_campaign(n=2))
    before = {p["id"]: p["media_path"] for p in c["posts"]}

    assert autogen.generate_for_campaign(BID, c["id"]) == 0
    assert model == []
    for pid, old in before.items():
        assert isolated.store.get_post(pid)["media_path"] == old and Path(old).exists()


def test_one_failed_generation_leaves_the_rest_of_the_campaign_alone(isolated, monkeypatch):
    monkeypatch.setattr(config, "GEMINI_API_KEY", "test-key")

    def flaky(prompt, **kw):
        if "Brief 2" in prompt:
            raise generator.GenerationError("HTTP 429: quota")
        return Image.new("RGB", (900, 1200))

    monkeypatch.setattr(generator, "generate_background", flaky)
    c = save(make_campaign(n=3, campaign_type="promotion",
                           posts=[make_post(d, image_brief=f"Brief {d}") for d in (1, 2, 3)]))
    card = c["posts"][1]["media_path"]

    assert autogen.generate_for_campaign(BID, c["id"]) == 2
    assert isolated.store.get_post(c["posts"][1]["id"])["media_path"] == card


def test_published_posts_are_left_alone(isolated, model):
    c = save(make_campaign(n=2, campaign_type="promotion"))
    isolated.store.update_post(c["posts"][0]["id"], status="published")
    assert autogen.generate_for_campaign(BID, c["id"]) == 1


def test_without_a_provider_nothing_is_attempted(isolated, monkeypatch):
    called = []
    monkeypatch.setattr(generator, "generate_background", lambda *a, **kw: called.append(1))
    c = save(make_campaign(n=2, campaign_type="promotion"))
    assert autogen.generate_for_campaign(BID, c["id"]) == 0
    assert called == []


def test_start_does_nothing_while_automatic_generation_is_off(isolated, model, monkeypatch):
    started = []
    monkeypatch.setattr(autogen.threading, "Thread", lambda *a, **kw: started.append(kw))
    autogen.start(BID, "cmp_anything")          # conftest keeps AUTO_GENERATE_IMAGES off
    assert started == []


def test_saving_a_campaign_starts_the_automatic_pass(isolated, model, monkeypatch):
    started = []
    monkeypatch.setattr(autogen, "start", lambda bid, cid: started.append((bid, cid)))
    c = save(make_campaign(n=2, campaign_type="promotion"))
    assert started == [(BID, c["id"])]


def test_a_backfill_can_fill_only_the_posts_still_on_their_card(isolated, model):
    c = save(make_campaign(n=3, campaign_type="promotion",
                           posts=[make_post(d, image_brief=f"Brief {d}") for d in (1, 2, 3)]))
    post = isolated.store.get_post(c["posts"][0]["id"])
    autogen.refresh_image(post, isolated.store.get_campaign(c["id"]), DEMO_BUSINESS, isolated.store,
                          background=Image.new("RGB", (900, 1200)))
    assert not autogen.still_on_its_card(isolated.store.get_post(post["id"]))

    assert autogen.generate_for_campaign(BID, c["id"], only_missing=True) == 2
    assert sorted(p for p, _ in model) == ["Brief 2", "Brief 3"]
    assert autogen.generate_for_campaign(BID, c["id"], only_missing=True) == 0


@pytest.mark.parametrize("brief", [
    "Your own team photo: the full team outside the office.",
    "Your own photo of the shopfront, with contact details visible.",
    "Staff headshots on a white wall.",
])
def test_a_brief_about_the_business_itself_gets_the_neighbourhood_instead(isolated, model, brief):
    c = save(make_campaign(n=1, campaign_type="promotion", posts=[make_post(1, image_brief=brief)]))
    assert autogen.generate_for_campaign(BID, c["id"]) == 1
    prompt, kw = model[0]
    assert "Balmain" in prompt and "not a specific house" in prompt and kw.get("raw_prompt") is True


def test_an_ordinary_brief_that_mentions_a_word_in_passing_is_left_alone(isolated, model):
    brief = "Sunlight through a terrace kitchen, a teapot on the bench."
    c = save(make_campaign(n=1, campaign_type="promotion", posts=[make_post(1, image_brief=brief)]))
    autogen.generate_for_campaign(BID, c["id"])
    assert model[0][0] == brief

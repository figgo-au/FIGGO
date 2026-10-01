"""media.autogen: which picture each post may use, and the pipeline that renders it. The
image model and the vision check are always stubbed -- nothing here reaches a provider."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image

import brand
import config
from business.profile import DEMO_BUSINESS
from campaigns import agent, creative
from core import claude
from media import autogen, generator, qa, uploads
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
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-key")
    calls: list[str] = []

    def fake(prompt, **kw):
        calls.append(prompt)
        return generator.Generated(image=Image.new("RGB", (1088, 1360), (30, 80, 120)),
                                   provider="openai", model="gpt-image-test", seconds=0.1,
                                   usage={"output_tokens": 400})

    monkeypatch.setattr(generator, "generate", fake)
    return calls


def save(campaign: dict) -> dict:
    claude.set_client(FakeClaude(
        response(tool_use("save_campaign", campaign, "t1"), stop="tool_use"),
        response(text("Saved.")),
    ))
    return agent.handle_message(BRIEF)["campaign"]


def campaign_of(n=3, campaign_type="general", **post_fields) -> dict:
    return make_campaign(n=n, campaign_type=campaign_type,
                         posts=[make_post(d, **post_fields) for d in range(1, n + 1)])


def _jpeg(colour=(200, 180, 150)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (1600, 1200), colour).save(buf, "JPEG")
    return buf.getvalue()


def _post(isolated, c, day):
    return isolated.store.get_post(next(p["id"] for p in c["posts"] if p["day"] == day))


def spec(isolated, c, day) -> dict:
    return _post(isolated, c, day)["creative"]


# --- at save time ---------------------------------------------------------------------------


def test_every_saved_post_starts_as_its_brand_graphic_with_its_spec(isolated):
    c = save(campaign_of(2, creative_family="local", micro_label="Local knowledge"))
    for p in c["posts"]:
        assert Path(p["media_path"]).exists()
        s = p["creative"]
        assert s["family"] == "local" and s["micro_label"] == "Local knowledge"
        assert s["source"] == "graphic" and s["layout"] in creative.GRAPHIC_LAYOUTS
        assert s["image_prompt"].startswith("A bright terrace living room")


# --- the policy table -----------------------------------------------------------------------


def test_an_offer_post_never_gets_an_illustration(isolated, model):
    c = save(campaign_of(2, campaign_type="new_listing", creative_family="offer"))
    assert autogen.generate_for_campaign(BID, c["id"]) == 0
    assert model == []
    s = spec(isolated, c, 1)
    assert s["source"] == "graphic"
    assert "Add photos of the property" in s["why_no_picture"]


def test_an_offer_post_uses_the_listing_photos_in_turn(isolated, model):
    c = save(campaign_of(3, campaign_type="new_listing", creative_family="offer"))
    a = uploads.save_photo(c["id"], "a.jpg", "image/jpeg", _jpeg((200, 0, 0)))
    b = uploads.save_photo(c["id"], "b.jpg", "image/jpeg", _jpeg((0, 200, 0)))
    assert autogen.generate_for_campaign(BID, c["id"]) == 3
    assert model == []
    used = [spec(isolated, c, d)["provenance"]["asset_id"] for d in (1, 2, 3)]
    assert used == [a["id"], b["id"], a["id"]]
    assert all(spec(isolated, c, d)["source"] == "customer_photo" for d in (1, 2, 3))
    assert spec(isolated, c, 1)["labels"] == []


def test_a_listing_campaign_never_gets_an_illustration_even_for_a_local_post(isolated, model):
    c = save(campaign_of(1, campaign_type="new_listing", creative_family="local"))
    autogen.generate_for_campaign(BID, c["id"])
    assert model == [] and spec(isolated, c, 1)["source"] == "graphic"


def test_a_local_photo_in_a_listing_campaign_is_labelled_a_location_shot(isolated, model):
    """NSW Fair Trading: a photo of the area, not the property, says 'location shot'."""
    brand.acknowledge_rights(BID)
    brand.save_asset(BID, "park.jpg", "image/jpeg", _jpeg(), kind="locality", suburb="Balmain")
    c = save(campaign_of(1, campaign_type="new_listing", creative_family="local"))
    autogen.generate_for_campaign(BID, c["id"])
    s = spec(isolated, c, 1)
    assert s["source"] == "business_photo" and s["labels"] == [creative.LOCATION_LABEL]


def test_a_local_post_elsewhere_prefers_the_business_photo_over_an_illustration(isolated, model):
    brand.acknowledge_rights(BID)
    brand.save_asset(BID, "street.jpg", "image/jpeg", _jpeg(), kind="locality")
    c = save(campaign_of(1, creative_family="local"))
    autogen.generate_for_campaign(BID, c["id"])
    assert model == []
    s = spec(isolated, c, 1)
    assert s["source"] == "business_photo" and s["labels"] == []


def test_a_local_post_with_no_photos_gets_a_labelled_illustration(isolated, model):
    c = save(campaign_of(1, creative_family="local",
                         image_prompt="Leafy harbourside street at dusk, eye-level 35mm"))
    assert autogen.generate_for_campaign(BID, c["id"]) == 1
    prompt = model[0]
    assert prompt.startswith(generator.house_prompt("real_estate"))
    assert "Scene: Leafy harbourside street at dusk, eye-level 35mm." in prompt
    assert "Composition:" in prompt
    s = spec(isolated, c, 1)
    assert s["source"] == "ai_generated" and s["labels"] == [creative.AI_LABEL]
    assert s["layout"] in creative.PHOTO_LAYOUTS
    assert s["provenance"]["model"] == "gpt-image-test" and s["provenance"]["prompt"] == prompt


def test_the_ai_label_can_be_switched_off(isolated, model, monkeypatch):
    monkeypatch.setattr(config, "AI_IMAGE_LABEL", False)
    c = save(campaign_of(1, creative_family="advice"))
    autogen.generate_for_campaign(BID, c["id"])
    assert spec(isolated, c, 1)["labels"] == []


def test_a_people_post_never_gets_invented_staff(isolated, model):
    c = save(campaign_of(1, creative_family="people"))
    autogen.generate_for_campaign(BID, c["id"])
    assert model == []
    assert "office or team" in spec(isolated, c, 1)["why_no_picture"]


def test_a_people_post_uses_the_business_own_team_photo(isolated, model):
    brand.acknowledge_rights(BID)
    team = brand.save_asset(BID, "team.jpg", "image/jpeg", _jpeg(), kind="team")
    c = save(campaign_of(1, creative_family="people"))
    autogen.generate_for_campaign(BID, c["id"])
    assert spec(isolated, c, 1)["provenance"]["asset_id"] == team["id"]


def test_an_insight_post_is_always_a_graphic(isolated, model):
    c = save(campaign_of(1, creative_family="insight", visual="photo"))
    autogen.generate_for_campaign(BID, c["id"])
    assert model == [] and spec(isolated, c, 1)["source"] == "graphic"


def test_a_post_designed_as_a_graphic_stays_one(isolated, model):
    c = save(campaign_of(1, creative_family="advice", visual="graphic",
                         key_points=["Book the inspection early", "Declutter first"]))
    autogen.generate_for_campaign(BID, c["id"])
    s = spec(isolated, c, 1)
    assert model == [] and s["source"] == "graphic" and s["layout"] == creative.POINTS_LAYOUT


def test_without_a_provider_illustrated_posts_stay_graphics(isolated, monkeypatch):
    called = []
    monkeypatch.setattr(generator, "generate", lambda *a, **kw: called.append(1))
    c = save(campaign_of(2, creative_family="advice"))
    assert autogen.generate_for_campaign(BID, c["id"]) == 0
    assert called == []


# --- the visual check -----------------------------------------------------------------------


def test_a_failed_check_is_retried_once_with_the_reason_as_feedback(isolated, model, monkeypatch):
    verdicts = iter([qa.Verdict(passed=False, text_detected=True, reason="a shop sign is readable"),
                     qa.Verdict(passed=True)])
    monkeypatch.setattr(qa, "check", lambda img, **kw: next(verdicts))
    c = save(campaign_of(1, creative_family="advice"))
    assert autogen.generate_for_campaign(BID, c["id"]) == 1
    assert len(model) == 2
    assert "rejected because: a shop sign is readable" in model[1]
    attempts = spec(isolated, c, 1)["provenance"]["attempts"]
    assert [a["qa"]["passed"] for a in attempts] == [False, True]


def test_failing_the_check_twice_leaves_the_post_a_graphic(isolated, model, monkeypatch):
    monkeypatch.setattr(qa, "check", lambda img, **kw: qa.Verdict(passed=False, reason="a face"))
    c = save(campaign_of(1, creative_family="advice"))
    assert autogen.generate_for_campaign(BID, c["id"]) == 0
    assert len(model) == 2 and spec(isolated, c, 1)["source"] == "graphic"


def test_one_failed_generation_leaves_the_rest_of_the_campaign_alone(isolated, monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-key")

    def flaky(prompt, **kw):
        if "Scene: Two" in prompt:
            raise generator.GenerationError("HTTP 500")
        return generator.Generated(Image.new("RGB", (900, 1200)), "openai", "m", 0.1)

    monkeypatch.setattr(generator, "generate", flaky)
    c = save(make_campaign(n=3, campaign_type="general", posts=[
        make_post(1, creative_family="advice", image_prompt="One scene"),
        make_post(2, creative_family="advice", image_prompt="Two scene"),
        make_post(3, creative_family="advice", image_prompt="Three scene")]))
    assert autogen.generate_for_campaign(BID, c["id"]) == 2
    assert spec(isolated, c, 2)["source"] == "graphic"


# --- files, re-renders and backfills ------------------------------------------------------------


def test_a_new_picture_replaces_the_old_files(isolated, model):
    c = save(campaign_of(1, creative_family="advice"))
    first_media = _post(isolated, c, 1)["media_path"]
    autogen.generate_for_campaign(BID, c["id"])
    p = _post(isolated, c, 1)
    assert not Path(first_media).exists() and Path(p["media_path"]).exists()
    old_bg = p["creative"]["background_path"]
    campaign = isolated.store.get_campaign(c["id"])
    autogen.refresh(p, campaign, DEMO_BUSINESS, isolated.store)
    p2 = _post(isolated, c, 1)
    assert not Path(old_bg).exists() and Path(p2["creative"]["background_path"]).exists()


def test_a_rerender_keeps_the_picture_and_costs_nothing(isolated, model):
    c = save(campaign_of(1, creative_family="advice"))
    autogen.generate_for_campaign(BID, c["id"])
    before = _post(isolated, c, 1)
    isolated.store.update_post(before["id"], image_headline="A new headline")
    campaign = isolated.store.get_campaign(c["id"])
    autogen.rerender(isolated.store.get_post(before["id"]), campaign, DEMO_BUSINESS, isolated.store)
    after = _post(isolated, c, 1)
    assert len(model) == 1                                   # nothing generated again
    assert after["creative"]["source"] == "ai_generated"
    assert after["media_path"] != before["media_path"]


def test_regenerating_moves_on_to_the_next_real_photo(isolated, model):
    c = save(campaign_of(1, campaign_type="new_listing", creative_family="offer"))
    a = uploads.save_photo(c["id"], "a.jpg", "image/jpeg", _jpeg((200, 0, 0)))
    b = uploads.save_photo(c["id"], "b.jpg", "image/jpeg", _jpeg((0, 200, 0)))
    autogen.generate_for_campaign(BID, c["id"])
    assert spec(isolated, c, 1)["provenance"]["asset_id"] == a["id"]
    campaign = isolated.store.get_campaign(c["id"])
    autogen.refresh(_post(isolated, c, 1), campaign, DEMO_BUSINESS, isolated.store, rotate=True)
    assert spec(isolated, c, 1)["provenance"]["asset_id"] == b["id"]


def test_a_backfill_can_fill_only_the_posts_still_on_a_graphic(isolated, model):
    c = save(campaign_of(3, creative_family="advice"))
    campaign = isolated.store.get_campaign(c["id"])
    autogen.refresh(_post(isolated, c, 1), campaign, DEMO_BUSINESS, isolated.store)
    assert len(model) == 1
    assert autogen.generate_for_campaign(BID, c["id"], only_missing=True) == 2
    assert len(model) == 3


def test_a_post_from_before_the_creative_spec_gets_a_safe_inferred_one(isolated, model):
    legacy = {"id": "pst_old", "day": 1, "angle": "Who we are",
              "image_brief": "Your own team photo outside the office."}
    assert creative.legacy_creative(legacy, "general")["family"] == "people"
    assert creative.legacy_creative({**legacy, "image_brief": "A quiet street."}, "general")["family"] == "advice"
    assert creative.legacy_creative(legacy, "new_listing")["family"] == "offer"
    assert creative.legacy_creative(legacy, "market_update")["visual"] == "graphic"


# --- background starts ------------------------------------------------------------------------


def test_start_does_nothing_while_automatic_generation_is_off(isolated, model, monkeypatch):
    started = []
    monkeypatch.setattr(autogen.threading, "Thread", lambda *a, **kw: started.append(kw))
    autogen.start(BID, "cmp_anything")          # conftest keeps AUTO_GENERATE_IMAGES off
    assert started == []


def test_saving_a_campaign_starts_the_automatic_pass(isolated, model, monkeypatch):
    started = []
    monkeypatch.setattr(autogen, "start", lambda bid, cid: started.append((bid, cid)))
    c = save(campaign_of(2))
    assert started == [(BID, c["id"])]

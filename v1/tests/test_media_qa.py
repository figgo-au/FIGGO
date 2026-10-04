"""media.qa: the vision check on generated images, against a fake Claude client."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from PIL import Image

import config
from core import claude
from media import qa

CLEAN = {"text_detected": False, "identifiable_person": False, "single_house_hero": False,
         "visible_artefacts": False, "calm_zone_ok": True, "reason": "ok"}


class FakeChecker:
    def __init__(self, found=None, error: Exception | None = None):
        self.found, self.error = found or CLEAN, error
        self.requests: list[dict] = []
        self.messages = self

    def create(self, **params):
        self.requests.append(params)
        if self.error:
            raise self.error
        return SimpleNamespace(stop_reason="end_turn",
                               content=[SimpleNamespace(type="text", text=json.dumps(self.found))])


@pytest.fixture
def checker(monkeypatch):
    monkeypatch.setattr(config, "IMAGE_QA", True)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test")

    def use(**kw):
        fake = FakeChecker(**kw)
        claude.set_client(fake)
        return fake
    yield use
    claude.set_client(None)


IMG = Image.new("RGB", (1088, 1360), (90, 120, 150))


def test_a_clean_image_passes(checker):
    fake = checker()
    v = qa.check(IMG, layout="photo_lower")
    assert v.passed and v.ran and v.model == config.IMAGE_QA_MODEL
    req = fake.requests[0]
    assert req["model"] == config.IMAGE_QA_MODEL
    # Structured output, not a forced tool or disabled thinking: current models refuse both.
    assert req["output_config"]["format"] == {"type": "json_schema", "schema": qa.VERDICT_SCHEMA}
    assert "tool_choice" not in req and "thinking" not in req
    image, ask = req["messages"][0]["content"]
    assert image["type"] == "image" and image["source"]["media_type"] == "image/jpeg"
    assert "lower third" in ask["text"]


@pytest.mark.parametrize("problem", ["text_detected", "identifiable_person", "visible_artefacts"])
def test_text_people_and_artefacts_always_fail(checker, problem):
    checker(found={**CLEAN, problem: True, "reason": "x"})
    assert not qa.check(IMG, layout="photo_band").passed


def test_a_busy_headline_zone_is_noted_but_never_fails_an_image(checker):
    checker(found={**CLEAN, "calm_zone_ok": False})
    v = qa.check(IMG, layout="photo_lower")
    assert v.passed and v.calm_zone_ok is False           # the layout's shading handles it


def test_a_lone_house_facade_only_fails_for_an_agency(checker):
    checker(found={**CLEAN, "single_house_hero": True})
    assert not qa.check(IMG, layout="photo_frame", industry="real_estate").passed
    assert qa.check(IMG, layout="photo_frame", industry="cafe").passed


def test_an_outage_of_the_checker_never_blocks_a_post(checker):
    checker(error=RuntimeError("credit balance is too low"))
    v = qa.check(IMG, layout="photo_lower")
    assert v.passed and not v.ran and "credit balance" in v.reason


def test_switched_off_it_never_calls_anything(checker, monkeypatch):
    fake = checker()
    monkeypatch.setattr(config, "IMAGE_QA", False)
    v = qa.check(IMG)
    assert v.passed and not v.ran and fake.requests == []


def test_a_refusal_from_the_checker_counts_as_not_checked(checker):
    fake = checker()
    fake.create = lambda **params: SimpleNamespace(stop_reason="refusal", content=[])
    v = qa.check(IMG, layout="photo_lower")
    assert v.passed and not v.ran and "declined" in v.reason

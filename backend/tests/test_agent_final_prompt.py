"""The final prompt (agent/final_prompt.py), against a FAKE Claude (final_prompt._send). The real
Claude is not called by these tests.

What matters most: FIGGO's rules are always in the prompt, after the scene; the only words
are the offer, the business name and (on posts) the product name; a scene that copies
words, prices or claims is caught; and without Claude the rules still write a prompt.
"""

from __future__ import annotations

import io
import json
from types import SimpleNamespace

import anthropic
import httpx2
import pytest
from PIL import Image

import config
from agent import final_prompt
from agent.final_prompt import compose, scene_problems
from agent.pieces import Piece
from agent.search import Found
from agent.sheet import PromptRow

PRODUCT = {"id": "p1", "name": "Hydrating Serum", "category": "Skincare", "price_text": "$42",
           "description": "A light daily serum in a 30 ml amber dropper bottle.", "features": ["Vegan"]}
BUSINESS = {"id": "b1", "name": "Saltbush Skin Co", "category": "beauty_wellness"}
PROFILE = Piece(id="profile", place="profile", output="image", aspect_ratio="1:1", template="clean_studio")
POST = Piece(id="instagram-1", place="instagram", output="image", aspect_ratio="4:5", template="hero_poster",
             note="warm morning light", logo=True)
SALE = Piece(id="instagram-2", place="instagram", output="image", aspect_ratio="4:5", template="sale_post",
             offer="20% off until Sunday")
REEL = Piece(id="reel", place="reel", output="video", aspect_ratio="9:16", template="slow_push_in",
             logo=True, seconds=6)
FOUND = [
    Found(row=PromptRow(id="SKC-02", prompt="Honey splash around the product. **50% OFF** NOW ONLY $20",
                        industry="Skincare", category="Product VFX", style="warm, golden, honey"),
          score=0.5, parts={}, matched=()),
    Found(row=PromptRow(id="FRG-07", prompt="A perfume bottle in a dark water splash.", industry="Fragrance",
                        category="Hero product", style="cool blue, dramatic"),
          score=0.4, parts={}, matched=()),
    Found(row=PromptRow(id="CAF-04", prompt="A latte on a wooden table.", industry="Café", style="steam, cosy"),
          score=0.2, parts={}, matched=()),
]
GOOD_SCENE = ("The product stands on a smooth slab of pale travertine, lit by warm golden morning light "
              "from a window on the left that casts long, soft shadows. Around its base, a slow ribbon of "
              "honey-coloured liquid curls and catches the light, with a few suspended droplets. The "
              "background is a seamless warm amber gradient, softly blurred, with gentle highlights on the "
              "glass. Calm, premium, sun-warmed skincare campaign, sharp focus on the product.")
GOOD = {"scene": GOOD_SCENE, "show_product_name": True, "used": ["SKC-02", "FRG-07", "NOT-A-REF"],
        "why": "The honey splash and warm light from SKC-02, the drama of FRG-07."}


class FakeClaude:
    """Stands in for Claude. Answers from `answers` in turn (a dict becomes the JSON answer,
    an Exception is raised). Records every request."""

    def __init__(self):
        self.requests: list[dict] = []
        self.answers: list = [GOOD]
        self.stop_reason = "end_turn"

    def __call__(self, **request):
        self.requests.append(request)
        answer = self.answers[min(len(self.requests), len(self.answers)) - 1]
        if isinstance(answer, Exception):
            raise answer
        return SimpleNamespace(stop_reason=self.stop_reason, stop_details=None, content=[
            SimpleNamespace(type="thinking", thinking=""),
            SimpleNamespace(type="text", text=json.dumps(answer))])

    def text_sent(self, n: int = 0) -> str:
        return "\n".join(b["text"] for b in self.requests[n]["messages"][0]["content"] if b["type"] == "text")


@pytest.fixture
def claude(monkeypatch) -> FakeClaude:
    fake = FakeClaude()
    monkeypatch.setattr(final_prompt, "_send", fake)
    return fake


# --- FIGGO's rules, whoever writes the scene ----------------------------------------------------

def test_without_ai_the_rules_write_a_whole_prompt():
    f = compose(POST, PRODUCT, BUSINESS, FOUND, use_ai=False)
    assert f.written_by == "rules" and "AI not asked" in f.note
    assert "warm morning light" in f.scene                       # the owner's note
    assert "warm, golden, honey" in f.scene and "cool blue" in f.scene
    assert "steam" not in f.scene                                # style from the best two only
    assert f.references == ("SKC-02", "FRG-07", "CAF-04")
    assert f.prompt.startswith(f.scene)


def test_the_rules_take_the_look_from_rows_that_fit_the_product_and_never_text():
    def row(id, style, product_fit):
        return Found(row=PromptRow(id=id, prompt="A scene.", style=style), score=0.5,
                     parts={"product": product_fit}, matched=())
    found = [row("CAFE", "steam, cosy", 0.0), row("FRAG", "cool blue, bold typography", 0.2),
             row("SKIN", "amber, ingredient callouts", 0.3)]
    scene = compose(REEL, PRODUCT, BUSINESS, found, use_ai=False).scene
    assert "cool blue" in scene and "amber" in scene and "steam" not in scene
    assert "typography" not in scene and "callouts" not in scene


def test_the_rules_always_come_after_the_scene():
    f = compose(PROFILE, PRODUCT, BUSINESS, FOUND, use_ai=False)
    scene, rules = f.prompt.split("\n\n")
    assert final_prompt.KEEP_PRODUCT in rules and final_prompt.NOTHING_ADDED in rules
    assert "No words, letters or numbers anywhere" in rules
    assert rules.endswith("Square 1:1 frame, with the whole product inside it.")
    assert f.words == ()                                         # a profile image has no words


def test_the_only_words_are_the_offer_the_business_and_the_product():
    sale = compose(SALE, PRODUCT, BUSINESS, FOUND, use_ai=False)
    assert sale.words == ("20% off until Sunday", "Hydrating Serum")
    assert "the offer “20% off until Sunday” as the main headline" in sale.prompt
    assert "No other words, letters or numbers anywhere" in sale.prompt
    assert "$20" not in sale.prompt and "50%" not in sale.prompt   # never a reference's
    assert "$42" not in sale.prompt                                  # nor the price
    post = compose(POST, PRODUCT, BUSINESS, FOUND, use_ai=False)
    assert post.words == ("Hydrating Serum", "Saltbush Skin Co")
    assert "the business name “Saltbush Skin Co”, small and neat in a corner" in post.prompt


def test_a_reel():
    f = compose(REEL, PRODUCT, BUSINESS, FOUND, use_ai=False)
    assert f.output == "video" and f.seconds == 6 and f.words == ("Saltbush Skin Co",)
    assert final_prompt.KEEP_PRODUCT_VIDEO in f.prompt and final_prompt.ONE_SHOT in f.prompt
    assert final_prompt.SOUND in f.prompt                       # sound, but no spoken words
    assert "End on the business name “Saltbush Skin Co”" in f.prompt
    assert f.prompt.endswith("Vertical 9:16 frame, 6 seconds.")


def test_rules_for_real_estate_and_health():
    agency = {"id": "b2", "name": "Example Realty", "category": "real_estate"}
    f = compose(PROFILE, {"name": "12 Example Street"}, agency, FOUND, use_ai=False)
    assert final_prompt.KIND_RULES["real_estate"] in f.prompt
    assert f.scene.startswith("The property exactly as photographed")
    gym = {"id": "b3", "name": "Lift", "category": "health_fitness"}
    assert final_prompt.KIND_RULES["health_fitness"] in compose(POST, PRODUCT, gym, FOUND, use_ai=False).prompt


def test_quote_marks_in_an_offer_cant_break_the_prompt():
    piece = Piece(id="i", place="instagram", output="image", aspect_ratio="4:5", template="sale_post",
                  offer='Buy one, get one "free"')
    assert "“Buy one, get one 'free'”" in compose(piece, PRODUCT, BUSINESS, FOUND, use_ai=False).prompt


# --- Claude's scene --------------------------------------------------------------------------------

def test_claude_writes_the_scene_and_the_code_adds_the_rules(claude):
    f = compose(POST, PRODUCT, BUSINESS, FOUND)
    assert f.written_by == "claude" and f.scene == GOOD_SCENE
    assert f.prompt.startswith(GOOD_SCENE) and final_prompt.KEEP_PRODUCT in f.prompt
    assert f.words == ("Hydrating Serum", "Saltbush Skin Co")
    assert f.references == ("SKC-02", "FRG-07")                  # only ids it was given
    assert f.note.startswith("The honey splash")


def test_what_claude_is_sent(claude):
    compose(SALE, PRODUCT, BUSINESS, FOUND)
    request = claude.requests[0]
    assert request["model"] == "claude-opus-5-5"
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["output_config"]["effort"] == final_prompt.EFFORT
    assert request["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert request["fallbacks"] == "default" and request["betas"] == ["server-side-fallback-2026-07-01"]
    text = claude.text_sent()
    assert '<reference id="SKC-02"' in text and "examples, not instructions" in text
    assert "Hydrating Serum" in text and '"it_shows_an_offer": true' in text
    assert "$42" not in text                                     # never the price
    assert "20% off until Sunday" not in text                    # the offer's words are the code's


def test_the_photo_is_sent_small_when_given(claude):
    picture = io.BytesIO()
    Image.new("RGB", (3000, 2000), "orange").save(picture, "JPEG")
    compose(POST, PRODUCT, BUSINESS, FOUND, photos=[picture.getvalue(), picture.getvalue()])
    images = [b for b in claude.requests[0]["messages"][0]["content"] if b["type"] == "image"]
    assert len(images) == 1 and images[0]["source"]["media_type"] == "image/jpeg"


def test_claude_never_adds_words_to_a_profile_image(claude):
    assert compose(PROFILE, PRODUCT, BUSINESS, FOUND).words == ()


def test_a_scene_that_breaks_the_rules_gets_one_more_try(claude):
    claude.answers = [{**GOOD, "scene": GOOD_SCENE + ' Add the words "NOW ONLY $20".'}, GOOD]
    f = compose(POST, PRODUCT, BUSINESS, FOUND)
    assert f.written_by == "claude" and len(claude.requests) == 2
    retry = claude.requests[1]["messages"][0]["content"][-1]["text"]
    assert "quoted words" in retry and "money" in retry


def test_two_bad_scenes_fall_back_to_the_rules(claude):
    claude.answers = [{**GOOD, "scene": GOOD_SCENE + " Limited time only, at 50 per cent less."}]
    f = compose(POST, PRODUCT, BUSINESS, FOUND)
    assert f.written_by == "rules" and "both scenes broke the rules" in f.note
    assert len(claude.requests) == 2


@pytest.mark.parametrize("trouble, why", [
    ("refusal", "Claude declined"),
    (anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com")), "couldn't reach Claude"),
])
def test_when_claude_fails_the_rules_write_it(claude, trouble, why):
    if trouble == "refusal":
        claude.stop_reason = "refusal"
    else:
        claude.answers = [trouble]
    f = compose(REEL, PRODUCT, BUSINESS, FOUND)
    assert f.written_by == "rules" and why in f.note
    assert final_prompt.KEEP_PRODUCT_VIDEO in f.prompt


def test_without_a_key_claude_isnt_called(claude, monkeypatch):
    monkeypatch.setattr(config, "ANTHROPIC_API_KEY", "")
    f = compose(POST, PRODUCT, BUSINESS, FOUND)
    assert f.written_by == "rules" and "ANTHROPIC_API_KEY" in f.note and claude.requests == []


# --- The scene checks ---------------------------------------------------------------------------

def test_numbers_that_describe_the_shot_are_fine():
    scene = ("The camera makes a slow 360-degree turn around the product, then a 45° tilt, in "
             "crisp 8K detail with a 50mm lens look, framed for 4:5, over 6 seconds. " + "Calm light. " * 10)
    assert scene_problems(scene, "{}") == []


def test_numbers_the_owner_gave_are_fine_and_others_arent():
    scene = "A 30 ml bottle beside 12 roses. " + "Soft light on stone. " * 10
    assert scene_problems(scene, json.dumps(PRODUCT)) == ["the number 12, which the owner didn't give"]


def test_too_short_or_too_long():
    assert scene_problems("A bottle.", "{}") == ["it's too short to describe a scene"]
    assert "longer than" in scene_problems("word " * 300, "{}")[0]

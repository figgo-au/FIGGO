"""Multilingual posts: translated after the English passes the rules, numbers kept exactly,
published in the language the owner chooses."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

import scheduler
from content import translate
from core import claude
from tests.conftest import FakeClaude, response, text

EN = "Spring colour special: 20% off until 25 September. Call (02) 9555 8100."
HI_OK = "स्प्रिंग कलर स्पेशल: 25 सितंबर तक २०% की छूट। (02) 9555 8100 पर कॉल करें।"


@pytest.mark.parametrize("raw,want", [
    ("५०% off", ["50"]), ("۵۰٪", ["50"]), ("౨౦ రోజులు", ["20"]), ("৩ বেড", ["3"]), ("੧੦ ਵਜੇ", ["10"]),
    ("$2,300", ["2300"]), ("from 9.30am", ["9.30"]),
])
def test_digits_in_every_script_become_numbers(raw, want):
    assert translate.numbers(raw) == want


def test_a_translation_must_keep_every_number_and_add_none():
    assert translate.number_problems(EN, HI_OK) == []
    assert translate.number_problems(EN, HI_OK.replace("२०%", "३०%")) == [
        "the translation lost 20", "the translation added 30, which the English doesn't say"]
    assert translate.number_problems("Open 9 to 5", "खुला 9 से 5 तक, शनिवार 10 बजे भी") == [
        "the translation added 10, which the English doesn't say"]


def test_a_spelled_out_number_may_become_digits_but_not_an_extra_one():
    # Seen in the 13 Oct review run: "Over the next seven days" became "7 ਦਿਨ" in Punjabi and
    # "৭ দিন" in Bengali, and the check refused both correct translations.
    english = "Over the next seven days we will cover the market. Call (02) 9555 8100."
    assert translate.number_problems(english, "ਅਗਲੇ 7 ਦਿਨਾਂ ਵਿੱਚ ... (02) 9555 8100") == []
    assert translate.number_problems(english, "আগামী ৭ দিনে ... (02) 9555 8100") == []
    assert translate.number_problems(english, "ਅਗਲੇ ਸੱਤ ਦਿਨਾਂ ਵਿੱਚ ... (02) 9555 8100") == []
    # Only as often as the English says it, and only that number.
    assert translate.number_problems(english, "7 ਦਿਨ, 7 ਦਿਨ ... (02) 9555 8100") == [
        "the translation added 7, which the English doesn't say"]
    assert translate.number_problems(english, "8 ਦਿਨ ... (02) 9555 8100") == [
        "the translation added 8, which the English doesn't say"]
    # "one" as a pronoun is not a number, so a 1 is still refused.
    assert translate.number_problems("It is the one we get asked about.", "ਇਹ 1 ਸਵਾਲ ਹੈ") == [
        "the translation added 1, which the English doesn't say"]
    # Whole words only: "often" holds "ten" but says no number.
    assert translate.spelled_numbers("We often get asked about a Two-bedroom terrace") == ["2"]


def _post(isolated, **creative):
    post = {"id": "pst_lang", "business_id": "demo-wren-co", "campaign_id": "cmp_lang", "day": 1,
            "scheduled_at": "2026-09-23T08:00:00+00:00", "timezone": "Australia/Sydney", "angle": "Colour special",
            "platforms": ["instagram", "facebook"], "instagram_caption": EN, "facebook_post": EN,
            "google_business_post": "", "hashtags": ["#NewtownHair", "#Colour", "#Sydney"], "image_headline": "20% off",
            "image_brief": "", "rationale": "", "media_path": None, "status": "awaiting_approval", "attempts": 0,
            "results": {}, "error": None, "approved_at": None, "source": "customer", "creative": creative}
    isolated.store.save_campaign({"id": "cmp_lang", "business_id": "demo-wren-co", "campaign_type": "promotion",
                                  "title": "t", "goal": "", "summary": "", "prompt": "", "created_at": post["scheduled_at"],
                                  "post_ids": ["pst_lang"], "source": "customer"}, [post])
    return post


def _answer(ig=HI_OK, fb=HI_OK):
    return response(text(json.dumps({"instagram_caption": ig, "facebook_post": fb, "google_business_post": "",
                                     "back_translation": "Spring colour special: 20% off until 25 September."})))


@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


def test_translate_choose_and_publish_in_hindi(client, isolated):
    _post(isolated)
    fake = FakeClaude(_answer())
    claude.set_client(fake)
    r = client.post("/api/posts/pst_lang/translate", json={"language": "hi"})
    assert r.status_code == 200, r.text
    tr = r.json()["translations"]["hi"]
    assert tr["instagram_caption"] == HI_OK and tr["back_translation"].startswith("Spring colour")
    assert "output_config" in fake.requests[0] and "Hindi" in fake.requests[0]["system"]
    assert client.put("/api/posts/pst_lang/language", json={"publish_language": "hi"}).json() == {"publish_language": "hi"}
    isolated.store.update_post("pst_lang", status="scheduled")
    scheduler.publish_post("pst_lang")
    sent = {s["platform"]: s["text"] for s in isolated.publisher.sent}
    assert sent["instagram"] == f"{HI_OK}\n\n#NewtownHair #Colour #Sydney" and sent["facebook"] == HI_OK


def test_both_languages_in_one_caption(client, isolated):
    _post(isolated)
    claude.set_client(FakeClaude(_answer()))
    client.post("/api/posts/pst_lang/translate", json={"language": "hi"})
    assert client.put("/api/posts/pst_lang/language", json={"publish_language": "bilingual:hi"}).status_code == 200
    post = isolated.store.get_post("pst_lang")
    assert translate.text_for(post, "facebook", EN) == f"{HI_OK}\n\n{EN}"


def test_a_translation_that_changes_a_number_is_refused(client, isolated):
    _post(isolated)
    claude.set_client(FakeClaude(_answer(ig=HI_OK.replace("२०%", "३०%"))))
    r = client.post("/api/posts/pst_lang/translate", json={"language": "hi"})
    assert r.status_code == 422 and "added 30" in r.json()["detail"]
    assert (isolated.store.get_post("pst_lang").get("creative") or {}).get("translations") is None


def test_language_choice_needs_a_translation_and_must_fit(client, isolated):
    _post(isolated)
    assert client.put("/api/posts/pst_lang/language", json={"publish_language": "pa"}).status_code == 400
    long_hi = HI_OK + " " + ("अ" * 2100)
    isolated.store.update_post("pst_lang", creative={"translations": {"hi": {"instagram_caption": long_hi, "facebook_post": HI_OK,
                                                                             "google_business_post": ""}}})
    r = client.put("/api/posts/pst_lang/language", json={"publish_language": "bilingual:hi"})
    assert r.status_code == 400 and "Instagram" in r.json()["detail"]
    assert client.post("/api/posts/pst_lang/translate", json={"language": "fr"}).status_code == 422


def test_english_stays_the_default():
    post = {"instagram_caption": EN, "hashtags": ["#a"], "creative": {"translations": {"hi": {"instagram_caption": HI_OK}}}}
    assert translate.text_for(post, "instagram", "ENGLISH") == "ENGLISH"

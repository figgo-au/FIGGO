"""agent/maker_openai.py: pictures through OpenAI, with a fake OpenAI and a fake file store."""

from __future__ import annotations

import base64
import json

import httpx
import pytest

import config
import storage
from agent import maker_openai
from agent.maker_openai import OpenAIImageMaker
from agent.makers import DONE, FAILED, WORKING, MakeJob

PHOTO = "biz-1/prod-1/photo-1.jpg"
PICTURE = b"\x89PNG-the-made-picture"
USAGE = {"input_tokens": 1500, "input_tokens_details": {"image_tokens": 1000, "text_tokens": 500},
         "output_tokens": 2000}


def job(**changes) -> MakeJob:
    fields = dict(business_id="biz-1", product_id="prod-1", piece_id="instagram-1",
                  output="image", prompt="Use the uploaded serum as the hero product. [rules]",
                  aspect_ratio="4:5", photos=(PHOTO, "biz-1/prod-1/photo-2.jpg"))
    return MakeJob(**{**fields, **changes})


@pytest.fixture
def files(monkeypatch) -> dict[str, bytes]:
    """figgo-files in memory, holding the owner's photo."""
    kept = {PHOTO: b"jpeg-of-the-real-serum"}

    def upload(path, data, content_type):
        assert path not in kept, "storage never overwrites"
        kept[path] = data

    def download(path):
        if path not in kept:
            raise storage.StorageError(404, "file storage answered 404")
        return kept[path]

    monkeypatch.setattr(storage, "upload", upload)
    monkeypatch.setattr(storage, "download", download)
    return kept


class OpenAIApi:
    """A fake OpenAI: records requests, answers with `reply` (a response or an exception)."""

    def __init__(self):
        self.requests: list[dict] = []
        self.reply: httpx.Response | Exception = httpx.Response(200, json={
            "created": 1, "data": [{"b64_json": base64.b64encode(PICTURE).decode()}],
            "usage": USAGE})

    def __call__(self, method, url, **kwargs):
        self.requests.append({"method": method, "url": url, **kwargs})
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


@pytest.fixture
def openai_api(monkeypatch) -> OpenAIApi:
    fake = OpenAIApi()
    monkeypatch.setattr(maker_openai, "_send", fake)
    return fake


def test_the_prompt_goes_unchanged_with_the_model_size_and_main_photo(openai_api, files):
    OpenAIImageMaker().start(job())
    sent = openai_api.requests[0]
    assert (sent["method"], sent["url"]) == ("POST", "https://api.openai.com/v1/images/edits")
    assert sent["data"]["prompt"] == job().prompt
    assert sent["data"]["model"] == "gpt-image-2.5-flare"
    assert sent["data"]["size"] == "1024x1280"
    assert sent["data"]["quality"] == "medium"                    # fixed: the team's choice
    assert sent["files"] == [("image[]", ("product.jpg", b"jpeg-of-the-real-serum", "image/jpeg"))]


@pytest.mark.parametrize("shape, size", [("1:1", "1024x1024"), ("4:5", "1024x1280"),
                                         ("9:16", "864x1536")])
def test_each_shape_has_a_size_the_model_accepts(openai_api, files, shape, size):
    OpenAIImageMaker().start(job(aspect_ratio=shape))
    assert openai_api.requests[0]["data"]["size"] == size
    w, h = (int(n) for n in size.split("x"))
    assert w % 16 == 0 and h % 16 == 0 and 655_360 <= w * h <= 8_294_400


def test_the_model_is_a_setting_so_2_6_is_one_line(openai_api, files, monkeypatch):
    monkeypatch.setattr(config, "OPENAI_IMAGE_MODEL", "gpt-image-2.6-flare")
    OpenAIImageMaker().start(job())
    assert openai_api.requests[0]["data"]["model"] == "gpt-image-2.6-flare"


def test_a_made_picture_is_kept_and_check_hands_it_back_with_its_cost(openai_api, files):
    maker = OpenAIImageMaker()
    job_id = maker.start(job())
    assert job_id.startswith("biz-1/prod-1/generated/tmp/")
    made = maker.check(job_id)
    assert made.status == DONE and made.data == PICTURE and made.content_type == "image/png"
    assert made.model == "gpt-image-2.5-flare"
    # 500 text tokens at $5, 1000 image tokens at $8, 2000 output tokens at $30, per million.
    assert made.cost_usd == pytest.approx((500 * 5 + 1000 * 8 + 2000 * 30) / 1e6)
    assert maker.check(job_id) == made                    # safe to ask again


def test_check_works_from_another_server_instance(openai_api, files):
    job_id = OpenAIImageMaker().start(job())
    assert OpenAIImageMaker().check(job_id).status == DONE


@pytest.mark.parametrize("reply, words", [
    (httpx.Response(400, json={"error": {"code": "moderation_blocked", "message": "blocked"}}),
     "content rules"),
    (httpx.Response(401, json={"error": {"message": "bad key"}}), "API key"),
    (httpx.Response(429, json={"error": {"code": "project_spend_limit_exceeded"}}), "spending limit"),
    (httpx.Response(503, json={"error": {"code": "server_is_overloaded"}}), "problem on its side"),
    (httpx.Response(200, json={"data": []}), "no picture"),
    (httpx.ReadTimeout("slow"), "too long"),
    (httpx.ConnectError("down"), "couldn't be reached"),
])
def test_every_failure_becomes_failed_in_plain_words_never_an_exception(openai_api, files, reply, words):
    openai_api.reply = reply
    maker = OpenAIImageMaker()
    made = maker.check(maker.start(job()))
    assert made.status == FAILED and words in made.error
    assert set(files) == {PHOTO}                          # nothing kept for a failure


def test_one_start_is_one_call_never_retried(openai_api, files):
    openai_api.reply = httpx.Response(500, json={})
    OpenAIImageMaker().start(job())
    assert len(openai_api.requests) == 1


def test_a_missing_key_is_refused_before_any_call(openai_api, files, monkeypatch):
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")
    with pytest.raises(RuntimeError, match="OPENAI_API_KEY"):
        OpenAIImageMaker().start(job())
    assert openai_api.requests == []


@pytest.mark.parametrize("changes, words", [({"output": "video"}, "pictures, not video"),
                                            ({"aspect_ratio": "16:9"}, "no picture size"),
                                            ({"photos": ()}, "no photo")])
def test_a_job_it_cant_make_fails_without_spending(openai_api, files, changes, words):
    maker = OpenAIImageMaker()
    made = maker.check(maker.start(job(**changes)))
    assert made.status == FAILED and words in made.error
    assert openai_api.requests == []


def test_a_storage_hiccup_while_checking_means_ask_again(openai_api, files, monkeypatch):
    maker = OpenAIImageMaker()
    job_id = maker.start(job())

    def down(path):
        raise storage.StorageError(0, "could not reach file storage")

    monkeypatch.setattr(storage, "download", down)
    assert maker.check(job_id).status == WORKING


def test_an_unknown_job_is_failed(openai_api, files):
    assert OpenAIImageMaker().check("biz-1/prod-1/generated/tmp/nope").status == FAILED


def test_cost_needs_a_known_model_and_counts():
    assert maker_openai.cost_usd("some-new-model", USAGE) is None
    assert maker_openai.cost_usd("gpt-image-2.5-flare", None) is None
    # Without a split of the input, it's text minus image tokens.
    assert maker_openai.cost_usd("gpt-image-2.5-flare", {"input_tokens": 100, "output_tokens": 0}) \
        == pytest.approx(100 * 5 / 1e6)


def test_the_kept_record_has_no_prompt_photo_or_key(openai_api, files):
    job_id = OpenAIImageMaker().start(job())
    about = json.loads(files[f"{job_id}.json"])
    assert set(about) == {"model", "content_type", "cost_usd"}

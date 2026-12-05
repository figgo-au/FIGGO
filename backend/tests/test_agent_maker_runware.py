"""agent/maker_runware.py: the reel through Runware (Seedance 2.5 Flash), with a fake Runware."""

from __future__ import annotations

import base64

import httpx
import pytest

import config
import storage
from agent import maker_runware
from agent.maker_runware import MODEL, URL, RunwareVideoMaker
from agent.makers import DONE, FAILED, WORKING, MakeJob

PHOTO = "biz-1/prod-1/photo-1.jpg"
VIDEO_URL = "https://vm.runware.ai/video/abc.mp4"
# The real network call, kept before any test replaces it (tests/conftest.py refuses it).
REAL_SEND = maker_runware._send


def job(**changes) -> MakeJob:
    fields = dict(business_id="biz-1", product_id="prod-1", piece_id="reel", output="video",
                  prompt="The serum on marble; a slow push in. [rules]", aspect_ratio="9:16",
                  photos=(PHOTO, "biz-1/prod-1/photo-2.png"), seconds=6, video_input="reference")
    return MakeJob(**{**fields, **changes})


@pytest.fixture(autouse=True)
def files(monkeypatch):
    monkeypatch.setattr(storage, "download", lambda path: f"bytes of {path}".encode())


class RunwareApi:
    """A fake Runware. `status` drives getResponse: processing, success or error."""

    def __init__(self):
        self.requests: list[dict] = []
        self.start_reply: httpx.Response | Exception | None = None
        self.status = "processing"
        self.poll_reply: httpx.Response | Exception | None = None
        self.video: httpx.Response = httpx.Response(200, content=b"mp4-bytes")

    def __call__(self, method, url, **kwargs):
        self.requests.append({"method": method, "url": url, **kwargs})
        if url == VIDEO_URL:
            return self.video
        assert url == URL
        task = kwargs["json"][0]
        uuid_ = task["taskUUID"]
        if task["taskType"] == "videoInference":
            reply = self.start_reply
            if reply is None:
                return httpx.Response(200, json={"data": [
                    {"taskType": "videoInference", "taskUUID": uuid_, "status": "processing"}]})
        else:
            reply = self.poll_reply
            if reply is None:
                if self.status == "error":
                    return httpx.Response(200, json={"errors": [
                        {"code": "invalidProviderContent", "message": "ByteDance refused",
                         "taskUUID": uuid_, "status": "error"}]})
                entry = {"taskType": "videoInference", "taskUUID": uuid_, "status": self.status}
                if self.status == "success":
                    entry.update(videoURL=VIDEO_URL, cost=0.9148)
                return httpx.Response(200, json={"data": [entry]})
        if isinstance(reply, Exception):
            raise reply
        return reply

    @property
    def started(self) -> dict:
        return next(r["json"][0] for r in self.requests
                    if r.get("json") and r["json"][0]["taskType"] == "videoInference")


@pytest.fixture
def runware_api(monkeypatch) -> RunwareApi:
    fake = RunwareApi()
    monkeypatch.setattr(maker_runware, "_send", fake)
    return fake


def test_the_task_has_the_model_prompt_length_size_sound_and_references(runware_api):
    job_id = RunwareVideoMaker().start(job())
    task = runware_api.started
    assert task["taskUUID"] == job_id
    assert task["model"] == MODEL == "bytedance:seedance@2.5-flash"
    assert task["positivePrompt"] == job().prompt                # unchanged
    assert task["duration"] == 6
    assert (task["width"], task["height"]) == (720, 1280)         # 720p, exactly 9:16
    assert "resolution" not in task                                # Seedance refuses both together
    assert task["settings"] == {"operation": "reference", "audio": True}
    assert task["deliveryMethod"] == "async" and task["includeCost"] is True
    assert "frameImages" not in task["inputs"]


def test_every_photo_is_a_reference_main_first_with_its_own_type(runware_api):
    RunwareVideoMaker().start(job())
    refs = runware_api.started["inputs"]["referenceImages"]
    assert [r.split(",", 1)[0] for r in refs] == ["data:image/jpeg;base64", "data:image/png;base64"]
    assert base64.b64decode(refs[0].split(",", 1)[1]) == f"bytes of {PHOTO}".encode()


def test_at_most_ten_references(runware_api):
    many = tuple(f"biz-1/prod-1/p{n}.jpg" for n in range(14))
    RunwareVideoMaker().start(job(photos=many))
    assert len(runware_api.started["inputs"]["referenceImages"]) == 10


def test_a_square_reel_is_960_by_960(runware_api):
    RunwareVideoMaker().start(job(aspect_ratio="1:1"))
    assert (runware_api.started["width"], runware_api.started["height"]) == (960, 960)


def test_check_follows_the_job_to_the_finished_video_and_its_cost(runware_api):
    maker = RunwareVideoMaker()
    job_id = maker.start(job())
    assert maker.check(job_id).status == WORKING
    runware_api.status = "success"
    made = maker.check(job_id)
    assert made.status == DONE and made.data == b"mp4-bytes" and made.content_type == "video/mp4"
    assert made.cost_usd == pytest.approx(0.9148) and made.model == MODEL
    video_get = [r for r in runware_api.requests if r["url"] == VIDEO_URL]
    assert video_get and video_get[0]["method"] == "GET"


def test_the_video_download_never_carries_the_key(monkeypatch):
    seen = {}

    def fake_request(method, url, timeout, headers, **kwargs):
        seen[url] = headers
        return httpx.Response(200)

    monkeypatch.setattr(httpx, "request", fake_request)        # the real _send, network faked
    REAL_SEND("POST", URL, json=[])
    REAL_SEND("GET", VIDEO_URL)
    assert seen[URL] == {"Authorization": "Bearer test-runware-key"}
    assert seen[VIDEO_URL] == {}


def test_a_refused_job_fails_in_plain_words(runware_api):
    maker = RunwareVideoMaker()
    job_id = maker.start(job())
    runware_api.status = "error"
    made = maker.check(job_id)
    assert made.status == FAILED and "content rules" in made.error


@pytest.mark.parametrize("reply, words", [
    (httpx.Response(401, json={"errors": [{"code": "invalidApiKey", "message": "bad"}]}), "API key"),
    (httpx.Response(402, json={"errors": [{"code": "x", "message": "Insufficient balance"}]}), "no credit"),
    (httpx.Response(400, json={"errors": [{"code": "sensitiveContentDetected", "message": "flagged"}]}),
     "content rules"),
    (httpx.Response(400, json={"errors": [{
        "code": "invalidProviderContent", "message": "flagged",
        "responseContent": "The request failed because the output audio may be related to "
                           "copyright restrictions. Request id: 0217"}]}),
     "content rules): The request failed because the output audio may be related to copyright restrictions."),
    (httpx.ReadTimeout("slow"), "too long"),
    (httpx.ConnectError("down"), "couldn't be reached"),
])
def test_a_start_that_fails_is_reported_by_check_never_raised(runware_api, reply, words):
    runware_api.start_reply = reply
    maker = RunwareVideoMaker()
    made = maker.check(maker.start(job()))
    assert made.status == FAILED and words in made.error
    assert len([r for r in runware_api.requests if r["json"][0]["taskType"] == "videoInference"]) == 1


@pytest.mark.parametrize("reply", [httpx.ConnectError("blip"), httpx.Response(503, json={}),
                                   httpx.Response(429, json={})])
def test_a_failed_check_is_not_a_failed_job(runware_api, reply):
    maker = RunwareVideoMaker()
    job_id = maker.start(job())
    runware_api.poll_reply = reply
    assert maker.check(job_id).status == WORKING


def test_an_expired_video_link_is_a_plain_failure(runware_api):
    maker = RunwareVideoMaker()
    job_id = maker.start(job())
    runware_api.status = "success"
    runware_api.video = httpx.Response(404)
    made = maker.check(job_id)
    assert made.status == FAILED and "expired" in made.error


@pytest.mark.parametrize("changes, words", [({"output": "image"}, "videos, not image"),
                                            ({"seconds": 45}, "4 to 30 seconds"),
                                            ({"aspect_ratio": "4:5"}, "no video shape"),
                                            ({"photos": ()}, "no photo")])
def test_a_job_it_cant_make_fails_without_spending(runware_api, changes, words):
    maker = RunwareVideoMaker()
    made = maker.check(maker.start(job(**changes)))
    assert made.status == FAILED and words in made.error
    assert runware_api.requests == []


def test_a_missing_key_is_refused_before_any_call(runware_api, monkeypatch):
    monkeypatch.setattr(config, "RUNWARE_API_KEY", "")
    with pytest.raises(RuntimeError, match="RUNWARE_API_KEY"):
        RunwareVideoMaker().start(job())
    assert runware_api.requests == []

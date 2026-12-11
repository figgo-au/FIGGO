"""agent/making.py and its routes: the owner approves, pieces are made one step per ask,
files are kept with the product, one piece can be written again or made again, and the
monthly credits hold.

Everything is FAKED: the database (agent_fakes' tables), storage (a dict), and the image and
video tools (FakeMaker). No real tool, model or storage is called.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

import app as app_module
import businesses
import config
import photos
import products
import storage
from agent import makers, making
from agent.makers import DONE, FAILED, WORKING, Made
from agent_fakes import CreditsTable, OutputsTable, RequestsTable

BIZ = {"id": "8c1d6f3e-1a2b-4c3d-9e8f-000000000001", "name": "Coastal Candle Co.", "category": "home_living"}
OTHER = "5e2a9b7c-1a2b-4c3d-9e8f-000000000002"
OWNER = "3b9e4c2a-7d1f-4e8a-9c6b-000000000003"
PRODUCT_ID = "11111111-2222-4333-8444-555555555555"
PRODUCT = {"id": PRODUCT_ID, "name": "Salt & Driftwood candle", "category": "Candles",
           "description": "Soy wax.", "price_text": "$34.95", "target_audience": None, "features": [],
           "availability": "in_stock", "custom_fields": [], "ai_enhanced_at": None}
PHOTO = f"{BIZ['id']}/{PRODUCT_ID}/photo-1.jpg"
# Two pictures and a 6-second reel: 2 picture credits and 6 reel seconds.
CHOICES = {
    "pictures": [{"platform": "profile", "same_as_instagram": False, "templates": ["clean_studio"], "note": "", "logo": False},
                 {"platform": "instagram", "same_as_instagram": False, "templates": ["lifestyle"], "note": "", "logo": False}],
    "offer": None,
    "reel": {"templates": [], "note": "", "logo": False},
}


class FakeMaker:
    """A picture or video tool. Videos say "working" on their first check."""

    def __init__(self, name, kind, content_type, cost, fail_start=(), fail_make=()):
        self.name, self.outputs = name, (kind,)
        self.content_type, self.cost = content_type, cost
        self.fail_start, self.fail_make = fail_start, fail_make
        self.started: list[str] = []
        self.checks: dict[str, int] = {}

    def start(self, job):
        if job.piece_id in self.fail_start:
            raise RuntimeError("down")
        self.started.append(job.piece_id)
        return f"{self.name}:{job.piece_id}"

    def check(self, job_id):
        self.checks[job_id] = self.checks.get(job_id, 0) + 1
        piece = job_id.split(":", 1)[1]
        if piece in self.fail_make:
            return Made(status=FAILED, job_id=job_id, error="the model refused it")
        if self.outputs == ("video",) and self.checks[job_id] == 1:
            return Made(status=WORKING, job_id=job_id)
        return Made(status=DONE, job_id=job_id, model=self.name, data=f"file of {piece}".encode(),
                    content_type=self.content_type, cost_usd=self.cost)


@pytest.fixture
def world(monkeypatch):
    requests, outs, used = RequestsTable(monkeypatch), OutputsTable(monkeypatch), CreditsTable(monkeypatch)
    files = {PHOTO: b"jpeg"}
    removed: list[str] = []
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
    monkeypatch.setattr(config, "AGENT_LLM_API_KEY", "")             # the rules write the scenes
    monkeypatch.setattr(config, "MONTHLY_PICTURES", 20)
    monkeypatch.setattr(config, "MONTHLY_REEL_SECONDS", 40)
    monkeypatch.setattr(storage, "download", lambda path: files[path])
    monkeypatch.setattr(storage, "upload", lambda path, data, ct: files.__setitem__(path, data))
    monkeypatch.setattr(storage, "remove", lambda path: removed.append(path))
    monkeypatch.setattr(storage, "signed_url", lambda path, seconds=3600: f"https://signed.test/{path}")
    monkeypatch.setattr(products, "get", lambda b, p: dict(PRODUCT) if (b, p) == (BIZ["id"], PRODUCT_ID) else None)
    monkeypatch.setattr(photos, "paths_for", lambda b, p: [PHOTO] if (b, p) == (BIZ["id"], PRODUCT_ID) else [])
    picture = FakeMaker("openai", "image", "image/png", 0.02)
    video = FakeMaker("runware", "video", "video/mp4", 0.91)
    monkeypatch.setattr(makers, "get_makers", lambda: [picture, video])
    requests.save(BIZ["id"], PRODUCT_ID, OWNER, CHOICES)
    return {"requests": requests, "outputs": outs, "files": files, "removed": removed,
            "picture": picture, "video": video, "credits": used}


def statuses(progress):
    return {o["piece_id"]: o["status"] for o in progress["outputs"]}


def drafts(progress):
    return progress["drafts"]


def approve(business=BIZ):
    """The owner's two steps: read the prompts, then say yes to all of them."""
    written = drafts(making.write_prompts(business, PRODUCT_ID))
    return making.make(business, PRODUCT_ID, [p["id"] for p in written])


def finish(times=5):
    for _ in range(times):
        last = making.advance(BIZ["id"], PRODUCT_ID)
    return last


def test_the_credits_are_shown_before_approving():
    assert making.credits_for(CHOICES) == {"pictures": 2, "reel_seconds": 6}
    longer = {**CHOICES, "reel": {**CHOICES["reel"], "seconds": 10, "aspect_ratio": "16:9"}}
    assert making.credits_for(longer) == {"pictures": 2, "reel_seconds": 10}


def test_the_prompts_are_written_for_the_owner_to_read_and_nothing_is_made(world):
    progress = making.write_prompts(BIZ, PRODUCT_ID)
    written = drafts(progress)
    assert [p["piece_id"] for p in written] == ["profile", "instagram-1", "reel"]
    assert {p["stale"] for p in written} == {False} and [p["credits"] for p in written] == [1, 1, 6]
    reel = written[2]
    assert reel["scene"] and reel["scene"] in reel["prompt"] and reel["aspect_ratio"] == "9:16"
    assert progress["request"] is None and progress["outputs"] == []
    assert progress["credits"]["pictures"] == {"used": 0, "limit": 20, "left": 20}
    assert world["requests"].rows[0]["status"] == "waiting"
    # Asking for progress never starts a draft.
    making.advance(BIZ["id"], PRODUCT_ID)
    assert world["picture"].started == [] and {r["status"] for r in world["outputs"].rows} == {"draft"}


def test_the_reel_is_made_in_the_length_and_shape_chosen(world):
    world["requests"].save(BIZ["id"], PRODUCT_ID, OWNER,
                           {**CHOICES, "reel": {**CHOICES["reel"], "seconds": 10, "aspect_ratio": "16:9"}})
    reel = drafts(making.write_prompts(BIZ, PRODUCT_ID))[2]
    assert (reel["seconds"], reel["aspect_ratio"], reel["credits"]) == (10, "16:9", 10)


def test_writing_them_all_again_replaces_them(world):
    first = drafts(making.write_prompts(BIZ, PRODUCT_ID))
    second = drafts(making.write_prompts(BIZ, PRODUCT_ID, everything=True))
    assert len(world["outputs"].rows) == 3 and {p["id"] for p in first}.isdisjoint(p["id"] for p in second)


def test_writing_again_keeps_the_prompts_that_are_up_to_date(world):
    first = drafts(making.write_prompts(BIZ, PRODUCT_ID))
    again = drafts(making.write_prompts(BIZ, PRODUCT_ID))
    assert [p["id"] for p in again] == [p["id"] for p in first]


def test_editing_one_picture_only_dates_its_own_prompt(world):
    first = {p["piece_id"]: p for p in drafts(making.write_prompts(BIZ, PRODUCT_ID))}
    edited = {**CHOICES, "pictures": [CHOICES["pictures"][0],
                                      {**CHOICES["pictures"][1], "templates": ["hero_poster"]}]}
    world["requests"].save(BIZ["id"], PRODUCT_ID, OWNER, edited)
    stale = {p["piece_id"]: p["stale"] for p in drafts(making.progress(BIZ["id"], PRODUCT_ID))}
    assert stale == {"profile": False, "instagram-1": True, "reel": False}
    # "Write the prompts" now writes just the edited one.
    after = {p["piece_id"]: p for p in drafts(making.write_prompts(BIZ, PRODUCT_ID))}
    assert after["profile"]["id"] == first["profile"]["id"] and after["reel"]["id"] == first["reel"]["id"]
    assert after["instagram-1"]["id"] != first["instagram-1"]["id"] and not after["instagram-1"]["stale"]


def test_a_removed_pictures_prompt_goes(world):
    making.write_prompts(BIZ, PRODUCT_ID)
    world["requests"].save(BIZ["id"], PRODUCT_ID, OWNER, {**CHOICES, "reel": None})
    after = drafts(making.write_prompts(BIZ, PRODUCT_ID))
    assert [p["piece_id"] for p in after] == ["profile", "instagram-1"]


def test_one_prompt_can_be_written_by_itself(world):
    written = drafts(making.write_prompts(BIZ, PRODUCT_ID, piece_id="reel"))
    assert [p["piece_id"] for p in written] == ["reel"]
    with pytest.raises(making.MakingError) as refused:
        making.write_prompts(BIZ, PRODUCT_ID, piece_id="facebook-1")
    assert refused.value.kind == "not_found"


def test_drafts_use_no_credits(world):
    making.write_prompts(BIZ, PRODUCT_ID)
    assert world["credits"].rows == []


def test_one_prompt_can_be_written_again_with_a_change(world):
    first = drafts(making.write_prompts(BIZ, PRODUCT_ID))
    progress = making.rewrite(BIZ, PRODUCT_ID, first[1]["id"], "more festive, with pine leaves")
    after = drafts(progress)
    assert [p["piece_id"] for p in after] == ["profile", "reel", "instagram-1"]
    assert after[0]["id"] == first[0]["id"] and after[1]["id"] == first[2]["id"]   # the others kept
    assert after[2]["id"] != first[1]["id"] and after[2]["change"] == "more festive, with pine leaves"
    assert world["picture"].started == [] and world["credits"].rows == []


def test_the_owner_can_make_just_some_of_the_prompts(world):
    written = drafts(making.write_prompts(BIZ, PRODUCT_ID))
    progress = making.make(BIZ, PRODUCT_ID, [written[0]["id"]])
    assert progress["request"]["status"] == "making"
    assert statuses(progress) == {"profile": "working"}
    # The others wait, still drafts, for the owner to make later.
    assert [p["piece_id"] for p in progress["drafts"]] == ["instagram-1", "reel"]
    last = finish()
    assert last["request"]["status"] == "made" and statuses(last) == {"profile": "done"}
    assert world["video"].started == []
    later = making.make(BIZ, PRODUCT_ID, [p["id"] for p in last["drafts"] if p["piece_id"] == "reel"])
    assert later["request"]["status"] == "making"
    assert finish()["request"]["status"] == "made" and world["video"].started == ["reel"]


def test_a_made_picture_can_be_made_again_and_the_first_is_kept(world):
    approve()
    made = finish()
    first = next(o for o in made["outputs"] if o["piece_id"] == "instagram-1")
    again = drafts(making.rewrite(BIZ, PRODUCT_ID, first["id"], "brighter"))
    assert [(p["piece_id"], p["change"]) for p in again] == [("instagram-1", "brighter")]
    making.make(BIZ, PRODUCT_ID, [again[0]["id"]])
    last = finish()
    both = [o for o in last["outputs"] if o["piece_id"] == "instagram-1"]
    assert [o["status"] for o in both] == ["done", "done"] and both[0]["id"] == first["id"]
    assert world["credits"].used(BIZ["id"])["image"] == 3


def test_prompts_written_before_the_choices_changed_are_out_of_date(world):
    written = drafts(making.write_prompts(BIZ, PRODUCT_ID))
    changed = {"pictures": [{**p, "note": "warmer"} for p in CHOICES["pictures"]],
               "offer": None, "reel": {**CHOICES["reel"], "note": "warmer"}}
    world["requests"].save(BIZ["id"], PRODUCT_ID, OWNER, changed)
    assert {p["stale"] for p in drafts(making.progress(BIZ["id"], PRODUCT_ID))} == {True}
    with pytest.raises(making.MakingError) as refused:
        making.make(BIZ, PRODUCT_ID, [p["id"] for p in written])
    assert refused.value.kind == "stale" and world["picture"].started == []
    with pytest.raises(making.MakingError) as refused:
        making.rewrite(BIZ, PRODUCT_ID, written[0]["id"])
    assert refused.value.kind == "stale"


def test_without_prompts_nothing_can_be_made(world):
    with pytest.raises(making.MakingError) as refused:
        making.make(BIZ, PRODUCT_ID, ["00000000-0000-4000-8000-000000000000"])
    assert refused.value.kind == "stale"


def test_approving_queues_one_output_per_piece_and_starts_nothing(world):
    progress = approve()
    assert progress["request"]["status"] == "making" and progress["drafts"] == []
    assert statuses(progress) == {"profile": "working", "instagram-1": "working", "reel": "working"}
    assert world["picture"].started == [] and world["video"].started == []
    job = world["outputs"].rows[0]["job"]
    assert job["photos"] == [PHOTO] and job["prompt"] and world["outputs"].rows[0]["prompt_by"] == "rules"
    assert progress["credits"]["pictures"]["used"] == 2 and progress["credits"]["reel_seconds"]["used"] == 6


def test_each_ask_starts_one_piece_and_keeps_finished_files(world):
    approve()
    first = making.advance(BIZ["id"], PRODUCT_ID)
    assert world["picture"].started == ["profile"]
    done = [o for o in first["outputs"] if o["status"] == "done"]
    assert [o["piece_id"] for o in done] == ["profile"]
    assert done[0]["url"] == f"/api/products/{PRODUCT_ID}/outputs/{done[0]['id']}/file"
    kept = f"{BIZ['id']}/{PRODUCT_ID}/generated/{done[0]['id']}.png"
    assert world["files"][kept] == b"file of profile"
    # OpenAI's temporary copy is tidied away once the picture is kept.
    assert world["removed"] == ["openai:profile.png", "openai:profile.json"]

    making.advance(BIZ["id"], PRODUCT_ID)                       # instagram-1
    third = making.advance(BIZ["id"], PRODUCT_ID)               # the reel starts: still working
    assert statuses(third)["reel"] == "working" and third["request"]["status"] == "making"
    last = making.advance(BIZ["id"], PRODUCT_ID)                # the reel is checked again: done
    assert set(statuses(last).values()) == {"done"} and last["request"]["status"] == "made"
    assert world["video"].started == ["reel"]


def test_once_made_asking_again_changes_nothing(world):
    approve()
    finish()
    before = [dict(r) for r in world["outputs"].rows]
    making.advance(BIZ["id"], PRODUCT_ID)
    assert world["outputs"].rows == before and world["picture"].started == ["profile", "instagram-1"]


def test_a_piece_that_fails_doesnt_stop_the_others_and_gets_its_credits_back(world):
    world["picture"].fail_make = ("profile",)
    world["video"].fail_start = ("reel",)
    approve()
    last = finish(4)
    assert statuses(last) == {"profile": "failed", "instagram-1": "done", "reel": "failed"}
    assert last["request"]["status"] == "made"
    errors = {o["piece_id"]: o["error"] for o in last["outputs"]}
    assert errors["profile"] == "the model refused it" and "couldn't be started" in errors["reel"]
    assert world["credits"].used(BIZ["id"]) == {"image": 1, "video": 0}


def started_minutes_ago(world, piece_id, minutes):
    row = next(r for r in world["outputs"].rows if r["piece_id"] == piece_id)
    row["started_at"] = datetime.now(timezone.utc) - timedelta(minutes=minutes)


def test_a_reel_that_never_finishes_is_given_up_on_and_its_credits_come_back(world, monkeypatch):
    monkeypatch.setattr(world["video"], "check", lambda job_id: Made(status=WORKING, job_id=job_id))
    approve()
    finish(3)                                                   # both pictures done, the reel started
    started_minutes_ago(world, "reel", 10)
    assert statuses(making.advance(BIZ["id"], PRODUCT_ID))["reel"] == "working"   # not yet
    started_minutes_ago(world, "reel", 16)
    last = making.advance(BIZ["id"], PRODUCT_ID)
    reel = next(o for o in last["outputs"] if o["piece_id"] == "reel")
    assert reel["status"] == "failed" and "stopped waiting" in reel["error"]
    assert last["request"]["status"] == "made" and world["credits"].used(BIZ["id"])["video"] == 0


def test_a_piece_stuck_starting_is_given_up_on_and_doesnt_block_the_rest(world):
    approve()
    stuck = next(r for r in world["outputs"].rows if r["piece_id"] == "profile")
    stuck["status"] = "starting"                                # its server stopped mid-start
    started_minutes_ago(world, "profile", 1)
    making.advance(BIZ["id"], PRODUCT_ID)
    assert world["picture"].started == ["instagram-1"]          # the next one isn't blocked
    assert stuck["status"] == "starting"                        # not yet given up on
    started_minutes_ago(world, "profile", 6)
    last = making.advance(BIZ["id"], PRODUCT_ID)
    profile = next(o for o in last["outputs"] if o["piece_id"] == "profile")
    assert profile["status"] == "failed" and "stopped waiting" in profile["error"]
    assert "profile" not in world["picture"].started            # never started (or paid for) twice
    assert world["credits"].used(BIZ["id"])["image"] == 1


def test_a_finished_file_storage_refuses_fails_instead_of_waiting_for_ever(world, monkeypatch):
    def too_big(path, data, content_type):
        raise storage.StorageError(400, 'file storage answered 400: {"statusCode":"413","error":"Payload too large"}')
    approve()
    monkeypatch.setattr(storage, "upload", too_big)
    first = making.advance(BIZ["id"], PRODUCT_ID)
    profile = next(o for o in first["outputs"] if o["piece_id"] == "profile")
    assert profile["status"] == "failed" and "too big to save" in profile["error"]
    assert world["credits"].used(BIZ["id"])["image"] == 1


def test_a_storage_hiccup_is_tried_again(world, monkeypatch):
    def busy(path, data, content_type):
        raise storage.StorageError(503, "file storage answered 503")
    approve()
    monkeypatch.setattr(storage, "upload", busy)
    assert statuses(making.advance(BIZ["id"], PRODUCT_ID))["profile"] == "working"


def test_a_double_click_makes_it_once(world):
    written = drafts(making.write_prompts(BIZ, PRODUCT_ID))
    making.make(BIZ, PRODUCT_ID, [p["id"] for p in written])
    with pytest.raises(making.MakingError) as refused:
        making.make(BIZ, PRODUCT_ID, [p["id"] for p in written])
    assert refused.value.kind == "stale"
    assert len(world["outputs"].rows) == 3 and len(world["credits"].rows) == 3


def test_past_the_months_credits_nothing_is_made(world, monkeypatch):
    monkeypatch.setattr(config, "MONTHLY_REEL_SECONDS", 5)
    with pytest.raises(making.MakingError) as refused:
        approve()
    assert refused.value.kind == "no_credits" and "6 seconds of reel" in str(refused.value)
    assert {r["status"] for r in world["outputs"].rows} == {"draft"}         # nothing queued
    assert world["requests"].rows[0]["status"] == "waiting" and world["picture"].started == []
    assert world["credits"].rows == []


def test_credits_used_earlier_in_the_month_count(world, monkeypatch):
    monkeypatch.setattr(config, "MONTHLY_PICTURES", 3)
    approve()                                                   # 2 of 3 pictures
    finish()
    world["requests"].save(BIZ["id"], PRODUCT_ID, OWNER, CHOICES)
    with pytest.raises(making.MakingError) as refused:
        approve()
    assert refused.value.kind == "no_credits" and "1 of your 3 left" in str(refused.value)


def test_without_a_photo_nothing_is_made(world, monkeypatch):
    monkeypatch.setattr(photos, "paths_for", lambda b, p: [])
    with pytest.raises(making.MakingError) as refused:
        approve()
    assert refused.value.kind == "no_photo" and world["requests"].rows[0]["status"] == "waiting"


def test_if_writing_the_prompts_fails_nothing_is_kept(world, monkeypatch):
    def broken(*args, **kwargs):
        raise RuntimeError("sheet missing")
    monkeypatch.setattr(making.flow, "prepare", broken)
    with pytest.raises(RuntimeError):
        making.write_prompts(BIZ, PRODUCT_ID)
    assert world["requests"].rows[0]["status"] == "waiting" and world["outputs"].rows == []


def test_another_business_sees_and_moves_nothing(world):
    approve()
    other = making.advance(OTHER, PRODUCT_ID)
    assert (other["request"], other["outputs"], other["drafts"]) == (None, [], [])
    assert other["credits"]["pictures"]["used"] == 0
    assert world["picture"].started == []


def test_a_job_survives_being_saved_as_json():
    from agent.makers import MakeJob
    job = MakeJob(business_id="b", product_id="p", piece_id="reel", output="video", prompt="x",
                  aspect_ratio="9:16", photos=("a.jpg", "b.jpg"), seconds=6, video_input="reference",
                  words=("Sale",), references=("R-1",))
    assert making.job_from_json(making.job_to_json(job)) == job


# --- The routes -----------------------------------------------------------------------------

@pytest.fixture
def client(world, monkeypatch):
    monkeypatch.setattr(businesses, "for_user", lambda user_id: dict(BIZ))
    overrides = app_module.app.dependency_overrides
    overrides[app_module.current_business] = lambda: BIZ["id"]
    overrides[app_module.current_user] = lambda: {"id": OWNER, "email": "owner@example.com"}
    yield TestClient(app_module.app)
    overrides.clear()


def test_the_requests_list_shows_the_credits_needed(client):
    r = client.get(f"/api/products/{PRODUCT_ID}/listing-requests")
    assert r.json()["requests"][0]["credits"] == {"pictures": 2, "reel_seconds": 6}


def test_the_credits_route(client, world):
    read_and_approve(client)
    r = client.get("/api/credits").json()
    assert r["pictures"] == {"used": 2, "limit": 20, "left": 18}
    assert r["reel_seconds"] == {"used": 6, "limit": 40, "left": 34}


WAITING = f"/api/products/{PRODUCT_ID}/listing-requests/waiting"


def read_and_approve(client):
    written = client.post(f"{WAITING}/prompts").json()["drafts"]
    return client.post(f"{WAITING}/make", json={"prompt_ids": [p["id"] for p in written]})


def test_the_prompts_route_shows_them_and_makes_nothing(client, world):
    r = client.post(f"{WAITING}/prompts")
    assert r.status_code == 200 and len(r.json()["drafts"]) == 3
    assert client.get(f"/api/products/{PRODUCT_ID}/outputs").json()["drafts"]
    assert world["picture"].started == []


def test_opening_the_page_only_looks_and_starts_nothing(client, world):
    read_and_approve(client)
    looked = client.get(f"/api/products/{PRODUCT_ID}/outputs?look=true").json()
    assert looked["request"]["status"] == "making" and world["picture"].started == []
    client.get(f"/api/products/{PRODUCT_ID}/outputs")
    assert world["picture"].started == ["profile"]


def test_make_needs_the_prompts_the_owner_saw(client):
    assert client.post(f"{WAITING}/make", json={"prompt_ids": []}).status_code == 422
    r = client.post(f"{WAITING}/make", json={"prompt_ids": ["00000000-0000-4000-8000-000000000000"]})
    assert r.status_code == 409 and "Write them again" in r.json()["detail"]


def test_make_then_ask_until_made_then_open_the_file(client, world):
    r = read_and_approve(client)
    assert r.status_code == 200 and r.json()["request"]["status"] == "making"
    for _ in range(4):
        progress = client.get(f"/api/products/{PRODUCT_ID}/outputs").json()
    assert progress["request"]["status"] == "made"
    reel = next(o for o in progress["outputs"] if o["piece_id"] == "reel")
    file = client.get(reel["url"], follow_redirects=False)
    assert file.status_code == 307
    assert file.headers["location"] == f"https://signed.test/{BIZ['id']}/{PRODUCT_ID}/generated/{reel['id']}.mp4"


def test_make_twice_says_so(client):
    read_and_approve(client)
    r = client.post(f"{WAITING}/prompts")
    assert r.status_code == 409 and "nothing waiting" in r.json()["detail"]


def test_the_rewrite_route_writes_one_prompt_again(client, world):
    assert client.post(f"{WAITING}/prompts", json={"piece_id": "reel"}).json()["drafts"][0]["piece_id"] == "reel"
    assert client.post(f"{WAITING}/prompts", json={"piece_id": "../x"}).status_code == 422
    written = client.post(f"{WAITING}/prompts").json()["drafts"]
    r = client.post(f"/api/products/{PRODUCT_ID}/outputs/{written[0]['id']}/rewrite",
                    json={"change": "slower"})
    assert r.status_code == 200
    assert [(p["piece_id"], p["change"]) for p in r.json()["drafts"]][-1] == ("reel", "slower")
    missing = client.post(f"/api/products/{PRODUCT_ID}/outputs/00000000-0000-4000-8000-000000000000/rewrite",
                          json={})
    assert missing.status_code == 404


def test_another_businesss_product_or_file_is_not_found(client, world):
    read_and_approve(client)
    client.get(f"/api/products/{PRODUCT_ID}/outputs")
    output_id = world["outputs"].rows[0]["id"]
    app_module.app.dependency_overrides[app_module.current_business] = lambda: OTHER
    assert client.post(f"{WAITING}/prompts").status_code == 404
    assert client.post(f"{WAITING}/make", json={"prompt_ids": [output_id]}).status_code == 404
    assert client.get(f"/api/products/{PRODUCT_ID}/outputs").status_code == 404
    assert client.get(f"/api/products/{PRODUCT_ID}/outputs/{output_id}/file",
                      follow_redirects=False).status_code == 404
    assert client.post(f"/api/products/{PRODUCT_ID}/outputs/{output_id}/rewrite", json={}).status_code == 404


def test_progress_says_how_long_each_piece_has_been_making(world):
    approve()
    first = making.advance(BIZ["id"], PRODUCT_ID)               # profile made; the rest queued
    shown = {o["piece_id"]: o for o in first["outputs"]}
    assert shown["instagram-1"]["elapsed_seconds"] is None      # waiting its turn
    assert shown["profile"]["expected_seconds"] == making.PICTURE_SECONDS
    making.advance(BIZ["id"], PRODUCT_ID)
    reel = {o["piece_id"]: o for o in making.advance(BIZ["id"], PRODUCT_ID)["outputs"]}["reel"]
    assert reel["status"] == "working" and reel["elapsed_seconds"] == 0
    assert reel["expected_seconds"] == 6 * making.REEL_SECONDS_PER_SECOND


def test_the_waiting_plan_can_be_cancelled(client, world):
    r = client.delete(WAITING)
    assert r.status_code == 200 and world["requests"].rows == []
    assert client.delete(WAITING).status_code == 404


def test_what_was_made_before_stays_in_view_when_a_new_plan_is_made(world):
    approve()
    first = finish()
    assert len(first["outputs"]) == 3
    world["requests"].save(BIZ["id"], PRODUCT_ID, OWNER, {**CHOICES, "reel": None})   # a new plan
    making_now = approve()
    assert making_now["request"]["status"] == "making"
    pieces = [(o["piece_id"], o["status"]) for o in making_now["outputs"]]
    # The new plan's pictures first, then everything made before.
    assert pieces[:2] == [("profile", "working"), ("instagram-1", "working")]
    assert [s for _, s in pieces[2:]] == ["done", "done", "done"]
    last = finish()
    assert len(last["outputs"]) == 5 and last["request"]["status"] == "made"


def test_a_picture_from_an_older_plan_can_be_made_again(world):
    approve()
    old = finish()["outputs"][0]
    world["requests"].save(BIZ["id"], PRODUCT_ID, OWNER, {**CHOICES, "reel": None})
    approve()
    finish()
    again = making.rewrite(BIZ, PRODUCT_ID, old["id"], "brighter")["drafts"]
    assert [(d["piece_id"], d["change"]) for d in again] == [("profile", "brighter")]
    making.make(BIZ, PRODUCT_ID, [again[0]["id"]])
    assert finish()["request"]["status"] == "made"

"""agent/making.py and its routes: the owner approves, pieces are made one step per ask,
files are kept with the product, and the day's spending cap holds.

Everything is FAKED: the database (agent_fakes' tables), storage (a dict), and the image and
video tools (FakeMaker). No real tool, model or storage is called.
"""

from __future__ import annotations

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
from agent_fakes import OutputsTable, RequestsTable

BIZ = {"id": "8c1d6f3e-1a2b-4c3d-9e8f-000000000001", "name": "Coastal Candle Co.", "category": "home_living"}
OTHER = "5e2a9b7c-1a2b-4c3d-9e8f-000000000002"
OWNER = "3b9e4c2a-7d1f-4e8a-9c6b-000000000003"
PRODUCT_ID = "11111111-2222-4333-8444-555555555555"
PRODUCT = {"id": PRODUCT_ID, "name": "Salt & Driftwood candle", "category": "Candles",
           "description": "Soy wax.", "price_text": "$34.95", "target_audience": None, "features": [],
           "availability": "in_stock", "custom_fields": [], "ai_enhanced_at": None}
PHOTO = f"{BIZ['id']}/{PRODUCT_ID}/photo-1.jpg"
# Two pictures and a reel: about 2 x $0.06 + $0.91.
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
    requests, outs = RequestsTable(monkeypatch), OutputsTable(monkeypatch)
    files = {PHOTO: b"jpeg"}
    removed: list[str] = []
    monkeypatch.setattr(config, "SUPABASE_SERVICE_ROLE_KEY", "test-service-key")
    monkeypatch.setattr(config, "AGENT_LLM_API_KEY", "")             # the rules write the scenes
    monkeypatch.setattr(config, "AGENT_DAILY_SPEND_USD", 3.0)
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
            "picture": picture, "video": video}


def statuses(progress):
    return {o["piece_id"]: o["status"] for o in progress["outputs"]}


def approve(business=BIZ):
    """The owner's two steps: read the prompts, then say yes to exactly those."""
    prompts = making.write_prompts(business, PRODUCT_ID)["prompts"]
    return making.make(business, PRODUCT_ID, [p["id"] for p in prompts["pieces"]])


def test_the_estimate_is_shown_before_approving():
    assert making.estimate(CHOICES) == pytest.approx(0.06 * 2 + 0.91)


def test_the_prompts_are_written_for_the_owner_to_read_and_nothing_is_made(world):
    progress = making.write_prompts(BIZ, PRODUCT_ID)
    prompts = progress["prompts"]
    assert [p["piece_id"] for p in prompts["pieces"]] == ["profile", "instagram-1", "reel"]
    assert prompts["stale"] is False and prompts["estimated_cost_usd"] == pytest.approx(1.03)
    reel = prompts["pieces"][2]
    assert reel["scene"] and reel["scene"] in reel["prompt"] and reel["aspect_ratio"] == "9:16"
    assert progress["request"] is None and progress["outputs"] == []
    assert world["requests"].rows[0]["status"] == "waiting"
    # Asking for progress never starts a draft.
    making.advance(BIZ["id"], PRODUCT_ID)
    assert world["picture"].started == [] and {r["status"] for r in world["outputs"].rows} == {"draft"}


def test_writing_the_prompts_again_replaces_them(world):
    first = making.write_prompts(BIZ, PRODUCT_ID)["prompts"]["pieces"]
    second = making.write_prompts(BIZ, PRODUCT_ID)["prompts"]["pieces"]
    assert len(world["outputs"].rows) == 3 and {p["id"] for p in first}.isdisjoint(p["id"] for p in second)


def test_drafts_cost_nothing_against_the_days_cap(world):
    making.write_prompts(BIZ, PRODUCT_ID)
    assert world["outputs"].spent_today(BIZ["id"]) == 0


def test_only_the_prompts_the_owner_saw_can_be_made(world):
    pieces = making.write_prompts(BIZ, PRODUCT_ID)["prompts"]["pieces"]
    with pytest.raises(making.MakingError) as refused:
        making.make(BIZ, PRODUCT_ID, [pieces[0]["id"]])               # not the whole set
    assert refused.value.kind == "stale"
    assert world["requests"].rows[0]["status"] == "waiting"


def test_prompts_written_before_the_choices_changed_are_out_of_date(world):
    pieces = making.write_prompts(BIZ, PRODUCT_ID)["prompts"]["pieces"]
    world["requests"].save(BIZ["id"], PRODUCT_ID, OWNER, CHOICES)      # saved again
    assert making.progress(BIZ["id"], PRODUCT_ID)["prompts"]["stale"] is True
    with pytest.raises(making.MakingError) as refused:
        making.make(BIZ, PRODUCT_ID, [p["id"] for p in pieces])
    assert refused.value.kind == "stale" and world["picture"].started == []


def test_without_prompts_nothing_can_be_made(world):
    with pytest.raises(making.MakingError) as refused:
        making.make(BIZ, PRODUCT_ID, ["00000000-0000-4000-8000-000000000000"])
    assert refused.value.kind == "stale"


def test_approving_queues_one_output_per_piece_and_starts_nothing(world):
    progress = approve()
    assert progress["request"]["status"] == "making" and progress["prompts"] is None
    assert statuses(progress) == {"profile": "working", "instagram-1": "working", "reel": "working"}
    assert world["picture"].started == [] and world["video"].started == []
    job = world["outputs"].rows[0]["job"]
    assert job["photos"] == [PHOTO] and job["prompt"] and world["outputs"].rows[0]["prompt_by"] == "rules"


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
    assert last["spent_usd"] == pytest.approx(0.02 * 2 + 0.91)
    assert world["video"].started == ["reel"]


def test_once_made_asking_again_changes_nothing(world):
    approve()
    for _ in range(5):
        making.advance(BIZ["id"], PRODUCT_ID)
    before = [dict(r) for r in world["outputs"].rows]
    making.advance(BIZ["id"], PRODUCT_ID)
    assert world["outputs"].rows == before and world["picture"].started == ["profile", "instagram-1"]


def test_a_piece_that_fails_doesnt_stop_the_others(world):
    world["picture"].fail_make = ("profile",)
    world["video"].fail_start = ("reel",)
    approve()
    for _ in range(4):
        last = making.advance(BIZ["id"], PRODUCT_ID)
    assert statuses(last) == {"profile": "failed", "instagram-1": "done", "reel": "failed"}
    assert last["request"]["status"] == "made"
    errors = {o["piece_id"]: o["error"] for o in last["outputs"]}
    assert errors["profile"] == "the model refused it" and "couldn't be started" in errors["reel"]


def test_a_double_click_makes_it_once(world):
    approve()
    with pytest.raises(making.MakingError) as refused:
        approve()
    assert refused.value.kind == "nothing_waiting"
    assert len(world["outputs"].rows) == 3


def test_over_the_days_cap_nothing_is_made(world, monkeypatch):
    monkeypatch.setattr(config, "AGENT_DAILY_SPEND_USD", 1.0)
    with pytest.raises(making.MakingError) as refused:
        approve()
    assert refused.value.kind == "over_budget" and "$1.03" in str(refused.value)
    assert {r["status"] for r in world["outputs"].rows} == {"draft"}         # nothing queued
    assert world["requests"].rows[0]["status"] == "waiting" and world["picture"].started == []


def test_whats_already_being_made_counts_against_the_cap(world, monkeypatch):
    approve()                                                  # about $1.03, not finished
    world["requests"].save(BIZ["id"], PRODUCT_ID, OWNER, CHOICES)
    monkeypatch.setattr(config, "AGENT_DAILY_SPEND_USD", 2.0)
    with pytest.raises(making.MakingError) as refused:
        approve()
    assert refused.value.kind == "over_budget"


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
    assert making.advance(OTHER, PRODUCT_ID) == {"request": None, "outputs": [], "spent_usd": 0.0,
                                                 "prompts": None}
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


def test_the_requests_list_shows_the_estimate(client):
    r = client.get(f"/api/products/{PRODUCT_ID}/listing-requests")
    assert r.json()["requests"][0]["estimated_cost_usd"] == pytest.approx(1.03)


WAITING = f"/api/products/{PRODUCT_ID}/listing-requests/waiting"


def read_and_approve(client):
    prompts = client.post(f"{WAITING}/prompts").json()["prompts"]
    return client.post(f"{WAITING}/make", json={"prompt_ids": [p["id"] for p in prompts["pieces"]]})


def test_the_prompts_route_shows_them_and_makes_nothing(client, world):
    r = client.post(f"{WAITING}/prompts")
    assert r.status_code == 200 and len(r.json()["prompts"]["pieces"]) == 3
    assert client.get(f"/api/products/{PRODUCT_ID}/outputs").json()["prompts"]["pieces"]
    assert world["picture"].started == []


def test_make_needs_the_prompts_the_owner_saw(client):
    assert client.post(f"{WAITING}/make", json={"prompt_ids": []}).status_code == 422
    r = client.post(f"{WAITING}/make", json={"prompt_ids": ["00000000-0000-4000-8000-000000000000"]})
    assert r.status_code == 409 and "Write the prompts again" in r.json()["detail"]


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

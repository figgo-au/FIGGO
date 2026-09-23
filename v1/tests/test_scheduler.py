"""The worker and the approval API, with the dry-run publisher."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi.testclient import TestClient

import app as app_module
import publishing
import scheduler
from publishing.base import Publisher, PublishResult


def seed_post(store, *, status="scheduled", minutes_from_now=-1, platforms=("instagram",), tmp=None):
    media = (tmp or Path(".")) / "m.jpg"
    media.write_bytes(b"jpg")
    at = datetime.now(timezone.utc) + timedelta(minutes=minutes_from_now)
    post = {
        "id": f"pst_{len(store.posts_with_status('scheduled','awaiting_approval','published','failed','publishing'))}",
        "campaign_id": "cmp_1", "day": 1, "scheduled_at": at.isoformat(), "timezone": "Australia/Sydney",
        "angle": "Just listed", "platforms": list(platforms),
        "instagram_caption": "Hello", "facebook_post": "Hello FB", "google_business_post": "",
        "hashtags": ["#A", "#B", "#C"], "image_headline": "H", "image_brief": "B", "rationale": "R",
        "media_path": str(media), "status": status, "attempts": 0, "results": {}, "error": None,
    }
    store.save_campaign({"id": "cmp_1", "business_id": "demo", "campaign_type": "new_listing", "title": "T",
                         "goal": "G", "summary": "S", "prompt": "P",
                         "created_at": datetime.now(timezone.utc).isoformat(),
                         "post_ids": [post["id"]]}, [post])
    return post["id"]


def test_a_due_post_is_published(isolated):
    pid = seed_post(isolated.store, tmp=isolated.tmp)
    scheduler.tick()
    post = isolated.store.get_post(pid)
    assert post["status"] == "published"
    # Dry run returns no url on purpose: a dead "open post" link is worse than none.
    assert post["results"]["instagram"]["url"] is None
    assert isolated.publisher.sent[0]["text"] == "Hello\n\n#A #B #C"


def test_a_post_that_isnt_due_is_left_alone(isolated):
    pid = seed_post(isolated.store, minutes_from_now=30, tmp=isolated.tmp)
    scheduler.tick()
    assert isolated.store.get_post(pid)["status"] == "scheduled"


def test_an_unapproved_post_never_publishes_on_its_own(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", tmp=isolated.tmp)
    scheduler.tick()
    assert isolated.store.get_post(pid)["status"] == "awaiting_approval"


def test_a_post_can_only_be_claimed_once(isolated):
    pid = seed_post(isolated.store, tmp=isolated.tmp)
    assert scheduler.publish_post(pid) is not None
    assert scheduler.publish_post(pid) is None       # already published
    assert len(isolated.publisher.sent) == 1


class Flaky(Publisher):
    name, live = "flaky", False

    def __init__(self, retryable=True):
        self.retryable, self.calls = retryable, 0

    def describe(self): return "flaky"
    def supports(self, platform): return platform == "instagram"
    def refresh(self, **kw): return PublishResult(status="published")

    def publish(self, **kw):
        self.calls += 1
        return PublishResult(status="failed", error="timeout", retryable=self.retryable)


def test_a_retryable_failure_goes_back_in_the_queue_then_gives_up(isolated):
    publishing.set_publisher(Flaky())
    pid = seed_post(isolated.store, tmp=isolated.tmp)
    for expected in ("scheduled", "scheduled", "failed"):
        scheduler.tick()
        assert isolated.store.get_post(pid)["status"] == expected


def test_a_final_failure_is_not_retried(isolated):
    publishing.set_publisher(Flaky(retryable=False))
    pid = seed_post(isolated.store, tmp=isolated.tmp)
    scheduler.tick()
    assert isolated.store.get_post(pid)["status"] == "failed"


def test_unconnected_platforms_are_skipped_and_the_rest_still_publish(isolated):
    class OnlyInstagram(type(isolated.publisher)):
        def supports(self, platform): return platform == "instagram"
    publishing.set_publisher(OnlyInstagram())
    pid = seed_post(isolated.store, platforms=("instagram", "facebook"), tmp=isolated.tmp)
    scheduler.tick()
    post = isolated.store.get_post(pid)
    assert post["status"] == "published"
    assert post["results"]["facebook"]["status"] == "skipped"


# --- API --------------------------------------------------------------------------------

def test_approve_then_the_scheduler_publishes(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=5, tmp=isolated.tmp)
    api = TestClient(app_module.app)
    assert api.post(f"/api/posts/{pid}/approve").json()["status"] == "scheduled"
    isolated.store.update_post(pid, scheduled_at=(datetime.now(timezone.utc) - timedelta(seconds=1)).isoformat())
    scheduler.tick()
    assert isolated.store.get_post(pid)["status"] == "published"


def test_rescheduling_into_the_past_is_refused(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    r = TestClient(app_module.app).patch(f"/api/posts/{pid}", json={"date": "2020-01-01", "time": "09:00"})
    assert r.status_code == 400


def test_publish_now_skips_the_queue(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=600, tmp=isolated.tmp)
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/publish-now")
    assert r.status_code == 200 and r.json()["status"] == "published"


def test_health_reports_dry_run_and_the_demo_business(isolated):
    h = TestClient(app_module.app).get("/api/health").json()
    assert h["live"] is False and h["business_is_demo"] is True

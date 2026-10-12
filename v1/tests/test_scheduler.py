"""The worker and the approval API, with the dry-run publisher."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

from fastapi.testclient import TestClient

import app as app_module
import publishing
import scheduler
from publishing.base import Publisher, PublishResult


def seed_post(store, *, status="scheduled", minutes_from_now=-1, platforms=("instagram",), tmp=None,
             campaign_type="new_listing"):
    media = (tmp or Path(".")) / "m.jpg"
    media.write_bytes(b"jpg")
    at = datetime.now(timezone.utc) + timedelta(minutes=minutes_from_now)
    pid = f"pst_{len(store.posts_with_status('scheduled','awaiting_approval','published','failed','publishing','expired'))}"
    # Each post gets its own campaign id: /api/stats reads posts through list_campaigns(),
    # so seeding a second post under a shared, hardcoded campaign id would overwrite the
    # first campaign's post_ids and silently drop it from anything that counts by campaign.
    cid = f"cmp_{pid}"
    post = {
        "id": pid,
        "campaign_id": cid, "day": 1, "scheduled_at": at.isoformat(), "timezone": "Australia/Sydney",
        "angle": "Just listed", "platforms": list(platforms),
        "instagram_caption": "Hello", "facebook_post": "Hello FB", "google_business_post": "",
        "hashtags": ["#A", "#B", "#C"], "image_headline": "H", "image_brief": "B", "rationale": "R",
        "media_path": str(media), "status": status, "attempts": 0, "results": {}, "error": None,
        "approved_at": None,
    }
    store.save_campaign({"id": cid, "business_id": "demo", "campaign_type": campaign_type, "title": "T",
                         "goal": "G", "summary": "S", "prompt": "P",
                         "created_at": datetime.now(timezone.utc).isoformat(),
                         "post_ids": [post["id"]], "source": "customer"}, [post])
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


def test_an_overdue_unapproved_post_expires_instead_of_publishing(isolated):
    """The scheduler only ever picks up 'scheduled' posts, so this one was never at risk
    of publishing -- but before the expiry sweep it sat in 'awaiting_approval' forever
    with nothing telling anyone. Real data showed four posts stuck exactly like this.
    """
    pid = seed_post(isolated.store, status="awaiting_approval", tmp=isolated.tmp)   # overdue by default
    scheduler.tick()
    assert isolated.store.get_post(pid)["status"] == "expired"
    assert isolated.publisher.sent == []


def test_an_unapproved_post_not_yet_due_is_left_alone(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=30, tmp=isolated.tmp)
    scheduler.tick()
    assert isolated.store.get_post(pid)["status"] == "awaiting_approval"


def test_rescheduling_an_expired_post_makes_it_actionable_again(isolated):
    pid = seed_post(isolated.store, status="expired", minutes_from_now=-60, tmp=isolated.tmp)
    # "Tomorrow" in the post's own timezone: the date and time are read as Sydney time, so a
    # UTC date failed every morning from 09:00 to 11:00 Sydney, when UTC is still on the
    # previous day and "UTC tomorrow, 09:00 Sydney" has already passed.
    future = datetime.now(ZoneInfo("Australia/Sydney")) + timedelta(days=1)
    r = TestClient(app_module.app).patch(f"/api/posts/{pid}",
                                         json={"date": future.date().isoformat(), "time": "09:00"})
    assert r.status_code == 200
    assert r.json()["status"] == "awaiting_approval"


def test_discarding_an_expired_post_removes_it(isolated):
    pid = seed_post(isolated.store, status="expired", tmp=isolated.tmp)
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/discard")
    assert r.status_code == 200
    assert isolated.store.get_post(pid) is None


def test_discard_refuses_a_post_that_isnt_awaiting_approval_or_expired(isolated):
    pid = seed_post(isolated.store, status="published", tmp=isolated.tmp)
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/discard")
    assert r.status_code == 409
    assert isolated.store.get_post(pid) is not None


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


def _sydney_today():
    from zoneinfo import ZoneInfo
    return datetime.now(timezone.utc).astimezone(ZoneInfo("Australia/Sydney")).date()


def _sydney_safe_future_time() -> str:
    """A time-of-day on "today" that's always still ahead of now, in Sydney. A fixed
    "12:00" broke the moment a test ran after noon Sydney time -- this reschedule endpoint
    also refuses a time in the past, unrelated to whatever a test is actually checking."""
    from zoneinfo import ZoneInfo
    now = datetime.now(timezone.utc).astimezone(ZoneInfo("Australia/Sydney"))
    return min(now.replace(hour=23, minute=59), now + timedelta(hours=1)).strftime("%H:%M")


def test_dragging_a_post_onto_a_day_that_already_has_that_platform_is_refused(isolated):
    seed_post(isolated.store, status="awaiting_approval", minutes_from_now=5, tmp=isolated.tmp,
              platforms=("instagram",))
    moving = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60 * 24 * 10, tmp=isolated.tmp,
                       platforms=("instagram",))
    r = TestClient(app_module.app).patch(
        f"/api/posts/{moving}", json={"date": _sydney_today().isoformat(), "time": _sydney_safe_future_time()})
    assert r.status_code == 409
    assert "Instagram" in r.json()["detail"]


def test_dragging_onto_a_day_with_only_a_different_platform_is_fine(isolated):
    seed_post(isolated.store, status="awaiting_approval", minutes_from_now=5, tmp=isolated.tmp,
              platforms=("facebook",))
    moving = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60 * 24 * 10, tmp=isolated.tmp,
                       platforms=("instagram",))
    r = TestClient(app_module.app).patch(
        f"/api/posts/{moving}", json={"date": _sydney_today().isoformat(), "time": _sydney_safe_future_time()})
    assert r.status_code == 200


def test_rescheduling_a_post_to_its_own_current_day_is_not_a_self_conflict(isolated):
    from zoneinfo import ZoneInfo
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp,
                    platforms=("instagram",))
    # Re-submit the post's own current slot unchanged -- if it registered as a conflict
    # with itself, even a no-op "reschedule" would be refused.
    local = datetime.fromisoformat(isolated.store.get_post(pid)["scheduled_at"]).astimezone(ZoneInfo("Australia/Sydney"))
    r = TestClient(app_module.app).patch(
        f"/api/posts/{pid}", json={"date": local.date().isoformat(), "time": local.strftime("%H:%M")})
    assert r.status_code == 200


def test_publish_now_skips_the_queue(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=600, tmp=isolated.tmp)
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/publish-now")
    assert r.status_code == 200 and r.json()["status"] == "published"


def test_health_reports_dry_run_and_the_demo_business(isolated):
    h = TestClient(app_module.app).get("/api/health").json()
    assert h["live"] is False and h["business_is_demo"] is True


def _post(pid, campaign_id, day, status, error=None, approved_at=None, source="customer"):
    return {"id": pid, "business_id": "demo", "campaign_id": campaign_id, "day": day,
            "scheduled_at": datetime.now(timezone.utc).isoformat(), "timezone": "Australia/Sydney",
            "angle": "a", "platforms": ["instagram"], "instagram_caption": "c",
            "facebook_post": "", "google_business_post": "", "hashtags": ["#a"],
            "image_headline": "H", "image_brief": "B", "rationale": "R", "media_path": None,
            "status": status, "attempts": 0, "results": {}, "error": error,
            "approved_at": approved_at, "source": source}


def test_stats_reports_approval_rate_median_time_types_and_failures(isolated):
    t0 = datetime(2026, 9, 1, tzinfo=timezone.utc)
    isolated.store.save_campaign(
        {"id": "cmp_a", "business_id": "demo", "campaign_type": "promotion", "title": "A",
         "goal": "g", "summary": "s", "prompt": "p", "created_at": t0.isoformat(),
         "post_ids": ["p_a1", "p_a2"], "source": "customer"},
        [_post("p_a1", "cmp_a", 1, "scheduled", approved_at=(t0 + timedelta(minutes=10)).isoformat()),
         _post("p_a2", "cmp_a", 2, "failed", error="Publishing failed.",
               approved_at=(t0 + timedelta(minutes=20)).isoformat())])
    isolated.store.save_campaign(
        {"id": "cmp_b", "business_id": "demo", "campaign_type": "general", "title": "B",
         "goal": "g", "summary": "s", "prompt": "p", "created_at": t0.isoformat(),
         "post_ids": ["p_b1", "p_b2"], "source": "baseline"},
        [_post("p_b1", "cmp_b", 1, "expired", source="baseline"),
         _post("p_b2", "cmp_b", 2, "awaiting_approval", source="baseline")])

    stats = TestClient(app_module.app).get("/api/stats").json()

    assert stats["posts_per_campaign"] == 2.0
    # 2 approved (scheduled + failed both count -- they were decided), 1 expired,
    # 1 still awaiting_approval and undecided -- excluded from the rate either way.
    assert stats["approval_rate"] == round(2 / 3, 3)
    assert stats["approved_campaign_types"] == {"promotion": 2}
    assert stats["median_approve_minutes"] == 15.0   # median of 10 and 20 minutes
    assert stats["failure_reasons"] == {"Publishing failed.": 1}
    assert stats["campaigns_by_source"] == {"customer": 1, "baseline": 1}
    # cmp_a (customer): both its posts decided, 0 expired -> 1.0. cmp_b (baseline): 0
    # decided, 1 expired -> 0.0. Two very different stories a combined rate would hide.
    assert stats["approval_rate_by_source"] == {"customer": 1.0, "baseline": 0.0}


def test_stats_reports_published_by_week(isolated):
    now = datetime.now(timezone.utc)
    this_monday = now.date() - timedelta(days=now.weekday())
    last_monday = this_monday - timedelta(days=7)
    p_this_week = _post("p_w1", "cmp_w", 1, "published")
    p_this_week["scheduled_at"] = datetime.combine(this_monday, datetime.min.time(),
                                                    timezone.utc).isoformat()
    p_this_week["results"] = {"instagram": {"status": "published", "external_id": None,
                                            "url": None, "error": None}}
    p_last_week = _post("p_w2", "cmp_w", 2, "published")
    p_last_week["scheduled_at"] = datetime.combine(last_monday, datetime.min.time(),
                                                    timezone.utc).isoformat()
    p_last_week["results"] = {"facebook": {"status": "published", "external_id": None,
                                           "url": None, "error": None}}
    isolated.store.save_campaign(
        {"id": "cmp_w", "business_id": "demo", "campaign_type": "promotion", "title": "W",
         "goal": "g", "summary": "s", "prompt": "p", "created_at": now.isoformat(),
         "post_ids": ["p_w1", "p_w2"], "source": "customer"},
        [p_this_week, p_last_week])

    weeks = TestClient(app_module.app).get("/api/stats").json()["published_by_week"]

    assert len(weeks) == 12   # a continuous 12-week axis, not just the weeks with data
    assert weeks[-1] == {"week_start": this_monday.isoformat(), "by_platform": {"instagram": 1}}
    assert weeks[-2] == {"week_start": last_monday.isoformat(), "by_platform": {"facebook": 1}}
    # A real, measured 0 for a week with nothing published -- not omitted from the axis.
    assert weeks[0]["by_platform"] == {}


def test_stats_approval_rate_and_median_are_none_with_nothing_decided(isolated):
    seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    stats = TestClient(app_module.app).get("/api/stats").json()
    assert stats["approval_rate"] is None
    assert stats["median_approve_minutes"] is None
    assert stats["approved_campaign_types"] == {}
    assert stats["failure_reasons"] == {}


def test_stats_counts_expired_separately_from_awaiting(isolated):
    """The dashboard bug this whole feature exists for: an overdue post must stop being
    counted as 'awaiting' the moment it can no longer be acted on as one.
    """
    seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    seed_post(isolated.store, status="expired", minutes_from_now=-60, tmp=isolated.tmp)
    stats = TestClient(app_module.app).get("/api/stats").json()
    assert stats["awaiting"] == 1
    assert stats["expired"] == 1


# --- editing a post's own copy ------------------------------------------------------------

def test_editing_a_caption_is_saved(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/edit", json={"instagram_caption": "New copy here"})
    assert r.status_code == 200
    assert isolated.store.get_post(pid)["instagram_caption"] == "New copy here"


def test_an_edit_cannot_invent_a_figure_nobody_supplied(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    r = TestClient(app_module.app).post(
        f"/api/posts/{pid}/edit", json={"instagram_caption": "Prices up 12.4% this quarter!"})
    assert r.status_code == 400
    assert "12.4%" in r.json()["detail"]
    assert isolated.store.get_post(pid)["instagram_caption"] == "Hello"   # unchanged


def test_an_edit_cannot_break_the_instagram_length_limit(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    r = TestClient(app_module.app).post(
        f"/api/posts/{pid}/edit", json={"instagram_caption": "x" * 2200})
    assert r.status_code == 400


def test_a_published_post_cannot_be_edited(isolated):
    pid = seed_post(isolated.store, status="published", minutes_from_now=-60, tmp=isolated.tmp)
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/edit", json={"instagram_caption": "New"})
    assert r.status_code == 409


def test_editing_with_no_fields_is_a_no_op(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/edit", json={})
    assert r.status_code == 200
    assert r.json()["instagram_caption"] == "Hello"


# --- /api/posts/{id}/regenerate-image ------------------------------------------------------

def _png_bytes():
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new("RGB", (1600, 1200), (40, 90, 60)).save(buf, "PNG")
    return buf.getvalue()


def _stub_generator(monkeypatch):
    import config
    from media import generator
    from PIL import Image
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-key")
    prompts = []

    def fake(prompt, **kw):
        prompts.append(prompt)
        return generator.Generated(Image.new("RGB", (900, 900), (5, 6, 7)), "openai", "m", 0.1)
    monkeypatch.setattr(generator, "generate", fake)
    return prompts


def _acknowledge(api):
    r = api.put("/api/brand/settings", json={"rights_acknowledged": True})
    assert r.status_code == 200 and r.json()["rights_acknowledged_at"]


def test_regenerating_an_advice_post_illustrates_the_brief(isolated, monkeypatch):
    prompts = _stub_generator(monkeypatch)
    # A promotion post saved before the creative spec existed reads as "advice".
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp,
                    campaign_type="promotion")
    before = isolated.store.get_post(pid)["media_path"]
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/regenerate-image", json={"brief": "a nice graphic"})
    assert r.status_code == 200, r.text
    assert "Scene: a nice graphic." in prompts[0]
    after = isolated.store.get_post(pid)
    assert after["media_path"] != before and after["creative"]["source"] == "ai_generated"


def test_regenerating_without_a_brief_uses_the_posts_own_scene(isolated, monkeypatch):
    prompts = _stub_generator(monkeypatch)
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp,
                    campaign_type="promotion")
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/regenerate-image", json={"brief": "  "})
    assert r.status_code == 200, r.text
    assert "Scene: B." in prompts[0]   # seed_post's image_brief, as a legacy scene


def test_a_regenerated_image_gets_a_new_file_and_the_old_one_is_removed(isolated, monkeypatch):
    """A new file name is what makes the browser show the new picture instead of its cached
    copy of the old one; removing the old file keeps regenerations from piling up on disk."""
    _stub_generator(monkeypatch)
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp,
                    campaign_type="promotion")
    api = TestClient(app_module.app)

    first = api.post(f"/api/posts/{pid}/regenerate-image", json={"brief": "one"}).json()["media_path"]
    second = api.post(f"/api/posts/{pid}/regenerate-image", json={"brief": "two"}).json()["media_path"]
    assert first != second
    assert not Path(first).exists() and Path(second).exists()
    assert api.get(f"/media/{pid}.jpg").status_code == 200


def test_regenerating_without_a_configured_provider_is_refused(isolated, monkeypatch):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp,
                    campaign_type="promotion")
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/regenerate-image", json={"brief": "anything"})
    assert r.status_code == 503


def test_regenerating_a_property_post_without_a_photo_says_what_to_upload(isolated, monkeypatch):
    prompts = _stub_generator(monkeypatch)
    # seed_post's default campaign_type is new_listing: its posts are the offer.
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    r = TestClient(app_module.app).post(f"/api/posts/{pid}/regenerate-image", json={"brief": "a nice kitchen"})
    assert r.status_code == 422
    assert "Add photos of the property" in r.json()["detail"]
    assert prompts == []


def test_adding_property_photos_puts_them_on_the_property_posts(isolated, monkeypatch):
    prompts = _stub_generator(monkeypatch)
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    campaign_id = isolated.store.get_post(pid)["campaign_id"]
    api = TestClient(app_module.app)
    _acknowledge(api)
    up = api.post(f"/api/campaigns/{campaign_id}/photos",
                  files={"file": ("kitchen.jpg", _png_bytes(), "image/jpeg")})
    assert up.status_code == 200, up.text
    post = isolated.store.get_post(pid)
    assert post["creative"]["source"] == "customer_photo"
    assert post["creative"]["provenance"]["asset_id"] == up.json()["id"]
    assert prompts == []                       # real photos never cost a generation

    r = api.post(f"/api/posts/{pid}/regenerate-image", json={})
    assert r.status_code == 200, r.text


def test_uploading_photos_needs_the_rights_acknowledgement_first(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    campaign_id = isolated.store.get_post(pid)["campaign_id"]
    api = TestClient(app_module.app)
    r = api.post(f"/api/campaigns/{campaign_id}/photos",
                 files={"file": ("kitchen.jpg", _png_bytes(), "image/jpeg")})
    assert r.status_code == 403 and "permission" in r.json()["detail"]
    r = api.post("/api/brand/assets", data={"kind": "team"},
                 files={"file": ("team.jpg", _png_bytes(), "image/jpeg")})
    assert r.status_code == 400 and "permission" in r.json()["detail"]
    # Style references are never published, so they don't need it.
    r = api.post("/api/brand/assets", files={"file": ("ref.jpg", _png_bytes(), "image/jpeg")})
    assert r.status_code == 200 and r.json()["kind"] == "style"


def test_campaign_photos_round_trip_over_http(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    campaign_id = isolated.store.get_post(pid)["campaign_id"]
    api = TestClient(app_module.app)
    _acknowledge(api)

    assert api.get(f"/api/campaigns/{campaign_id}/photos").json() == []
    up = api.post(f"/api/campaigns/{campaign_id}/photos",
                  files={"file": ("kitchen.jpg", _png_bytes(), "image/jpeg")})
    photo_id = up.json()["id"]
    assert "path" not in up.json()   # the on-disk path never leaves the server

    listed = api.get(f"/api/campaigns/{campaign_id}/photos").json()
    assert len(listed) == 1 and listed[0]["id"] == photo_id

    got_file = api.get(f"/api/campaigns/{campaign_id}/photos/{photo_id}/file")
    assert got_file.status_code == 200 and got_file.content

    assert api.delete(f"/api/campaigns/{campaign_id}/photos/{photo_id}").status_code == 200
    assert api.get(f"/api/campaigns/{campaign_id}/photos").json() == []


# --- brand kit over HTTP ---------------------------------------------------------------------


def test_brand_colours_round_trip_and_are_made_legible(isolated):
    api = TestClient(app_module.app)
    r = api.put("/api/brand/settings", json={"primary": "#F7E36B", "accent": "#123456"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["primary"] == "#F7E36B" and body["colours_set_by_owner"]
    # Posts are drawn with a darkened version that white type can sit on.
    assert body["effective"]["primary"] != "#F7E36B"
    assert api.put("/api/brand/settings", json={"primary": "yellow"}).status_code == 400


def test_a_logo_suggests_brand_colours_until_the_owner_sets_their_own(isolated):
    import io
    from PIL import Image
    api = TestClient(app_module.app)
    _acknowledge(api)
    buf = io.BytesIO()
    logo = Image.new("RGBA", (300, 120), (0, 0, 0, 0))
    logo.paste((20, 90, 160, 255), (0, 0, 300, 60))       # blue
    logo.paste((230, 120, 30, 255), (0, 60, 300, 120))    # orange
    logo.save(buf, "PNG")
    r = api.post("/api/brand/assets", data={"kind": "logo"},
                 files={"file": ("logo.png", buf.getvalue(), "image/png")})
    assert r.status_code == 200, r.text
    settings = api.get("/api/brand/settings").json()
    assert settings["has_logo"] and settings["primary"] and not settings["colours_set_by_owner"]


def test_editing_the_headline_redraws_the_image(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp,
                    campaign_type="promotion")
    api = TestClient(app_module.app)
    before = isolated.store.get_post(pid)["media_path"]
    r = api.post(f"/api/posts/{pid}/edit", json={"image_headline": "Weekend open homes",
                                                  "micro_label": "Open home"})
    assert r.status_code == 200, r.text
    post = isolated.store.get_post(pid)
    assert post["image_headline"] == "Weekend open homes"
    assert post["creative"]["micro_label"] == "Open home"
    assert post["media_path"] != before


def test_a_headline_too_long_for_the_image_is_refused(isolated):
    pid = seed_post(isolated.store, status="awaiting_approval", minutes_from_now=60, tmp=isolated.tmp)
    r = TestClient(app_module.app).post(
        f"/api/posts/{pid}/edit", json={"image_headline": "word " * 12})
    assert r.status_code == 400 and "too long" in r.json()["detail"]


def test_uploading_a_photo_to_an_unknown_campaign_is_404(isolated):
    r = TestClient(app_module.app).post(
        "/api/campaigns/cmp_nope/photos", files={"file": ("a.jpg", _png_bytes(), "image/jpeg")})
    assert r.status_code == 404

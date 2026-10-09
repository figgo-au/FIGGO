"""The client dashboard: post metrics from the platform, and the overview counted from real rows."""

from __future__ import annotations

import httpx
import pytest
from fastapi.testclient import TestClient

import config
from business.profile import DEMO_BUSINESS
from channels import ingest
from core import claude
from crm import contacts, conversations, scheduling
from crm.repo import JsonRepo
from crm.tables import POST_METRICS
from insights import metrics, overview
from integrations import zernio_api
from tests.conftest import NOW, FakeClaude, response, text

SAMPLE = {"posts": [{"_id": "zp1", "platforms": [
    {"platform": "instagram", "analytics": {"impressions": 1200, "reach": 950, "likes": 61, "comments": 4,
                                            "shares": 3, "saves": 9, "views": 1800, "engagementRate": 4.1}},
    {"platform": "facebook", "analytics": {"impressions": 300, "reach": 280, "likes": 12, "clicks": 7}}]}]}


def test_metrics_are_found_per_platform_wherever_they_sit():
    assert metrics.extract(SAMPLE, "instagram") == {"impressions": 1200, "reach": 950, "likes": 61, "comments": 4,
                                                    "shares": 3, "saves": 9, "views": 1800, "engagement_rate": 4.1}
    assert metrics.extract(SAMPLE, "facebook") == {"impressions": 300, "reach": 280, "likes": 12, "clicks": 7}
    assert metrics.extract({"analytics": {"videoViews": 40, "linkClicks": 2}}, "instagram") == {"views": 40, "clicks": 2}
    assert metrics.extract({"status": "syncing"}, "instagram") == {}


@pytest.fixture
def zernio(monkeypatch):
    state = {"status": 200}

    def handler(request: httpx.Request):
        if request.url.path.endswith("/v1/analytics"):
            if state["status"] != 200:
                return httpx.Response(state["status"], json={"error": "x"})
            return httpx.Response(200, json=SAMPLE)
        return httpx.Response(404)
    monkeypatch.setattr(config, "ZERNIO_API_KEY", "sk_test")
    zernio_api.set_transport_for_tests(httpx.MockTransport(handler))
    yield state
    zernio_api.set_transport_for_tests(None)


def published_post(pid="pst_m1"):
    return {"id": pid, "business_id": DEMO_BUSINESS["id"], "campaign_id": "c", "day": 1, "scheduled_at": "2026-09-20T08:00:00+00:00",
            "status": "published", "platforms": ["instagram", "facebook"], "angle": "Open home",
            "results": {"instagram": {"status": "published", "external_id": "zp1"},
                        "facebook": {"status": "published", "external_id": "zp1"}}}


def test_sync_stores_one_row_per_post_and_platform(zernio):
    repo = JsonRepo(DEMO_BUSINESS["id"])
    out = metrics.sync_post(repo, published_post())
    assert out["instagram"]["views"] == 1800 and out["facebook"]["clicks"] == 7
    metrics.sync_post(repo, published_post())              # refresh, not duplicate
    rows = {r["platform"]: r for r in repo.list(POST_METRICS)}
    assert set(rows) == {"instagram", "facebook"} and rows["instagram"]["reach"] == 950
    assert rows["facebook"]["views"] is None                # not returned: stays unknown, not 0


def test_a_plan_without_analytics_says_so(zernio):
    zernio["status"] = 402
    assert "plan" in metrics.sync_post(JsonRepo("x"), published_post())["unavailable"]


def test_dry_run_posts_are_never_looked_up(zernio):
    post = published_post()
    post["results"] = {"instagram": {"status": "published", "external_id": "dry_pst_m1-instagram"}}
    assert metrics.sync_post(JsonRepo("x"), post) == {}


def test_overview_counts_real_rows(isolated, zernio):
    repo = JsonRepo(DEMO_BUSINESS["id"])
    empty = overview.overview(repo, isolated.store, 30)
    assert empty["leads"]["new"] == 0 and empty["conversations"]["median_first_response_seconds"] is None
    assert empty["content"]["views"] is None and empty["leads"]["won_value"] is None
    contacts.create(repo, name="A", phone="0491 570 101", source="instagram_dm")
    contacts.create(repo, name="B", phone="0491 570 102", source="instagram_dm")
    c = contacts.create(repo, name="C", phone="0491 570 103", source="reel_popup")
    from datetime import datetime, time
    from zoneinfo import ZoneInfo
    scheduling.book(repo, contact_id=c["id"], kind_id="inspection", created_via="ai_chat",
                    start=datetime.combine(NOW.date().replace(day=24), time(10), ZoneInfo("Australia/Sydney")))
    claude.set_client(FakeClaude(response(text("Hi! How can I help?"))))
    conv = conversations.start(repo, contact_id=c["id"], channel="web_chat")
    ingest.handle_inbound(repo, channel="web_chat", text="Hello", conversation=conv)
    post = published_post()
    isolated.store.save_campaign({"id": "c", "business_id": DEMO_BUSINESS["id"], "campaign_type": "x", "title": "t", "goal": "",
                                  "summary": "", "prompt": "", "created_at": post["scheduled_at"], "post_ids": [post["id"]],
                                  "source": "customer"}, [{**post, "timezone": "Australia/Sydney", "instagram_caption": "",
                                                           "facebook_post": "", "google_business_post": "", "hashtags": [],
                                                           "image_headline": "", "image_brief": "", "rationale": "",
                                                           "media_path": None, "attempts": 1, "error": None, "approved_at": None,
                                                           "source": "customer", "creative": None}])
    metrics.sync_post(repo, post)
    o = overview.overview(repo, isolated.store, 30)
    assert o["leads"]["new"] == 3 and o["leads"]["by_source"][0] == {"source": "instagram_dm", "count": 2}
    assert o["bookings"]["made"] == 1 and o["bookings"]["by_ai"] == 1
    assert o["conversations"]["total"] == 1 and o["conversations"]["ai_replies"] == 1
    assert o["conversations"]["median_first_response_seconds"] == 0
    assert o["content"]["published"] == 1 and o["content"]["views"] == 1800 and o["content"]["clicks"] == 7
    assert o["content"]["top_posts"][0]["angle"] == "Open home"


def test_overview_api_and_sync_guard(isolated):
    import app as app_module
    client = TestClient(app_module.app)
    assert client.get("/api/insights/overview", params={"days": 7}).json()["days"] == 7
    assert client.post("/api/insights/sync-metrics").status_code == 409     # dry-run server: nothing to read

"""Flash offers: a same-week promotion written by the same agent from a short form.

The clock is Wed 23 Sep 2026 08:00 Sydney (conftest NOW). "20% off" is in the owner's terms,
so the agent may use it; an invented "30%" is refused by rules.py like any other campaign.
"""

from __future__ import annotations

import json
from datetime import date

import pytest
from fastapi.testclient import TestClient

from campaigns import slots
from content import flash
from core import claude
from tests.conftest import NOW, FakeClaude, make_post, response, text, tool_use

TODAY = NOW.date()


def flash_campaign(pct: str = "20%", days: int = 3) -> dict:
    posts = []
    openers = ["Spring colour special:", "Thinking about a new shade?", "Last chance this week:"]
    for d in range(1, days + 1):
        posts.append(make_post(
            d, instagram_caption=f"{openers[d - 1]} {pct} off all colour services until Friday 25 September. "
                                 f"Mention FLASH when you book.",
            image_headline=f"{pct} off colour", key_points=[], micro_label="Flash offer", creative_family="offer",
            visual="graphic", hashtags=["#NewtownHair", "#ColourSpecial", "#InnerWest"]))
    return {"campaign_type": "promotion", "title": "Spring colour flash", "goal": "Fill quiet weekdays.",
            "summary": "Three days, one offer, real end date.", "posts": posts}


def sse(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.strip().split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if ": " in line)
        if "event" in lines:
            out.append((lines["event"], json.loads(lines.get("data", "{}"))))
    return out


@pytest.fixture
def client():
    import app as app_module
    return TestClient(app_module.app)


FORM = {"offer": "Spring colour special", "terms": "20% off all colour services until Friday",
        "ends_on": "2026-09-25", "platforms": ["instagram"], "how_to_claim": "Mention FLASH when you book"}


def test_a_flash_offer_is_written_with_the_owners_terms(client, isolated):
    fake = FakeClaude(response(tool_use("save_campaign", flash_campaign()), stop="tool_use"),
                      response(text("Your flash offer is ready to approve.")))
    claude.set_client(fake)
    r = client.post("/api/campaigns/flash", json=FORM)
    assert r.status_code == 200
    kinds = [k for k, _ in sse(r.text)]
    assert "result" in kinds and "error" not in kinds
    brief = fake.requests[0]["messages"][0]["content"]
    brief = brief if isinstance(brief, str) else json.dumps(brief)
    assert "20% off all colour services until Friday" in brief and "Thursday" not in brief
    assert "3-day promotion" in brief and "Friday 25 September" in brief
    assert not fake.requests[1]["messages"][-1]["content"][0]["is_error"], _debug_tool_result(fake)
    camp = isolated.store.list_campaigns()[0]
    assert camp["source"] == "flash" and camp["campaign_type"] == "promotion" and len(camp["posts"]) == 3
    assert all(p["source"] == "flash" for p in camp["posts"])


def test_an_invented_figure_is_refused(client, isolated):
    fake = FakeClaude(response(tool_use("save_campaign", flash_campaign("30%")), stop="tool_use"),
                      response(text("I couldn't save that.")))
    claude.set_client(fake)
    client.post("/api/campaigns/flash", json=FORM)
    tool_result = fake.requests[1]["messages"][-1]["content"][0]
    assert tool_result["is_error"] and "30" in tool_result["content"]
    assert isolated.store.list_campaigns() == []


@pytest.mark.parametrize("change,needle", [
    ({"ends_on": "2026-09-22"}, "already passed"),
    ({"ends_on": "2026-10-05"}, "a week at most"),
    ({"platforms": ["tiktok"]}, "Choose at least one"),
    ({"terms": "x"}, "exact terms"),
])
def test_the_form_is_checked_before_any_writing(client, change, needle):
    claude.set_client(FakeClaude())        # nothing may reach the model
    r = client.post("/api/campaigns/flash", json={**FORM, **change})
    assert r.status_code == 400 and needle in r.json()["detail"]


def test_flash_posts_share_days_with_the_plan_but_not_with_each_other():
    from zoneinfo import ZoneInfo
    tz = ZoneInfo("Australia/Sydney")

    def view(pid, source, day, campaign):
        return slots.PostView(id=pid, campaign_id=campaign, platforms=("instagram",), local_day=day,
                              status="scheduled", source=source, campaign_name=campaign)

    regular = [view("p1", "customer", date(2026, 9, 24), "c1")]
    flash_day = [view("f1", "flash", date(2026, 9, 24), "cf")]
    assert slots.slot_error(flash_day, regular, new_source="flash") is None            # alongside the plan
    assert slots.slot_error(regular, flash_day, new_source="customer") is None         # and the plan alongside it
    second = [view("f2", "flash", date(2026, 9, 24), "cf2")]
    assert "taken" in slots.slot_error(second, flash_day, new_source="flash")          # never two flash posts
    _ = tz


def test_brief_and_window():
    form = flash.FlashForm("Winter warmers", "Free upgrade to a large coffee before 10am", date(2026, 9, 27), ["instagram", "facebook"])
    assert flash.days(form, TODAY) == 5
    b = flash.brief(form, TODAY)
    assert "Sunday 27 September" in b and "Instagram, Facebook" in b and "won't last" in b      # named as banned
    assert flash.validate(form, TODAY) == []


def _debug_tool_result(fake):
    return fake.requests[1]["messages"][-1]["content"][0]["content"]

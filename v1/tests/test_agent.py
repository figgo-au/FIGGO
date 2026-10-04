"""The agent loop, driven by a scripted fake Claude. No API calls, no cost."""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

import pytest

from campaigns import agent, tools
from core import claude
from tests.conftest import (BRIEF, NOW, SYDNEY, FakeClaude, make_campaign, make_post, response, text,
                            tool_use)


@pytest.fixture(autouse=True)
def _fresh_sessions():
    agent._sessions.clear()
    yield
    claude.set_client(None)


def run(fake: FakeClaude, message: str = BRIEF, session_id=None, origin="customer") -> dict:
    claude.set_client(fake)
    return agent.handle_message(message, session_id=session_id, origin=origin)


def test_happy_path_saves_a_campaign_awaiting_approval(isolated):
    fake = FakeClaude(
        response(tool_use("get_business_profile", {}, "t1"),
                 tool_use("get_scheduling_context", {}, "t2"), stop="tool_use"),
        response(tool_use("save_campaign", make_campaign(), "t3"), stop="tool_use"),
        response(text("Your 7-day campaign is ready for approval.")),
    )
    out = run(fake)

    assert out["reply"] == "Your 7-day campaign is ready for approval."
    c = out["campaign"]
    assert c and len(c["posts"]) == 7
    assert all(p["status"] == "awaiting_approval" for p in c["posts"])
    assert all(Path(p["media_path"]).exists() for p in c["posts"])
    # Stored in UTC: 18:30 Sydney (AEST, +10) is 08:30 UTC.
    assert c["posts"][0]["scheduled_at"].startswith("2026-09-23T08:30:00")
    # Every real conversation is customer-initiated by default -- nothing has to opt in.
    assert c["source"] == "customer"
    assert all(p["source"] == "customer" for p in c["posts"])


def test_a_model_written_html_entity_in_the_title_is_unescaped(isolated):
    """Real, seen in production: the model occasionally writes a business name containing
    "&" back out as "&amp;" in title/goal/summary specifically -- never in the actual post
    captions -- and "Harper &amp; Finch" showing up verbatim in the UI looks broken."""
    c = make_campaign(title="Harper &amp; Finch peninsula introduction",
                      goal="Introduce Harper &amp; Finch to Balmain.")
    out = run(FakeClaude(
        response(tool_use("save_campaign", c, "t1"), stop="tool_use"),
        response(text("Saved.")),
    ))
    assert out["campaign"]["title"] == "Harper & Finch peninsula introduction"
    assert out["campaign"]["goal"] == "Introduce Harper & Finch to Balmain."


def test_a_baseline_session_tags_its_campaign_and_posts_as_baseline(isolated):
    """The auto-generated-at-signup pipeline (planned next) reuses this exact agent loop,
    just with origin="baseline" on the session's first message -- this is the only thing
    that tells its campaigns apart from a real conversation."""
    fake = FakeClaude(
        response(tool_use("get_business_profile", {}, "t1"),
                 tool_use("get_scheduling_context", {}, "t2"), stop="tool_use"),
        response(tool_use("save_campaign", make_campaign(), "t3"), stop="tool_use"),
        response(text("Written.")),
    )
    out = run(fake, origin="baseline")
    c = out["campaign"]
    assert c["source"] == "baseline"
    assert all(p["source"] == "baseline" for p in c["posts"])


def test_customer_campaign_beats_baseline_without_double_booking_a_platform_day(isolated):
    """The end-to-end version of campaigns/slots.py's own pure-logic test (which proves the
    scheduling math): a 14-day baseline, then a 7-day customer campaign from today, through
    the real agent loop and the real store -- proves the wiring, not just the algorithm."""
    baseline_fake = FakeClaude(
        response(tool_use("get_business_profile", {}, "t1"),
                 tool_use("get_scheduling_context", {}, "t2"), stop="tool_use"),
        response(tool_use("save_campaign", make_campaign(14), "t3"), stop="tool_use"),
        response(text("Written.")),
    )
    run(baseline_fake, origin="baseline")

    customer_fake = FakeClaude(
        response(tool_use("get_business_profile", {}, "t1"),
                 tool_use("get_scheduling_context", {}, "t2"), stop="tool_use"),
        response(tool_use("save_campaign", make_campaign(7), "t3"), stop="tool_use"),
        response(text("Your campaign is ready.")),
    )
    out = run(customer_fake)
    campaign = out["campaign"]
    assert campaign and len(campaign["posts"]) == 7
    assert all(p["source"] == "customer" for p in campaign["posts"])

    all_posts = [p for c in tools.get_store().list_campaigns() for p in c["posts"]]
    occupying = ("awaiting_approval", "scheduled", "publishing", "published")
    seen = set()
    for p in all_posts:
        if p["status"] not in occupying:
            continue
        day = datetime.fromisoformat(p["scheduled_at"]).astimezone(SYDNEY).date()
        for platform in p["platforms"]:
            key = (platform, day)
            assert key not in seen, f"double-booked: {key}"
            seen.add(key)

    baseline_posts = [p for p in all_posts if p["source"] == "baseline"]
    assert len(baseline_posts) == 14                             # nothing deleted
    last_original_day = NOW.date() + timedelta(days=13)
    moved = [p for p in baseline_posts
             if datetime.fromisoformat(p["scheduled_at"]).astimezone(SYDNEY).date() > last_original_day]
    assert moved, "expected at least one baseline post pushed past the original 14 days"


def test_a_second_message_in_a_baseline_session_keeps_its_origin(isolated):
    """origin only matters when a session is first created -- a later call passing the
    (wrong) default must not flip an existing baseline session back to customer."""
    fake1 = FakeClaude(
        response(tool_use("get_business_profile", {}, "t1"),
                 tool_use("get_scheduling_context", {}, "t2"), stop="tool_use"),
        response(tool_use("save_campaign", make_campaign(), "t3"), stop="tool_use"),
        response(text("Written.")),
    )
    first = run(fake1, origin="baseline")
    sid = first["session_id"]

    fake2 = FakeClaude(response(text("Sure, what would you like changed?")))
    run(fake2, message="thanks", session_id=sid)   # origin defaults to "customer" on this call
    assert agent._sessions[sid].ctx.origin == "baseline"


def test_parallel_tool_results_go_back_in_one_message(isolated):
    fake = FakeClaude(
        response(tool_use("get_business_profile", {}, "t1"),
                 tool_use("get_scheduling_context", {}, "t2"), stop="tool_use"),
        response(text("Anything else?")),
    )
    run(fake)
    last_user = fake.requests[1]["messages"][-1]
    assert last_user["role"] == "user"
    assert [r["tool_use_id"] for r in last_user["content"]] == ["t1", "t2"]


def test_a_rejected_campaign_goes_back_to_the_agent_to_fix(isolated):
    bad = make_campaign()
    bad["posts"][0]["hashtags"] = ["#OnlyOne"]
    fake = FakeClaude(
        response(tool_use("save_campaign", bad, "t1"), stop="tool_use"),
        response(tool_use("save_campaign", make_campaign(), "t2"), stop="tool_use"),
        response(text("Fixed and saved.")),
    )
    out = run(fake)

    rejection = fake.requests[1]["messages"][-1]["content"][0]
    assert rejection["is_error"] is True
    assert "NOT SAVED" in rejection["content"] and "hashtags" in rejection["content"]
    assert out["campaign"] is not None
    assert isolated.store.list_campaigns() and len(isolated.store.list_campaigns()) == 1


def test_a_clarifying_question_saves_nothing(isolated):
    fake = FakeClaude(response(text("What's the address and price guide?")))
    out = run(fake, "New listing, make a 7 day campaign")
    assert out["campaign"] is None
    assert out["reply"] == "What's the address and price guide?"
    assert isolated.store.list_campaigns() == []


def test_the_answer_continues_the_same_conversation(isolated):
    first = run(FakeClaude(response(text("What's the address?"))), "New listing, 7 days")
    fake = FakeClaude(
        response(tool_use("save_campaign", make_campaign(), "t1"), stop="tool_use"),
        response(text("Done.")),
    )
    out = run(fake, BRIEF, session_id=first["session_id"])
    assert out["session_id"] == first["session_id"]
    # The earlier question is still in the history sent to Claude.
    sent = fake.requests[0]["messages"]
    assert sent[0]["content"] == "New listing, 7 days" and len(sent) == 3
    assert out["campaign"] is not None


def test_saving_again_replaces_an_unapproved_draft(isolated):
    fake = FakeClaude(
        response(tool_use("save_campaign", make_campaign(), "t1"), stop="tool_use"),
        response(text("Saved.")),
    )
    first = run(fake)
    old_ids = set(first["campaign"]["post_ids"])

    fake2 = FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=5), "t1"), stop="tool_use"),
        response(text("Shortened to five days.")),
    )
    second = run(fake2, "Make it 5 days", session_id=first["session_id"])
    assert second["campaign"]["id"] == first["campaign"]["id"]
    assert len(second["campaign"]["posts"]) == 5
    assert not old_ids & set(second["campaign"]["post_ids"])


# --- Cross-campaign scheduling: the bug Nikhil found in the real app --------------------
# Baseline covered day 21-28, a customer campaign covered 22-28, and both put a post on
# Instagram on the 22nd. Two things had to be true for that: nothing checked across
# campaigns at all, and nothing distinguished "the customer's own campaign" (never touched)
# from "an unapproved post the system wrote for them" (fine to move).

def test_a_flexible_baseline_post_moves_out_of_the_way_of_a_new_customer_campaign(isolated):
    from datetime import datetime, timedelta
    from tests.conftest import NOW, SYDNEY

    baseline = run(FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1), "t1"), stop="tool_use"),
        response(text("Baseline written.")),
    ), BRIEF, origin="baseline")
    baseline_post_id = baseline["campaign"]["post_ids"][0]
    assert isolated.store.get_post(baseline_post_id)["source"] == "baseline"

    # A real conversation writes a 3-day campaign that also lands on today, instagram --
    # exactly the collision from the real bug report.
    fake = FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=3), "t1"), stop="tool_use"),
        response(text("Done.")),
    )
    out = run(fake, BRIEF, origin="customer")

    assert out["campaign"] is not None
    moved = isolated.store.get_post(baseline_post_id)
    assert moved["source"] == "baseline"              # still the same post, not replaced
    assert moved["instagram_caption"]                  # content untouched
    moved_date = datetime.fromisoformat(moved["scheduled_at"]).astimezone(SYDNEY).date()
    # The new campaign runs today through today+2; the bumped post lands the day after.
    assert moved_date == NOW.date() + timedelta(days=3)
    # The tool result -- what the agent actually sees and can relay to the customer --
    # says something moved. out["reply"] here is the FakeClaude script's own scripted
    # final line, not a real model summarising the tool result, so that's not the place
    # to look for it.
    tool_result = fake.requests[1]["messages"][-1]["content"][0]
    assert not tool_result["is_error"]
    assert "moved" in tool_result["content"].lower()


def test_an_approved_baseline_post_is_fixed_not_movable(isolated):
    baseline = run(FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1), "t1"), stop="tool_use"),
        response(text("Baseline written.")),
    ), BRIEF, origin="baseline")
    isolated.store.update_post(baseline["campaign"]["post_ids"][0], status="scheduled")

    fake = FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1), "t1"), stop="tool_use"),
        response(text("Can't do it.")),
    )
    run(fake, BRIEF, origin="customer")
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"]
    assert "Instagram" in result["content"] and "taken" in result["content"].lower()


def test_a_new_customer_campaign_is_refused_over_another_customers_campaign(isolated):
    first = run(FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1), "t1"), stop="tool_use"),
        response(text("First campaign saved.")),
    ), BRIEF)
    assert first["campaign"]["source"] == "customer"

    fake = FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1), "t1"), stop="tool_use"),
        response(text("Can't do both.")),
    )
    run(fake, BRIEF)
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"]
    assert "Instagram" in result["content"] and "taken" in result["content"].lower()


def test_resaving_the_same_campaign_never_conflicts_with_its_own_old_posts(isolated):
    """A campaign being replaced (e.g. "make it 5 days instead of 7") must not be treated
    as colliding with itself -- own_ids has to exclude exactly this campaign's own posts."""
    fake = FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=7), "t1"), stop="tool_use"),
        response(text("Saved.")),
    )
    first = run(fake)

    fake2 = FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=7), "t1"), stop="tool_use"),
        response(text("Still saved.")),
    )
    second = run(fake2, "Actually, redo it", session_id=first["session_id"])
    assert second["campaign"] is not None
    result = fake2.requests[-1]["messages"][-1]
    # No tool-result error was sent back for this resave -- the campaign's own old posts
    # must not register as a conflict with its own new ones.
    assert not any(b.get("is_error") for b in result["content"] if isinstance(b, dict))


def test_a_session_id_cannot_be_reused_by_a_different_business(isolated):
    """session_id is a bare string the browser echoes back on every /api/chat call. If the
    business that created it didn't have to match the business asking to continue it, one
    tenant could carry on another tenant's conversation -- and get a campaign written into
    their business -- just by supplying that id. The caller's own business_id must win.
    """
    claude.set_client(FakeClaude(response(text("Hi, tell me more."))))
    first = agent.handle_message("Hello", business_id="business-a")
    sid = first["session_id"]
    assert agent._sessions[sid].ctx.business_id == "business-a"

    claude.set_client(FakeClaude(response(text("Hi."))))
    second = agent.handle_message("Hello", session_id=sid, business_id="business-b")

    assert second["session_id"] != sid                                  # not reused
    assert agent._sessions[second["session_id"]].ctx.business_id == "business-b"
    assert agent._sessions[sid].ctx.business_id == "business-a"         # left untouched


def test_edit_post_changes_one_day_without_touching_the_rest(isolated):
    first = run(FakeClaude(response(tool_use("save_campaign", make_campaign(), "t1"), stop="tool_use"),
                           response(text("Saved."))))
    before_ids = first["campaign"]["post_ids"]

    fake = FakeClaude(
        response(tool_use("edit_post", {
            "day": 2, "instagram_caption": "A punchier version of day 2.",
            "facebook_post": None, "google_business_post": None, "hashtags": None,
        }, "t1"), stop="tool_use"),
        response(text("Done — only day 2 changed.")),
    )
    out = run(fake, "Change day 2, I don't like it", session_id=first["session_id"])

    # Same campaign, same post ids -- edit_post is a scalpel, not a rewrite.
    assert out["campaign"]["id"] == first["campaign"]["id"]
    assert out["campaign"]["post_ids"] == before_ids
    day2 = next(p for p in out["campaign"]["posts"] if p["day"] == 2)
    assert day2["instagram_caption"] == "A punchier version of day 2."
    other_days = [p for p in out["campaign"]["posts"] if p["day"] != 2]
    assert all(p["instagram_caption"].startswith("Post number") for p in other_days)


def test_edit_post_is_refused_once_that_day_has_published(isolated):
    """Editing a *scheduled* (approved but not yet live) post is allowed on purpose -- it's
    the same rule the calendar drawer's own Edit button follows, and a single-post edit
    doesn't carry the risk a whole-campaign resave does. Once it's actually gone out,
    though, there's nothing left to edit."""
    first = run(FakeClaude(response(tool_use("save_campaign", make_campaign(), "t1"), stop="tool_use"),
                           response(text("Saved."))))
    day2_id = next(p["id"] for p in first["campaign"]["posts"] if p["day"] == 2)
    isolated.store.update_post(day2_id, status="published")

    fake = FakeClaude(
        response(tool_use("edit_post", {
            "day": 2, "instagram_caption": "New copy", "facebook_post": None,
            "google_business_post": None, "hashtags": None,
        }, "t1"), stop="tool_use"),
        response(text("Can't change it now.")),
    )
    run(fake, "Change day 2", session_id=first["session_id"])
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "already" in result["content"]


def test_edit_post_can_touch_an_already_approved_day(isolated):
    """A single-post edit doesn't carry the danger a whole-campaign resave does, so unlike
    save_campaign it stays available once the day it's touching has been approved -- as
    long as that day hasn't actually gone out yet."""
    first = run(FakeClaude(response(tool_use("save_campaign", make_campaign(), "t1"), stop="tool_use"),
                           response(text("Saved."))))
    day2_id = next(p["id"] for p in first["campaign"]["posts"] if p["day"] == 2)
    isolated.store.update_post(day2_id, status="scheduled")   # approved

    fake = FakeClaude(
        response(tool_use("edit_post", {
            "day": 2, "instagram_caption": "A punchier version.", "facebook_post": None,
            "google_business_post": None, "hashtags": None,
        }, "t1"), stop="tool_use"),
        response(text("Updated day 2.")),
    )
    out = run(fake, "Change day 2", session_id=first["session_id"])
    assert out["campaign"] is not None
    day2 = next(p for p in out["campaign"]["posts"] if p["day"] == 2)
    assert day2["instagram_caption"] == "A punchier version." and day2["status"] == "scheduled"


def test_edit_post_still_enforces_the_rules(isolated):
    """A hand-picked chat edit is held to the same bar as a freshly written post -- no
    invented figures just because the model, not the customer, produced this text."""
    first = run(FakeClaude(response(tool_use("save_campaign", make_campaign(), "t1"), stop="tool_use"),
                           response(text("Saved."))))
    fake = FakeClaude(
        response(tool_use("edit_post", {
            # The customer never gave this number -- if the model invents one while
            # "punching up" the copy, that's exactly what this rule exists to catch.
            "day": 1, "instagram_caption": "Prices in the area are up 12.4% this year!",
            "facebook_post": None, "google_business_post": None, "hashtags": None,
        }, "t1"), stop="tool_use"),
        response(text("Couldn't do that.")),
    )
    run(fake, "Make day 1 punchier", session_id=first["session_id"])
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "12.4%" in result["content"]


def test_edit_post_with_no_saved_campaign_is_refused(isolated):
    fake = FakeClaude(
        response(tool_use("edit_post", {
            "day": 1, "instagram_caption": "x", "facebook_post": None,
            "google_business_post": None, "hashtags": None,
        }, "t1"), stop="tool_use"),
        response(text("There's nothing to edit yet.")),
    )
    run(fake, "Change day 1")
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "no campaign" in result["content"]


def test_an_approved_campaign_cannot_be_replaced(isolated):
    first = run(FakeClaude(response(tool_use("save_campaign", make_campaign(), "t1"), stop="tool_use"),
                           response(text("Saved."))))
    isolated.store.update_post(first["campaign"]["post_ids"][0], status="scheduled")

    fake = FakeClaude(response(tool_use("save_campaign", make_campaign(), "t1"), stop="tool_use"),
                      response(text("Can't replace it.")))
    run(fake, "Redo it", session_id=first["session_id"])
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "already approved" in result["content"]


def test_a_refusal_is_reported_not_raised(isolated):
    out = run(FakeClaude(response(text(""), stop="refusal")))
    assert out["campaign"] is None and "declined" in out["error"]


def test_running_out_of_output_budget_is_reported(isolated):
    out = run(FakeClaude(response(text("partial"), stop="max_tokens")))
    assert "output budget" in out["error"]


def test_a_crashing_tool_is_returned_to_the_agent_as_an_error(isolated, monkeypatch):
    def boom(ctx):
        raise RuntimeError("database down")
    monkeypatch.setattr(tools, "_business_profile", boom)
    fake = FakeClaude(response(tool_use("get_business_profile", {}, "t1"), stop="tool_use"),
                      response(text("Sorry.")))
    run(fake)
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "database down" in result["content"]


# --- Request shape -------------------------------------------------------------------------

def test_request_uses_the_configured_model_and_caching(isolated):
    fake = FakeClaude(response(text("Hi.")))
    run(fake)
    req = fake.requests[0]
    assert req["model"] == "claude-opus-5"
    assert req["cache_control"] == {"type": "ephemeral"}
    assert "thinking" not in req          # Opus 5 runs adaptive thinking by default
    assert "temperature" not in req       # removed on current models


def test_refusal_fallbacks_are_requested(isolated):
    fake = FakeClaude(response(text("Hi.")))
    run(fake)
    req = fake.requests[0]
    assert req["extra_body"] == {"fallbacks": "default"}
    assert req["extra_headers"]["anthropic-beta"] == "server-side-fallback-2026-07-01"


def test_save_campaign_is_strict_and_the_system_prompt_is_stable(isolated):
    save = next(t for t in tools.TOOLS if t["name"] == "save_campaign")
    assert save["strict"] is True
    assert save["input_schema"]["additionalProperties"] is False
    assert save["input_schema"]["properties"]["posts"]["items"]["additionalProperties"] is False

    a, b = FakeClaude(response(text("1"))), FakeClaude(response(text("2")))
    run(a)
    run(b)
    assert a.requests[0]["system"] == b.requests[0]["system"]   # cacheable: no dates, no ids


def test_effort_is_dropped_for_models_that_reject_it(isolated, monkeypatch):
    """Haiku 4.5 and 4.5-era Sonnet 400 on `effort`, which in a loop looks like the
    model failing rather than a bad request."""
    from core.claude import supports_effort
    assert supports_effort("claude-opus-5") and supports_effort("claude-sonnet-5")
    assert not supports_effort("claude-haiku-4-5") and not supports_effort("claude-sonnet-4-5")

    import config as cfg
    monkeypatch.setattr(cfg, "MODEL", "claude-haiku-4-5")
    fake = FakeClaude(response(text("Hi.")))
    run(fake)
    assert "output_config" not in fake.requests[0]


# --- streaming ------------------------------------------------------------------------

def test_stream_reports_progress_then_the_result(isolated):
    """The UI shows these while the model works; a minute of silence reads as a crash."""
    claude.set_client(FakeClaude(
        response(tool_use("get_business_profile", {}, "t1"), stop="tool_use"),
        response(tool_use("save_campaign", make_campaign(), "t2"), stop="tool_use"),
        response(text("All done.")),
    ))
    events = list(agent.stream_message(BRIEF))
    kinds = [k for k, _ in events]

    assert kinds[-1] == "result"
    labels = [(d["label"], d.get("done", False)) for k, d in events if k == "status"]
    assert ("Reading your business profile", False) in labels
    assert ("Got your profile", True) in labels
    assert ("Writing the campaign", False) in labels
    assert ("Campaign saved", True) in labels

    result = events[-1][1]
    assert result["campaign_id"] and result["reply"] == "All done."


def test_stream_says_when_the_rules_sent_it_back(isolated):
    bad = make_campaign()
    bad["posts"][0]["hashtags"] = ["#One"]
    claude.set_client(FakeClaude(
        response(tool_use("save_campaign", bad, "t1"), stop="tool_use"),
        response(tool_use("save_campaign", make_campaign(), "t2"), stop="tool_use"),
        response(text("Fixed.")),
    ))
    labels = [d["label"] for k, d in agent.stream_message(BRIEF) if k == "status"]
    assert "Some posts broke the rules — fixing them" in labels


def test_stream_surfaces_a_failure_instead_of_hanging(isolated):
    claude.set_client(FakeClaude(response(text(""), stop="refusal")))
    events = list(agent.stream_message(BRIEF))
    assert events[-1][0] == "result" and events[-1][1]["error"]


# --- generate_post_image ------------------------------------------------------------------
# The scalpel for a bad picture, matching edit_post's role for bad copy: only the picture
# changes, and what a post may show is fixed by its creative family -- an offer or people
# post can never get an illustration standing in for the real thing.

def _stub_generator(monkeypatch, calls=None, image=None):
    import config
    from PIL import Image
    from media import generator
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-key")
    calls = [] if calls is None else calls

    def fake(prompt, **kw):
        calls.append(prompt)
        return generator.Generated(image or Image.new("RGB", (900, 900), (10, 20, 30)),
                                   "openai", "gpt-image-test", 0.1)
    monkeypatch.setattr(generator, "generate", fake)
    return calls


def _advice_campaign(n=1):
    return make_campaign(n=n, campaign_type="promotion",
                         posts=[make_post(d, creative_family="advice") for d in range(1, n + 1)])


def test_generating_a_new_image_illustrates_the_agents_scene(isolated, monkeypatch):
    calls = _stub_generator(monkeypatch)
    saved = run(FakeClaude(
        response(tool_use("save_campaign", _advice_campaign(), "t1"), stop="tool_use"),
        response(text("Saved.")),
    ), BRIEF)
    post_id = saved["campaign"]["post_ids"][0]
    original = isolated.store.get_post(post_id)["media_path"]

    fake = FakeClaude(
        response(tool_use("generate_post_image", {"day": 1, "brief": "a cosy cafe counter"}, "t1"), stop="tool_use"),
        response(text("New image ready.")),
    )
    out = run(fake, "I don't like the photo", session_id=saved["session_id"])
    assert out["campaign"] is not None
    assert len(calls) == 1 and "Scene: a cosy cafe counter." in calls[0]
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert not result["is_error"] and "new illustration" in result["content"]
    post = isolated.store.get_post(post_id)
    assert post["media_path"] != original and post["creative"]["source"] == "ai_generated"
    # Nothing else about the post changed.
    assert post["instagram_caption"] == saved["campaign"]["posts"][0]["instagram_caption"]
    assert post["day"] == 1 and post["status"] == "awaiting_approval"


def test_generation_is_refused_without_a_configured_provider(isolated, monkeypatch):
    saved = run(FakeClaude(
        response(tool_use("save_campaign", _advice_campaign(), "t1"), stop="tool_use"),
        response(text("Saved.")),
    ), BRIEF)
    fake = FakeClaude(
        response(tool_use("generate_post_image", {"day": 1, "brief": "anything"}, "t1"), stop="tool_use"),
        response(text("Can't right now.")),
    )
    run(fake, "New photo please", session_id=saved["session_id"])
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "isn't turned on" in result["content"]


def test_generation_failure_is_reported_not_silently_swallowed(isolated, monkeypatch):
    import config
    from media import generator
    monkeypatch.setattr(config, "OPENAI_API_KEY", "test-key")

    def boom(prompt, **kw):
        raise generator.GenerationError("the model timed out")
    monkeypatch.setattr(generator, "generate", boom)

    saved = run(FakeClaude(
        response(tool_use("save_campaign", _advice_campaign(), "t1"), stop="tool_use"),
        response(text("Saved.")),
    ), BRIEF)
    fake = FakeClaude(
        response(tool_use("generate_post_image", {"day": 1, "brief": "anything"}, "t1"), stop="tool_use"),
        response(text("Couldn't.")),
    )
    run(fake, "New photo please", session_id=saved["session_id"])
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "the model timed out" in result["content"]


def test_an_offer_post_never_gets_an_illustration_whatever_the_agent_asks(isolated, monkeypatch):
    """new_listing is real estate's whole reason for existing -- an AI picture standing in
    for the actual house is exactly the misleading-conduct risk the text rules guard
    against. The agent's brief ("a nice kitchen") is never sent; the reply says what the
    customer can upload instead."""
    calls = _stub_generator(monkeypatch)
    # make_campaign()'s defaults: a new_listing campaign of "offer" posts.
    saved = run(FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1), "t1"), stop="tool_use"),
        response(text("Saved.")),
    ))
    fake = FakeClaude(
        response(tool_use("generate_post_image", {"day": 1, "brief": "a nice kitchen"}, "t1"), stop="tool_use"),
        response(text("Need a real photo.")),
    )
    run(fake, "New photo please", session_id=saved["session_id"])
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "Add photos of the property" in result["content"]
    assert calls == []   # never even asked the image model


def test_a_people_post_never_gets_invented_staff_whatever_the_agent_asks(isolated, monkeypatch):
    calls = _stub_generator(monkeypatch)
    saved = run(FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1, campaign_type="general", posts=[
            make_post(1, creative_family="people")]), "t1"), stop="tool_use"),
        response(text("Saved.")),
    ), BRIEF)
    fake = FakeClaude(
        response(tool_use("generate_post_image", {"day": 1, "brief": "the team smiling outside"}, "t1"),
                 stop="tool_use"),
        response(text("Upload a team photo.")),
    )
    run(fake, "Show our team", session_id=saved["session_id"])
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "office or team" in result["content"]
    assert calls == []


def test_a_property_post_uses_an_uploaded_photo_when_one_exists(isolated, monkeypatch):
    import io
    from PIL import Image
    from media import uploads

    saved = run(FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1), "t1"), stop="tool_use"),
        response(text("Saved.")),
    ))
    campaign_id = saved["campaign"]["id"]
    post_id = saved["campaign"]["post_ids"][0]

    buf = io.BytesIO()
    Image.new("RGB", (1600, 1200), (50, 80, 60)).save(buf, "JPEG")
    uploads.save_photo(campaign_id, "kitchen.jpg", "image/jpeg", buf.getvalue())
    calls = _stub_generator(monkeypatch)

    fake = FakeClaude(
        response(tool_use("generate_post_image", {"day": 1, "brief": "irrelevant"}, "t1"), stop="tool_use"),
        response(text("Used your photo.")),
    )
    out = run(fake, "Use my photo instead", session_id=saved["session_id"])
    assert out["campaign"] is not None
    assert calls == []   # the real photo was used, the image model was never called
    post = isolated.store.get_post(post_id)
    assert post["creative"]["source"] == "customer_photo"
    from pathlib import Path
    assert Path(post["media_path"]).exists()


def test_edit_post_can_change_the_words_on_the_image(isolated, monkeypatch):
    saved = run(FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1), "t1"), stop="tool_use"),
        response(text("Saved.")),
    ))
    post_id = saved["campaign"]["post_ids"][0]
    before = isolated.store.get_post(post_id)["media_path"]
    fake = FakeClaude(
        response(tool_use("edit_post", {"day": 1, "instagram_caption": None, "facebook_post": None,
                                        "google_business_post": None, "hashtags": None,
                                        "image_headline": "Open this Saturday",
                                        "micro_label": "Open home"}, "t1"), stop="tool_use"),
        response(text("Updated.")),
    )
    run(fake, "Change the headline", session_id=saved["session_id"])
    post = isolated.store.get_post(post_id)
    assert post["image_headline"] == "Open this Saturday"
    assert post["creative"]["micro_label"] == "Open home"
    assert post["media_path"] != before        # the image was redrawn with the new words


def test_generate_image_for_an_unknown_day_is_refused(isolated):
    saved = run(FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1, campaign_type="promotion"), "t1"), stop="tool_use"),
        response(text("Saved.")),
    ), BRIEF)
    fake = FakeClaude(
        response(tool_use("generate_post_image", {"day": 9, "brief": "anything"}, "t1"), stop="tool_use"),
        response(text("No such day.")),
    )
    run(fake, "Fix day 9", session_id=saved["session_id"])
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "no day 9" in result["content"]


def test_generate_image_with_no_campaign_yet_is_refused(isolated):
    fake = FakeClaude(
        response(tool_use("generate_post_image", {"day": 1, "brief": "anything"}, "t1"), stop="tool_use"),
        response(text("Nothing to change yet.")),
    )
    run(fake, "New photo please")
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and "no campaign" in result["content"]


def test_only_save_campaign_and_generate_post_image_are_strict():
    """The API compiles every strict tool into one grammar and refuses the whole request when
    it's too large -- with edit_post strict too, every campaign failed on the live API
    ("the compiled grammar is too large"). Making another tool strict needs a live check."""
    assert sorted(t["name"] for t in tools.TOOLS if t.get("strict")) == ["generate_post_image", "save_campaign"]


def test_malformed_edit_post_input_is_refused_not_crashed(isolated):
    saved = run(FakeClaude(
        response(tool_use("save_campaign", make_campaign(n=1), "t1"), stop="tool_use"),
        response(text("Saved.")),
    ))
    fake = FakeClaude(
        response(tool_use("edit_post", {"day": 1, "format": "carousel",
                                        "slides": [{"title": "A"}], "visual": "video"}, "t1"), stop="tool_use"),
        response(text("Let me fix that.")),
    )
    run(fake, "Make day 1 a carousel", session_id=saved["session_id"])
    result = fake.requests[1]["messages"][-1]["content"][0]
    assert result["is_error"] and result["content"].startswith("NOT SAVED.")
    assert "slides must each have" in result["content"] and "visual must be one of" in result["content"]


def test_an_upstream_api_error_reaches_the_owner_as_a_plain_sentence(isolated):
    import anthropic
    import httpx
    req = httpx.Request("POST", "https://api.anthropic.com/v1/messages")
    resp = httpx.Response(400, request=req, headers={"request-id": "req_123"},
                          json={"type": "error", "error": {"type": "invalid_request_error", "message": "grammar"}})
    exc = anthropic.BadRequestError("Error code: 400 - {...}", response=resp, body=None)
    msg = agent._readable(exc)
    assert "went wrong on our side" in msg and "req_123" in msg and "Error code" not in msg


def test_a_long_silent_turn_keeps_the_stream_alive_with_pings(isolated, monkeypatch):
    import time as _time
    monkeypatch.setattr(agent, "KEEPALIVE_S", 0.05)
    real = agent.handle_message

    def slow(*a, **kw):
        _time.sleep(0.3)                    # the model writing a long campaign, silently
        return real(*a, **kw)
    monkeypatch.setattr(agent, "handle_message", slow)
    claude.set_client(FakeClaude(response(text("Hello."))))
    kinds = [k for k, _ in agent.stream_message("Hi")]
    assert kinds.count("ping") >= 2 and kinds[-1] == "result"

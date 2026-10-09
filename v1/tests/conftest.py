"""Shared test setup: isolated storage, dry-run publishing, a fixed clock, a fake Claude."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

import config
import publishing
import session_store
import store as store_module
import usage_guard
from campaigns import tools
from publishing.dryrun import DryRunPublisher

SYDNEY = ZoneInfo("Australia/Sydney")
NOW = datetime(2026, 9, 23, 8, 0, tzinfo=SYDNEY)   # a Wednesday morning

BRIEF = ("New listing at 14 Cameron Street, Balmain. 3 bed terrace, price guide $2.1m to $2.3m. "
         "Open home Saturday 10am. Create a 7-day campaign.")


@pytest.fixture(autouse=True)
def isolated(tmp_path, monkeypatch):
    """Every test gets its own store, media folder and a dry-run publisher. Nothing real."""
    monkeypatch.setattr(config, "MEDIA_DIR", tmp_path / "media")
    # The brand kit (brand.py) lives under DATA_DIR: without this, a test would read -- and
    # an upload test would write -- the real logo, colours and photos of whoever's checkout
    # it ran on.
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    # Tests run as though no accounts and no database were configured, so they need no
    # session and never touch a real Postgres. Without this, merely having real credentials
    # in .env turns tests red (or, worse, has them quietly write into a real database) --
    # the suite would depend on which machine and which developer's .env it ran on.
    # db.py reads DATABASE_URL straight from the environment, not from this config module,
    # so it has to be blanked here as an env var, not a config attribute.
    # tests/test_auth.py switches auth back on for itself; test_pg_store.py,
    # test_session_store.py and test_usage_guard.py each restore the real DATABASE_URL for
    # themselves (captured at import time, before this fixture ever runs) -- their whole
    # point is testing against a real database.
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "")
    monkeypatch.setenv("DATABASE_URL", "")
    # Same for image generation: every saved campaign now kicks off background generation
    # (media/autogen.py), so a real key in .env would have the suite making real, paid API
    # calls. Tests that exercise generation set a key and stub the call themselves.
    monkeypatch.setattr(config, "GEMINI_API_KEY", "")
    monkeypatch.setattr(config, "OPENAI_API_KEY", "")
    monkeypatch.setattr(config, "IMAGE_PROVIDER", "")
    # And the automatic pass stays off even when a test does set a key: it runs on
    # background threads, which can outlive the test and write into the next one's store.
    # tests/test_media_autogen.py calls generate_for_campaign directly instead.
    monkeypatch.setattr(config, "AUTO_GENERATE_IMAGES", False)
    # The vision check on generated images is a real (paid) Claude call; tests that exercise
    # it switch it back on and stub the client (tests/test_media_qa.py).
    monkeypatch.setattr(config, "IMAGE_QA", False)
    # Uploads kick off follow-up work (re-picking photos, redrawing posts) on background
    # threads; in tests that work runs inline instead, so it can't outlive the test and so
    # a test can see what an upload changed.
    from media import autogen
    monkeypatch.setattr(autogen, "_background", lambda fn, *a, name="", **kw: fn(*a, **kw))
    s = store_module.Store(tmp_path / "store.json")
    store_module.set_store(s)
    pub = DryRunPublisher()
    publishing.set_publisher(pub)
    monkeypatch.setattr(tools.ToolContext, "now_local", lambda self: NOW)
    # Most tests call campaigns.agent.handle_message directly, never through the app's
    # lifespan, so no business row exists for session_store's foreign key to point at. A
    # real DATABASE_URL would otherwise make ordinary agent tests fail on that constraint.
    # tests/test_session_store.py switches this back on for itself.
    session_store.set_enabled_for_tests(False)
    usage_guard.set_enabled_for_tests(False)   # same reasoning; tests/test_usage_guard.py re-enables
    # The CRM: one frozen "now", and nothing that could leave the machine -- no replies sent
    # to a real inbox, no worker thread, no inbox polling, no phone provider -- whatever the
    # .env of the machine running the suite says.
    from core import clock
    monkeypatch.setattr(clock, "_frozen", NOW)
    for name, value in (("MESSENGER", "dryrun"), ("INBOX_SYNC", False), ("CRM_WORKER_ENABLED", False),
                        ("TWILIO_AUTH_TOKEN", ""), ("TWILIO_ACCOUNT_SID", ""),
                        ("ZERNIO_WEBHOOK_SECRET", ""), ("ZERNIO_ALLOW_PROFILE_CREATE", False),
                        ("CRM_WORKER_BUSINESS_PREFIX", ""),
                        # A live Zernio key in .env must never reach a test: tests that need
                        # one set a fake key and a fake transport themselves.
                        ("ZERNIO_API_KEY", ""), ("PUBLISHER", "dryrun")):
        monkeypatch.setattr(config, name, value)
    import channels
    from assistant import report as ai_report
    from channels.dryrun import DryRunMessenger
    from core import ratelimit
    monkeypatch.setattr(ai_report, "INLINE", True)        # reports run in the test, not on a thread
    ratelimit.reset()
    messenger = DryRunMessenger()
    channels.set_messenger(messenger)
    yield SimpleNamespace(store=s, publisher=pub, tmp=tmp_path, messenger=messenger)
    channels.set_messenger(None)
    publishing.set_publisher(None)
    store_module.set_store(None)


def make_post(day: int, start: date = NOW.date(), **overrides) -> dict:
    p = {
        "day": day,
        "date": (start + timedelta(days=day - 1)).isoformat(),
        "time": "18:30",
        "angle": f"Angle {day}",
        "platforms": ["instagram"],
        "instagram_caption": f"Post number {day} about 14 Cameron Street in Balmain, guide $2.1m to $2.3m.",
        "facebook_post": "",
        "google_business_post": "",
        "hashtags": ["#BalmainRealEstate", "#InnerWestSydney", "#JustListed"],
        "creative_family": "offer",
        "visual": "photo",
        "micro_label": "Just listed",
        "image_headline": f"Day {day} headline",
        "key_points": [],
        "image_brief": "The front of the house.",
        "image_prompt": "A bright terrace living room in morning light, eye-level 35mm editorial.",
        "format": "single",
        "slides": [],
        "photo_request": "",
        "if_no_photo": "keep",
        "rationale": "Because.",
    }
    p.update(overrides)
    return p


def make_campaign(n: int = 7, **overrides) -> dict:
    c = {
        "campaign_type": "new_listing",
        "title": "14 Cameron St launch",
        "goal": "Fill Saturday's open home.",
        "summary": "Announce, feature, neighbourhood, remind, open home, recap.",
        "posts": [make_post(d) for d in range(1, n + 1)],
    }
    c.update(overrides)
    return c


# --- Fake Claude ------------------------------------------------------------------------

def text(t: str):
    return SimpleNamespace(type="text", text=t)


def tool_use(name: str, input: dict, id: str = "tu_1"):
    return SimpleNamespace(type="tool_use", id=id, name=name, input=input)


def response(*blocks, stop: str = "end_turn"):
    usage = SimpleNamespace(input_tokens=1000, output_tokens=500,
                            cache_creation_input_tokens=0, cache_read_input_tokens=0)
    return SimpleNamespace(content=list(blocks), stop_reason=stop, usage=usage, stop_details=None)


class _Stream:
    """Stands in for the SDK's MessageStream.

    Iterating it replays the same event shapes the real stream emits, because the agent
    loop reads those to report progress: a `content_block_start` when the model begins a
    tool call, and `text` events as it writes. A double that only answered
    get_final_message() would let a broken progress path pass.
    """

    def __init__(self, resp):
        self.resp = resp

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        for block in self.resp.content:
            if block.type == "tool_use":
                yield SimpleNamespace(type="content_block_start", content_block=block)
            elif block.type == "text" and block.text:
                yield SimpleNamespace(type="text", text=block.text, snapshot=block.text)

    def get_final_message(self):
        return self.resp


class FakeClaude:
    """Replays scripted responses and records every request it was sent."""

    def __init__(self, *script):
        self.script = list(script)
        self.requests: list[dict] = []
        self.messages = self

    def stream(self, **params):
        # Snapshot the message list: the loop keeps appending to the same list object.
        self.requests.append({**params, "messages": list(params["messages"])})
        return _Stream(self.script.pop(0))

"""PgStore against a real Postgres, tenant isolation first.

Skipped entirely when DATABASE_URL is absent, so the suite still runs with no database.

The isolation tests are the point of this file. A bug in the rest of PgStore shows a
customer the wrong number; a bug in the scoping shows one customer another customer's
content. So every read, write, claim and delete is tried across the tenant line and
asserted to come back empty -- not merely "returns something sensible".
"""

from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import psycopg
import pytest

import config  # noqa: F401  -- imported for its side effect: loads .env before db reads it
import db
from pg_store import PgStore, ensure_business

pytestmark = pytest.mark.skipif(not db.is_enabled(),
                                reason="needs DATABASE_URL: no Postgres configured")

# Captured now, before conftest.py's `isolated` (autouse) blanks DATABASE_URL for every
# test -- this file's whole point is running against a real database, so every test here
# restores it. db.py reads the env var directly, not this module's own copy.
_REAL_DATABASE_URL = os.environ.get("DATABASE_URL", "")


@pytest.fixture(autouse=True)
def _real_database(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", _REAL_DATABASE_URL)

NOW = datetime.now(timezone.utc)
PAST = NOW - timedelta(minutes=5)
FUTURE = NOW + timedelta(days=3)


def make_post(pid, business_id, campaign_id, day, at, status="awaiting_approval", **over):
    p = {
        "id": pid, "business_id": business_id, "campaign_id": campaign_id, "day": day,
        "scheduled_at": at.isoformat(), "timezone": "Australia/Sydney",
        "angle": f"angle {day}", "platforms": ["instagram"],
        "instagram_caption": f"caption {day}", "facebook_post": "",
        "google_business_post": "", "hashtags": ["#a", "#b"], "image_headline": "H",
        "image_brief": "B", "rationale": "R", "media_path": None, "status": status,
        "attempts": 0, "results": {}, "error": None, "approved_at": None,
    }
    p.update(over)
    return p


def make_campaign(cid, business_id):
    return {"id": cid, "business_id": business_id, "campaign_type": "promotion",
            "title": f"campaign for {business_id}", "goal": "g", "summary": "s",
            "prompt": "p", "created_at": NOW.isoformat(), "post_ids": []}


@pytest.fixture
def tenants():
    """Two businesses with a campaign each, and the unscoped worker store.

    Ids are unique per test so a crashed run leaves nothing that collides with the next,
    and the businesses are deleted afterwards -- campaigns and posts cascade with them.
    """
    tag = uuid.uuid4().hex[:8]
    a_id, b_id = f"pgtest-a-{tag}", f"pgtest-b-{tag}"
    with db.connect() as conn, conn.cursor() as cur:
        for bid, name in ((a_id, "Alpha Cafe"), (b_id, "Beta Salon")):
            cur.execute("INSERT INTO businesses (id, name, timezone) VALUES (%s,%s,%s)",
                        (bid, name, "Australia/Sydney"))

    alpha, beta = PgStore(a_id), PgStore(b_id)
    a_cmp, b_cmp = f"cmp_a_{tag}", f"cmp_b_{tag}"
    alpha.save_campaign(
        make_campaign(a_cmp, a_id),
        [make_post(f"pst_a1_{tag}", a_id, a_cmp, 1, PAST, "scheduled"),
         make_post(f"pst_a2_{tag}", a_id, a_cmp, 2, FUTURE)])
    beta.save_campaign(
        make_campaign(b_cmp, b_id),
        [make_post(f"pst_b1_{tag}", b_id, b_cmp, 1, PAST, "scheduled")])

    yield SimpleNamespace(alpha=alpha, beta=beta, worker=PgStore(None),
                          a_id=a_id, b_id=b_id, a_cmp=a_cmp, b_cmp=b_cmp,
                          a1=f"pst_a1_{tag}", a2=f"pst_a2_{tag}", b1=f"pst_b1_{tag}",
                          tag=tag)

    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("DELETE FROM businesses WHERE id IN (%s, %s)", (a_id, b_id))


# --- tenant isolation ------------------------------------------------------------------

def test_one_tenant_cannot_read_anothers_post(tenants):
    assert tenants.alpha.get_post(tenants.b1) is None
    assert tenants.beta.get_post(tenants.a1) is None


def test_one_tenant_cannot_read_anothers_campaign(tenants):
    assert tenants.alpha.get_campaign(tenants.b_cmp) is None


def test_campaign_list_is_scoped_to_one_business(tenants):
    listed = tenants.alpha.list_campaigns()
    assert [c["id"] for c in listed if c["id"] == tenants.b_cmp] == []
    assert all(c["business_id"] == tenants.a_id for c in listed)


def test_due_posts_is_scoped_to_one_business(tenants):
    assert all(p["business_id"] == tenants.a_id for p in tenants.alpha.due_posts())


def test_overdue_unapproved_is_scoped_to_one_business(tenants):
    # a1/b1 are PAST but "scheduled", not "awaiting_approval" -- add ones that actually are.
    a3, b2 = f"pst_a3_{tenants.tag}", f"pst_b2_{tenants.tag}"
    tenants.alpha.save_campaign(make_campaign(tenants.a_cmp, tenants.a_id),
                                [make_post(a3, tenants.a_id, tenants.a_cmp, 3, PAST)])
    tenants.beta.save_campaign(make_campaign(tenants.b_cmp, tenants.b_id),
                               [make_post(b2, tenants.b_id, tenants.b_cmp, 2, PAST)])

    found = {p["id"] for p in tenants.alpha.overdue_unapproved()}
    assert a3 in found
    assert b2 not in found


def test_worker_store_sees_every_tenants_overdue_unapproved(tenants):
    a3, b2 = f"pst_a3_{tenants.tag}", f"pst_b2_{tenants.tag}"
    tenants.alpha.save_campaign(make_campaign(tenants.a_cmp, tenants.a_id),
                                [make_post(a3, tenants.a_id, tenants.a_cmp, 3, PAST)])
    tenants.beta.save_campaign(make_campaign(tenants.b_cmp, tenants.b_id),
                               [make_post(b2, tenants.b_id, tenants.b_cmp, 2, PAST)])

    found = {p["id"] for p in tenants.worker.overdue_unapproved()}
    assert {a3, b2} <= found


def test_overdue_unapproved_ignores_posts_not_yet_due(tenants):
    future_id = f"pst_a3_{tenants.tag}"
    tenants.alpha.save_campaign(make_campaign(tenants.a_cmp, tenants.a_id),
                                [make_post(future_id, tenants.a_id, tenants.a_cmp, 3, FUTURE)])
    assert future_id not in {p["id"] for p in tenants.alpha.overdue_unapproved()}


def test_posts_with_status_is_scoped_to_one_business(tenants):
    found = tenants.alpha.posts_with_status("scheduled")
    assert tenants.b1 not in [p["id"] for p in found]


def test_one_tenant_cannot_claim_anothers_post(tenants):
    assert tenants.alpha.claim_for_publishing(tenants.b1, ("scheduled",)) is None
    # ...and the post is untouched, not merely unreturned.
    assert tenants.beta.get_post(tenants.b1)["status"] == "scheduled"


def test_one_tenant_cannot_update_anothers_post(tenants):
    with pytest.raises(KeyError):
        tenants.alpha.update_post(tenants.b1, status="failed")
    assert tenants.beta.get_post(tenants.b1)["status"] == "scheduled"


def test_one_tenant_cannot_delete_anothers_post(tenants):
    tenants.alpha.delete_posts([tenants.b1])          # silent: nothing matched
    assert tenants.beta.get_post(tenants.b1) is not None


def test_worker_store_sees_every_tenant(tenants):
    due = {p["id"] for p in tenants.worker.due_posts()}
    assert {tenants.a1, tenants.b1} <= due


# --- round trip ------------------------------------------------------------------------

def test_campaign_round_trips(tenants):
    got = tenants.alpha.get_campaign(tenants.a_cmp)
    assert got["title"] == f"campaign for {tenants.a_id}"
    assert got["campaign_type"] == "promotion"
    assert got["prompt"] == "p"


def test_posts_come_back_ordered_by_day(tenants):
    got = tenants.alpha.get_campaign(tenants.a_cmp)
    assert [p["day"] for p in got["posts"]] == [1, 2]


def test_post_ids_are_derived_from_posts(tenants):
    got = tenants.alpha.get_campaign(tenants.a_cmp)
    assert got["post_ids"] == [tenants.a1, tenants.a2]


def test_scheduled_at_comes_back_as_an_iso_string(tenants):
    post = tenants.alpha.get_post(tenants.a1)
    # The rest of the app treats scheduled_at as a string. A datetime here would break
    # JSON serialisation at the API boundary instead of failing in this test.
    assert isinstance(post["scheduled_at"], str)
    assert datetime.fromisoformat(post["scheduled_at"])


def test_array_columns_round_trip_as_lists(tenants):
    post = tenants.alpha.get_post(tenants.a1)
    assert post["platforms"] == ["instagram"]
    assert post["hashtags"] == ["#a", "#b"]


def test_source_defaults_to_customer_when_the_caller_omits_it(tenants):
    """make_post/make_campaign (this file's own helpers, and plenty of hand-built dicts
    elsewhere) never set `source` -- posts.source and campaigns.source are NOT NULL, so an
    omitted key must default sensibly rather than send an explicit NULL and fail the
    constraint on every test in this file, not just this one."""
    assert tenants.alpha.get_post(tenants.a1)["source"] == "customer"
    assert tenants.alpha.get_campaign(tenants.a_cmp)["source"] == "customer"


def test_source_is_respected_when_the_caller_sets_it(tenants):
    tag = tenants.tag
    cid, pid = f"cmp_baseline_{tag}", f"pst_baseline_{tag}"
    tenants.alpha.save_campaign(
        {**make_campaign(cid, tenants.a_id), "source": "baseline"},
        [{**make_post(pid, tenants.a_id, cid, 1, FUTURE), "source": "baseline"}])
    assert tenants.alpha.get_post(pid)["source"] == "baseline"
    assert tenants.alpha.get_campaign(cid)["source"] == "baseline"


def test_results_jsonb_round_trips(tenants):
    tenants.alpha.update_post(tenants.a2, results={
        "instagram": {"status": "published", "external_id": "x1",
                      "url": "http://e.com", "error": None}})
    got = tenants.alpha.get_post(tenants.a2)["results"]
    assert got["instagram"]["external_id"] == "x1"
    assert got["instagram"]["status"] == "published"


def test_creative_jsonb_round_trips_and_starts_empty(tenants):
    assert tenants.alpha.get_post(tenants.a2)["creative"] is None   # a post from before it
    spec = {"family": "local", "micro_label": "Local knowledge", "key_points": ["One"],
            "source": "ai_generated", "labels": ["AI-generated illustration"],
            "provenance": {"model": "gpt-image-2.5-flare", "qa": {"passed": True}}}
    tenants.alpha.update_post(tenants.a2, creative=spec)
    assert tenants.alpha.get_post(tenants.a2)["creative"] == spec


def test_a_post_saved_with_a_creative_spec_keeps_it(tenants):
    cid, pid = f"cmp_{uuid.uuid4().hex[:8]}", f"pst_{uuid.uuid4().hex[:8]}"
    spec = {"family": "offer", "micro_label": "Just listed"}
    tenants.alpha.save_campaign(make_campaign(cid, tenants.a_id),
                                [make_post(pid, tenants.a_id, cid, 1, FUTURE, creative=spec)])
    assert tenants.alpha.get_post(pid)["creative"] == spec


def test_list_campaigns_carries_its_posts(tenants):
    listed = tenants.alpha.list_campaigns()
    mine = next(c for c in listed if c["id"] == tenants.a_cmp)
    assert [p["id"] for p in mine["posts"]] == [tenants.a1, tenants.a2]


# --- claiming --------------------------------------------------------------------------

def test_claim_moves_the_post_to_publishing(tenants):
    claimed = tenants.worker.claim_for_publishing(tenants.a1, ("scheduled",))
    assert claimed["status"] == "publishing"
    assert claimed["attempts"] == 1


def test_a_second_claim_finds_nothing(tenants):
    """The double-publish guard: two callers race, exactly one wins."""
    assert tenants.worker.claim_for_publishing(tenants.a1, ("scheduled",)) is not None
    assert tenants.worker.claim_for_publishing(tenants.a1, ("scheduled",)) is None
    assert tenants.worker.get_post(tenants.a1)["attempts"] == 1


def test_claim_refuses_a_post_in_the_wrong_status(tenants):
    # a2 is awaiting_approval, so a scheduler sweep must not pick it up.
    assert tenants.worker.claim_for_publishing(tenants.a2, ("scheduled",)) is None


# --- update_post ----------------------------------------------------------------------

def test_update_returns_the_updated_row(tenants):
    updated = tenants.alpha.update_post(tenants.a2, status="scheduled", error=None)
    assert updated["status"] == "scheduled"


def test_update_rejects_an_unknown_column(tenants):
    """Field names reach SQL as identifiers, so an unchecked kwarg would be injection."""
    with pytest.raises(ValueError):
        tenants.alpha.update_post(tenants.a2, nonsense="x")


def test_update_with_no_fields_returns_the_current_row(tenants):
    assert tenants.alpha.update_post(tenants.a1)["id"] == tenants.a1


def test_update_of_a_missing_post_raises(tenants):
    with pytest.raises(KeyError):
        tenants.alpha.update_post("pst_does_not_exist", status="failed")


# --- transactions ---------------------------------------------------------------------

def test_a_campaign_whose_posts_fail_is_not_half_saved(tenants):
    """One bad post must take the whole campaign with it.

    A campaign saved without its posts, or with only some of them, would show the owner
    a calendar with holes in it -- and publish whatever did land.
    """
    cid = f"cmp_bad_{tenants.tag}"
    good = make_post(f"pst_ok_{tenants.tag}", tenants.a_id, cid, 1, FUTURE)
    bad = make_post(f"pst_bad_{tenants.tag}", tenants.a_id, cid, 2, FUTURE, status=None)
    with pytest.raises(psycopg.errors.NotNullViolation):
        tenants.alpha.save_campaign(make_campaign(cid, tenants.a_id), [good, bad])

    assert tenants.alpha.get_campaign(cid) is None
    assert tenants.alpha.get_post(f"pst_ok_{tenants.tag}") is None


def test_saving_the_same_campaign_twice_does_not_duplicate_posts(tenants):
    campaign = make_campaign(tenants.a_cmp, tenants.a_id)
    campaign["title"] = "retitled"
    tenants.alpha.save_campaign(campaign, [make_post(tenants.a1, tenants.a_id,
                                                     tenants.a_cmp, 1, PAST, "scheduled")])
    got = tenants.alpha.get_campaign(tenants.a_cmp)
    assert got["title"] == "retitled"
    assert got["post_ids"] == [tenants.a1, tenants.a2]


# --- ensure_business ------------------------------------------------------------------

def test_ensure_business_creates_then_updates(tenants):
    bid = f"pgtest-e-{tenants.tag}"
    ensure_business({"id": bid, "name": "First Name", "timezone": "Australia/Perth",
                     "areas_served": ["Perth"], "team": [], "avoid": []})
    ensure_business({"id": bid, "name": "Renamed", "timezone": "Australia/Perth",
                     "areas_served": ["Perth", "Fremantle"], "team": [], "avoid": []})
    with db.connect() as conn, conn.cursor() as cur:
        cur.execute("SELECT name, areas_served FROM businesses WHERE id = %s", (bid,))
        name, areas = cur.fetchone()
        cur.execute("DELETE FROM businesses WHERE id = %s", (bid,))
    assert name == "Renamed"        # an upsert, not a second row and not a crash
    assert areas == ["Perth", "Fremantle"]

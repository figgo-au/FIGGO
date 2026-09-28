"""Ready-made briefs for a business that has not asked for anything yet.

The starters are a pure function of the profile, so these tests are cheap and cover every
industry. That matters more than it sounds: a typo in a placeholder is a KeyError raised on
the very first screen a new customer sees, and formatting every template for every industry
is the only thing that catches it.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app as app_module
from business.profile import DEMO_BUSINESS, industry_label
from campaigns import starters as mod
from campaigns.starters import starters_for

ALL_INDUSTRIES = list(mod._SETS) + ["other", "something_we_never_thought_of", ""]


def profile(**over) -> dict:
    p = {"name": "Bella Cafe", "industry": "cafe", "suburb": "Fremantle",
         "areas_served": ["Fremantle", "South Fremantle"]}
    p.update(over)
    return p


# --- every industry, every template ----------------------------------------------------

@pytest.mark.parametrize("industry", ALL_INDUSTRIES)
def test_every_industry_gets_three_starters(industry):
    assert len(starters_for(profile(industry=industry))) == 3


@pytest.mark.parametrize("industry", ALL_INDUSTRIES)
def test_no_template_placeholder_survives(industry):
    """A missed placeholder would print "{name}" to a customer, or raise KeyError."""
    for s in starters_for(profile(industry=industry)):
        for field in ("title", "why", "brief"):
            assert "{" not in s[field] and "}" not in s[field], (industry, field, s[field])


@pytest.mark.parametrize("industry", ALL_INDUSTRIES)
def test_every_brief_forbids_invented_facts(industry):
    """rules.py rejects a figure the customer never gave, so the brief has to say so.

    Without this the agent would keep resubmitting campaigns containing invented prices
    until it ran out of attempts, and the customer would get nothing.
    """
    for s in starters_for(profile(industry=industry)):
        assert "Do not invent prices" in s["brief"]
        assert "no specific offer" in s["brief"]


@pytest.mark.parametrize("industry", ALL_INDUSTRIES)
def test_every_brief_asks_for_seven_days(industry):
    for s in starters_for(profile(industry=industry)):
        assert "7-day campaign" in s["brief"]


@pytest.mark.parametrize("industry", ALL_INDUSTRIES)
def test_starter_ids_are_unique(industry):
    ids = [s["id"] for s in starters_for(profile(industry=industry))]
    assert len(set(ids)) == len(ids)


# --- baseline_brief: the auto-write-at-signup pipeline's source text -------------------

@pytest.mark.parametrize("industry", ALL_INDUSTRIES)
def test_baseline_brief_asks_for_fourteen_days_not_seven(industry):
    brief = mod.baseline_brief(profile(industry=industry), days=14)
    assert "14-day campaign" in brief
    assert "7-day campaign" not in brief


@pytest.mark.parametrize("industry", ALL_INDUSTRIES)
def test_baseline_brief_is_the_industrys_introduce_starter(industry):
    """Not a new brief written for this -- the same "introduce the business" starter every
    industry already offers as its natural first campaign, just for more days."""
    p = profile(industry=industry)
    introduce = next(s for s in starters_for(p) if s["id"] == "introduce")
    assert introduce["brief"].replace("7-day", "14-day") == mod.baseline_brief(p, days=14)


@pytest.mark.parametrize("industry", ALL_INDUSTRIES)
def test_baseline_brief_still_forbids_invented_facts(industry):
    brief = mod.baseline_brief(profile(industry=industry))
    assert "Do not invent prices" in brief
    assert "no specific offer" in brief


def test_baseline_brief_no_template_placeholder_survives():
    for industry in ALL_INDUSTRIES:
        assert "{" not in mod.baseline_brief(profile(industry=industry))


# --- the profile is used, and gaps in it do not break anything -------------------------

def test_the_business_name_appears():
    first = starters_for(profile(name="Hunt Plumbing", industry="trades"))[0]
    assert "Hunt Plumbing" in first["title"]
    assert "Hunt Plumbing" in first["brief"]


def test_an_unknown_industry_falls_back_to_the_general_set():
    got = starters_for(profile(industry="llama_grooming"))
    assert [s["id"] for s in got] == ["introduce", "new_customers", "why_us"]


def test_the_other_industry_never_reads_as_the_word_other():
    """industry_label had no entry for it, which produced "a other in Hobart"."""
    assert industry_label("other") == "small business"
    for s in starters_for(profile(industry="other", suburb="Hobart")):
        assert "a other" not in s["brief"]


def test_areas_are_listed_like_a_person_would():
    got = starters_for(profile(industry="cafe",
                               areas_served=["Fremantle", "South Fremantle", "Beaconsfield"]))
    assert "Fremantle, South Fremantle and Beaconsfield" in got[1]["brief"]


def test_a_long_list_of_areas_is_cut_short():
    """A brief naming nine suburbs reads like a directory, not a campaign."""
    got = starters_for(profile(industry="cafe", areas_served=list("ABCDEFGHI")))
    assert "A, B and C" in got[1]["brief"]
    assert "D" not in got[1]["brief"].replace("Do not invent", "")


def test_no_service_areas_falls_back_to_the_suburb():
    got = starters_for(profile(industry="cafe", areas_served=[], suburb="Newtown"))
    assert all("Newtown" in s["brief"] for s in got[:2])


def test_a_card_title_names_one_place_not_the_whole_list():
    """Titles are headings. "Introduce X to A, B and C" is too long to read at a glance."""
    got = starters_for(profile(industry="cafe",
                               areas_served=["Fremantle", "South Fremantle", "Beaconsfield"]))
    assert got[0]["title"] == "Introduce Bella Cafe to Fremantle"


def test_a_profile_with_almost_nothing_in_it_still_works():
    """Only the name is required at onboarding, so the rest can genuinely be missing."""
    got = starters_for({"name": "Someone"})
    assert len(got) == 3
    assert all("{" not in s["brief"] for s in got)
    assert "your area" in got[0]["brief"] or "Someone" in got[0]["brief"]


def test_the_demo_business_gets_real_estate_starters():
    got = starters_for(DEMO_BUSINESS)
    assert [s["id"] for s in got] == ["introduce", "appraisals", "local_knowledge"]
    assert "Balmain" in got[0]["title"]


# --- the endpoint ----------------------------------------------------------------------

def test_the_endpoint_returns_starters():
    with TestClient(app_module.app) as client:
        r = client.get("/api/starters")
        assert r.status_code == 200
        body = r.json()
        assert len(body) == 3
        assert {"id", "title", "why", "brief"} <= set(body[0])


def test_starters_need_a_session_when_auth_is_on(monkeypatch):
    """They describe a specific business, so they are not public."""
    import config
    monkeypatch.setattr(config, "SUPABASE_URL", "https://project.supabase.co")
    monkeypatch.setattr(config, "SUPABASE_ANON_KEY", "anon-key")
    with TestClient(app_module.app) as client:
        assert client.get("/api/starters").status_code == 401

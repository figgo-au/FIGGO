"""Agentic-2 (KAN-17) — listing search and the tools built on it.

The tests that matter most are the budget ones. Pure vector search would happily return
the $8.5m waterfront to someone asking for a $1m home, because the two are semantically
similar and embeddings cannot compare numbers. Hard filters exist to make that impossible,
so those tests are the load-bearing ones here.

Semantic ranking is exercised separately and marked `slow` — it loads the real model.
"""

from __future__ import annotations

import pytest

from agent import tools
from crm import listings, search, vectors

pytestmark = pytest.mark.gemini  # keeps conftest's provider pinning out of the way


@pytest.fixture(autouse=True)
def _clean_index():
    vectors.reset_store()
    search.reset_index()
    yield
    vectors.reset_store()
    search.reset_index()


# --- Budget: the reason this is not pure vector search -------------------------


def test_budget_ceiling_excludes_the_waterfront_mansion():
    """The failure this whole design exists to prevent."""
    res = search.search(listing_type="for_sale", max_price=1_000_000)
    assert "wharf-rd" not in [r["id"] for r in res.listings]


def test_every_result_respects_the_budget_ceiling():
    res = search.search(listing_type="for_sale", max_price=1_500_000, limit=10)
    assert res.listings, "expected some stock under $1.5m"
    assert all(r["price_min"] <= 1_500_000 for r in res.listings)


def test_budget_floor_excludes_cheaper_stock():
    res = search.search(listing_type="for_sale", min_price=3_000_000, limit=10)
    assert all(r["price_max"] >= 3_000_000 for r in res.listings)


def test_guide_range_straddling_the_budget_is_still_offered():
    """$2.4m-$2.6m is a fair suggestion to someone with $2.5m; excluding it hides real stock."""
    res = search.search(listing_type="for_sale", max_price=2_500_000, limit=20)
    assert "darvall-st" in [r["id"] for r in res.listings]


def test_rental_budget_is_per_week_not_total():
    """"Under 800" means $800/week for a rental and $800 total for a sale."""
    res = search.search(listing_type="for_rent", max_price=800, limit=20)
    assert res.listings
    assert all(r["rent_pw"] <= 800 for r in res.listings)


# --- Other hard filters --------------------------------------------------------


def test_suburb_filter_is_exact():
    res = search.search(suburb="Balmain", limit=20)
    assert all(r["suburb"] == "Balmain" for r in res.listings)


def test_suburb_filter_is_case_insensitive():
    assert search.search(suburb="balmain", limit=20).total_matches > 0


def test_listing_type_separates_sales_from_rentals():
    assert all(r["type"] == "for_sale" for r in search.search(listing_type="for_sale", limit=20).listings)
    assert all(r["type"] == "for_rent" for r in search.search(listing_type="for_rent", limit=20).listings)


def test_min_beds_filter():
    res = search.search(min_beds=4, limit=20)
    assert res.listings and all(r["beds"] >= 4 for r in res.listings)


def test_min_parking_filter():
    res = search.search(min_parking=2, limit=20)
    assert res.listings and all(r["parking"] >= 2 for r in res.listings)


def test_filters_combine():
    res = search.search(suburb="Balmain", listing_type="for_sale", min_beds=3,
                        max_price=2_500_000, limit=20)
    for r in res.listings:
        assert r["suburb"] == "Balmain" and r["type"] == "for_sale"
        assert r["beds"] >= 3 and r["price_min"] <= 2_500_000


# --- Availability --------------------------------------------------------------


def test_sold_and_leased_are_hidden_from_browsing():
    ids = [r["id"] for r in search.search(limit=50).listings]
    assert "thompson-st" not in ids   # sold
    assert "allen-st" not in ids      # leased


def test_under_offer_still_appears_in_search():
    """Chosen behaviour: show it, flagged, so the AI can offer alternatives."""
    ids = [r["id"] for r in search.search(listing_type="for_sale", limit=50).listings]
    assert "evans-st" in ids


def test_under_offer_status_is_visible_in_the_display_line():
    assert "UNDER_OFFER" in listings.display_line(listings.get("evans-st"))


# --- Result shaping ------------------------------------------------------------


def test_default_limit_is_three():
    assert len(search.search().listings) == 3


def test_total_matches_counts_before_the_limit():
    res = search.search(listing_type="for_sale", limit=3)
    assert res.total_matches > 3
    assert len(res.listings) == 3


def test_display_says_how_many_matched():
    res = search.search(listing_type="for_sale", limit=3)
    assert f"{res.total_matches} matching properties" in res.display()
    assert "showing the closest 3" in res.display()


def test_limit_is_capped():
    assert len(search.search(limit=999).listings) <= search.MAX_LIMIT


def test_no_matches_returns_empty_not_an_error():
    res = search.search(suburb="Balmain", listing_type="for_sale", max_price=100_000)
    assert res.listings == [] and res.total_matches == 0
    assert "NO MATCHES" in res.display()


def test_results_are_price_ordered_without_a_query():
    prices = [r["price_min"] for r in search.search(listing_type="for_sale", limit=10).listings]
    assert prices == sorted(prices)


# --- Named lookup --------------------------------------------------------------


def test_find_by_name_matches_a_full_address():
    assert search.find_by_name("14 Cameron Street, Balmain")["id"] == "cameron-st"


def test_find_by_name_matches_a_street_only():
    assert search.find_by_name("the one on Wharf Road")["id"] == "wharf-rd"


def test_find_by_name_finds_sold_stock():
    """A caller ringing about a sold listing must not be told it never existed."""
    assert search.find_by_name("22 Thompson Street")["id"] == "thompson-st"


def test_find_by_name_returns_none_when_unknown():
    assert search.find_by_name("99 Nowhere Street") is None


# --- Tool layer ----------------------------------------------------------------


def test_search_tool_returns_readable_text():
    out = tools.dispatch("search_listings", {"suburb": "Balmain", "listing_type": "for_sale"}).text
    assert "FOR SALE" in out and "Balmain" in out


def test_search_tool_suggests_a_recovery_when_nothing_matches():
    out = tools.dispatch("search_listings", {
        "suburb": "Balmain", "listing_type": "for_sale", "max_price": 100_000,
    }).text
    assert "NO MATCHES" in out
    assert "widening the search" in out


def test_price_filter_without_listing_type_is_refused_as_ambiguous():
    """$800 means a sale price or a weekly rent depending on intent -- never guess."""
    out = tools.dispatch("search_listings", {"max_price": 800}).text
    assert "AMBIGUOUS" in out
    assert "buying or renting" in out


def test_price_filter_with_listing_type_is_accepted():
    out = tools.dispatch("search_listings", {"listing_type": "for_rent", "max_price": 800}).text
    assert "AMBIGUOUS" not in out and "FOR RENT" in out


def test_lookup_tool_flags_under_offer():
    out = tools.dispatch("lookup_listing", {"address_or_street": "109 Evans Street"}).text
    assert "under offer" in out.lower()


def test_lookup_tool_flags_sold():
    out = tools.dispatch("lookup_listing", {"address_or_street": "22 Thompson Street"}).text
    assert "sold" in out.lower() and "no longer available" in out.lower()


def test_lookup_tool_handles_unknown_property():
    assert "NO MATCH" in tools.dispatch("lookup_listing", {"address_or_street": "99 Nowhere St"}).text


def test_callers_cannot_unhide_sold_stock_via_the_tool():
    """`include_inactive` is ours, not the model's -- it must be stripped."""
    out = tools.dispatch("search_listings", {"include_inactive": True, "limit": 50}).text
    assert "thompson-st" not in out


def test_unknown_tool_name_is_reported_not_raised():
    assert "no such tool" in tools.dispatch("not_a_tool", {}).text


def test_bad_arguments_come_back_as_text_the_model_can_recover_from():
    out = tools.dispatch("search_listings", {"nonsense_argument": 1}).text
    assert "invalid arguments" in out


def test_tool_names_match_their_schemas():
    assert set(tools.TOOL_NAMES) == {s["name"] for s in tools.TOOL_SPECS}


# --- Semantic ranking (real model) ---------------------------------------------


@pytest.mark.slow
def test_semantic_query_reorders_within_the_filtered_set():
    """Ranking must never smuggle in a property the filters excluded."""
    res = search.search(listing_type="for_sale", max_price=2_000_000,
                        query="needs renovation, original condition", limit=10)
    assert res.listings
    assert all(r["price_min"] <= 2_000_000 for r in res.listings)
    assert res.listings[0]["id"] == "perry-st"   # the one described as needing work


@pytest.mark.slow
def test_semantic_query_cannot_override_the_budget():
    """The headline case: asking for a waterfront home on a small budget must not return one."""
    res = search.search(listing_type="for_sale", max_price=1_200_000,
                        query="waterfront home with a jetty and pool", limit=10)
    assert "wharf-rd" not in [r["id"] for r in res.listings]

"""Per-call shortlist — the properties actually put to the caller.

The scenario this exists for: the AI shows two properties, the conversation moves on, and
the caller says "can you repeat those?". Tool results do not survive the turn that fetched
them, so without this the AI has only its own sentence to work from and must either
re-search or invent.
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from agent import conversation, shortlist, tools

pytestmark = pytest.mark.gemini


@pytest.fixture(autouse=True)
def _clean():
    shortlist._shortlists.clear()
    yield
    shortlist._shortlists.clear()


# --- Recording -----------------------------------------------------------------


def test_shown_listings_are_recorded():
    shortlist.record_shown("c1", ["cameron-st", "darvall-st"])
    assert shortlist.discussed_ids("c1") == ["cameron-st", "darvall-st"]


def test_showing_the_same_listing_twice_does_not_duplicate():
    shortlist.record_shown("c1", ["cameron-st"])
    shortlist.record_shown("c1", ["cameron-st", "darvall-st"])
    assert shortlist.discussed_ids("c1") == ["cameron-st", "darvall-st"]


def test_calls_do_not_share_a_shortlist():
    shortlist.record_shown("c1", ["cameron-st"])
    shortlist.record_shown("c2", ["wharf-rd"])
    assert shortlist.discussed_ids("c1") == ["cameron-st"]
    assert shortlist.discussed_ids("c2") == ["wharf-rd"]


def test_order_is_preserved_so_the_second_one_means_something():
    shortlist.record_shown("c1", ["cameron-st", "darvall-st", "beattie-st"])
    assert shortlist.discussed_ids("c1")[1] == "darvall-st"


# --- Reactions -----------------------------------------------------------------


def test_rejection_is_recorded_with_a_reason():
    shortlist.record_shown("c1", ["cameron-st"])
    assert shortlist.set_status("c1", "cameron-st", shortlist.REJECTED, "no parking")
    assert shortlist.rejected_ids("c1") == ["cameron-st"]
    assert "no parking" in shortlist.context_block("c1")


def test_interest_is_recorded():
    shortlist.record_shown("c1", ["wharf-rd"])
    shortlist.set_status("c1", "wharf-rd", shortlist.INTERESTED)
    assert shortlist.interested_ids("c1") == ["wharf-rd"]


def test_cannot_react_to_a_property_never_shown():
    """Guards against the model inventing a conversation that didn't happen."""
    assert shortlist.set_status("c1", "cameron-st", shortlist.REJECTED) is False
    assert shortlist.rejected_ids("c1") == []


def test_a_rejected_listing_stays_visible_so_it_is_not_re_offered():
    shortlist.record_shown("c1", ["cameron-st"])
    shortlist.set_status("c1", "cameron-st", shortlist.REJECTED, "too small")
    assert "ruled out" in shortlist.context_block("c1")


# --- Trimming ------------------------------------------------------------------


def test_old_entries_are_trimmed():
    shortlist.record_shown("c1", [f"id{i}" for i in range(shortlist.MAX_TRACKED + 4)])
    assert len(shortlist.get("c1")) == shortlist.MAX_TRACKED


def test_trimming_never_drops_something_the_caller_reacted_to():
    shortlist.record_shown("c1", ["cameron-st"])
    shortlist.set_status("c1", "cameron-st", shortlist.INTERESTED)
    shortlist.record_shown("c1", [f"filler{i}" for i in range(shortlist.MAX_TRACKED + 4)])
    assert "cameron-st" in shortlist.discussed_ids("c1")


# --- Context block -------------------------------------------------------------


def test_context_block_is_empty_before_anything_is_shown():
    assert shortlist.context_block("c1") == ""


def test_context_block_names_the_properties_and_their_prices():
    shortlist.record_shown("c1", ["cameron-st"])
    block = shortlist.context_block("c1")
    assert "14 Cameron Street" in block and "$2.1m - $2.3m" in block


# --- Wired into the conversation ------------------------------------------------


def _fake_model(script):
    calls = {"n": 0}

    def _run(system, messages, tool_specs):
        i = calls["n"]
        calls["n"] += 1
        return script[i]
    return _run


def test_a_search_during_a_call_populates_the_shortlist():
    script = [
        ("", [{"id": "t1", "name": "search_listings",
               "input": {"suburb": "Balmain", "listing_type": "for_sale", "min_beds": 3}}]),
        ("We've got two in Balmain.", []),
    ]
    with patch("agent.llm.chat_with_tools", side_effect=_fake_model(script)):
        call_id, _ = conversation.start_call()
        conversation.handle_message(call_id, "3 bedroom in Balmain")

    assert shortlist.discussed_ids(call_id), "the search should have filled the shortlist"


def test_the_repeat_those_scenario():
    """The whole point: on a later turn the AI is handed what it already showed."""
    script = [
        ("", [{"id": "t1", "name": "search_listings",
               "input": {"suburb": "Balmain", "listing_type": "for_sale", "min_beds": 3}}]),
        ("We've got two in Balmain.", []),
        ("Sure -- Cameron Street and Darvall Street.", []),
    ]
    seen_on_second_turn = {}

    def _run(system, messages, tool_specs):
        i = len(seen_on_second_turn)
        seen_on_second_turn[i] = messages
        return script[i]

    with patch("agent.llm.chat_with_tools", side_effect=_run):
        call_id, _ = conversation.start_call()
        conversation.handle_message(call_id, "3 bedroom in Balmain")
        conversation.handle_message(call_id, "Sorry, can you repeat those?")

    # The final turn must carry the call notes, so no second search is needed.
    final = seen_on_second_turn[max(seen_on_second_turn)]
    notes = [m for m in final if "[Call notes]" in str(m.get("content", ""))]
    assert notes, "the shortlist should be injected into the next turn"
    assert "Cameron Street" in notes[0]["content"]


def test_call_shortlist_reports_what_happened():
    shortlist.record_shown("c1", ["cameron-st", "darvall-st"])
    shortlist.set_status("c1", "darvall-st", shortlist.REJECTED, "too small")
    out = conversation.call_shortlist("c1")
    assert out["discussed"] == ["cameron-st", "darvall-st"]
    assert out["rejected"] == ["darvall-st"]


# --- Tool layer ------------------------------------------------------------------


def test_interest_tool_records_a_rejection():
    shortlist.record_shown("c1", ["cameron-st"])
    out = tools.dispatch("update_listing_interest",
                         {"listing_id": "cameron-st", "status": "rejected", "note": "no parking"},
                         call_id="c1")
    assert "Recorded" in out.text
    assert shortlist.rejected_ids("c1") == ["cameron-st"]


def test_interest_tool_refuses_a_listing_never_shown():
    out = tools.dispatch("update_listing_interest",
                         {"listing_id": "wharf-rd", "status": "rejected"}, call_id="c1")
    assert "has not been shown" in out.text


def test_interest_tool_rejects_a_bad_status():
    shortlist.record_shown("c1", ["cameron-st"])
    out = tools.dispatch("update_listing_interest",
                         {"listing_id": "cameron-st", "status": "maybe"}, call_id="c1")
    assert "ERROR" in out.text


def test_search_tool_reports_the_ids_it_showed():
    out = tools.dispatch("search_listings", {"suburb": "Balmain", "listing_type": "for_sale"})
    assert out.listing_ids and all(isinstance(i, str) for i in out.listing_ids)


def test_lookup_tool_reports_the_id_it_showed():
    out = tools.dispatch("lookup_listing", {"address_or_street": "14 Cameron Street"})
    assert out.listing_ids == ["cameron-st"]


def test_a_failed_lookup_shows_nothing():
    out = tools.dispatch("lookup_listing", {"address_or_street": "99 Nowhere St"})
    assert out.listing_ids == []

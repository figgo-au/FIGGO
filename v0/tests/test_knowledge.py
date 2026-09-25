"""Agentic-3 (KAN-18) — company fundamentals knowledge base.

The retrieval accuracy suite is the important part. Vector search alone got 3 of 6 sample
questions wrong on this corpus -- "do I need a building inspection" returned the open-homes
entry, and "how much are your fees" returned landlord management fees to a seller. The fix
was a title keyword boost plus titles written in the words callers actually use, and these
tests exist so that accuracy cannot quietly regress.
"""

from __future__ import annotations

import pytest

from agent import tools
from crm import knowledge, search, vectors

pytestmark = pytest.mark.gemini


@pytest.fixture(autouse=True)
def _clean():
    vectors.reset_store()
    search.reset_knowledge_index()
    yield
    vectors.reset_store()
    search.reset_knowledge_index()


# --- Content -------------------------------------------------------------------


def test_every_entry_has_the_required_fields():
    for entry in knowledge.all_entries():
        assert entry["id"] and entry["title"] and entry["content"]
        assert entry["category"]


def test_entry_ids_are_unique():
    ids = [e["id"] for e in knowledge.all_entries()]
    assert len(ids) == len(set(ids))


def test_entries_are_paragraphs_not_one_liners():
    """KAN-16 finding: short documents separate weakly. Guard against bullet-point drift."""
    for entry in knowledge.all_entries():
        assert len(entry["content"]) > 200, f"{entry['id']} is too short to retrieve reliably"


def test_embedding_text_includes_the_title():
    entry = knowledge.get("commission-structure")
    assert entry["title"] in knowledge.embedding_text(entry)


# --- Retrieval accuracy ----------------------------------------------------------

# (expected entry, question a caller would actually ask)
RETRIEVAL_CASES = [
    ("commission-structure",     "what commission do you charge"),
    ("commission-structure",     "what percentage do you take"),
    ("commission-structure",     "how much do you charge to sell my house"),
    ("marketing-costs",          "what does the advertising cost"),
    ("sale-process-overview",    "how long does it take to sell"),
    ("appraisal-process",        "can someone tell me what my place is worth"),
    ("auction-vs-private-treaty", "should I go to auction"),
    ("pets-in-rentals",          "can I have a pet"),
    ("building-and-pest",        "do I need a building inspection"),
    ("making-an-offer",          "how do I make an offer"),
    ("cooling-off",              "is there a cooling off period"),
    ("property-management-fees", "what do you charge to manage my investment property"),
    ("rental-application",       "what do I need to apply for a rental"),
    ("areas-covered",            "which suburbs do you work in"),
]


@pytest.mark.slow
@pytest.mark.parametrize("expected,question", RETRIEVAL_CASES)
def test_retrieval_returns_the_right_entry_first(expected, question):
    results = search.search_knowledge(question, limit=3)
    assert results, f"nothing returned for {question!r}"
    assert results[0]["id"] == expected, (
        f"{question!r} returned {results[0]['id']!r}, expected {expected!r}"
    )


@pytest.mark.slow
def test_a_seller_asking_about_fees_does_not_get_landlord_fees():
    """A specific regression: this pair was measurably confused before the title boost."""
    top = search.search_knowledge("how much do you charge to sell my house", limit=1)
    assert top[0]["id"] == "commission-structure"


@pytest.mark.slow
def test_an_unrelated_question_returns_nothing_rather_than_a_weak_match():
    """Returning a near-miss is worse than nothing -- the model would answer from it."""
    assert search.search_knowledge("what is the capital of France", limit=3) == []


# --- Keyword boost --------------------------------------------------------------


def test_title_overlap_scores_shared_words():
    entry = {"title": "Building and pest inspections"}
    assert search._title_overlap("do I need a building inspection", entry) > 0
    assert search._title_overlap("what is the weather", entry) == 0


def test_stopwords_do_not_count_as_overlap():
    entry = {"title": "How to make an offer"}
    # "what do I" is all stopwords, so overlap should come only from "offer"
    assert search._title_overlap("what do I offer", entry) == 1.0


# --- Tool layer ------------------------------------------------------------------


@pytest.mark.slow
def test_company_info_tool_answers_a_fee_question():
    out = tools.dispatch("search_company_info", {"question": "what commission do you charge"})
    assert "1.8%" in out.text and "2.2%" in out.text


@pytest.mark.slow
def test_company_info_tool_defers_when_it_has_no_answer():
    out = tools.dispatch("search_company_info", {"question": "what is the capital of France"})
    assert "NO MATCH" in out.text
    assert "Do not improvise" in out.text


@pytest.mark.slow
def test_company_info_tool_returns_no_listing_ids():
    """Knowledge entries are not properties and must not land in the call shortlist."""
    out = tools.dispatch("search_company_info", {"question": "what commission do you charge"})
    assert out.listing_ids == []


def test_company_info_is_registered():
    assert "search_company_info" in tools.TOOL_NAMES


# --- Prompt boundary --------------------------------------------------------------


def test_critical_facts_stay_in_the_prompt_not_the_knowledge_base():
    """Hours, address and phone must never depend on a retrieval succeeding."""
    from agent.context_pack import SYSTEM_PROMPT

    assert "(02) 9555 8100" in SYSTEM_PROMPT
    assert "12 Darling Street" in SYSTEM_PROMPT
    assert "Mon-Fri" in SYSTEM_PROMPT


def test_prompt_carries_the_fee_caveat_rule():
    from agent.context_pack import SYSTEM_PROMPT

    assert "confirmed in writing" in SYSTEM_PROMPT

"""copy_rules.py: the plain-code checks on AI-written listing copy. No model, no fakes."""

from __future__ import annotations

import pytest

import copy_rules

SOURCE = "House Blend. From $18 / 250 g. Roasted weekly. 100% Arabica. Price 2.1-2.3m"


def test_numbers_the_owner_gave_are_fine():
    assert copy_rules.problems("Only $18 for a 250 g bag of 100% Arabica.", SOURCE) == []


def test_a_multiplied_or_ranged_figure_the_owner_gave_is_fine():
    assert copy_rules.problems("Offers around $2.1m to $2,300,000.", SOURCE) == []


@pytest.mark.parametrize("copy, invented", [
    ("Now just $15.", "15"),
    ("Made with 12 secret spices.", "12"),
    ("Lasts 30 days.", "30"),
    ("Save 20% this week.", "20"),
    ("Over 1,000 happy customers.", "1,000"),
])
def test_an_invented_number_is_caught(copy, invented):
    found = copy_rules.problems(copy, SOURCE)
    assert any(invented in p for p in found), found


@pytest.mark.parametrize("copy", [
    "Guaranteed to impress.", "The best in Australia.", "Cures headaches.",
    "Hurry, while stocks last!", "Clinically proven blend.", "The cheapest around.",
])
def test_a_claim_australian_consumer_law_forbids_is_caught(copy):
    assert copy_rules.problems(copy, SOURCE), copy


def test_banned_words_inside_other_words_are_fine():
    # "secure", "procured" and "curated" contain "cure" but aren't the word "cure".
    assert copy_rules.banned_claims("A secure, procured, curated blend.") == []


def test_plain_good_copy_passes():
    copy = ("A smooth, chocolatey everyday blend, roasted weekly in small batches. "
            "Perfect for home brewers who want a reliable morning cup.")
    assert copy_rules.problems(copy, SOURCE) == []

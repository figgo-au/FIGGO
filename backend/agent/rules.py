"""Checks on what the agent saves, enforced in code.

The system prompt asks the model for the same things, but a model can slip; these can't.
Australian Consumer Law forbids misleading claims, and an offer the owner never made would
be one, so:

    figures_not_given   every figure in an offer must be one the owner gave: typed in this
                        conversation, or in the product's own details
    claims_in           words that promise what FIGGO can't check ("guaranteed", "best in
                        Australia", "clinically proven"...) are refused outright

Both are deliberately simple and strict. A refusal goes back to the model, which asks the
owner or rewords; it never reaches the owner as an error.
"""

from __future__ import annotations

import re

# A figure: 20, 20%, $19.95, 1,000. Compared without commas, so "1,000" and "1000" match.
_FIGURE = re.compile(r"\d+(?:[.,]\d+)*")

# Claims FIGGO can't check, with what to call them when refusing.
_CLAIMS = [
    (re.compile(r"\bguarantee[ds]?\b", re.I), "a guarantee"),
    (re.compile(r"\brisk[- ]free\b", re.I), "\"risk-free\""),
    (re.compile(r"\bbest\b[\w' ]{0,20}\b(?:australia|aussie|world|town|city|market)\b", re.I),
     "a \"best in...\" claim"),
    (re.compile(r"(?:#\s?1\b|\bnumber one\b|\bno\.? ?1\b)", re.I), "a \"number one\" claim"),
    (re.compile(r"\b(?:cheapest|lowest prices?)\b", re.I), "a \"cheapest\" claim"),
    (re.compile(r"\bclinically\b|\bdoctor[- ]recommended\b|\bscientifically proven\b", re.I),
     "a medical or scientific claim"),
    (re.compile(r"\bcures?\b|\bheals?\b", re.I), "a health claim"),
    (re.compile(r"\baward[- ]winning\b", re.I), "an award"),
]


def _figures(text: str) -> list[str]:
    return [f.replace(",", "") for f in _FIGURE.findall(text or "")]


def figures_not_given(text: str, given: str) -> list[str]:
    """The figures in `text` that don't appear in `given` (what the owner wrote), in order,
    each once."""
    known = set(_figures(given))
    missing: list[str] = []
    for figure in _figures(text):
        if figure not in known and figure not in missing:
            missing.append(figure)
    return missing


def claims_in(text: str) -> list[str]:
    """The kinds of unchecked claim in `text`, each once."""
    return [name for pattern, name in _CLAIMS if pattern.search(text or "")]

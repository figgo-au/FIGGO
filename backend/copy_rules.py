"""Checks AI-written copy must pass before an owner even sees it (FIGG-11, scenario 3:
"must not introduce unsupported claims, incorrect prices, or fabricated product features").

Plain code, not a model: fast, free, and the same answer every time. Carried over from the
old branch's campaigns/rules.py (source_numbers, unverified_figures, the banned claims),
with two changes for products:
- Every number is checked, not only prices and percentages: "made with 12 herbs" or
  "lasts 30 days" is an invented feature if the owner never said it.
- The banned claims add the ones general retail risks under Australian Consumer Law
  ("best in Australia", "cures", "while stocks last"), beside the original ones.
"""

from __future__ import annotations

import re

# Claims that create legal exposure under Australian Consumer Law (misleading conduct,
# unsupported superlatives, health claims, made-up urgency). Matched as whole phrases,
# ignoring case.
BANNED_CLAIMS: dict[str, str] = {
    "guarantee": "no guarantees",
    "guaranteed": "no guarantees",
    "risk-free": "no 'risk-free' claims",
    "risk free": "no 'risk-free' claims",
    "can't lose": "no 'can't lose' claims",
    "sure thing": "no certainty claims",
    "best in australia": "no unsupported 'best' claims",
    "best in the world": "no unsupported 'best' claims",
    "number one": "no unsupported 'number one' claims",
    "cheapest": "no 'cheapest' claims",
    "lowest price": "no 'lowest price' claims",
    "clinically proven": "no 'clinically proven' claims",
    "scientifically proven": "no 'scientifically proven' claims",
    "cure": "no health cure claims",
    "cures": "no health cure claims",
    "miracle": "no miracle claims",
    "won't last": "no made-up urgency",
    "while stocks last": "no made-up urgency",
    "limited time": "no made-up urgency",
    "hurry": "no made-up urgency",
    "act now": "no made-up urgency",
    "will increase in value": "no predictions of growth",
}

_MULT = {"k": 1e3, "m": 1e6, "million": 1e6, "b": 1e9, "bn": 1e9, "billion": 1e9}
_NUM = r"\d[\d,]*(?:\.\d+)?"
_ANY_NUM = re.compile(r"(" + _NUM + r")\s*(k|m|million|bn|b|billion)?\b", re.I)
_RANGE = re.compile(r"(" + _NUM + r")\s*(?:-|–|—|to)\s*\$?(" + _NUM + r")\s*(k|m|million|bn|b|billion)\b", re.I)


def _to_float(raw: str) -> float:
    return float(raw.replace(",", ""))


def source_numbers(text: str) -> set[float]:
    """Every number the owner actually gave us.

    Generous on purpose: the bare number and its multiplied value both count, so an owner
    writing "2.1-2.3m" makes "$2.1m" and "$2,100,000" acceptable in the copy.
    """
    found: set[float] = set()
    for raw, mult in _ANY_NUM.findall(text):
        n = _to_float(raw)
        found.add(n)
        if mult:
            found.add(n * _MULT[mult.lower()])
    for a, b, mult in _RANGE.findall(text):           # "2.1-2.3m": the m applies to both
        for raw in (a, b):
            found.add(_to_float(raw) * _MULT[mult.lower()])
    return found


def unverified_figures(copy: str, supplied: set[float]) -> list[str]:
    """Numbers in the copy (prices, percentages, counts, sizes) the owner never gave us."""
    bad = []
    for raw, mult in _ANY_NUM.findall(copy):
        n = _to_float(raw)
        value = n * _MULT[mult.lower()] if mult else n
        if n not in supplied and value not in supplied:
            bad.append(f"{raw}{mult or ''}")
    return bad


def banned_claims(copy: str) -> list[str]:
    low = copy.lower()
    return [f"“{phrase}” ({why})" for phrase, why in BANNED_CLAIMS.items()
            if re.search(r"(?<![a-z])" + re.escape(phrase) + r"(?![a-z])", low)]


# Words the AI says to the owner rather than to shoppers ("If you can share what the
# product is, I can turn it into a clear listing"). Copy shows these as they are, so a
# listing or a post could go out asking the shopper for details: never let one through.
_TO_THE_OWNER = re.compile(
    r"\b(if you (can|could) (share|provide|tell|send|add|let)|please (share|provide|tell|send|add|let)"
    r"|let me know|could you (share|provide|tell|send|add)|can you (share|provide|tell|send|add)"
    r"|i can (turn|write|make|create|help)|i('d| would) (need|be happy|love)|i (need|don't have|do not have)"
    r"|(more|additional|further) (details|information|info) (about|on|would|to|so|is|are)"
    r"|as an ai|placeholder|insert (the|your|product)"
    r"|catalogue listing|(clear|better|good|helpful) listing|(this|the) listing|your (catalogue|listing|shop|store|range)"
    r"|(the )?product name only|only the product name|(not|aren't|isn't|weren't|wasn't) (specified|provided|given|known|mentioned)"
    r"|to go on|details (are|were) (limited|not)|based on (the (product )?name|the (details|information|facts)|what (you|we|was|is))|(details|information|info) (provided|given|available|supplied)"
    r"|(no|without) (extra |more |further |additional |other )?(details|information)|is presented as)\b"
    r"|\[[^\]]*\]|\{[^}]*\}",
    re.I)


def talks_to_the_owner(copy: str) -> list[str]:
    """Bits of the copy that speak to the owner (asking for details, saying what the AI
    could do, placeholders) instead of describing the product."""
    return sorted({m.group(0) for m in _TO_THE_OWNER.finditer(copy)})


def problems(copy: str, source: str) -> list[str]:
    """Everything wrong with `copy`, given everything the owner wrote (`source`)."""
    found = [f"the number {n}, which you didn't give" for n in unverified_figures(copy, source_numbers(source))]
    found += [f"the claim {c}" for c in banned_claims(copy)]
    return found

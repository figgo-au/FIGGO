"""Phone numbers as one canonical string (E.164), so the same person is the same contact
whether they typed "0412 345 678", "+61 412 345 678" or "(04) 1234-5678".

Australian-first: a local number is read as Australian. Anything already in international
form (+CC...) passes through. Not a full numbering-plan validator -- just enough that two
spellings of one number dedupe, and junk is refused rather than stored.
"""

from __future__ import annotations

import re


def to_e164(raw: str | None, default_country: str = "61") -> str | None:
    """Canonical +<digits>, or None when there is no usable number in `raw`."""
    if not raw:
        return None
    text = raw.strip()
    plus = text.startswith("+") or text.startswith("00")
    digits = re.sub(r"\D", "", text)
    if text.startswith("00"):
        digits = digits[2:]
    if not digits:
        return None
    if plus:
        number = digits
    elif digits.startswith(default_country) and len(digits) >= 11:
        number = digits                                  # "61412345678" without the plus
    elif digits.startswith("0"):
        number = default_country + digits[1:]            # "0412 345 678" -> 61412345678
    elif len(digits) == 9 and default_country == "61":
        number = default_country + digits                # "412345678": trunk 0 dropped
    else:
        return None
    if not 8 <= len(number) <= 15:
        return None
    if number.startswith("61") and len(number) != 11:
        return None                                      # AU numbers are 9 digits after +61
    return "+" + number


def display(e164: str | None) -> str:
    """Friendly AU formatting for the UI: +61412345678 -> 0412 345 678."""
    if not e164:
        return ""
    if e164.startswith("+61") and len(e164) == 12:
        local = "0" + e164[3:]
        if local.startswith("04"):
            return f"{local[:4]} {local[4:7]} {local[7:]}"
        return f"({local[:2]}) {local[2:6]} {local[6:]}"
    return e164

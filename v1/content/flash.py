"""Flash offers: a same-week discount push, outside the regular content calendar.

The owner fills in a short form -- what's on, the exact terms, when it ends, where to post,
how to claim -- and the same campaign agent writes it, with a system-written brief (the
pattern the first-two-weeks baseline already uses). The owner's terms are quoted into the
brief, which is what lets rules.py accept the figures in them: no price or percentage
appears that the owner didn't type. Urgency comes only from the real end date.

Flash posts sit on top of the planned calendar (campaigns/slots.py): they may share a day
with a regular post, never with another flash post, and they move nothing.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta

PLATFORM_WORDS = {"instagram": "Instagram", "facebook": "Facebook", "google_business": "Google Business Profile"}
MAX_DAYS = 7


@dataclass
class FlashForm:
    offer: str              # "Spring colour special"
    terms: str              # "20% off all colour services, Mon-Fri" -- the owner's exact words
    ends_on: date           # the last day it runs
    platforms: list[str]
    how_to_claim: str = ""  # "Mention FLASH20 when you book"


def validate(form: FlashForm, today: date) -> list[str]:
    problems = []
    if len(form.offer.strip()) < 3:
        problems.append("Give the offer a short name.")
    if len(form.terms.strip()) < 5:
        problems.append("Write the exact terms customers get (e.g. '20% off colour services until Sunday').")
    if form.ends_on < today:
        problems.append("The end date has already passed.")
    elif (form.ends_on - today).days + 1 > MAX_DAYS:
        problems.append(f"A flash offer runs for a week at most; pick an end date by {(today + timedelta(days=MAX_DAYS - 1)).strftime('%A %d %B')}.")
    bad = [p for p in form.platforms if p not in PLATFORM_WORDS]
    if bad or not form.platforms:
        problems.append("Choose at least one of Instagram, Facebook or Google Business Profile.")
    return problems


def days(form: FlashForm, today: date) -> int:
    return (form.ends_on - today).days + 1


def brief(form: FlashForm, today: date) -> str:
    n = days(form, today)
    where = ", ".join(PLATFORM_WORDS[p] for p in form.platforms)
    end = form.ends_on.strftime("%A %d %B").replace(" 0", " ")
    claim = form.how_to_claim.strip()
    return (
        f"FLASH OFFER. A short, same-week promotion that runs alongside the regular calendar.\n"
        f"Offer: {form.offer.strip()}\n"
        f"Exact terms, from the owner (quote them word for word; never change, round or add a number): "
        f"{form.terms.strip()}\n"
        f"Runs until: {end}.\n"
        + (f"How to claim: {claim}\n" if claim else "")
        + f"Write a {n}-day promotion campaign (campaign_type promotion), one post a day starting today, "
        f"on {where} only. Every post states the offer and that it ends {end}. The only urgency is that real "
        f"end date: no 'won't last', no invented scarcity, no figures beyond the terms above. "
        f"Vary the angle each day (what it is, who it's for, a reminder, last chance on the final day). "
        f"Don't ask questions; save the campaign."
    )

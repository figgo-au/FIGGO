"""Turning what a new owner tells us into a `businesses` row.

Everything here is asked once, at signup, and then feeds two things: the profile the
campaign agent writes from, and the starter campaigns we offer an owner who has not asked
for anything yet. So the questions are chosen for what a copywriter would need to know,
not for what a database would like to store.

Only four answers are required -- name, what they do, suburb, state. Every other field
improves the writing but must not block someone from getting in, because an onboarding
form with fourteen required fields is an onboarding form people abandon.
"""

from __future__ import annotations

import re
import uuid
from typing import Literal

from pydantic import BaseModel, Field, field_validator

# The state answers the timezone, so we never ask for it. Getting this wrong means posting
# at the wrong hour, which is the one thing the product exists to get right.
STATE_TIMEZONES = {
    "NSW": "Australia/Sydney",
    "ACT": "Australia/Sydney",
    "VIC": "Australia/Melbourne",
    "QLD": "Australia/Brisbane",
    "SA": "Australia/Adelaide",
    "WA": "Australia/Perth",
    "TAS": "Australia/Hobart",
    "NT": "Australia/Darwin",
}
# Known gap: far-west NSW (Broken Hill) runs on Adelaide time, and Eucla in WA has its own
# offset. Both are rare enough to fix by hand if a customer ever turns up there.

INDUSTRIES = ("real_estate", "cafe", "restaurant", "trades", "beauty", "fitness",
              "retail", "professional", "other")


class OnboardingIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    industry: str
    suburb: str = Field(min_length=1, max_length=80)
    state: str
    areas_served: list[str] = Field(default_factory=list, max_length=20)
    phone: str | None = Field(default=None, max_length=40)
    website: str | None = Field(default=None, max_length=200)
    instagram_handle: str | None = Field(default=None, max_length=60)
    team: list[dict] = Field(default_factory=list, max_length=20)
    brand_voice: str | None = Field(default=None, max_length=2000)
    avoid: list[str] = Field(default_factory=list, max_length=20)
    # "date" (a future start) isn't offered: rules.py requires every campaign's first post
    # to be dated today (or tomorrow after 10pm local) -- a deliberate freshness rule, not
    # an oversight, and changing it is a separate, shared-file decision, not this ticket's.
    start_posting: Literal["today", "manual"] = "today"

    @field_validator("state")
    @classmethod
    def known_state(cls, value: str) -> str:
        value = value.strip().upper()
        if value not in STATE_TIMEZONES:
            raise ValueError(f"state must be one of {', '.join(STATE_TIMEZONES)}")
        return value

    @field_validator("industry")
    @classmethod
    def known_industry(cls, value: str) -> str:
        value = value.strip().lower()
        if value not in INDUSTRIES:
            raise ValueError(f"industry must be one of {', '.join(INDUSTRIES)}")
        return value

    @field_validator("instagram_handle")
    @classmethod
    def bare_handle(cls, value: str | None) -> str | None:
        """Owners type it both ways, and a URL or a stray @ breaks the publisher lookup."""
        if not value:
            return None
        handle = value.strip().rstrip("/").split("/")[-1].lstrip("@")
        return f"@{handle}" if handle else None


def slug(name: str) -> str:
    """A readable id with a random tail.

    Readable because these ids show up in logs and support conversations, and random
    because two businesses are genuinely allowed to be called Bella's Cafe.
    """
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "business"
    return f"{base}-{uuid.uuid4().hex[:6]}"


def to_profile(data: OnboardingIn) -> dict:
    """The `businesses` row, ready for `pg_store.ensure_business`."""
    return {
        "id": slug(data.name),
        "name": data.name.strip(),
        "industry": data.industry,
        "suburb": data.suburb.strip(),
        "state": data.state,
        "country": "Australia",
        "timezone": STATE_TIMEZONES[data.state],
        # An owner who names no service areas serves their own suburb.
        "areas_served": [a.strip() for a in data.areas_served if a.strip()]
                        or [data.suburb.strip()],
        "phone": data.phone,
        "website": data.website,
        "instagram_handle": data.instagram_handle,
        "team": data.team,
        "brand_voice": data.brand_voice,
        "avoid": data.avoid,
        "is_demo": False,
    }

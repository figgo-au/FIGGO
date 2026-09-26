"""The business the agent is writing for.

⚠ DEMO DATA — TEMPORARY. There is no onboarding or RAG yet, so every campaign is written
for this one fictional agency. Delete DEMO_BUSINESS and read the real customer record here
once onboarding exists. Nothing else should need to change: callers only use get_profile().
"""

from __future__ import annotations

DEMO_BUSINESS = {
    "id": "demo-wren-co",
    "is_demo": True,
    "name": "Wren & Co Property",
    "industry": "real_estate",
    "suburb": "Balmain",
    "state": "NSW",
    "country": "Australia",
    "timezone": "Australia/Sydney",
    "areas_served": ["Balmain", "Birchgrove", "Rozelle", "Lilyfield", "Leichhardt", "Annandale"],
    "phone": "(02) 9555 8100",
    "website": "wrenandco.example.com.au",
    "instagram_handle": "@caretide123",
    "team": [
        {"name": "Sophie Wren", "role": "Principal & Selling Agent"},
        {"name": "Daniel Nguyen", "role": "Sales Agent"},
        {"name": "Maggie O'Brien", "role": "Property Manager"},
    ],
    "brand_voice": (
        "Warm, local and understated. Knows the Inner West street by street. Confident "
        "without hype: no 'stunning', 'breathtaking' or exclamation marks. Short sentences. "
        "Sounds like a neighbour who happens to be very good at real estate."
    ),
    "avoid": [
        "Superlatives and hype words",
        "Pressure tactics and fake urgency ('won't last!')",
        "Emojis beyond one per post",
    ],
}


def current_business_id() -> str:
    """The business this request belongs to.

    ⚠ TEMPORARY. Always the demo business until auth exists, at which point this reads
    the authenticated user's business from the request instead. Everything downstream --
    the store's tenant scoping especially -- already routes through here, so auth only
    has to change this one function.
    """
    return DEMO_BUSINESS["id"]


def get_profile(business_id: str | None = None) -> dict:
    """The profile for `business_id`. Always the demo agency until onboarding exists."""
    return DEMO_BUSINESS


def profile_text(profile: dict) -> str:
    """The profile as the agent reads it."""
    team = "; ".join(f"{m['name']} ({m['role']})" for m in profile["team"])
    return (
        f"{'[DEMO BUSINESS] ' if profile.get('is_demo') else ''}{profile['name']}\n"
        f"Industry: real estate agency, {profile['suburb']} {profile['state']}, {profile['country']}\n"
        f"Areas served: {', '.join(profile['areas_served'])}\n"
        f"Team: {team}\n"
        f"Phone: {profile['phone']} | Website: {profile['website']} | Instagram: {profile['instagram_handle']}\n"
        f"Timezone: {profile['timezone']}\n"
        f"Brand voice: {profile['brand_voice']}\n"
        f"Avoid: {'; '.join(profile['avoid'])}"
    )

"""The business the agent is writing for, and which business a request belongs to.

Real profiles come from the `businesses` table. DEMO_BUSINESS remains as the fallback for
a checkout with no database -- the tests and Nikhil's local dev loop both run that way --
and as the sample agency the demo account shows.

`current_business_id()` is the one place the tenant is decided. Read its docstring before
changing it: it raises where a friendlier function would return a default, and that is the
whole point.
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
    # Demo bypasses onboarding entirely (see app.py), so the first-two-weeks
    # auto-generator never applies to it -- explicit here rather than left to .get()
    # defaults, since the whole point of this field is being checked before that endpoint runs.
    "baseline_generated_at": None,
}


def current_business_id() -> str:
    """The business this request belongs to.

    The single place the tenant is decided. Everything that reads or writes customer data
    routes through here via `store.get_store()`.

    It raises rather than guessing. A function like this returning None or a default would
    hand back an unscoped store, and an unscoped store shows one customer another
    customer's content -- so there is deliberately no fallback once auth is on.
    """
    import auth

    if not auth.is_enabled():
        return DEMO_BUSINESS["id"]          # local development, no Supabase configured

    identity = auth.current_identity()
    if identity is None:
        raise RuntimeError(
            "no authenticated identity on this request. Either it bypassed "
            "auth.require_session, or it is background work that should be using "
            "store.worker_store() instead.")
    if identity.business_id is None:
        raise RuntimeError(f"user {identity.user_id} has not finished onboarding")
    return identity.business_id


def get_profile(business_id: str | None = None) -> dict:
    """The profile the agent writes for, read from Postgres once there is one to read.

    Falls back to the demo agency only when there is no database at all, which is how
    the tests and a bare local checkout run.
    """
    import db

    if not db.is_enabled():
        return DEMO_BUSINESS

    business_id = business_id or current_business_id()
    if business_id == DEMO_BUSINESS["id"]:
        return DEMO_BUSINESS

    with db.connect() as conn, conn.cursor() as cur:
        cur.execute(
            "SELECT id, name, industry, suburb, state, country, timezone, areas_served,"
            " phone, website, instagram_handle, team, brand_voice, avoid, is_demo,"
            " baseline_generated_at"
            " FROM businesses WHERE id = %s", (business_id,))
        row = cur.fetchone()
    if row is None:
        raise KeyError(f"no such business: {business_id}")

    columns = ("id", "name", "industry", "suburb", "state", "country", "timezone",
               "areas_served", "phone", "website", "instagram_handle", "team",
               "brand_voice", "avoid", "is_demo", "baseline_generated_at")
    profile = dict(zip(columns, row))
    if profile["baseline_generated_at"] is not None:
        profile["baseline_generated_at"] = profile["baseline_generated_at"].isoformat()
    return profile


INDUSTRY_LABELS = {
    "real_estate": "real estate agency",
    "cafe": "cafe",
    "restaurant": "restaurant",
    "trades": "trade business",
    "beauty": "salon",
    "fitness": "gym or studio",
    "retail": "retail shop",
    "professional": "professional services firm",
    "other": "small business",      # never the literal "other": "a other in Hobart"
}


def industry_label(industry: str | None) -> str:
    """A phrase the model can read. Unknown values pass through, rather than vanishing."""
    if not industry:
        return "small business"
    return INDUSTRY_LABELS.get(industry, industry.replace("_", " "))


def profile_text(profile: dict) -> str:
    """The profile as the agent reads it.

    Every field is optional except the name: a row that came out of onboarding may have
    gaps, and a missing phone number must not crash campaign generation. Empty lines are
    dropped rather than sent as "Phone: None", which the model would happily write into a
    caption.
    """
    lines = [f"{'[DEMO BUSINESS] ' if profile.get('is_demo') else ''}{profile['name']}"]

    place = " ".join(p for p in (profile.get("suburb"), profile.get("state")) if p)
    where = ", ".join(p for p in (place, profile.get("country")) if p)
    lines.append(f"Industry: {industry_label(profile.get('industry'))}"
                 + (f", {where}" if where else ""))

    if profile.get("areas_served"):
        lines.append(f"Areas served: {', '.join(profile['areas_served'])}")
    if profile.get("team"):
        lines.append("Team: " + "; ".join(
            f"{m['name']} ({m['role']})" for m in profile["team"]))

    contact = " | ".join(f"{label}: {profile[key]}" for label, key in
                         (("Phone", "phone"), ("Website", "website"),
                          ("Instagram", "instagram_handle")) if profile.get(key))
    if contact:
        lines.append(contact)

    lines.append(f"Timezone: {profile.get('timezone', 'Australia/Sydney')}")
    if profile.get("brand_voice"):
        lines.append(f"Brand voice: {profile['brand_voice']}")
    if profile.get("avoid"):
        lines.append(f"Avoid: {'; '.join(profile['avoid'])}")
    return "\n".join(lines)

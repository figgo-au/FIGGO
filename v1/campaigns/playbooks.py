"""What a good campaign looks like, per campaign type.

The agent picks one of these based on what the customer asked for. Adding a campaign type
means adding an entry here. Nothing else changes: the schema enum and the system prompt are
both built from this dict.

Each playbook describes a shape, not a script. The agent should adapt it to what the
customer actually said, not fill in a template.
"""

from __future__ import annotations

PLAYBOOKS: dict[str, dict] = {
    "new_listing": {
        "label": "New listing",
        "arc": (
            "Announce (just listed, hero image, key facts) -> best feature -> lifestyle / "
            "neighbourhood -> open home reminder -> a second feature or the agent's take -> "
            "open home day -> recap and next step."
        ),
        "must": "Address, the price guide exactly as given, open home times if given, a clear call to action.",
    },
    "price_reduction": {
        "label": "Price adjustment",
        "arc": (
            "Lead with the new price guide as news -> why it's worth a second look -> "
            "features re-told for the new buyer pool -> urgency grounded in real dates "
            "(next open home), never manufactured."
        ),
        "must": "The new guide exactly as given. Never the old price, unless the customer supplied both.",
    },
    "market_update": {
        "label": "Market update",
        "arc": (
            "What's happening, in the customer's own figures -> what it means for sellers -> "
            "what it means for buyers -> an invitation (appraisal / chat) -> a local proof point."
        ),
        "must": "Only market figures the customer gave you. If they gave none, write without numbers.",
    },
    "investment_project": {
        "label": "Investment / new project",
        "arc": (
            "Introduce the project -> location and amenity -> the product (layouts, "
            "finishes) -> who it suits -> register interest / display suite."
        ),
        "must": (
            "No guaranteed returns, yields, growth or rental figures. Any render must be "
            "labelled 'artist's impression'."
        ),
    },
    "open_home": {
        "label": "Open home push",
        "arc": "Save the date -> reasons to come -> what you'll see -> day-before reminder -> today.",
        "must": "Exact open home day, date and time as given.",
    },
    "just_sold": {
        "label": "Just sold",
        "arc": (
            "The result as news -> the story of the campaign -> what it signals for "
            "neighbours -> invitation to talk about selling."
        ),
        "must": "Only the result the customer gave. Never invent a sale price, days on market or buyer count.",
    },
    "promotion": {
        "label": "Offer / promotion",
        "arc": "Announce the offer -> who it's for -> how it works -> reminder -> deadline.",
        "must": "The offer's exact terms and end date as given. Nothing implied beyond them.",
    },
    "general": {
        "label": "General brand campaign",
        "arc": "Mix of local knowledge, team, results and invitations. Varied, never repetitive.",
        "must": "A clear reason for each post to exist.",
    },
}

CAMPAIGN_TYPES: list[str] = list(PLAYBOOKS)

# Campaign types that depict an actual property. An AI-generated image standing in for one
# is misleading, not a style choice -- the same reason the text-writing prompt already says
# "prefer the customer's own photos... never to depict a real property". investment_project
# is deliberately not here: its own `must` already allows an AI render, on the condition
# it's labelled "artist's impression", which is the established exception, not a gap.
REQUIRES_REAL_PHOTO: frozenset[str] = frozenset({
    "new_listing", "price_reduction", "open_home", "just_sold",
})


def playbooks_text() -> str:
    return "\n".join(
        f"- {key} ({p['label']}): {p['arc']} MUST: {p['must']}" for key, p in PLAYBOOKS.items()
    )

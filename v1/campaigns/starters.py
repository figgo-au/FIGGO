"""Ready-made campaign briefs for an owner who has not asked for anything yet.

A new customer finishes onboarding and lands on an empty board. An empty board is the worst
first impression this product can make, so we offer campaigns built from what onboarding
already told us.

**A starter is a brief, not a campaign.** Clicking one sends its text through the same
`/api/chat` path a typed request takes, so the agent, the rules, the store and the
scheduler are all exactly the code already tested. Nothing here writes a post.

Two things every brief has to do, both learned from how the agent behaves:

* **Be self-sufficient.** The agent asks a clarifying question and stops when a brief is
  missing something essential, which would leave a new customer staring at a question
  instead of a campaign. So each brief states that there is no specific offer or event and
  tells the agent to work from the business itself.
* **Forbid invented facts.** We know nothing about their prices, discounts or results, and
  `rules.py` rejects a campaign containing a figure the customer did not supply. Saying so
  in the brief means the agent writes without numbers rather than resubmitting until it
  gives up.

Deterministic on purpose: free, instant, and it cannot fail at the most fragile moment in
the product. The real tailoring happens when the owner picks one and the agent writes it.
"""

from __future__ import annotations

from business.profile import industry_label

# No specific offer, event, price or result is ever assumed -- we do not know any of them.
_NO_FACTS = ("There is no specific offer, event or price to promote, so build it from the "
             "business itself. Do not invent prices, discounts, percentages, results or "
             "figures of any kind.")

# Three per industry. The first introduces the business, because that is the campaign that
# makes sense for someone who has never posted. Fields come from _context() below.
_SETS: dict[str, list[dict]] = {
    "real_estate": [
        {"key": "introduce",
         "title": "Introduce {name} to {suburb}",
         "why": "The campaign that makes sense first: who you are and why sellers should call you.",
         "brief": "Create a {days}-day campaign introducing {name} to owners and buyers in {where}. "
                  "Cover how well we know these streets, how we work with sellers, and how to "
                  "get in touch. " + _NO_FACTS},
        {"key": "appraisals",
         "title": "Reach owners thinking about selling",
         "why": "Speaks to the people most likely to become your next listing.",
         "brief": "Create a {days}-day campaign aimed at owners in {where} who have been wondering "
                  "what their home is worth, inviting them to ask us for an appraisal. " + _NO_FACTS},
        {"key": "local_knowledge",
         "title": "What we know about {suburb}",
         "why": "Local knowledge is the one thing a portal cannot copy.",
         "brief": "Create a {days}-day campaign showing how well we know {suburb} and the areas "
                  "around it — the streets, the schools, who buys here and why. Position us as "
                  "the agency that actually lives here. " + _NO_FACTS},
    ],
    "cafe": [
        {"key": "introduce",
         "title": "Introduce {name} to {suburb}",
         "why": "Most people nearby still do not know you exist.",
         "brief": "Create a {days}-day campaign introducing {name}, a cafe in {suburb}, to people "
                  "nearby. Cover what we serve, what the place feels like and why people come "
                  "back. " + _NO_FACTS},
        {"key": "quiet_mornings",
         "title": "Fill the quiet hours",
         "why": "Turns your slowest shifts into the ones worth posting about.",
         "brief": "Create a {days}-day campaign encouraging people in {where} to visit {name} "
                  "during quieter weekday mornings, when there is no queue and there are "
                  "tables free. " + _NO_FACTS},
        {"key": "behind_counter",
         "title": "Behind the counter",
         "why": "People follow cafes for the people in them, not the menu.",
         "brief": "Create a {days}-day campaign about the people and the craft behind {name} — how "
                  "the coffee is made, who makes it, what we care about. " + _NO_FACTS},
    ],
    "restaurant": [
        {"key": "introduce",
         "title": "Introduce {name} to {suburb}",
         "why": "The first campaign for a room people have not booked yet.",
         "brief": "Create a {days}-day campaign introducing {name}, a restaurant in {suburb}, to "
                  "people nearby. Cover the food, the room and the occasions it suits. " + _NO_FACTS},
        {"key": "midweek",
         "title": "Fill midweek tables",
         "why": "Weekends look after themselves; Tuesday to Thursday is where the money is.",
         "brief": "Create a {days}-day campaign encouraging people in {where} to book {name} "
                  "midweek rather than only at weekends. " + _NO_FACTS},
        {"key": "kitchen",
         "title": "Inside the kitchen",
         "why": "Shows the care behind the plate, which is what people pay for.",
         "brief": "Create a {days}-day campaign about the kitchen at {name} — how the food is "
                  "made, who makes it and what we care about. " + _NO_FACTS},
    ],
    "trades": [
        {"key": "introduce",
         "title": "Introduce {name} to {suburb}",
         "why": "People hire the tradesperson they have heard of.",
         "brief": "Create a {days}-day campaign introducing {name} to homeowners in {where}. Cover "
                  "the work we do, how we work, and how to get a quote. " + _NO_FACTS},
        {"key": "recent_work",
         "title": "Show recent jobs",
         "why": "Finished work is the most persuasive thing you own.",
         "brief": "Create a {days}-day campaign built around the kind of jobs we do in {where}, "
                  "what is involved in each and what a customer can expect. " + _NO_FACTS},
        {"key": "book_next_month",
         "title": "Fill next month",
         "why": "Aims at the calendar, which is the number that matters.",
         "brief": "Create a {days}-day campaign aimed at filling {name}'s calendar for the coming "
                  "weeks, making it easy for someone in {where} to get in touch. " + _NO_FACTS},
    ],
    "beauty": [
        {"key": "introduce",
         "title": "Introduce {name} to {suburb}",
         "why": "New clients come from people who already know your name.",
         "brief": "Create a {days}-day campaign introducing {name}, a salon in {suburb}, to people "
                  "nearby. Cover what we do, who does it and how to book. " + _NO_FACTS},
        {"key": "quiet_slots",
         "title": "Fill quiet weekday slots",
         "why": "Weekday gaps are the easiest bookings to win.",
         "brief": "Create a {days}-day campaign encouraging people in {where} to book quieter "
                  "weekday appointments at {name}. " + _NO_FACTS},
        {"key": "the_work",
         "title": "Show the work",
         "why": "Your results are the portfolio.",
         "brief": "Create a {days}-day campaign about the work we do at {name} and the care that "
                  "goes into it, so someone can picture their own appointment. " + _NO_FACTS},
    ],
    "fitness": [
        {"key": "introduce",
         "title": "Introduce {name} to {suburb}",
         "why": "The barrier is not price, it is not knowing what walking in is like.",
         "brief": "Create a {days}-day campaign introducing {name} in {suburb} to people nearby. "
                  "Cover what training here is actually like and how to start. " + _NO_FACTS},
        {"key": "first_session",
         "title": "What a first session feels like",
         "why": "Answers the fear that stops most people signing up.",
         "brief": "Create a {days}-day campaign walking someone in {where} through what their "
                  "first session at {name} would be like, start to finish, so it feels "
                  "approachable. " + _NO_FACTS},
        {"key": "community",
         "title": "The people who train here",
         "why": "People stay for the room, not the equipment.",
         "brief": "Create a {days}-day campaign about the community at {name} — who trains here, "
                  "the coaches, and what keeps people coming back. " + _NO_FACTS},
    ],
    "retail": [
        {"key": "introduce",
         "title": "Introduce {name} to {suburb}",
         "why": "A shop nobody knows about is a shop nobody visits.",
         "brief": "Create a {days}-day campaign introducing {name}, a shop in {suburb}, to people "
                  "nearby. Cover what we stock, what makes us worth the trip and where to "
                  "find us. " + _NO_FACTS},
        {"key": "in_store_now",
         "title": "What is in store now",
         "why": "Gives people a reason to come this week rather than someday.",
         "brief": "Create a {days}-day campaign about the kinds of things people find in {name} "
                  "right now and who each one suits. " + _NO_FACTS},
        {"key": "local_shop",
         "title": "Why shop local",
         "why": "The argument a chain store cannot make.",
         "brief": "Create a {days}-day campaign about why people in {where} choose a local shop "
                  "like {name} over ordering online. " + _NO_FACTS},
    ],
    "professional": [
        {"key": "introduce",
         "title": "Introduce {name} to {suburb}",
         "why": "People hire the firm they have already heard from.",
         "brief": "Create a {days}-day campaign introducing {name} to people and businesses in "
                  "{where}. Cover what we help with, how we work and how to get started. "
                  + _NO_FACTS},
        {"key": "questions",
         "title": "Answer the questions clients ask",
         "why": "Being useful first is how professional services earn trust.",
         "brief": "Create a {days}-day campaign answering the questions clients most often ask "
                  "{name}, one per post, in plain language. " + _NO_FACTS},
        {"key": "how_to_start",
         "title": "How working with us begins",
         "why": "Removes the not-knowing that stops people calling.",
         "brief": "Create a {days}-day campaign explaining what happens when someone in {where} "
                  "first contacts {name}, step by step, so it feels easy to begin. " + _NO_FACTS},
    ],
}

# Anything not listed above, including "other". Deliberately readable rather than clever:
# a business we have no playbook for still gets three sensible campaigns.
_DEFAULT: list[dict] = [
    {"key": "introduce",
     "title": "Introduce {name} to {suburb}",
     "why": "The campaign that makes sense first: who you are and why it matters.",
     "brief": "Create a {days}-day campaign introducing {name}, a {industry} in {suburb}, to "
              "people nearby. Cover what we do, what makes us different and how to get in "
              "touch. " + _NO_FACTS},
    {"key": "new_customers",
     "title": "Reach people who have not heard of you",
     "why": "Aimed at the people nearby who are not customers yet.",
     "brief": "Create a {days}-day campaign aimed at people in {where} who have never used "
              "{name}, explaining what we do and why it is worth trying. " + _NO_FACTS},
    {"key": "why_us",
     "title": "Why people choose {name}",
     "why": "Makes the case for you without needing an offer.",
     "brief": "Create a {days}-day campaign about why people choose {name} — what we care about, "
              "how we work, and what customers get that they would not elsewhere. " + _NO_FACTS},
]


def _humanise(items: list[str]) -> str:
    """['a','b','c'] -> 'a, b and c'. Reads like a person wrote it, because a customer reads it."""
    items = [i for i in items if i]
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + " and " + items[-1]


def _context(profile: dict) -> dict:
    """The handful of facts the briefs interpolate. Everything has a sane fallback."""
    suburb = (profile.get("suburb") or "").strip()
    areas = [a for a in (profile.get("areas_served") or []) if a]
    # Three at most: a brief listing nine suburbs reads like a directory, not a campaign.
    where = _humanise(areas[:3]) or suburb or "your area"
    return {
        "name": profile.get("name") or "your business",
        "suburb": suburb or where,
        "where": where,
        "industry": industry_label(profile.get("industry")),
    }


def starters_for(profile: dict) -> list[dict]:
    """Three ready-made briefs for this business, in the order they should be offered."""
    ctx = _context(profile)
    chosen = _SETS.get(profile.get("industry") or "", _DEFAULT)
    return [{"id": s["key"],
             "title": s["title"].format(**ctx),
             "why": s["why"].format(**ctx),
             "brief": s["brief"].format(**ctx, days=7)} for s in chosen]


def baseline_brief(profile: dict, days: int = 14) -> str:
    """The brief the auto-write-at-signup pipeline sends through the real agent the moment
    a new customer says "start today" -- the same "introduce the business" starter every
    industry already offers as its natural first campaign (see the comment on `_SETS`
    above), just for `days` instead of the usual 7. Not a new brief written for this: the
    whole point is reusing exactly what a customer would have clicked themselves.
    """
    ctx = _context(profile)
    chosen = _SETS.get(profile.get("industry") or "", _DEFAULT)
    intro = next(s for s in chosen if s["key"] == "introduce")
    return intro["brief"].format(**ctx, days=days)

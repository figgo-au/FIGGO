"""Sample listings, referrals and alerts for a real-estate demo (crm/seed.py calls this).

The listing book is v0's (v0/crm/listings.py), the same inner-west streets the receptionist
was built and tested on, so a demo can ask for "a three-bedroom in Balmain under $2.5m" and
get the answers v0 gave. Every address is a real street with an invented number; every row is
is_sample, so clearing sample data removes exactly these.
"""

from __future__ import annotations

from core import clock
from crm import activity
from crm.repo import Repo
from crm.tables import BOOKINGS, LISTING_ALERTS, LISTINGS, REFERRALS

# ref, address, suburb, beds, baths, parking, kind, headline, price text, open home, agent, status
_FOR_SALE = [
    ("cameron-st", "14 Cameron Street, Balmain", "Balmain", 3, 2, 0, "terrace",
     "Freestanding Victorian terrace, renovated kitchen, private courtyard", "$2.1m - $2.3m",
     "Saturday 10:00am - 10:30am", "lead", "available"),
    ("beattie-st", "61 Beattie Street, Balmain", "Balmain", 4, 2, 1, "house",
     "Double-fronted family home, district views from the upper level, lock-up garage", "$3.4m - $3.6m",
     "Saturday 11:00am - 11:30am", "lead", "available"),
    ("mullens-st", "88 Mullens Street, Balmain", "Balmain", 2, 1, 0, "house",
     "Original workers cottage, high ceilings, sunny north-facing rear garden", "$1.6m - $1.75m",
     "Saturday 9:00am - 9:30am", "second", "available"),
    ("darvall-st", "12 Darvall Street, Balmain", "Balmain", 3, 1, 1, "semi",
     "Brick semi, quiet cul-de-sac, level lawn and established gardens", "$2.4m - $2.6m",
     "Saturday 12:00pm - 12:30pm", "lead", "available"),
    ("evans-st", "3/109 Evans Street, Rozelle", "Rozelle", 2, 1, 1, "apartment",
     "Ground-floor garden apartment in a boutique block of six", "$1.25m - $1.35m",
     "By appointment", "second", "under_offer"),
    ("wharf-rd", "27 Wharf Road, Birchgrove", "Birchgrove", 5, 3, 2, "house",
     "Waterfront home with harbour frontage, swimming pool and private jetty", "$8.5m - $9.2m",
     "Saturday 12:00pm - 12:30pm", "lead", "available"),
    ("louisa-rd", "104 Louisa Road, Birchgrove", "Birchgrove", 4, 3, 1, "house",
     "Architect-designed home on the peninsula, water glimpses from two levels", "$5.2m - $5.6m",
     "Saturday 1:00pm - 1:30pm", "lead", "available"),
    ("hearn-st", "5 Hearn Street, Leichhardt", "Leichhardt", 3, 2, 2, "house",
     "Freestanding home, open-plan living, double carport and low-maintenance yard", "$1.85m - $2.0m",
     "Saturday 10:00am - 10:30am", "second", "available"),
    ("norton-st", "402/180 Norton Street, Leichhardt", "Leichhardt", 2, 2, 1, "apartment",
     "Modern apartment above the shops, secure parking, walk to light rail", "$980k - $1.05m",
     "Saturday 11:00am - 11:30am", "second", "available"),
    ("justin-st", "19 Justin Street, Lilyfield", "Lilyfield", 4, 2, 1, "house",
     "Fully renovated family home, north-facing garden, close to the bay run", "$2.75m - $2.95m",
     "Saturday 9:30am - 10:00am", "lead", "available"),
    ("perry-st", "7 Perry Street, Lilyfield", "Lilyfield", 3, 1, 0, "house",
     "Original condition, needs full renovation, wide frontage with rear lane access", "$1.7m - $1.85m",
     "Saturday 2:00pm - 2:30pm", "second", "available"),
    ("johnston-st", "244 Johnston Street, Annandale", "Annandale", 4, 3, 2, "house",
     "Grand Victorian on a wide block, period detail throughout, pool and studio", "$3.1m - $3.3m",
     "Saturday 11:30am - 12:00pm", "lead", "available"),
    ("booth-st", "61 Booth Street, Annandale", "Annandale", 2, 1, 0, "terrace",
     "Single-fronted terrace, updated bathroom, courtyard garden, quiet end of the street", "$1.4m - $1.5m",
     "Saturday 10:30am - 11:00am", "second", "available"),
    ("formosa-st", "9 Formosa Street, Drummoyne", "Drummoyne", 4, 2, 2, "house",
     "Full brick home with water views, large entertaining terrace, double garage", "$2.9m - $3.15m",
     "Saturday 1:00pm - 1:30pm", "lead", "available"),
    ("thompson-st", "22 Thompson Street, Drummoyne", "Drummoyne", 3, 2, 1, "semi",
     "Renovated semi close to the ferry, sold prior to auction", "$1.95m - $2.1m",
     None, "second", "sold"),
    # Not live yet: set it to Available in the demo and watch the alerts go out.
    ("gilchrist-pl", "22 Gilchrist Place, Balmain", "Balmain", 3, 2, 1, "terrace",
     "Light-filled terrace on a quiet lane, new kitchen, sunny rear deck", "$2.2m - $2.35m",
     "Saturday 9:00am - 9:30am", "lead", "draft"),
]

# ref, address, suburb, beds, baths, parking, kind, headline, rent text, available from, open home, status
_FOR_RENT = [
    ("nicholson-st", "8/22 Nicholson Street, Balmain", "Balmain", 2, 1, 1, "apartment",
     "Top-floor apartment, north-facing balcony, secure off-street parking", "$780 per week", "now",
     "Wednesday 5:30pm - 5:45pm", "available"),
    ("darling-st", "412/180 Darling Street, Balmain", "Balmain", 1, 1, 0, "apartment",
     "Studio-style apartment above the shops, walk to the ferry, ideal for one professional", "$540 per week",
     "12 October", "Wednesday 6:00pm - 6:15pm", "available"),
    ("rowntree-st", "15 Rowntree Street, Birchgrove", "Birchgrove", 3, 2, 1, "house",
     "Freestanding cottage with a large garden, pets considered on application", "$1,250 per week",
     "1 October", "Thursday 5:00pm - 5:20pm", "available"),
    ("terry-st", "6/40 Terry Street, Rozelle", "Rozelle", 2, 1, 0, "unit",
     "Renovated unit in a small block, internal laundry, close to Darling Street", "$695 per week", "now",
     "Wednesday 5:00pm - 5:15pm", "available"),
    ("victoria-rd", "88/500 Victoria Road, Rozelle", "Rozelle", 1, 1, 1, "apartment",
     "Modern one-bedder with secure parking and lift access", "$610 per week", "now",
     "Wednesday 5:45pm - 6:00pm", "available"),
    ("marion-st", "31 Marion Street, Leichhardt", "Leichhardt", 3, 1, 1, "semi",
     "Semi with a sunny backyard, walk to Norton Street cafes and schools", "$950 per week", "now",
     "Thursday 5:30pm - 5:50pm", "available"),
    ("allen-st", "12/7 Allen Street, Leichhardt", "Leichhardt", 2, 2, 1, "apartment",
     "Two-bedroom apartment with study nook, leased last week", "$820 per week", None, None, "leased"),
    ("denison-st", "45 Denison Street, Annandale", "Annandale", 4, 2, 1, "house",
     "Large family home, separate living areas, close to Annandale North Public", "$1,450 per week",
     "5 October", "Thursday 4:30pm - 4:50pm", "available"),
    ("trafalgar-st", "3/88 Trafalgar Street, Annandale", "Annandale", 2, 1, 1, "apartment",
     "Quiet rear-facing apartment, updated kitchen, small pet considered", "$740 per week", "now",
     "Wednesday 4:45pm - 5:00pm", "available"),
    ("tranmere-st", "20 Tranmere Street, Drummoyne", "Drummoyne", 3, 2, 2, "townhouse",
     "Modern townhouse with double garage, walk to the bay run and ferry", "$1,100 per week", "now",
     "Thursday 5:15pm - 5:35pm", "available"),
    ("lyons-rd", "9/155 Lyons Road, Drummoyne", "Drummoyne", 2, 1, 1, "apartment",
     "Bright apartment with balcony, security building, close to buses", "$700 per week", "now",
     "Wednesday 6:15pm - 6:30pm", "available"),
]


def _pick(members: list[dict], roles: tuple[str, ...]) -> list[dict]:
    return [m for m in members if m["role"] in roles] or members


def load(repo: Repo, members: list[dict], made: list[dict]) -> dict:
    """Write the sample book and its history. `made` is the sample contacts, in seed order."""
    from crm.listings import create

    sellers = _pick(members, ("owner", "sales_agent", "manager"))
    managers = _pick(members, ("property_manager",))
    lead, second = sellers[0], sellers[1 % len(sellers)]
    by_ref: dict[str, dict] = {}
    for ref, address, suburb, beds, baths, parking, kind, headline, price, open_home, who, status in _FOR_SALE:
        by_ref[ref] = create(repo, {
            "type": "for_sale", "ref": ref, "address": address, "suburb": suburb, "beds": beds, "baths": baths,
            "parking": parking, "property_kind": kind, "headline": headline, "price_text": price,
            "open_home": open_home, "status": status,
            "agent_member_id": (lead if who == "lead" else second)["id"],
        }, is_sample=True)
    for i, (ref, address, suburb, beds, baths, parking, kind, headline, rent, available, open_home, status) \
            in enumerate(_FOR_RENT):
        by_ref[ref] = create(repo, {
            "type": "for_rent", "ref": ref, "address": address, "suburb": suburb, "beds": beds, "baths": baths,
            "parking": parking, "property_kind": kind, "headline": headline, "price_text": rent,
            "available_from": available, "open_home": open_home, "status": status,
            "agent_member_id": managers[i % len(managers)]["id"],
        }, is_sample=True)

    people = {c["name"]: c for c in made}
    # The booked buyer's inspection is of a particular house.
    priya = people.get("Priya Raman")
    if priya:
        for b in repo.list(BOOKINGS, {"contact_id": priya["id"], "is_sample": True}, limit=5):
            repo.update(BOOKINGS, b["id"], listing_id=by_ref["cameron-st"]["id"],
                        location=by_ref["cameron-st"]["address"])
    _alerts(repo, by_ref, people)
    _referrals(repo, people, sellers, managers, by_ref)
    return {"listings": len(by_ref)}


def _alerts(repo: Repo, by_ref: dict, people: dict) -> None:
    """Some history: one buyer told by DM, one a call still to make."""
    now = clock.iso(clock.now_utc())
    rows = [("Priya Raman", "cameron-st", "sent", "instagram_dm", None),
            ("Kenji Watanabe", "justin-st", "task", "phone",
             "No chat that can be messaged right now (Instagram, Facebook and WhatsApp only allow it within "
             "24 hours of their last message)")]
    for name, ref, status, channel, reason in rows:
        c = people.get(name)
        if not c:
            continue
        listing = by_ref[ref]
        repo.insert(LISTING_ALERTS, {
            "listing_id": listing["id"], "contact_id": c["id"], "trigger": "new_listing", "status": status,
            "channel": channel, "reason": reason, "sent_at": now if status == "sent" else None, "is_sample": True,
            "message": f"Hi {name.split()[0]}, a new listing for sale that matches what you're after: "
                       f"{listing['address']}.",
        })
        activity.log(repo, kind="alert", contact_id=c["id"], actor="ai" if status == "sent" else "system",
                     ref_type="listing", ref_id=listing["id"], is_sample=True,
                     summary=(f"Told about {listing['address']} (Instagram)" if status == "sent"
                              else f"To do: let them know about {listing['address']}"))


def _referrals(repo: Repo, people: dict, sellers: list[dict], managers: list[dict], by_ref: dict) -> None:
    pm = managers[0]
    rows = [
        ("Daniel Okafor", "won", sellers[0], "7 Grove Street, Lilyfield",
         "Long-time landlord with us. Sold his investment property through the sales team.",
         {"share_pct": 20, "sale_price": 1_950_000, "commission_rate_pct": 2.0}),
        ("Amelia Clarke", "appraisal", sellers[1 % len(sellers)], "3/41 Mansfield Street, Rozelle",
         "Landlord. Tenant moves out in November; thinking of selling rather than re-leasing.",
         {"share_pct": 20}),
    ]
    for name, status, to, address, notes, money in rows:
        c = people.get(name)
        if not c:
            continue
        row = repo.insert(REFERRALS, {
            "contact_id": c["id"], "kind": "rental_to_sales", "status": status, "from_member_id": pm["id"],
            "to_member_id": to["id"], "property_address": address, "notes": notes, "is_sample": True,
            "closed_at": clock.iso(clock.now_utc()) if status == "won" else None, **money,
        })
        activity.log(repo, kind="referral", contact_id=c["id"], actor="staff", ref_type="referral", ref_id=row["id"],
                     summary=f"Referred: rental → sales, {pm['name']} to {to['name']}", is_sample=True)

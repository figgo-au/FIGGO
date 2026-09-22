"""Company fundamentals — the agency knowledge the AI can quote.

Retrieved on demand rather than held in the prompt, because there is far more of it than a
prompt should carry and a caller only ever needs a slice.

**Deliberately not everything lives here.** Short facts that must never fail a retrieval --
hours, address, phone, team names, the headline commission range -- stay in the system
prompt in `agent/context_pack.py`. A retrieval miss on "what are your fees" would leave the
AI with nothing, or worse, a neighbouring chunk it improvises from. Only the long tail is
retrieved.

Entries are written as **paragraphs, phrased the way a caller would ask**, not as bullets.
That is the direct application of the KAN-16 finding: one-line facts separate weakly under
a small embedding model, and richer text is what buys the margin.

Backend seam: this list stands in for an `agency_knowledge` table
(id, agency_id, category, title, content, updated_at). When that lands, only `all_entries()`
changes -- indexing, search and the tool stay as they are.
"""

from __future__ import annotations

ENTRIES: list[dict] = [
    # --- Selling: fees and money ---------------------------------------------
    {
        "id": "commission-structure",
        "category": "fees",
        "title": "Selling commission rate: what percentage we charge to sell your home",
        "content": (
            "Our selling commission is typically between 1.8% and 2.2% of the final sale price "
            "plus GST. Where a particular property sits in that range depends on the price "
            "bracket, how much marketing the campaign needs, and whether it goes to auction. "
            "The exact figure is always confirmed in writing by the agent before anything is "
            "signed, so nobody is ever guessing at what they will pay. There are no hidden "
            "charges beyond the agreed commission and the marketing costs agreed up front."
        ),
    },
    {
        "id": "marketing-costs",
        "category": "fees",
        "title": "Marketing and advertising costs to sell a property",
        "content": (
            "Marketing is charged separately from commission and is agreed before the campaign "
            "starts. A standard Inner West campaign usually runs between $4,000 and $8,000, "
            "covering professional photography, floor plans, listings on realestate.com.au and "
            "Domain, signboard, and printed brochures. Video, drone footage and styling are "
            "optional extras. We give every seller an itemised marketing schedule so they can "
            "see exactly what each item costs and remove anything they do not want."
        ),
    },
    {
        "id": "when-commission-paid",
        "category": "fees",
        "title": "When commission is payable, and what if the property does not sell",
        "content": (
            "Commission is only payable on a successful sale, and it comes out at settlement "
            "rather than up front. If the property does not sell, no commission is charged. "
            "Marketing costs are the exception: those are agreed and invoiced regardless of the "
            "outcome, because they are paid out to third parties like the portals and photographers."
        ),
    },
    # --- Selling: process -----------------------------------------------------
    {
        "id": "appraisal-process",
        "category": "selling",
        "title": "Booking a free appraisal to find out what your property is worth",
        "content": (
            "An appraisal is free and carries no obligation. One of our agents visits the "
            "property, walks through it with the owner, and gives a considered opinion of what "
            "it should achieve based on recent comparable sales in the same pocket. It usually "
            "takes about forty-five minutes and we can generally book one within a few days. "
            "Owners get a written summary afterwards with the comparable sales it was based on. "
            "An appraisal is not a formal valuation and cannot be used for bank or legal purposes."
        ),
    },
    {
        "id": "sale-process-overview",
        "category": "selling",
        "title": "How long it takes to sell, and the steps from appraisal to settlement",
        "content": (
            "The usual path is: an appraisal, then choosing a method of sale and agreeing the "
            "commission and marketing, then your solicitor prepares the contract of sale, which "
            "must legally be ready before the property can be advertised. From there it is "
            "photography and copywriting, the listing going live, two to four weeks of open "
            "homes, and then either auction day or negotiating offers. Once a contract is "
            "exchanged, settlement is typically six weeks. Start to finish, most sellers are "
            "looking at eight to ten weeks from first appraisal to settlement."
        ),
    },
    {
        "id": "campaign-length",
        "category": "selling",
        "title": "How long a campaign runs",
        "content": (
            "A standard sales campaign is four weeks of advertising with open homes on Saturdays "
            "and usually a midweek inspection. Auction campaigns are typically four weeks ending "
            "on auction day. Private treaty campaigns can run longer if needed. Shorter "
            "campaigns of two to three weeks work for properties with obvious buyer demand, but "
            "most sellers get a better result from a full four weeks of exposure."
        ),
    },
    {
        "id": "auction-vs-private-treaty",
        "category": "selling",
        "title": "Auction or private treaty: which method of sale to choose",
        "content": (
            "Auction suits properties where demand is strong and the price is genuinely hard to "
            "pin down, which describes a lot of Inner West terraces and anything with a water "
            "outlook. It creates a deadline and unconditional contracts on the day. Private "
            "treaty, where the property is listed with a price and offers are negotiated, suits "
            "more predictable properties and sellers who prefer not to have a public auction. "
            "The agent will recommend one based on the property, but it is always the seller's choice."
        ),
    },
    {
        "id": "contract-of-sale",
        "category": "selling",
        "title": "Preparing the contract of sale before advertising can start",
        "content": (
            "In New South Wales a property cannot legally be advertised for sale until the "
            "contract of sale is prepared. That is done by the seller's solicitor or "
            "conveyancer, not by us, and it usually takes about a week to ten days. Sellers "
            "often do not realise this is the step that gates everything else, so it is worth "
            "starting early. We can recommend local solicitors, but the choice is entirely the "
            "seller's and we take no fee for the referral."
        ),
    },
    {
        "id": "styling-and-preparation",
        "category": "selling",
        "title": "Preparing and styling a property for sale",
        "content": (
            "Most properties benefit from decluttering, a deep clean, minor repairs and tidying "
            "the garden before photography. Full professional styling, where furniture is hired "
            "for the campaign, typically costs between $3,000 and $6,000 for a four week hire on "
            "an average Inner West home. It is optional, but on vacant properties in particular "
            "it usually pays for itself. The agent will advise what is worth doing and what is not."
        ),
    },
    # --- Buying ----------------------------------------------------------------
    {
        "id": "making-an-offer",
        "category": "buying",
        "title": "How to make an offer",
        "content": (
            "Offers on a private treaty listing are submitted to the agent in writing, usually by "
            "email, including the price, the deposit, the settlement period and any conditions. "
            "The agent presents every offer to the vendor. The vendor decides whether to accept, "
            "counter or decline, and nothing is binding on either side until contracts are "
            "exchanged. We cannot say in advance how a vendor will respond to a given number."
        ),
    },
    {
        "id": "deposit-and-settlement",
        "category": "buying",
        "title": "Deposit and settlement periods",
        "content": (
            "The standard deposit in New South Wales is 10% of the purchase price, paid on "
            "exchange of contracts, though a vendor can agree to a smaller deposit. The usual "
            "settlement period is six weeks, and 42 days is the most common. Longer or shorter "
            "settlements can be negotiated as part of an offer, and flexibility on settlement is "
            "often worth as much to a vendor as a slightly higher price."
        ),
    },
    {
        "id": "cooling-off",
        "category": "buying",
        "title": "Cooling-off periods",
        "content": (
            "Private treaty purchases in New South Wales come with a five business day cooling-off "
            "period, during which a buyer can withdraw and forfeit 0.25% of the purchase price. "
            "There is no cooling-off period on a property bought at auction. Buyers should always "
            "have their solicitor review the contract before signing, and we cannot give legal "
            "advice on it ourselves."
        ),
    },
    {
        "id": "building-and-pest",
        "category": "buying",
        "title": "Building and pest inspections",
        "content": (
            "Buyers are strongly encouraged to arrange their own building and pest inspection "
            "before committing, particularly on the older terraces and semis common across "
            "Balmain, Rozelle and Annandale. A combined report typically costs $600 to $900. On "
            "some campaigns the vendor provides a report that all buyers can access, which saves "
            "everyone duplicating the cost. Ask the agent whether one exists for a given property."
        ),
    },
    {
        "id": "open-homes",
        "category": "buying",
        "title": "Open homes and private inspections",
        "content": (
            "Most of our properties have a Saturday open home, usually a thirty minute window, "
            "and many also have a midweek evening inspection. Registration is not required to "
            "attend, though we do ask for a name and contact number on arrival so we can keep "
            "people updated. Private inspections outside those times can usually be arranged "
            "with the listing agent for genuinely interested buyers."
        ),
    },
    # --- Renting ---------------------------------------------------------------
    {
        "id": "rental-application",
        "category": "renting",
        "title": "Applying for a rental: documents, bond and processing time",
        "content": (
            "Applications are submitted after inspecting the property. Applicants need photo "
            "identification, proof of income such as recent payslips, and rental history or "
            "references. Processing usually takes two to three business days once the owner has "
            "everything. The bond is four weeks rent and is lodged with NSW Fair Trading, and "
            "the first two weeks rent is payable in advance on signing."
        ),
    },
    {
        "id": "pets-in-rentals",
        "category": "renting",
        "title": "Pets in rental properties",
        "content": (
            "Whether pets are allowed is the owner's decision and it varies property by property. "
            "Some of our listings say pets are considered on application, which means the owner "
            "will look at the specific animal rather than ruling it out. Strata by-laws can also "
            "restrict pets in apartments. Always ask about a specific property rather than "
            "assuming either way."
        ),
    },
    {
        "id": "property-management-fees",
        "category": "renting",
        "title": "Property management fees for landlords renting out an investment property",
        "content": (
            "We manage rental properties for a fee of 5.5% to 6.6% of rent collected including "
            "GST, depending on the property and how many the owner has with us. That covers "
            "tenant selection, rent collection, routine inspections, arranging repairs and "
            "handling any tribunal matters. A letting fee of one to two weeks rent applies when "
            "a new tenant is placed. Maggie O'Brien manages our rental portfolio."
        ),
    },
    {
        "id": "routine-inspections",
        "category": "renting",
        "title": "Routine inspections and repairs",
        "content": (
            "Routine inspections happen roughly every six months, with at least seven days notice "
            "given to tenants as required in New South Wales. Repairs are reported to us and we "
            "arrange tradespeople on the owner's behalf. Urgent repairs, such as a burst pipe, "
            "gas leak or a failure of an essential service, are dealt with immediately and "
            "tenants should call the office straight away rather than waiting."
        ),
    },
    # --- The agency ------------------------------------------------------------
    {
        "id": "areas-covered",
        "category": "agency",
        "title": "Suburbs and areas we cover across the Inner West",
        "content": (
            "We work across the Inner West of Sydney, with the bulk of our listings in Balmain, "
            "Birchgrove, Rozelle, Lilyfield, Leichhardt, Annandale and Drummoyne. We know the "
            "peninsula and the streets around the bay run particularly well. We do occasionally "
            "take listings slightly outside that footprint for existing clients, but we are "
            "deliberately a local agency rather than a network trying to cover all of Sydney."
        ),
    },
    {
        "id": "why-choose-us",
        "category": "agency",
        "title": "What makes the agency different",
        "content": (
            "We are a small independent agency rather than a franchise, which means the agent a "
            "seller meets at the appraisal is the agent who runs their campaign and stands at "
            "their auction. Sophie Wren has sold across the peninsula for over fifteen years. We "
            "deliberately keep the number of listings per agent low so that every campaign gets "
            "proper attention rather than being one of thirty on someone's list."
        ),
    },
    {
        "id": "appraisal-vs-valuation",
        "category": "agency",
        "title": "The difference between an appraisal and a valuation",
        "content": (
            "An appraisal is an agent's opinion of likely selling price, based on comparable "
            "sales and local knowledge. It is free and has no legal standing. A valuation is a "
            "formal document produced by a licensed valuer, usually for a bank, a court, or a "
            "family settlement, and it costs several hundred dollars. If someone needs a figure "
            "for a mortgage or legal purpose, they need a valuer, not an agent."
        ),
    },
    {
        "id": "market-conditions",
        "category": "agency",
        "title": "Talking about the market",
        "content": (
            "The Inner West market moves constantly and conditions differ between price brackets "
            "and property types, so anything general said on a phone call risks being wrong for a "
            "specific property. The agent will talk through current conditions and recent "
            "comparable sales for a particular street at an appraisal, where it can be grounded "
            "in actual evidence rather than generalities."
        ),
    },
    {
        "id": "complaints-and-contact",
        "category": "agency",
        "title": "Complaints and getting hold of someone",
        "content": (
            "Anyone unhappy with something should ask for the principal, Sophie Wren, and we will "
            "call back the same business day wherever possible. Outside office hours a message "
            "can be left and it is picked up first thing. For anything urgent involving a rental "
            "property, such as a burst pipe or a lockout, the office number diverts to an "
            "after-hours line."
        ),
    },
]

BY_ID: dict[str, dict] = {row["id"]: row for row in ENTRIES}

CATEGORIES: list[str] = sorted({row["category"] for row in ENTRIES})


def all_entries() -> list[dict]:
    """The knowledge base. Becomes a database read once Backend adds `agency_knowledge`."""
    return list(ENTRIES)


def get(entry_id: str) -> dict | None:
    return BY_ID.get(entry_id)


def embedding_text(entry: dict) -> str:
    """What gets indexed. Title plus body -- the title carries the caller's phrasing."""
    return f"{entry['title']}. {entry['content']}"


def display(entry: dict) -> str:
    """What the tool hands back to the model."""
    return f"[{entry['id']}] {entry['title']}\n{entry['content']}"

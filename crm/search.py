"""Listing search — hard filters first, semantic ranking second.

Why hybrid, and not pure vector search: embeddings cannot do arithmetic. A caller saying
"something around a million in Balmain" is semantically close to the $8.5m Birchgrove
waterfront home, and a pure vector search will happily return it. Offering a caller a
property four times their budget is not a ranking imperfection, it is the kind of mistake
that ends a sales call.

So budget, bedrooms, suburb and sale-vs-rent are applied as **exact filters** that a
listing either passes or does not. Semantic search then only ever *orders* the properties
that already qualify, which is what it is genuinely good at: "quiet", "needs work",
"family home", "close to the water".

With no free-text query the results are ordered by price, ascending, which is the sane
default when someone just says "what have you got in Balmain?".
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

from . import embeddings, knowledge, listings, vectors

log = logging.getLogger(__name__)

# A phone call is not a search results page: three is what a person can hold in their head.
DEFAULT_LIMIT = 3
MAX_LIMIT = 10

_indexed = False
_knowledge_indexed = False


@dataclass
class SearchResponse:
    listings: list[dict] = field(default_factory=list)
    total_matches: int = 0          # before the limit, so the AI can say "7 fit, here are 3"
    filters_applied: dict = field(default_factory=dict)
    semantic_query: str | None = None

    def display(self) -> str:
        """What the model sees. Deliberately plain text, not JSON."""
        if not self.listings:
            return "NO MATCHES. No properties match those criteria."

        header = (
            f"{self.total_matches} matching propert"
            f"{'y' if self.total_matches == 1 else 'ies'}"
        )
        if self.total_matches > len(self.listings):
            header += f", showing the closest {len(self.listings)}"
        lines = [listings.display_line(row) for row in self.listings]
        return header + ":\n" + "\n".join(lines)


def ensure_indexed(force: bool = False) -> int:
    """Index the listing book for semantic ranking. Idempotent, cheap after the first call."""
    global _indexed
    if _indexed and not force:
        return 0

    store = vectors.get_store()
    docs = [
        {
            "doc_id": row["id"],
            "content": listings.embedding_text(row),
            "metadata": {"suburb": row["suburb"], "type": row["type"]},
        }
        for row in listings.all_listings()
    ]
    count = store.upsert_many(vectors.NS_LISTINGS, docs)
    _indexed = True
    log.info("indexed %d listings for semantic search", count)
    return count


def reset_index() -> None:
    global _indexed
    _indexed = False


def _passes(row: dict, *, suburb, listing_type, min_beds, max_beds,
            min_price, max_price, min_parking, include_inactive) -> bool:
    if not include_inactive and row["status"] in listings.INACTIVE_STATUSES:
        return False
    if listing_type and row["type"] != listing_type:
        return False
    if suburb and row["suburb"].lower() != suburb.lower():
        return False
    if min_beds is not None and row["beds"] < min_beds:
        return False
    if max_beds is not None and row["beds"] > max_beds:
        return False
    if min_parking is not None and row["parking"] < min_parking:
        return False

    # Budget. A sale listing has a guide range, so "under $2.5m" means the bottom of the
    # guide is within reach -- a $2.4m-$2.6m property is a fair suggestion to someone with
    # $2.5m, and excluding it would hide genuinely relevant stock.
    if row["type"] == "for_sale":
        low, high = row["price_min"], row["price_max"]
    else:
        low = high = row["rent_pw"]

    if max_price is not None and low > max_price:
        return False
    if min_price is not None and high < min_price:
        return False
    return True


def search(
    *,
    query: str | None = None,
    suburb: str | None = None,
    listing_type: str | None = None,
    min_beds: int | None = None,
    max_beds: int | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    min_parking: int | None = None,
    include_inactive: bool = False,
    limit: int = DEFAULT_LIMIT,
) -> SearchResponse:
    """Filter exactly, then rank semantically.

    `min_price`/`max_price` are whole dollars for a sale and dollars-per-week for a rental
    -- the unit follows `listing_type`, because a caller saying "under 800" means something
    completely different depending on which they are after.
    """
    limit = max(1, min(limit, MAX_LIMIT))

    candidates = [
        row for row in listings.all_listings()
        if _passes(row, suburb=suburb, listing_type=listing_type,
                   min_beds=min_beds, max_beds=max_beds,
                   min_price=min_price, max_price=max_price,
                   min_parking=min_parking, include_inactive=include_inactive)
    ]

    filters = {k: v for k, v in {
        "suburb": suburb, "type": listing_type, "min_beds": min_beds,
        "max_beds": max_beds, "min_price": min_price, "max_price": max_price,
        "min_parking": min_parking,
    }.items() if v is not None}

    if not candidates:
        return SearchResponse(listings=[], total_matches=0,
                              filters_applied=filters, semantic_query=query)

    if query:
        ordered = _rank_semantically(candidates, query)
    else:
        # No stated preference: cheapest first. Predictable, and matches how a buyer thinks.
        ordered = sorted(
            candidates,
            key=lambda r: r["price_min"] if r["type"] == "for_sale" else r["rent_pw"],
        )

    return SearchResponse(
        listings=ordered[:limit],
        total_matches=len(candidates),
        filters_applied=filters,
        semantic_query=query,
    )


def _rank_semantically(candidates: list[dict], query: str) -> list[dict]:
    """Order the eligible set by how well it matches the caller's words.

    Semantic ranking never adds or removes a property -- it only reorders what the filters
    already approved. If embedding fails (no model, provider down), the filters still gave
    a correct answer, so fall back to price order rather than failing the call.
    """
    try:
        ensure_indexed()
        allowed = {row["id"] for row in candidates}
        hits = vectors.get_store().search(
            vectors.NS_LISTINGS, query, limit=len(listings.all_listings())
        )
        ranked = [listings.get(h.doc_id) for h in hits if h.doc_id in allowed]
        # Anything the index missed still belongs in the results -- it passed the filters.
        ranked_ids = {row["id"] for row in ranked}
        return ranked + [row for row in candidates if row["id"] not in ranked_ids]
    except embeddings.EmbeddingError as exc:
        log.warning("semantic ranking unavailable, falling back to price order: %s", exc)
        return sorted(
            candidates,
            key=lambda r: r["price_min"] if r["type"] == "for_sale" else r["rent_pw"],
        )


def find_by_name(text: str) -> dict | None:
    """Match a property the caller names directly, including sold and leased stock.

    A caller ringing about a listing they saw online must not be told it doesn't exist just
    because it is under offer or already gone.
    """
    low = text.lower()
    for row in listings.all_listings():
        if row["id"] in low or row["address"].lower() in low:
            return row
    # Street name alone, e.g. "the one on Cameron Street".
    for row in listings.all_listings():
        street = row["address"].split(",")[0].lower()
        street = " ".join(street.split()[1:])  # drop the number
        if street and street in low:
            return row
    return None


# --- Company knowledge --------------------------------------------------------


def ensure_knowledge_indexed(force: bool = False) -> int:
    """Index the agency knowledge base. Idempotent."""
    global _knowledge_indexed
    if _knowledge_indexed and not force:
        return 0

    docs = [
        {
            "doc_id": e["id"],
            "content": knowledge.embedding_text(e),
            "metadata": {"category": e["category"], "title": e["title"]},
        }
        for e in knowledge.all_entries()
    ]
    count = vectors.get_store().upsert_many(vectors.NS_COMPANY, docs)
    _knowledge_indexed = True
    log.info("indexed %d knowledge entries", count)
    return count


def reset_knowledge_index() -> None:
    global _knowledge_indexed
    _knowledge_indexed = False


# Below this combined score the match is noise rather than an answer. Returning a weak chunk
# is worse than returning nothing: the model will answer from it and sound confidently wrong.
#
# Measured on this corpus (vector similarity + title boost):
#     on-topic questions   0.73 - 1.13   ("can I have a pet" was the weakest at 0.73)
#     off-topic questions  0.49 - 0.62   ("can you help me book a flight" the strongest)
# 0.68 sits in that gap. The errors are deliberately asymmetric: a missed on-topic question
# makes the AI defer to a human, which is graceful, while a false positive has it answering
# a flight-booking question with the complaints policy.
MIN_KNOWLEDGE_SCORE = 0.68

# How much weight keyword overlap with the entry title carries, against vector similarity.
# Vectors alone were measurably wrong on this corpus -- "do I need a building inspection"
# ranked "open homes" and "routine inspections" above "building and pest inspections", and
# "how much are your fees" put landlord management fees above selling commission. Titles are
# short and topical, so overlap with them is a strong, cheap signal. This is mitigation 2
# from the KAN-16 retrieval finding.
TITLE_BOOST = 0.35

_STOPWORDS = {
    "a", "an", "and", "are", "at", "be", "can", "do", "does", "for", "from", "have", "how",
    "i", "in", "is", "it", "long", "much", "my", "need", "of", "on", "or", "the", "to",
    "we", "what", "when", "who", "will", "with", "you", "your", "me",
}


def _keywords(text: str) -> set[str]:
    words = "".join(c.lower() if c.isalnum() else " " for c in text).split()
    return {w for w in words if w not in _STOPWORDS and len(w) > 2}


def _title_overlap(query: str, entry: dict) -> float:
    """Fraction of the query's meaningful words that appear in the entry's title."""
    q = _keywords(query)
    if not q:
        return 0.0
    return len(q & _keywords(entry["title"])) / len(q)


def search_knowledge(query: str, limit: int = 3) -> list[dict]:
    """Find agency knowledge entries answering a question.

    Hybrid: vector similarity for meaning, plus a keyword boost on the title for the domain
    terms embeddings blur together ("building inspection" vs "routine inspection"). Returns
    an empty list rather than a weak match -- the model is told to defer to a human rather
    than answer from a chunk that only looked relevant.
    """
    try:
        ensure_knowledge_indexed()
        # Pull a wide net, then re-rank. Cheap: the corpus is small and already in memory.
        hits = vectors.get_store().search(
            vectors.NS_COMPANY, query, limit=len(knowledge.all_entries())
        )

        scored = []
        for hit in hits:
            entry = knowledge.get(hit.doc_id)
            if entry is None:
                continue
            combined = hit.score + TITLE_BOOST * _title_overlap(query, entry)
            if combined >= MIN_KNOWLEDGE_SCORE:
                scored.append((combined, entry))

        scored.sort(key=lambda pair: pair[0], reverse=True)
        return [entry for _, entry in scored[:limit]]
    except embeddings.EmbeddingError as exc:
        log.warning("knowledge search unavailable: %s", exc)
        return []

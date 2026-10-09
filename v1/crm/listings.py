"""The agency's listing book: what's for sale and for rent, and how the AI finds the right ones.

Two kinds of price on every listing, and the difference is the law, not tidiness:

    price_text                      exactly what the agency published ("$2.1m - $2.3m",
                                    "Auction", "$780 per week"). The only price anyone says.
    price_min / price_max / rent_pw numbers for filtering a search. Never read out, never
                                    turned back into a sentence by the AI.

Quoting a price the agency didn't publish is underquoting (NSW and Victoria), so a listing
with no price_text has no price as far as the AI is concerned, whatever numbers it carries.

Search is v0's filter-then-rank (v0/crm/search.py): hard filters decide what is eligible
(type, suburb, bedrooms, budget, parking), then the customer's own words only reorder that
set. Ranking never adds or removes a property. v0 ranked with embeddings; a business's book
is a few dozen listings, so a word-overlap score does the same job here without a vector
store to run or pay for.

What the AI may offer depends on status:
    available, under_offer   suggest freely (an under-offer one is said to be under offer)
    sold, leased             only if the customer asks about that property by name
    draft, withdrawn         never mentioned
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from core import clock
from crm.repo import Repo
from crm.tables import LISTINGS, TEAM

TYPES = {"for_sale": "For sale", "for_rent": "For rent"}
STATUSES = {"draft": "Draft", "available": "Available", "under_offer": "Under offer", "sold": "Sold",
            "leased": "Leased", "withdrawn": "Withdrawn"}
PROPERTY_KINDS = {"house": "House", "apartment": "Apartment", "townhouse": "Townhouse", "terrace": "Terrace",
                  "semi": "Semi", "unit": "Unit", "land": "Land", "other": "Other"}
OFFERABLE = frozenset({"available", "under_offer"})
HISTORICAL = frozenset({"sold", "leased"})
HIDDEN = frozenset({"draft", "withdrawn"})

DEFAULT_LIMIT = 5
MAX_LIMIT = 10

_TEXT_FIELDS = ("ref", "address", "suburb", "postcode", "property_kind", "headline", "description", "price_text",
                "available_from", "open_home")


# --- writing --------------------------------------------------------------------------------

def _clean(value, limit: int) -> str | None:
    text = " ".join(str(value).split()) if value is not None else ""
    return text[:limit] or None


def _int(value, name: str, lo: int, hi: int) -> int | None:
    if value in (None, ""):
        return None
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be a whole number") from None
    if not lo <= n <= hi:
        raise ValueError(f"{name} must be between {lo:,} and {hi:,}")
    return n


def _money(n: int) -> str:
    if n >= 1_000_000:
        m = n / 1_000_000
        return f"${m:.2f}".rstrip("0").rstrip(".") + "m"
    if n >= 1000 and n % 1000 == 0:
        return f"${n // 1000}k"
    return f"${n:,}"


def default_price_text(row: dict) -> str | None:
    """The agency's own numbers written as a guide, for when they typed numbers but no text.
    It's still their figure (never a derived or rounded one), so it's safe to publish."""
    if row.get("type") == "for_rent":
        return f"${row['rent_pw']:,} per week" if row.get("rent_pw") else None
    lo, hi = row.get("price_min"), row.get("price_max")
    if lo and hi and lo != hi:
        return f"{_money(lo)} - {_money(hi)}"
    if lo or hi:
        return _money(lo or hi)
    return None


_AMOUNT = re.compile(r"\$\s*([\d,]+(?:\.\d+)?)\s*(m|mil|million|k)?\b", re.IGNORECASE)


def numbers_from_text(text: str | None) -> list[int]:
    """Dollar amounts in a price guide, so "$2.1m - $2.3m" can still be filtered on when the
    agency only typed the words. Anything ambiguous yields nothing (and the listing then
    just doesn't appear in budget searches) rather than a guessed number."""
    out = []
    for amount, unit in _AMOUNT.findall(text or ""):
        try:
            value = float(amount.replace(",", ""))
        except ValueError:
            return []
        unit = (unit or "").lower()
        value *= 1_000_000 if unit.startswith("m") else 1000 if unit == "k" else 1
        out.append(int(round(value)))
    return out


def _prepare(fields: dict, current: dict | None = None) -> dict:
    """Validate and normalise a create or a partial update; returns the columns to write."""
    merged = {**(current or {}), **fields}
    out: dict = {}
    kind = merged.get("type")
    if kind not in TYPES:
        raise ValueError("type must be for_sale or for_rent")
    if "type" in fields:
        out["type"] = kind
    if "status" in fields:
        if fields["status"] not in STATUSES:
            raise ValueError(f"unknown status {fields['status']!r}")
        out["status"] = fields["status"]
    for col, limit in (("ref", 40), ("address", 200), ("suburb", 80), ("postcode", 10), ("headline", 160),
                       ("description", 4000), ("price_text", 80), ("available_from", 60), ("open_home", 160)):
        if col in fields:
            out[col] = _clean(fields[col], limit)
    if "property_kind" in fields:
        pk = fields["property_kind"] or None
        if pk is not None and pk not in PROPERTY_KINDS:
            raise ValueError(f"unknown property kind {pk!r}")
        out["property_kind"] = pk
    for col in ("beds", "baths", "parking"):
        if col in fields:
            out[col] = _int(fields[col], col, 0, 20) or 0
    if "features" in fields:
        out["features"] = [f for f in (_clean(x, 60) for x in (fields["features"] or [])[:20]) if f]
    if "photos" in fields:
        out["photos"] = [p for p in (fields["photos"] or [])[:20] if isinstance(p, dict) and p.get("url")]
    if "agent_member_id" in fields:
        out["agent_member_id"] = fields["agent_member_id"] or None

    # Prices: the numbers that belong to this type, nothing else.
    for col, hi in (("price_min", 200_000_000), ("price_max", 200_000_000), ("rent_pw", 100_000)):
        if col in fields:
            out[col] = _int(fields[col], col.replace("_", " "), 0, hi)
    final = {**merged, **out}
    if kind == "for_sale":
        if final.get("rent_pw") is not None and ("rent_pw" in fields or "type" in fields):
            out["rent_pw"] = None
        lo, hi = final.get("price_min"), final.get("price_max")
        if lo is not None and hi is not None and lo > hi:
            raise ValueError("the lowest price can't be above the highest")
    else:
        for col in ("price_min", "price_max"):
            if final.get(col) is not None and (col in fields or "type" in fields):
                out[col] = None
    final = {**merged, **out}

    # Text the agency typed is the guide. With only numbers, write the guide from them; with
    # only text, read numbers from it for filtering (and if that's unclear, leave them empty).
    touched = {"price_text", "price_min", "price_max", "rent_pw", "type"} & set(fields)
    numbers_given = any(fields.get(c) is not None for c in ("price_min", "price_max", "rent_pw"))
    if touched:
        if final.get("price_text") and "price_text" in fields and not numbers_given:
            # New words, no numbers: the old numbers belonged to the old guide, so re-read them.
            nums = numbers_from_text(final["price_text"])
            if kind == "for_sale":
                out["price_min"], out["price_max"] = (min(nums), max(nums)) if 1 <= len(nums) <= 2 else (None, None)
            else:
                out["rent_pw"] = nums[0] if len(nums) == 1 else None
        elif not final.get("price_text"):
            out["price_text"] = default_price_text(final)
    if not (final.get("address") or "").strip():
        raise ValueError("a listing needs an address")
    if not (final.get("suburb") or "").strip():
        raise ValueError("a listing needs a suburb")
    return out


def create(repo: Repo, fields: dict, *, is_sample: bool = False) -> dict:
    values = _prepare(fields)
    if fields.get("agent_member_id") and repo.get(TEAM, fields["agent_member_id"]) is None:
        raise ValueError("unknown team member")
    values.setdefault("type", fields["type"])
    status = values.get("status") or "available"
    now = clock.iso(clock.now_utc())
    values.update(status=status, is_sample=is_sample, status_changed_at=now,
                  listed_at=now if status in OFFERABLE else None)
    return repo.insert(LISTINGS, values)


def update(repo: Repo, listing_id: str, fields: dict) -> tuple[dict, str | None]:
    """Apply an edit. Returns (listing, previous status if the status changed, else None)."""
    current = repo.get(LISTINGS, listing_id)
    if current is None:
        raise KeyError(listing_id)
    values = _prepare(fields, current)
    if values.get("agent_member_id") and repo.get(TEAM, values["agent_member_id"]) is None:
        raise ValueError("unknown team member")
    previous = None
    if "status" in values and values["status"] != current["status"]:
        previous = current["status"]
        values["status_changed_at"] = clock.iso(clock.now_utc())
        if values["status"] in OFFERABLE and not current.get("listed_at"):
            values["listed_at"] = values["status_changed_at"]
    if not values:
        return current, None
    return repo.update(LISTINGS, listing_id, **values), previous


# --- reading --------------------------------------------------------------------------------

def label(row: dict) -> str:
    return row.get("address") or row.get("ref") or row["id"]


def price_line(row: dict) -> str:
    """The price exactly as the AI may say it."""
    if row.get("price_text"):
        if row["type"] == "for_rent":
            when = f", available {row['available_from']}" if row.get("available_from") else ""
            return f"Rent: {row['price_text']}{when} (say exactly this)"
        return f"Price: {row['price_text']} (say exactly this, never a different figure)"
    return "Price: not published. Don't give, estimate or hint at one; offer to have the agent get in touch"


def _status_note(row: dict) -> str:
    return {"under_offer": " [UNDER OFFER: say so]", "sold": " [SOLD]", "leased": " [LEASED]"}.get(row["status"], "")


def display_line(row: dict, agents: dict[str, str] | None = None) -> str:
    """One listing as the search tool hands it to the model."""
    kind = "FOR SALE" if row["type"] == "for_sale" else "FOR RENT"
    what = PROPERTY_KINDS.get(row.get("property_kind") or "", "").lower()
    agent = (agents or {}).get(row.get("agent_member_id") or "")
    bits = [f"[{row['id']}] {kind}{_status_note(row)}: {row['address']} -- "
            f"{row['beds']} bed, {row['baths']} bath, {row['parking']} car{', ' + what if what else ''}."]
    if row.get("headline"):
        bits.append(f"{row['headline'].rstrip('.')}.")
    bits.append(f"{price_line(row)}.")
    if row.get("open_home"):
        bits.append(f"Open/inspection: {row['open_home']}.")
    if agent:
        bits.append(f"Agent: {agent}.")
    return " ".join(bits)


def detail_text(row: dict, agents: dict[str, str] | None = None) -> str:
    """Everything the AI may say about one listing (lookup_listing)."""
    lines = [display_line(row, agents)]
    if row.get("description"):
        lines.append(f"Description: {row['description']}")
    if row.get("features"):
        lines.append("Features: " + ", ".join(row["features"]))
    if row["status"] in HISTORICAL:
        lines.append("This one is no longer available. Say so, don't give a sale price, and offer similar "
                     "available listings or to register their interest.")
    return "\n".join(lines)


def agent_names(repo: Repo) -> dict[str, str]:
    return {m["id"]: m["name"] for m in repo.list(TEAM, limit=200)}


# --- search ---------------------------------------------------------------------------------

@dataclass
class Filters:
    listing_type: str | None = None
    suburbs: list[str] = field(default_factory=list)
    min_beds: int | None = None
    max_beds: int | None = None
    min_price: int | None = None        # whole dollars for a sale, dollars a week for a rental
    max_price: int | None = None
    min_parking: int | None = None

    def as_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v not in (None, [], "")}


def price_range(row: dict) -> tuple[int | None, int | None]:
    if row["type"] == "for_sale":
        return row.get("price_min") or row.get("price_max"), row.get("price_max") or row.get("price_min")
    return row.get("rent_pw"), row.get("rent_pw")


def passes(row: dict, f: Filters, *, include_inactive: bool = False) -> bool:
    """v0's _passes, made safe for listings without numbers (they fail a budget filter
    rather than slipping through it -- see `unpriced`)."""
    if row["status"] in HIDDEN:
        return False
    if not include_inactive and row["status"] not in OFFERABLE:
        return False
    if f.listing_type and row["type"] != f.listing_type:
        return False
    if f.suburbs and (row.get("suburb") or "").strip().lower() not in {s.strip().lower() for s in f.suburbs}:
        return False
    if f.min_beds is not None and row["beds"] < f.min_beds:
        return False
    if f.max_beds is not None and row["beds"] > f.max_beds:
        return False
    if f.min_parking is not None and row["parking"] < f.min_parking:
        return False
    if f.min_price is None and f.max_price is None:
        return True
    # Budget. A sale guide is a range, so "under $2.5m" admits a $2.4m-$2.6m guide: the bottom
    # of it is within reach, and hiding it would hide genuinely relevant stock (v0's rule).
    low, high = price_range(row)
    if low is None:
        return False
    if f.max_price is not None and low > f.max_price:
        return False
    if f.min_price is not None and high < f.min_price:
        return False
    return True


def unpriced(row: dict, f: Filters) -> bool:
    """Matches everything except the budget, only because it has no numbers to compare."""
    if f.min_price is None and f.max_price is None:
        return False
    return price_range(row)[0] is None and passes(row, Filters(**{**f.__dict__, "min_price": None, "max_price": None}))


_STOP = frozenset("a an and are as at be but by for from has have i im in is it its me my of on or our so that the "
                  "their them there this to us was we were what with would you your want looking need like place "
                  "property home something somewhere around near close".split())
_WORD = re.compile(r"[a-z0-9]+")


def _words(text: str) -> set[str]:
    out = set()
    for w in _WORD.findall((text or "").lower()):
        if len(w) > 2 and w not in _STOP:
            out.add(w[:-1] if len(w) > 4 and w.endswith("s") else w)
    return out


def _score(row: dict, wanted: set[str]) -> int:
    if not wanted:
        return 0
    have = _words(" ".join(str(row.get(k) or "") for k in ("headline", "description", "property_kind", "address"))
                  + " " + " ".join(row.get("features") or []))
    return len(wanted & have)


def _price_key(row: dict) -> int:
    return price_range(row)[0] if price_range(row)[0] is not None else 10**12


@dataclass
class SearchResult:
    rows: list[dict]
    total: int
    unpriced: int
    filters: dict


def search(repo: Repo, f: Filters, *, query: str | None = None, include_inactive: bool = False,
           include_samples: bool = True, limit: int = DEFAULT_LIMIT) -> SearchResult:
    """Filter exactly, then order by how well each matches the customer's words (cheapest
    first on a tie, and when they gave no words at all)."""
    limit = max(1, min(int(limit or DEFAULT_LIMIT), MAX_LIMIT))
    where = {} if include_samples else {"is_sample": False}
    book = repo.list(LISTINGS, where or None, limit=1000)
    eligible = [r for r in book if passes(r, f, include_inactive=include_inactive)]
    no_price = sum(1 for r in book if unpriced(r, f))
    wanted = _words(query or "")
    ordered = sorted(eligible, key=lambda r: (-_score(r, wanted), _price_key(r), r["address"]))
    return SearchResult(ordered[:limit], len(eligible), no_price, f.as_dict())


def find(repo: Repo, ref: str, *, include_samples: bool = True) -> dict | None:
    """One listing by id, the agency's reference, or the words of its address."""
    ref = (ref or "").strip()
    if not ref:
        return None
    if ref.startswith("[") and "]" in ref:
        ref = ref[1:ref.index("]")]
    row = repo.get(LISTINGS, ref) if ref.startswith("lst") else None
    if row is None:
        where = {} if include_samples else {"is_sample": False}
        book = [r for r in repo.list(LISTINGS, where or None, limit=1000) if r["status"] not in HIDDEN]
        want = ref.lower()
        row = next((r for r in book if (r.get("ref") or "").lower() == want), None)
        if row is None:
            words = _WORD.findall(want)
            hits = [r for r in book if words and all(w in r["address"].lower() for w in words)]
            row = hits[0] if len(hits) == 1 else None
    if row is None or row["status"] in HIDDEN or (row.get("is_sample") and not include_samples):
        return None
    return row

"""Finding the best prompts in the sheet for one piece: the agent's `find_prompts`.

Given what is being made (an Instagram hero poster, a profile image, a reel...) and the
product it's for, find_prompts() returns the top 5 rows of the prompt sheet, best first.
They are the examples the text AI learns from when it writes the final prompt (final_prompt.py).

How a row is scored, in plain words:
- Fit for the job (W_JOB): does it make the same kind of thing? The row's category and
  template ids (and, less, its prompt) against the place (profile, Instagram, reel) and the
  template the owner chose.
- Fit for the product (W_PRODUCT): is it about a similar product or business? The row's
  industry (and, less, its style and prompt) against the product's name, category,
  description and the kind of business.
- Fit for the look (W_LOOK): the owner's own note ("warm evening light") against the row's
  style and prompt. With no note, its share goes to the other two.
- Small extras: the row lists the template the owner chose (+), it has the right shape (+),
  the team's score (+ or -), it's a sale prompt but there's no offer (-), it shows people,
  which FIGGO's pictures leave out (-).
Each column is compared on its own and then weighed, so a long prompt can't drown out a
one-word industry.

Then the five are picked:
- Variety: each next pick is the best row that is least like the ones already picked
  (maximal marginal relevance), so they aren't five versions of one idea.
- The product's own slot: the row that fits the product best is always among the five (if
  it fits at all), so the text AI sees how the team shoots this kind of product even when the
  template the owner chose pulls the other four from other industries.

The industry is never a filter. A perfume can learn from a skincare prompt when that prompt
suits the job better. Only the output (image or video) must match, and `require` (used for
real estate: only prompts about property, since an AI scene must never invent a property).

Words are matched as words and as ideas: "perfume", "parfum" and "scent" all also count as
the idea "fragrance" (CONCEPTS below), so the sheet and the owner can use different words.
When a good match is missed, add the word to CONCEPTS.

Plain code: no AI, no network, the same answer every time, and `why` says what matched.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from agent.sheet import PromptRow, Sheet

TOP = 5

# How much each part counts. Tuned on the demo sheet; tune again on the real one.
W_JOB, W_PRODUCT, W_LOOK = 0.40, 0.35, 0.15
B_TEMPLATE = 0.15        # the row lists the template the owner chose
B_SHAPE = 0.04           # same aspect ratio
B_SCORE = 0.05           # team score 5 -> +0.05, 3 -> 0, 1 -> -0.05
P_SALE = 0.15            # a sale or offer prompt, but this piece has no offer
P_PEOPLE = 0.05          # people, faces or hands: FIGGO's pictures leave them out
MIN_RELEVANCE = 0.08     # below this a row isn't a fit at all
VARIETY = 0.25           # how much variety counts against relevance when picking the five
PRODUCT_SLOT_MIN = 0.10  # the product's own slot needs at least this much fit for the product

# Within each fit, how much each column counts.
JOB_FIELDS = (("label", 0.7), ("prompt", 0.3))
PRODUCT_FIELDS = (("industry", 0.6), ("style", 0.15), ("prompt", 0.25))
LOOK_FIELDS = (("style", 0.5), ("prompt", 0.5))

# --- Words and ideas ------------------------------------------------------------------------

STOP = frozenset("""
a an and are as at be been but by for from has have in into is it its of on onto or so that the
their them then there these this those to up use used using was were with without you your our
we us very more most all any each every some such than too also just only not no do does
uploaded upload preserve preserving exact exactly unchanged keep keeping make create add show
ultra quality hd px output specifications specification resolution available maximum highest
product
""".split())

# Ideas (left) and the words that mean them (right). A word can belong to more than one idea,
# and a broad idea (beauty) sits beside the narrow one (fragrance), so near neighbours match a
# little. Words are written as the stemmer leaves them: singular, lower case, no accents.
CONCEPTS: dict[str, str] = {
    # What the product is
    "beauty": "beauty cosmetic skincare makeup fragrance perfume parfum serum moisturiser "
              "moisturizer lipstick haircare shampoo nail salon spa wellness",
    "skincare": "skincare skin serum moisturiser moisturizer cleanser toner lotion facial "
                "spf sunscreen balm mask dropper",
    "makeup": "makeup cosmetic lipstick lip mascara foundation eyeshadow blush gloss palette",
    "fragrance": "fragrance perfume parfum scent cologne eau attar oud mist candle",
    "haircare": "haircare hair shampoo conditioner",
    "food": "food burger pizza cake pastry bakery bread dessert chocolate snack meal dish "
            "breakfast lunch dinner brunch croissant cookie doughnut donut plate restaurant",
    "drink": "drink coffee latte espresso cappuccino tea matcha juice smoothie beverage "
             "cocktail wine beer cup",
    "cafe": "cafe coffee latte espresso barista restaurant bistro eatery",
    "fashion": "fashion clothing apparel dress shirt tee jacket coat jean outfit garment "
               "shoe sneaker boot hat scarf activewear knitwear",
    "accessories": "accessory jewellery jewelry ring necklace earring bracelet pendant watch "
                   "sunglass bag handbag wallet",
    "jewellery": "jewellery jewelry ring necklace earring bracelet pendant gold silver gem diamond",
    "home": "home homeware decor interior candle vase cushion furniture lamp lighting ceramic "
            "linen bedding kitchenware plant print artwork",
    "property": "property house apartment townhouse realestate listing rental bedroom backyard "
                "exterior facade driveway acreage",
    "fitness": "fitness gym workout supplement protein vitamin activewear yoga sport training",
    "health": "health healthcare clinic medical dental physio",
    "pet": "pet dog cat puppy kitten treat",
    "tech": "tech gadget device electronic headphone earbud speaker phone charger smart",
    "event": "event party balloon wedding birthday celebration florist flower bouquet",
    "gift": "gift hamper present bundle giftset",
    "brand": "brand logo branding wordmark d2c dtc ecommerce",
    # What the picture or video is for
    "hero": "hero showcase spotlight centrepiece centerpiece signature",
    "poster": "poster ad advert advertisement campaign banner flyer",
    "sale": "sale discount offer promo promotion deal clearance markdown",
    "launch": "launch new arrival introducing opening release drop",
    "lifestyle": "lifestyle everyday routine scene lived",
    "flatlay": "flatlay overhead knolling",
    "closeup": "closeup macro detail texture",
    "info": "info information feature ingredient note callout benefit spec",
    "studio": "studio seamless backdrop plain minimal catalogue catalog",
    "natural": "natural nature outdoor garden botanical sunlight daylight window organic leaf",
    "thumbnail": "thumbnail profile listing website catalogue shop store marketplace doordash",
    "social": "instagram insta ig facebook fb social feed post story reel tiktok",
    "people": "person people model woman man girl boy hand finger face presenter barista "
              "customer family ugc",
    "season": "christmas festive holiday xmas diwali eid easter valentine anniversary eofy "
              "summer winter spring autumn",
    # The look
    "luxury": "luxury luxurious premium elegant sophisticated luxe opulent upscale",
    "warm": "warm golden amber sunset cosy cozy honey",
    "fresh": "fresh airy coastal ocean beach sea water aqua",
    "moody": "moody dark dramatic black cinematic noir shadow",
    "bright": "bright colourful colorful vibrant playful bold pop",
    "soft": "soft pastel gentle calm serene",
    # How a video moves
    "pushin": "pushin dolly approach",
    "turn": "turn rotate rotation spin orbit turntable 360",
    "sweep": "sweep glint shine shimmer sparkle gleam",
    "reveal": "reveal unveil unbox unboxing emerge",
    "float": "float levitate levitating hover suspended weightless",
    "pan": "pan slide tracking glide walkthrough drone flythrough",
    "liquid": "liquid splash pour drip droplet honey wave ripple",
}

# Two-word phrases that mean one idea. Both words are used up by the phrase.
PHRASES: dict[tuple[str, str], tuple[str, ...]] = {
    ("flat", "lay"): ("flatlay",), ("top", "down"): ("flatlay",), ("bird", "eye"): ("flatlay",),
    ("close", "up"): ("closeup",), ("push", "in"): ("pushin",), ("zoom", "in"): ("pushin",),
    ("real", "estate"): ("property",), ("for", "sale"): ("property",), ("for", "lease"): ("property",),
    ("living", "room"): ("property", "home"), ("open", "home"): ("property",),
    ("new", "arrival"): ("launch",), ("just", "landed"): ("launch",), ("coming", "soon"): ("launch",),
    ("just", "listed"): ("property", "launch"), ("hero", "product"): ("hero",),
    ("light", "sweep"): ("sweep",), ("walk", "through"): ("pan",), ("fly", "through"): ("pan",),
    ("direct", "consumer"): ("brand",), ("product", "info"): ("info",),
    ("before", "after"): ("people",), ("white", "background"): ("studio",),
    ("website", "thumbnail"): ("thumbnail",), ("profile", "image"): ("thumbnail",),
    ("home", "decor"): ("home",), ("new", "year"): ("season",), ("mother", "day"): ("season",),
    ("product", "listing"): ("thumbnail",), ("hand", "made"): (), ("hand", "crafted"): (),
    ("hand", "poured"): ("home",), ("hand", "painted"): (),
    # "cream" alone is a colour or milk as often as a skincare product.
    ("face", "cream"): ("skincare", "beauty"), ("eye", "cream"): ("skincare", "beauty"),
    ("hand", "cream"): ("skincare", "beauty"), ("night", "cream"): ("skincare", "beauty"),
    ("day", "cream"): ("skincare", "beauty"), ("body", "cream"): ("skincare", "beauty"),
}

_CONCEPTS_OF: dict[str, tuple[str, ...]] = {}
for _idea, _words in CONCEPTS.items():
    for _w in _words.split():
        _CONCEPTS_OF[_w] = _CONCEPTS_OF.get(_w, ()) + (_idea,)

_WORD = re.compile(r"[a-z0-9]+")
IDEA = "~"        # marks an idea among the words: "~fragrance"

# Words that end in s but aren't plurals.
NO_STEM = frozenset("christmas canvas lens series species news always perhaps does yes plus atlas "
                    "glass dress".split())


def _fold(text: str) -> str:
    """Lower case, accents off (café -> cafe), & -> and."""
    text = unicodedata.normalize("NFKD", text.replace("&", " and "))
    return "".join(c for c in text if not unicodedata.combining(c)).lower()


def stem(word: str) -> str:
    """A light, safe stemmer: plurals only (serums -> serum, accessories -> accessory)."""
    if word in NO_STEM:
        return word
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith(("ches", "shes", "sses", "xes")):
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith(("ss", "us", "is", "ous")):
        return word[:-1]
    return word


NEGATIONS = frozenset("no without never not nor".split())


def terms(text: str) -> list[str]:
    """The words and ideas in `text`, in order. A word right after "no", "without"... is
    left out: "no people, no text" is about neither."""
    words = _WORD.findall(_fold(text))
    out: list[str] = []
    i = 0
    while i < len(words):
        if i and words[i - 1] in NEGATIONS:
            i += 1
            continue
        pair = (stem(words[i]), stem(words[i + 1])) if i + 1 < len(words) else None
        if pair in PHRASES:
            out.extend(IDEA + idea for idea in PHRASES[pair])
            i += 2
            continue
        word = stem(words[i])
        i += 1
        ideas = _CONCEPTS_OF.get(word, ())
        if word not in STOP and len(word) > 1 and not word.isdigit():
            out.append(word)
        out.extend(IDEA + idea for idea in ideas)
    return out


def template_words(template_id: str) -> str:
    """A template id as words: hero_poster -> "hero poster"."""
    return template_id.replace("_", " ")


# --- Vectors ----------------------------------------------------------------------------------

Vector = dict[str, float]


def _counts(text: str, weight: float = 1.0) -> Counter:
    counts: Counter = Counter()
    for t in terms(text):
        counts[t] += weight
    return counts


def _vector(counts: Counter, idf: dict[str, float], *, known_only: bool = False) -> Vector:
    vec = {t: (1 + math.log(1 + c)) * idf.get(t, 0.0 if known_only else 1.0)
           for t, c in counts.items() if c > 0}
    vec = {t: w for t, w in vec.items() if w > 0}
    norm = math.sqrt(sum(w * w for w in vec.values()))
    return {t: w / norm for t, w in vec.items()} if norm else {}


def cosine(a: Vector, b: Vector) -> float:
    if len(a) > len(b):
        a, b = b, a
    return sum(w * b.get(t, 0.0) for t, w in a.items())


@dataclass(frozen=True)
class _Indexed:
    row: PromptRow
    fields: dict[str, Vector]        # label (category + templates), industry, style, prompt
    whole: Vector                    # everything: for variety, and for `why`
    ideas: frozenset[str]            # every idea in the row
    is_sale: bool
    has_people: bool


class Index:
    """The sheet, ready to search. Build it once per sheet (it's cheap)."""

    def __init__(self, sheet: Sheet) -> None:
        rows = sheet.active()
        texts = {r.id: self._texts(r) for r in rows}
        wholes = {r.id: sum((_counts(t, w) for t, w in self._whole(r)), Counter()) for r in rows}
        df: Counter = Counter()
        for counts in wholes.values():
            df.update(counts.keys())
        n = len(rows)
        self.idf = {t: math.log((n + 1) / (d + 1)) + 1 for t, d in df.items()}
        self.items: list[_Indexed] = []
        for r in rows:
            fields = {name: _vector(_counts(text), self.idf) for name, text in texts[r.id].items()}
            ideas = frozenset(t[1:] for t in wholes[r.id] if t.startswith(IDEA))
            label_and_prompt = _counts(texts[r.id]["label"]) + _counts(r.prompt)
            self.items.append(_Indexed(
                row=r, fields=fields, whole=_vector(wholes[r.id], self.idf), ideas=ideas,
                is_sale=IDEA + "sale" in label_and_prompt, has_people="people" in ideas))

    @staticmethod
    def _texts(r: PromptRow) -> dict[str, str]:
        return {"label": " ".join([r.category, *(template_words(t) for t in r.templates)]),
                "industry": r.industry, "style": r.style, "prompt": r.prompt}

    @staticmethod
    def _whole(r: PromptRow) -> list[tuple[str, float]]:
        return [(r.industry, 1.0), (r.category, 1.0), (" ".join(template_words(t) for t in r.templates), 1.0),
                (r.style, 1.5), (r.prompt, 1.0)]

    def query(self, text: str) -> Vector:
        """A query's vector. Words the sheet never uses can't match anything, so they're left
        out; otherwise they'd only shrink every score."""
        return _vector(_counts(text), self.idf, known_only=True)


def _fit(query: Vector, item: _Indexed, fields: tuple[tuple[str, float], ...]) -> float:
    """How well `query` fits the row's `fields`, weighed; empty columns don't count."""
    if not query:
        return 0.0
    used = [(item.fields[name], weight) for name, weight in fields if item.fields[name]]
    total = sum(weight for _, weight in used)
    return sum(weight * cosine(query, vec) for vec, weight in used) / total if total else 0.0


# --- The search ---------------------------------------------------------------------------------

@dataclass(frozen=True)
class Want:
    """What is being made, in words. pieces.want_for() builds one from a listing request."""
    output: str                      # image or video
    job: str                         # e.g. "instagram post poster social media feed hero poster"
    product: str                     # e.g. "Hydrating Serum Skincare ... Beauty & Wellness"
    look: str = ""                   # the owner's note, if any
    template: str | None = None      # the template id the owner chose, if any
    aspect_ratio: str | None = None
    offer: bool = False              # there is a real offer to show
    require: tuple[str, ...] = ()    # ideas a row must have (real estate: "property")


@dataclass(frozen=True)
class Found:
    row: PromptRow
    score: float                     # how well it fits (the variety step doesn't change it)
    parts: dict[str, float]          # the score's parts, for `why` and for tuning
    matched: tuple[str, ...]         # the words and ideas it matched, strongest first

    def why(self) -> str:
        shown = [m.replace(IDEA, "≈") for m in self.matched[:8]]
        extras = [name for name in ("template", "shape") if self.parts.get(name, 0) > 0]
        extras += [name for name in ("sale", "people") if self.parts.get(name, 0) < 0]
        text = ", ".join(shown) if shown else "no shared words"
        return text + (f" (+{', '.join(extras)})" if extras else "")


def _relevance(item: _Indexed, want: Want, q_job: Vector, q_product: Vector, q_look: Vector) -> dict[str, float]:
    if q_look:
        w_job, w_product, w_look = W_JOB, W_PRODUCT, W_LOOK
    else:
        share = (W_JOB + W_PRODUCT + W_LOOK) / (W_JOB + W_PRODUCT)
        w_job, w_product, w_look = W_JOB * share, W_PRODUCT * share, 0.0
    r = item.row
    return {
        "job": w_job * _fit(q_job, item, JOB_FIELDS),
        "product": w_product * _fit(q_product, item, PRODUCT_FIELDS),
        "look": w_look * _fit(q_look, item, LOOK_FIELDS),
        "template": B_TEMPLATE if want.template and want.template in r.templates else 0.0,
        "shape": B_SHAPE if want.aspect_ratio and r.aspect_ratio == want.aspect_ratio else 0.0,
        "score": B_SCORE * (r.score - 3) / 2 if r.score is not None else 0.0,
        "sale": -P_SALE if item.is_sale and not want.offer else 0.0,
        "people": -P_PEOPLE if item.has_people else 0.0,
    }


def _matched(item: _Indexed, queries: list[Vector]) -> tuple[str, ...]:
    strength: dict[str, float] = {}
    for q in queries:
        for t, w in q.items():
            if t in item.whole:
                strength[t] = strength.get(t, 0.0) + w * item.whole[t]
    return tuple(t for t, _ in sorted(strength.items(), key=lambda kv: (-kv[1], kv[0])))


def find_prompts(index: Index, want: Want, k: int = TOP) -> list[Found]:
    """The best `k` rows for `want`, best first. Fewer when fewer rows fit at all."""
    q_job = index.query(want.job + " " + (template_words(want.template) if want.template else ""))
    q_product = index.query(want.product)
    q_look = index.query(want.look) if want.look.strip() else {}

    scored: list[tuple[float, _Indexed, dict[str, float]]] = []
    for item in index.items:
        if item.row.output != want.output or not set(want.require) <= item.ideas:
            continue
        parts = _relevance(item, want, q_job, q_product, q_look)
        score = sum(parts.values())
        if score >= MIN_RELEVANCE:
            scored.append((score, item, parts))
    scored.sort(key=lambda s: (-s[0], s[1].row.id))

    # Variety: each next pick is the best fit that is least like the ones already picked.
    picked: list[tuple[float, _Indexed, dict[str, float]]] = []
    candidates = list(scored)
    while candidates and len(picked) < k:
        def value(entry: tuple[float, _Indexed, dict[str, float]]) -> float:
            closest = max((cosine(entry[1].whole, p[1].whole) for p in picked), default=0.0)
            return (1 - VARIETY) * entry[0] - VARIETY * closest
        best = max(enumerate(candidates), key=lambda e: (value(e[1]), -e[0]))[1]
        candidates.remove(best)
        picked.append(best)

    # The product's own slot: the best fit for the product itself is always among them
    # (never one pushed down on purpose: a sale prompt without an offer, people).
    unpenalised = [s for s in scored if min(s[2].values()) >= 0]
    if picked and unpenalised and k > 1:
        for_product = max(unpenalised, key=lambda s: (s[2]["product"], s[0]))
        if for_product[2]["product"] >= PRODUCT_SLOT_MIN and for_product not in picked:
            picked[-1 if len(picked) == k else len(picked):] = [for_product]

    picked.sort(key=lambda s: (-s[0], s[1].row.id))
    queries = [q for q in (q_job, q_product, q_look) if q]
    return [Found(row=item.row, score=round(score, 4),
                  parts={name: round(v, 4) for name, v in parts.items() if v},
                  matched=_matched(item, queries))
            for score, item, parts in picked]

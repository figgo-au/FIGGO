"""The facts the AI front desk is allowed to state about the business.

Owners write these in plain words (or answer the starter questions). The assistant reads
every active item in its system prompt and is told to answer from them and nothing else, so
a question the owner never answered becomes "let me get someone to confirm that", not a
guess. A business's whole knowledge base is small (typically a few thousand words), which is
why it's read in full rather than searched: no retrieval misses, and a customer writing in
Hindi still gets an answer from English facts.
"""

from __future__ import annotations

from crm.repo import Repo
from crm.tables import KNOWLEDGE

MAX_ITEMS = 120
MAX_BODY = 4000
MAX_TOTAL_CHARS = 40000      # ~10k tokens: plenty for a small business, cheap with caching

# Questions an owner can answer to get started; each answer becomes one item.
STARTER_QUESTIONS: dict[str, list[str]] = {
    "_all": [
        "Where are you, and is there parking or public transport nearby?",
        "What do you charge, or how do you talk about price? (Leave blank and the AI will never quote one.)",
        "What should someone bring or know before their first visit?",
        "What's your cancellation or rescheduling policy?",
    ],
    "real_estate": [
        "How does someone book a private inspection, and how long are they?",
        "Do you offer free appraisals? What happens at one?",
        "What do tenants need to apply for a rental?",
        "Who should a landlord talk to about property management?",
    ],
    "trades": [
        "What areas do you cover, and do you charge a call-out fee?",
        "Do you do emergency jobs after hours?",
        "Are you licensed and insured? (Licence numbers can go here.)",
    ],
    "beauty": [
        "Which treatments do you offer, and how long does each take?",
        "Do you need a patch test or consultation first for any service?",
    ],
    "fitness": [
        "What classes or sessions do you run, and is there a free trial?",
        "What are your membership options?",
    ],
    "cafe": ["Do you take bookings, and for how many?", "Do you cater for dietary requirements?"],
    "restaurant": ["Do you take bookings, and for how many?", "Do you cater for dietary requirements?"],
}


def starter_questions(industry: str | None) -> list[str]:
    return STARTER_QUESTIONS.get(industry or "", []) + STARTER_QUESTIONS["_all"]


def items(repo: Repo, *, active_only: bool = True) -> list[dict]:
    return repo.list(KNOWLEDGE, {"active": True} if active_only else None, order="created_at", limit=MAX_ITEMS)


def add(repo: Repo, *, title: str, body: str, category: str | None = None, source: str = "manual",
        is_sample: bool = False) -> dict:
    title, body = " ".join((title or "").split())[:200], (body or "").strip()[:MAX_BODY]
    if not title or not body:
        raise ValueError("an answer needs a question or title and some text")
    if repo.count(KNOWLEDGE, {"active": True}) >= MAX_ITEMS:
        raise ValueError(f"the knowledge base holds up to {MAX_ITEMS} answers; remove an old one first")
    return repo.insert(KNOWLEDGE, {"title": title, "body": body, "category": category, "source": source,
                                   "is_sample": is_sample})


def update(repo: Repo, item_id: str, fields: dict) -> dict:
    changes = {k: v for k, v in fields.items() if k in ("title", "body", "category", "active")}
    if "title" in changes:
        changes["title"] = " ".join((changes["title"] or "").split())[:200]
        if not changes["title"]:
            raise ValueError("a title can't be empty")
    if "body" in changes:
        changes["body"] = (changes["body"] or "").strip()[:MAX_BODY]
        if not changes["body"]:
            raise ValueError("an answer can't be empty")
    return repo.update(KNOWLEDGE, item_id, **changes)


def as_text(repo: Repo, *, include_samples: bool = True) -> str:
    """Every active answer, as the assistant reads it. Capped so one runaway paste can't
    make every reply expensive. Sample answers only where samples are allowed (the demo and
    test threads, see assistant/engine.samples_allowed)."""
    out, total = [], 0
    for it in items(repo):
        if it.get("is_sample") and not include_samples:
            continue
        chunk = f"### {it['title']}\n{it['body']}"
        if total + len(chunk) > MAX_TOTAL_CHARS:
            break
        out.append(chunk)
        total += len(chunk)
    return "\n\n".join(out)

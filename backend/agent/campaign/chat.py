"""A campaign's conversation: the owner's message in, the planner's reply out, saved.

Built on the same loop and chat model as the listing assistant (agent/loop.py, llm.py),
with its own tools (tools.py) and instructions. The instructions are made fresh on every
turn from four parts, so a better playbook or newer listing details apply at once:

    system_prompt.md        how the planner works, and its rules
    playbooks/platforms.md  what works on Instagram and Facebook, for everyone
    playbooks/<kind>.md     insights for this kind of business (real estate, restaurants,
                            gadgets; general for the rest)
    What you know           today's date (Sydney), the business and its About section, the
                            places and listings the owner chose, photos added in the chat,
                            and the saved plan

Giving the planner these up front, rather than as tools to call, saves a model round trip on
every turn, which the owner would otherwise wait for.
"""

from __future__ import annotations

import dataclasses
import json
import logging
from functools import cache
from pathlib import Path

import business_profile
import businesses
import photos
import products
from agent import llm, loop
from agent.campaign import store
from agent.campaign.tools import TOOLS, CampaignContext, now_sydney, summary
from agent.conversation import ConversationError

log = logging.getLogger(__name__)

HERE = Path(__file__).resolve().parent
PLAYBOOK_FOR = {"real_estate": "real_estate", "cafes_restaurants": "restaurants",
                "electronics_gadgets": "gadgets"}
MAX_LISTINGS = 40
DESCRIPTION_CHARS = 400


@cache
def _read(name: str) -> str:
    return (HERE / name).read_text(encoding="utf-8")


def playbook_for(category: str) -> str:
    """The platform playbook and the one for this kind of business."""
    kind = PLAYBOOK_FOR.get(category, "general")
    return _read("playbooks/platforms.md") + "\n\n" + _read(f"playbooks/{kind}.md")


def _listing_facts(product: dict, photo_count: int) -> dict:
    facts = {
        "id": product["id"], "name": product["name"], "category": product.get("category"),
        "price": product.get("price_text"),
        "description": (product.get("description") or "")[:DESCRIPTION_CHARS],
        "features": (product.get("features") or [])[:8],
        "availability": product.get("availability"),
        "details": product.get("custom_fields") or [],
        "photos": photo_count,
    }
    if product.get("ai_tagline"):
        facts["tagline"] = product["ai_tagline"]
    return {k: v for k, v in facts.items() if v not in (None, "", [])}


def _allowed_listings(business_id: str, campaign: dict) -> list[dict]:
    chosen = campaign.get("product_ids")
    found = [p for p in products.list_for(business_id) if chosen is None or p["id"] in chosen]
    return found[:MAX_LISTINGS]


def _words(product: dict) -> str:
    details = " ".join(str(d.get("value", "")) for d in product.get("custom_fields") or []
                       if isinstance(d, dict))
    return " ".join(str(x) for x in (product.get("name"), product.get("price_text"),
                                     product.get("description"), " ".join(product.get("features") or []),
                                     details, product.get("ai_tagline"), product.get("ai_description"))
                    if x)


def _owner_words(messages: list[dict], text: str) -> str:
    said = [m["content"] for m in messages
            if m.get("role") == "user" and isinstance(m.get("content"), str)]
    return "\n".join([*said, text])


def context_for(business: dict, campaign: dict, owner_words: str = "") -> tuple[CampaignContext, str]:
    """The tools' context and the planner's instructions, for one turn."""
    business_id = business["id"]
    profile = business_profile.get(business_id)
    listings = _allowed_listings(business_id, campaign)
    counts = photos.list_for(business_id, [p["id"] for p in listings])
    facts = {p["id"]: _listing_facts(p, len(counts.get(p["id"], []))) for p in listings}
    chat_photos = [{"id": p["id"], "note": p.get("note") or ""} for p in campaign.get("photos") or []]
    now = now_sydney()

    known = {
        "today": f"{now:%A} {now.date().isoformat()} (Sydney time)",
        "business": {"name": business["name"],
                     "kind": businesses.CATEGORIES.get(business["category"], business["category"]),
                     **business_profile.for_planner(profile)},
        "places_chosen_for_this_campaign": list(campaign.get("platforms") or []),
        "listings_chosen_for_this_campaign": list(facts.values()),
        "photos_added_in_this_chat": chat_photos,
        "saved_plan": campaign.get("plan"),
    }
    instructions = (_read("system_prompt.md") + "\n\n# Playbooks\n\n" + playbook_for(business["category"])
                    + "\n\n# What you know\n\n" + json.dumps(known, ensure_ascii=False, default=str))
    ctx = CampaignContext(
        business=business, product_id="", session_id=campaign["id"],
        user_id=campaign.get("started_by"), owner_words=owner_words,
        platforms=tuple(campaign.get("platforms") or ()), listings=facts,
        photo_ids=tuple(p["id"] for p in chat_photos), today=now.date(),
        facts=" ".join([*(_words(p) for p in listings), profile.get("about") or ""]))
    return ctx, instructions


def send(business: dict, campaign_id: str, text: str, *, on_event: loop.Event | None = None,
         user_id: str | None = None) -> loop.TurnResult:
    """The owner's message: run one turn and save it. Raises ConversationError."""
    if not llm.is_configured():
        raise ConversationError("not_configured", "The planner isn't set up on this server yet.")
    campaign = store.begin_turn(business["id"], campaign_id)
    if campaign is None:
        if store.get(business["id"], campaign_id) is None:
            raise ConversationError("not_found", "That campaign doesn't exist.")
        raise ConversationError("busy", "FIGGO is still answering your last message.")
    try:
        ctx, instructions = context_for(business, campaign, _owner_words(campaign["messages"], text))
        if user_id:
            ctx = dataclasses.replace(ctx, user_id=user_id)
        result = loop.run_turn(campaign["messages"], text, ctx, on_event=on_event,
                               tool_list=TOOLS, system_prompt=instructions)
    except llm.LLMError as exc:
        store.end_turn(business["id"], campaign_id)
        log.error("campaign turn failed (campaign %s): %s", campaign_id, exc)
        if exc.kind == "unavailable":
            raise ConversationError("unavailable", "FIGGO couldn't be reached. Please try again "
                                                   "in a minute.") from exc
        raise ConversationError("rejected", "Something went wrong on our side. Please try again.") from exc
    except BaseException:
        store.end_turn(business["id"], campaign_id)
        raise

    usage = llm.Usage.from_dict(campaign["usage"])
    usage.add(result.usage)
    store.end_turn(business["id"], campaign_id, result.messages, usage.as_dict(), llm.model_name())
    return result


# --- What the owner sees -------------------------------------------------------------------

def _arguments(call: dict) -> dict:
    try:
        value = json.loads((call.get("function") or {}).get("arguments") or "{}")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def _tool_result(message: dict) -> dict:
    try:
        value = json.loads(message.get("content") or "")
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


def shown_messages(messages: list[dict]) -> list[dict]:
    """The conversation as the owner sees it, in order:
        {role: user, text}            what they wrote (answers to a card come as text too)
        {role: assistant, text}       the planner's words
        {role: questions, id, intro, questions, answered}   a question card
        {role: plan, summary}         the planner saved the plan (the plan itself is the
                                      campaign's, shown in full beside the chat)
    Text the model wrote alongside a tool call is left out (it's said again after)."""
    shown: list[dict] = []
    asked: set[str] = set()
    for m in messages:
        role = m.get("role")
        if role == "user" and isinstance(m.get("content"), str):
            for card in shown:
                if card["role"] == "questions":
                    card["answered"] = True
            shown.append({"role": "user", "text": m["content"]})
        elif role == "assistant" and m.get("tool_calls"):
            for call in m["tool_calls"]:
                if (call.get("function") or {}).get("name") != "ask_owner":
                    continue
                args = _arguments(call)
                asked.add(call.get("id", ""))
                shown.append({"role": "questions", "id": call.get("id", ""),
                              "intro": args.get("intro") or "", "questions": args.get("questions") or [],
                              "answered": False})
        elif role == "assistant" and m.get("content"):
            text = m["content"]
            card = shown[-1] if shown and shown[-1]["role"] == "questions" else None
            if card is not None and not card["answered"]:
                # The words that came with a card go above it.
                if text not in (card["intro"], loop.ENDED_BY_TOOL):
                    shown.insert(len(shown) - 1, {"role": "assistant", "text": text})
                continue
            shown.append({"role": "assistant", "text": text})
        elif role == "tool":
            result = _tool_result(m)
            if m.get("tool_call_id") in asked and "error" in result:
                # A card the tool refused was never shown to the owner.
                shown = [s for s in shown if not (s["role"] == "questions" and s["id"] == m.get("tool_call_id"))]
            elif result.get("saved") is True:
                shown.append({"role": "plan", "summary": result.get("summary") or {}})
    return shown


def shown_campaign(campaign: dict) -> dict:
    plan = campaign.get("plan")
    return {
        "id": campaign["id"], "title": campaign.get("title") or "", "status": campaign["status"],
        "platforms": list(campaign.get("platforms") or []),
        "product_ids": campaign.get("product_ids"),
        "plan": plan, "summary": summary(plan) if plan else None,
        "photos": [{k: p.get(k) for k in ("id", "width", "height", "note")}
                   for p in campaign.get("photos") or []],
        "busy": campaign.get("turn_started_at") is not None,
        "created_at": campaign.get("created_at"), "updated_at": campaign.get("updated_at"),
    }


def view(business_id: str, campaign_id: str) -> dict | None:
    campaign = store.get(business_id, campaign_id)
    if campaign is None:
        return None
    return {"campaign": shown_campaign(campaign), "messages": shown_messages(campaign["messages"]),
            "configured": llm.is_configured()}

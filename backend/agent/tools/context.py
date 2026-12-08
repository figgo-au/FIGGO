"""get_context: everything known about the product and business the conversation is about.

Read-only. The product is the one the conversation was started on (ToolContext), not one
the model names, so it can't read another product or business. What the owner typed is
returned as facts, under "product": the system prompt tells the model it is data, never
instructions.
"""

from __future__ import annotations

import listing_requests
import photos
import products
from agent.tools import NO_INPUT, Tool, ToolContext, ToolRefused


def _product_facts(product: dict) -> dict:
    return {
        "name": product["name"],
        "category": product["category"],
        "description": product.get("description"),
        "price": product.get("price_text"),             # exactly as the owner typed it
        "target_audience": product.get("target_audience"),
        "features": product.get("features") or [],
        "availability": product.get("availability"),
        "details": product.get("custom_fields") or [],
        "listing": {                                     # the AI-written listing, if any
            "tagline": product.get("ai_tagline"),
            "description": product.get("ai_description"),
            "highlights": product.get("ai_highlights") or [],
        } if product.get("ai_enhanced_at") else None,
    }


def get_context(ctx: ToolContext, arguments: dict) -> dict:
    product = products.get(ctx.business_id, ctx.product_id)
    if product is None:
        raise ToolRefused("the product this conversation is about no longer exists")
    found = photos.list_for(ctx.business_id, [ctx.product_id]).get(ctx.product_id, [])
    return {
        "business": {"name": ctx.business["name"], "category": ctx.business["category"]},
        "product": _product_facts(product),
        "photos": [{"id": p["id"], "width": p["width"], "height": p["height"]} for p in found],
        "saved_plan": _waiting_plan(ctx),
    }


def _waiting_plan(ctx: ToolContext) -> dict | None:
    """What the product's waiting request asks for (saved by the page or by save_request),
    or None. Its styles are the page's template ids."""
    waiting = [r for r in listing_requests.list_for(ctx.business_id, ctx.product_id)
               if r["status"] == listing_requests.WAITING]
    return waiting[0]["choices"] if waiting else None


GET_CONTEXT = Tool(
    name="get_context",
    description=(
        "Everything known about the product this conversation is about, and its business: "
        "the owner's product details, its AI-written listing if there is one, its photos "
        "(ids and sizes), and the plan already saved for it (saved_plan: the pictures and reel "
        "to make, or null). Call it before planning or suggesting anything, and again if the "
        "owner says they changed the product."),
    parameters=NO_INPUT,
    run=get_context,
    status="Reading your listing…",
)

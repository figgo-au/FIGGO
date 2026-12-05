"""A live check of the configured chat model: one short conversation turn with tools.

    cd backend && .venv/Scripts/python -m agent.smoke              (Windows)
    cd backend && .venv/Scripts/python -m agent.smoke --models     (list the model ids)

Run it after changing the AGENT_LLM_* settings, for example when switching to OpenAI. It
uses a made-up product, not the database, and spends a few cents' worth of tokens at most
(nothing on a free tier). Passes when the model calls get_context and then replies in words.
"""

from __future__ import annotations

import sys

import config
from agent import llm, loop
from agent.tools import Tool, ToolContext
from agent.tools.context import GET_CONTEXT

SAMPLE = {
    "business": {"name": "Coastal Candle Co.", "category": "home_living"},
    "product": {
        "name": "Salt & Driftwood soy candle", "category": "Candles",
        "description": "Hand-poured soy wax candle with a cotton wick. Smells like a sea breeze.",
        "price": "$34.95", "target_audience": "People decorating a calm, beachy home",
        "features": ["40-hour burn", "Reusable amber glass jar"], "availability": "in_stock",
        "details": [], "listing": None,
    },
    "photos": [{"id": "photo-1", "width": 1600, "height": 1600}],
}

SAMPLE_CONTEXT = Tool(name=GET_CONTEXT.name, description=GET_CONTEXT.description,
                      parameters=GET_CONTEXT.parameters, run=lambda ctx, args: SAMPLE,
                      status=GET_CONTEXT.status)

MESSAGE = "Hi! I'd like to promote this candle for Christmas. What do you suggest?"


def list_models() -> None:
    for model in llm._openai_client().models.list():
        print(model.id)


def main() -> int:
    if not llm.is_configured():
        print("Not set up: AGENT_LLM_API_KEY and AGENT_LLM_MODEL must be set in backend/.env")
        return 1
    if "--models" in sys.argv:
        list_models()
        return 0

    where = config.AGENT_LLM_BASE_URL or "OpenAI"
    print(f"Model {config.AGENT_LLM_MODEL} at {where}\n")
    print(f"Owner: {MESSAGE}\n")
    print("Agent: ", end="", flush=True)

    def show(kind: str, data: dict) -> None:
        if kind == "text":
            print(data["text"], end="", flush=True)
        elif kind == "status":
            print(f"[{data['tool']}: {data['text']}]\n       ", end="", flush=True)

    ctx = ToolContext(business={"id": "smoke-test", **SAMPLE["business"]},
                      product_id="smoke-product", session_id="smoke")
    try:
        result = loop.run_turn([], MESSAGE, ctx, on_event=show, tool_list=[SAMPLE_CONTEXT])
    except llm.LLMError as exc:
        print(f"\n\nFAILED ({exc.kind}): {exc}")
        return 1

    usage = result.usage
    print(f"\n\nTools called: {result.tool_calls or 'none'}")
    print(f"Model calls: {usage.calls}, tokens in/out: {usage.input_tokens}/{usage.output_tokens}")
    ok = "get_context" in result.tool_calls and bool(result.reply.strip())
    print("PASSED" if ok else "CHECK: expected a get_context call and then a reply in words")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

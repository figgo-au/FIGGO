"""The campaign agent: a conversation with a business owner about one product, ending in a
campaign plan, and pictures and clips made once the owner approves it.

The plan, step by step: docs/AGENT_BACKEND_PLAN.md.

    llm.py           the chat model (any OpenAI-compatible service)
    loop.py          one turn: model <-> tools until it replies, within limits
    conversation.py  a turn, saved (what the API calls)
    sessions.py      saved conversations (figgo.agent_sessions)
    tools/           what the agent can look up or do
    smoke.py         a live check of the configured chat model
"""

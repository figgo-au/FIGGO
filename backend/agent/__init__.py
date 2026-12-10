"""The agent: a conversation with a business owner about one product, ending in a campaign
plan, and the pictures and reel made once the owner approves it.

The design is docs/AGENT_DESIGN.md; the backend plan, step by step, docs/AGENT_BACKEND_PLAN.md.

The conversation:

    llm.py           the chat model (any OpenAI-compatible service)
    loop.py          one turn: model <-> tools until it replies, within limits
    conversation.py  a turn, saved (what the API calls)
    sessions.py      saved conversations (figgo.agent_sessions)
    tools/           what the agent can look up or do
    smoke.py         a live check of the configured chat model

From a listing request to made files (plain code except one optional text-AI call):

    listing request (what the owner chose; listing_requests.py)
      -> pieces.py        one piece per picture or reel to make
      -> search.py        the top 5 prompts from the team's prompt sheet for each piece
      -> final_prompt.py  one final prompt per piece, written from those 5 (the text AI, or plain
                          rules without it), with FIGGO's rules added in code
      -> flow.py          a MakeJob per piece
      -> makers.py        the image and video tools take the job and make the file:
                          maker_openai.py (pictures), maker_runware.py (the reel)

The prompt sheet is sheet.py's prompt_sheet.csv: a DEMO until the team's tested sheet
replaces it (docs/HANDOVER_PROMPT_SHEET.md). The whole flow: docs/PROMPT_SEARCH.md.

Try it from backend/:  .venv/Scripts/python -m agent --help
"""

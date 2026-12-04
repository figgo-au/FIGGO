"""Pai: from what the owner asked for to the prompts the image and video models get.

The design is docs/PAI_AGENT.md (branch pai-agent-design). This package is the part that
turns a saved listing request into ready-to-make jobs. It is plain code except one optional
Claude call, and it makes nothing itself:

    listing request (what the owner chose; listing_requests.py)
      -> pieces.py        one piece per picture or reel to make
      -> search.py        the top 5 prompts from the team's prompt sheet for each piece
      -> final_prompt.py  one final prompt per piece, written from those 5 (Claude, or plain
                          rules without it), with FIGGO's rules added in code
      -> flow.py          a MakeJob per piece
      -> makers.py        the image and video tools take the job and make the file
                          (the contract; the real tools are still to build)

The prompt sheet is sheet.py's prompt_sheet.csv: a DEMO until the team's tested sheet
replaces it (docs/HANDOVER_PROMPT_SHEET.md). The whole flow, and who builds what next:
docs/PROMPT_SEARCH.md.

Try it from backend/:  .venv/Scripts/python -m pai --help
"""

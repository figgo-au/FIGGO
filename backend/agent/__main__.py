"""Try the agent's prompt search from the command line (run from backend/):

    .venv/Scripts/python -m agent check-sheet [sheet.csv]
        Checks a prompt sheet: every problem with its row number, and what's in it.

    .venv/Scripts/python -m agent search --product "Hydrating Serum, skincare" --place instagram --template hero_poster
        The top 5 prompts for one piece, and why each was picked.

    .venv/Scripts/python -m agent try agent/examples/serum.json [--ai] [--photo photo.jpg]
        A whole listing request: every piece, its top 5 and its final prompt. Without --ai the
        scenes are written by the rules; with --ai the chat model writes them (AGENT_LLM_* in
        backend/.env: OpenAI, a fraction of a cent a run).

    .venv/Scripts/python -m agent template-examples [--all] [--only ID ...] [--pick N]
        Finds each template's example: a photo on Unsplash (UNSPLASH_ACCESS_KEY) or a video
        on Pixabay (PIXABAY_API_KEY), both free, and
        writes it into agent/templates.json, to review before committing.

(Mac: .venv/bin/python.) Nothing here makes a picture or a video.
"""

from __future__ import annotations

import argparse
import json
import sys
import textwrap
from collections import Counter
from pathlib import Path

from agent import flow, sheet as sheets
from agent.pieces import pieces_from, want_for
from agent.search import Index, find_prompts

PLACES = ("profile", "instagram", "facebook", "reel")


def _sheet(path: str | None) -> sheets.Sheet:
    try:
        return sheets.load(path or sheets.SHEET_PATH)
    except sheets.SheetError as exc:
        print("The prompt sheet can't be used:")
        for problem in exc.problems:
            print("  -", problem)
        sys.exit(1)


def _show_found(found, indent: str = "  ") -> None:
    if not found:
        print(indent + "(no prompt in the sheet fits)")
    for n, f in enumerate(found, start=1):
        label = " · ".join(x for x in (f.row.industry, f.row.category) if x)
        print(f"{indent}{n}. {f.row.id:<10} {f.score:.3f}  {label}")
        print(f"{indent}   matched: {f.why()}")


def check_sheet(args) -> None:
    s = _sheet(args.sheet)
    active = s.active()
    print(f"{s.source}: {len(s.rows)} prompts, {len(active)} in use "
          f"({len(s.rows) - len(active)} switched off).")
    for title, values in (("Outputs", [r.output for r in active]),
                          ("Industries", [r.industry or "(none)" for r in active]),
                          ("Categories", [r.category or "(none)" for r in active]),
                          ("Templates", [t for r in active for t in r.templates] or ["(none)"])):
        counts = ", ".join(f"{name} {n}" for name, n in Counter(values).most_common())
        print(f"{title}: {counts}")
    if s.warnings:
        print("Worth knowing:")
        for w in s.warnings:
            print("  -", w)
    print("No problems: the search can use it.")


def search(args) -> None:
    index = Index(_sheet(args.sheet))
    name, _, category = args.product.partition(",")
    product = {"id": "try", "name": name.strip(), "category": category.strip(), "description": args.description}
    business = {"id": "try", "name": "Your business", "category": args.kind}
    if args.place == "reel":
        choices = {"pictures": [], "reel": {"templates": [args.template] if args.template else [],
                                            "note": args.note, "logo": False}}
    else:
        choices = {"pictures": [{"platform": args.place, "templates": [args.template] if args.template else [],
                                 "note": args.note, "logo": False}],
                   "offer": {"text": args.offer, "confirmed": True} if args.offer else None}
    piece = pieces_from(choices)[0]
    found = find_prompts(index, want_for(piece, product, business), k=args.k)
    print(f"Top {args.k} for {piece.output} {piece.id} ({piece.aspect_ratio}), template "
          f"{piece.template or 'FIGGO chooses'}:")
    _show_found(found)


def try_request(args) -> None:
    request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    index = Index(_sheet(args.sheet))
    photo = [Path(args.photo).read_bytes()] if args.photo else None
    ready = flow.prepare(request["choices"], request["product"], request["business"],
                         photos=request.get("photos", []), photo_data=photo, index=index,
                         use_ai=args.ai, k=args.k)
    print(f"{request['product']['name']} ({request['business']['name']}): {len(ready)} pieces to make.")
    for p in ready:
        f = p.final
        extra = f", {f.seconds} seconds" if f.seconds else ""
        print("\n" + "=" * 90)
        print(f"{p.piece.id}: {p.piece.output} {p.piece.aspect_ratio}{extra}, template "
              f"{p.piece.template or 'FIGGO chooses'}"
              + (f", also used for {', '.join(p.piece.also_for)}" if p.piece.also_for else ""))
        print("Top prompts:")
        _show_found(p.found)
        print(f"Final prompt ({f.written_by}; {f.note or 'no note'}):")
        for para in f.prompt.split("\n\n"):
            print(textwrap.indent(textwrap.fill(para, 88), "  "))
            print()
        print(f"  Words in it: {', '.join(f.words) or 'none'}. From: {', '.join(f.references) or 'none'}.")


def main(argv: list[str] | None = None) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")       # ≈ and accents on Windows terminals
    parser = argparse.ArgumentParser(prog="python -m agent", description="Try the agent's prompt search.")
    commands = parser.add_subparsers(dest="command", required=True)

    c = commands.add_parser("check-sheet", help="check a prompt sheet")
    c.add_argument("sheet", nargs="?", help="a CSV file (default: agent/prompt_sheet.csv)")
    c.set_defaults(run=check_sheet)

    s = commands.add_parser("search", help="the top prompts for one piece")
    s.add_argument("--product", required=True, help='the product\'s name, then its category: "Rose Oud, fragrance"')
    s.add_argument("--description", default="", help="what the owner wrote about it")
    s.add_argument("--kind", default="other", help="the kind of business, e.g. beauty_wellness, real_estate")
    s.add_argument("--place", choices=PLACES, default="instagram")
    s.add_argument("--template", default="", help="a template id, e.g. hero_poster (default: FIGGO chooses)")
    s.add_argument("--note", default="", help="the owner's note, e.g. 'warm evening light'")
    s.add_argument("--offer", default="", help="the offer, for a sale post")
    s.add_argument("--k", type=int, default=5)
    s.add_argument("--sheet", help="a CSV file (default: agent/prompt_sheet.csv)")
    s.set_defaults(run=search)

    t = commands.add_parser("try", help="a whole listing request, from a JSON file")
    t.add_argument("request", help="e.g. agent/examples/serum.json")
    t.add_argument("--ai", action="store_true", help="let the text AI write the scenes (costs money)")
    t.add_argument("--photo", help="the product's photo, so the text AI can see it (with --ai)")
    t.add_argument("--k", type=int, default=5)
    t.add_argument("--sheet", help="a CSV file (default: agent/prompt_sheet.csv)")
    t.set_defaults(run=try_request)

    e = commands.add_parser("template-examples", help="find the templates' example photos (Unsplash) and videos (Pixabay)")
    e.add_argument("--all", action="store_true", help="every template, not only those without an example")
    e.add_argument("--only", nargs="+", metavar="ID", help="just these templates")
    e.add_argument("--pick", type=int, default=1, help="take the Nth result instead of the first")
    e.set_defaults(run=template_examples)

    args = parser.parse_args(argv)
    args.run(args)


def template_examples(args) -> None:
    from agent import template_examples as examples
    for line in examples.run(everything=args.all, only=args.only, pick=args.pick):
        print(line)


if __name__ == "__main__":
    main()

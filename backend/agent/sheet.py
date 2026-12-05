"""The prompt sheet: the team's tested prompts, one per row.

Kalam's sheet will be the real one. Until then, prompt_sheet.csv holds DEMO rows written to
show the format and to test the search (every one says status "demo").

Where it comes from: the team writes prompts in a spreadsheet and tests them in the Model
Lab (branch leonardo-testing). The sheet is saved as CSV here and committed, so a changed
prompt shows line by line in the pull request and is reviewed like code. How to write it and
put it here: docs/HANDOVER_PROMPT_SHEET.md.

The columns are the Model Lab's (docs/PROMPT_SHEET_FORMAT.md on leonardo-testing), so one
sheet works in both places, plus FIGGO's own: industry, style, templates, score, status,
model, example, notes. The Model Lab ignores columns it doesn't know.

Check a sheet:  cd backend && .venv/Scripts/python -m agent check-sheet [path.csv]
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

SHEET_PATH = Path(__file__).resolve().parent / "prompt_sheet.csv"

OUTPUTS = ("image", "video")
ASPECT_RATIOS = ("1:1", "4:5", "9:16", "16:9", "2:3", "3:2", "3:4", "4:3")
VIDEO_INPUTS = ("first_frame", "reference", "text")
# use: tested and kept by the team. demo: an example only (not tested; Claude wrote it or it
# came from an early Model Lab round). off: kept in the sheet but never used.
STATUSES = ("use", "demo", "off")
TEMPLATE_ID = re.compile(r"^[a-z0-9_]{1,40}$")     # the same rule as app.py's TemplateId


@dataclass(frozen=True)
class PromptRow:
    """One prompt. Only `id` and `prompt` must be filled in; everything else helps the
    search find it for the right job (search.py says how each column is used)."""
    id: str                          # test_id: unique and never reused (outputs record it)
    prompt: str                      # the prompt exactly as tested
    output: str = "image"            # image or video
    industry: str = ""               # the big category: Skincare, Real estate, Café, D2C...
    category: str = ""               # what it makes: Website thumbnail, Insta sale poster...
    style: str = ""                  # words for the look: luxury, warm, beach, studio
    templates: tuple[str, ...] = ()  # the customer-facing template ids it suits
    aspect_ratio: str = ""           # 1:1, 4:5, 9:16...
    video_input: str = ""            # video: first_frame, reference or text
    duration: float | None = None    # video: seconds
    score: float | None = None       # the team's average score, 1 to 5 (Model Lab)
    model: str = ""                  # the model it was tested and kept on
    criteria: str = ""               # what a reviewer checks (Model Lab)
    ref_image: str = ""              # the reference image it was tested with
    example: str = ""                # a kept output (file or link), for the template screens
    status: str = "use"
    notes: str = ""
    line: int = 0                    # its row in the sheet, for messages


@dataclass
class Sheet:
    rows: list[PromptRow]
    warnings: list[str] = field(default_factory=list)
    source: str = ""

    def active(self) -> list[PromptRow]:
        """The rows the search may use: everything but status "off"."""
        return [r for r in self.rows if r.status != "off"]


class SheetError(Exception):
    """The sheet can't be used. `problems` lists every one, with its row number."""

    def __init__(self, problems: list[str]) -> None:
        super().__init__("; ".join(problems))
        self.problems = problems


def _norm(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", header.lower())


# Column names -> fields. The Model Lab's names and its older aliases (Tag, address, Standardized
# Test Prompt...) are accepted, so one sheet works in both places.
_EXACT = {
    "testid": "id", "id": "id", "test": "id", "promptid": "id",
    "industry": "industry", "bigcategory": "industry", "vertical": "industry", "sector": "industry",
    "businesskind": "industry", "businesstype": "industry", "niche": "industry",
    "category": "category", "tag": "category", "tags": "category", "usecase": "category",
    "placement": "category", "piece": "category",
    "style": "style", "look": "style", "mood": "style", "keywords": "style",
    "templates": "templates", "template": "templates", "templateid": "templates", "templateids": "templates",
    "output": "output", "kind": "output", "type": "output", "media": "output", "outputtype": "output",
    "ratio": "aspect_ratio", "size": "aspect_ratio", "format": "aspect_ratio",
    "videoinput": "video_input", "imageuse": "video_input", "refuse": "video_input",
    "videomode": "video_input", "input": "video_input",
    "length": "duration", "seconds": "duration", "secs": "duration",
    "score": "score", "rating": "score", "teamscore": "score", "averagescore": "score", "avgscore": "score",
    "status": "status", "state": "status",
    "model": "model", "testedmodel": "model", "bestmodel": "model", "keptmodel": "model",
    "refimage": "ref_image", "referenceimage": "ref_image", "reference": "ref_image", "ref": "ref_image",
    "image": "ref_image", "imagefile": "ref_image", "address": "ref_image", "inputimage": "ref_image",
    "refimg": "ref_image",
    "example": "example", "exampleimage": "example", "keptimage": "example", "bestoutput": "example",
    "notes": "notes", "note": "notes", "comment": "notes", "comments": "notes",
    # The Model Lab's own, not used by the search: known, so they don't raise a warning.
    "product": "", "productname": "", "sku": "", "targetsku": "", "resolution": "", "audio": "",
}


def _field(header: str) -> str | None:
    """The field a column fills, "" for a known column FIGGO doesn't use, None if unknown."""
    h = _norm(header)
    if h in _EXACT:
        return _EXACT[h]
    if "aspect" in h:
        return "aspect_ratio"
    if "duration" in h:
        return "duration"
    if "evaluat" in h or "criteria" in h or "passfail" in h:
        return "criteria"
    if "prompt" in h:
        return "prompt"
    return None


def _number(raw: str) -> float | None:
    try:
        return float(raw)
    except ValueError:
        return None


def parse(text: str, source: str = "the sheet") -> Sheet:
    """Read a sheet saved as CSV. Raises SheetError with every problem found."""
    reader = csv.reader(io.StringIO(text.lstrip("﻿")))
    lines = [(n, row) for n, row in enumerate(reader, start=1) if any(c.strip() for c in row)]
    if not lines:
        raise SheetError([f"{source} is empty"])

    header_line, headers = lines[0]
    columns: list[str | None] = []
    warnings: list[str] = []
    problems: list[str] = []
    for header in headers:
        f = _field(header)
        if f is None and header.strip():
            warnings.append(f"the column {header.strip()!r} isn't one FIGGO knows, so it's ignored")
        columns.append(f or None)
    if "prompt" not in columns:
        raise SheetError([f"{source} has no prompt column (row {header_line} should hold the column names)"])

    rows: list[PromptRow] = []
    seen: dict[str, int] = {}
    for n, cells in lines[1:]:
        values: dict[str, str] = {}
        for column, cell in zip(columns, cells):
            if column and cell.strip() and column not in values:
                values[column] = cell.strip()
        where = f"row {n}"
        row_problems: list[str] = []

        prompt = values.get("prompt", "")
        if not prompt:
            row_problems.append(f"{where}: the prompt is empty")
        row_id = values.get("id", "")
        if not row_id:
            row_problems.append(f"{where}: give it a test_id (every output records which prompt made it)")
        elif row_id in seen:
            row_problems.append(f"{where}: the test_id {row_id!r} is already used on row {seen[row_id]}")
        else:
            seen[row_id] = n

        output = values.get("output", "image").lower()
        if output not in OUTPUTS:
            row_problems.append(f"{where}: output must be image or video, not {output!r}")
        aspect = values.get("aspect_ratio", "").replace(" ", "")
        if aspect and aspect not in ASPECT_RATIOS:
            row_problems.append(f"{where}: aspect_ratio {aspect!r} isn't one of {', '.join(ASPECT_RATIOS)}")
        video_input = values.get("video_input", "").lower()
        if video_input and video_input not in VIDEO_INPUTS:
            row_problems.append(f"{where}: video_input must be one of {', '.join(VIDEO_INPUTS)}")
        duration = None
        if "duration" in values:
            duration = _number(values["duration"])
            if duration is None or duration <= 0:
                row_problems.append(f"{where}: duration must be a number of seconds")
        score = None
        if "score" in values:
            score = _number(values["score"])
            if score is None or not 1 <= score <= 5:
                row_problems.append(f"{where}: score must be a number from 1 to 5")
        status = values.get("status", "use").lower()
        if status not in STATUSES:
            row_problems.append(f"{where}: status must be use, demo or off, not {status!r}")
        templates = []
        for raw in re.split(r"[,;]", values.get("templates", "")):
            if raw.strip():
                tid = re.sub(r"[^a-z0-9]+", "_", raw.strip().lower()).strip("_")
                if TEMPLATE_ID.match(tid):
                    templates.append(tid)
                else:
                    row_problems.append(f"{where}: {raw.strip()!r} isn't a template id (letters, numbers and _)")

        if row_problems:
            problems += row_problems
            continue
        if not values.get("industry") and not values.get("category"):
            warnings.append(f"{where} ({row_id}) has no industry or category, so it's harder to find")
        rows.append(PromptRow(
            id=row_id, prompt=prompt, output=output, industry=values.get("industry", ""),
            category=values.get("category", ""), style=values.get("style", ""),
            templates=tuple(dict.fromkeys(templates)), aspect_ratio=aspect,
            video_input=video_input, duration=duration, score=score,
            model=values.get("model", ""), criteria=values.get("criteria", ""),
            ref_image=values.get("ref_image", ""), example=values.get("example", ""),
            status=status, notes=values.get("notes", ""), line=n))

    if problems:
        raise SheetError(problems)
    if not rows:
        raise SheetError([f"{source} has no prompts"])
    demo = sum(r.status == "demo" for r in rows)
    if demo:
        warnings.append(f"{demo} of {len(rows)} rows are DEMO prompts (status demo), not tested ones")
    return Sheet(rows=rows, warnings=warnings, source=source)


def load(path: Path | str = SHEET_PATH) -> Sheet:
    """Read the sheet at `path`. Raises SheetError."""
    path = Path(path)
    try:
        text = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError as exc:
        raise SheetError([f"there's no prompt sheet at {path}"]) from exc
    except UnicodeDecodeError as exc:
        raise SheetError([f"{path.name} isn't UTF-8: save it as 'CSV UTF-8' and try again"]) from exc
    return parse(text, source=path.name)


@lru_cache(maxsize=4)
def _cached(path: str, modified: float) -> Sheet:
    return load(path)


def current(path: Path | str = SHEET_PATH) -> Sheet:
    """The sheet, read once and kept until the file changes."""
    path = Path(path)
    try:
        modified = path.stat().st_mtime
    except FileNotFoundError as exc:
        raise SheetError([f"there's no prompt sheet at {path}"]) from exc
    return _cached(str(path), modified)

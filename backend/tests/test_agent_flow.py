"""The whole flow (agent/flow.py): a saved listing request in, ready jobs out, started on the
tools; the examples in agent/examples; and the `python -m agent` commands. No real Claude (the
scenes are written by the rules here) and no real image or video tool (DryRunMaker).
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app import ListingRequestIn
from agent import flow
from agent.__main__ import main
from agent.makers import DONE, DryRunMaker
from agent.search import terms

EXAMPLES = sorted((Path(flow.__file__).parent / "examples").glob("*.json"))
SERUM = json.loads((Path(flow.__file__).parent / "examples" / "serum.json").read_text(encoding="utf-8"))


def prepare(example: dict = SERUM):
    return flow.prepare(example["choices"], example["product"], example["business"],
                        photos=example["photos"], use_ai=False)


def test_a_ready_job_for_every_piece():
    ready = prepare()
    assert [p.piece.id for p in ready] == ["profile", "instagram-1", "instagram-2", "reel"]
    for p in ready:
        assert p.job.prompt == p.final.prompt
        assert p.job.photos == tuple(SERUM["photos"])
        assert (p.job.business_id, p.job.product_id) == ("example-business-1", "example-product-1")
        assert p.job.references == p.final.references and 0 < len(p.found) <= 5
    sale, reel = ready[2], ready[3]
    assert sale.job.words[0] == "20% off until Sunday"
    assert (reel.job.output, reel.job.aspect_ratio, reel.job.seconds, reel.job.video_input) == (
        "video", "9:16", 6, "reference")
    assert all(f.row.output == "video" for f in reel.found)


def test_the_jobs_are_started_on_the_tool_for_their_output():
    images, videos = DryRunMaker(), DryRunMaker()
    videos.outputs = ("video",)
    images.outputs = ("image",)
    started = flow.start(prepare(), [images, videos])
    assert set(started) == {"profile", "instagram-1", "instagram-2", "reel"}
    assert [j.piece_id for j in images.jobs] == ["profile", "instagram-1", "instagram-2"]
    assert [j.piece_id for j in videos.jobs] == ["reel"]
    assert videos.check(started["reel"]).status == DONE


def test_nothing_starts_when_a_tool_is_missing():
    images = DryRunMaker()
    images.outputs = ("image",)
    with pytest.raises(LookupError, match="video"):
        flow.start(prepare(), [images])
    assert images.jobs == []


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_every_example_is_what_the_add_product_steps_save(path):
    example = json.loads(path.read_text(encoding="utf-8"))
    assert ListingRequestIn(**example["choices"]).model_dump() == example["choices"]
    assert prepare(example)


def test_the_house_uses_only_property_prompts():
    house = json.loads((Path(flow.__file__).parent / "examples" / "house.json").read_text(encoding="utf-8"))
    for p in prepare(house):
        assert p.found and all("~property" in terms(f"{f.row.industry} {f.row.category} {f.row.prompt}")
                               for f in p.found)


# --- python -m agent ---------------------------------------------------------------------------------

def test_check_sheet(capsys):
    main(["check-sheet"])
    out = capsys.readouterr().out
    assert "No problems" in out and "DEMO" in out


def test_check_sheet_names_the_problem_rows(tmp_path, capsys):
    bad = tmp_path / "bad.csv"
    bad.write_text("test_id,prompt,output\nA,One,gif\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        main(["check-sheet", str(bad)])
    assert "row 2" in capsys.readouterr().out


def test_search(capsys):
    main(["search", "--product", "Rose Oud, fragrance", "--kind", "beauty_wellness",
          "--template", "hero_poster"])
    out = capsys.readouterr().out
    assert "Top 5 for image instagram-1 (4:5)" in out and "matched:" in out


def test_try(capsys):
    main(["try", str(EXAMPLES[0])])
    out = capsys.readouterr().out
    assert "Final prompt (rules" in out and "pieces to make" in out

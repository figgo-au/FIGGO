"""The prompt sheet (agent/sheet.py): reading it, every problem named with its row, and the
sheet in the repository staying usable (so a broken sheet fails here, not for a customer).
"""

from __future__ import annotations

import os

import pytest

from agent import sheet as sheets


def lines(*rows: str) -> str:
    return "\n".join(rows) + "\n"


def test_reads_the_model_lab_columns_and_figgos_own():
    s = sheets.parse(lines(
        "test_id,industry,category,prompt,output,aspect_ratio,templates,style,score,status,model,example,notes",
        'T-1,Skincare,Insta poster,"Use the uploaded serum, unchanged.",image,4:5,"hero_poster, Sale Post",'
        'warm,4.5,use,GPT Image 2.6,kept/t1.png,Team favourite'))
    r = s.rows[0]
    assert (r.id, r.industry, r.category, r.output, r.aspect_ratio) == ("T-1", "Skincare", "Insta poster", "image", "4:5")
    assert r.prompt == "Use the uploaded serum, unchanged."
    assert r.templates == ("hero_poster", "sale_post")       # tidied into ids
    assert (r.style, r.score, r.status, r.model, r.example, r.notes) == (
        "warm", 4.5, "use", "GPT Image 2.6", "kept/t1.png", "Team favourite")
    assert r.line == 2


def test_older_model_lab_names_and_excels_bom_still_work():
    s = sheets.parse("﻿Test ID,Tag,Standardized Test Prompt,address\nA,Website thumbnail,Prompt text,perfume.jpg\n")
    r = s.rows[0]
    assert (r.id, r.category, r.prompt, r.ref_image) == ("A", "Website thumbnail", "Prompt text", "perfume.jpg")
    assert (r.output, r.status) == ("image", "use")             # the defaults


def test_video_columns():
    s = sheets.parse(lines("test_id,prompt,output,video_input,duration,aspect_ratio",
                           "V,Slow push-in,video,first_frame,6,9:16"))
    r = s.rows[0]
    assert (r.output, r.video_input, r.duration, r.aspect_ratio) == ("video", "first_frame", 6.0, "9:16")


def test_columns_figgo_doesnt_know_are_ignored_with_a_warning():
    s = sheets.parse(lines("test_id,prompt,owner,product_name", "A,Prompt,Kalam,Serum"))
    assert s.rows[0].prompt == "Prompt"
    assert any("'owner'" in w for w in s.warnings)
    assert not any("product_name" in w for w in s.warnings)     # a Model Lab column: known


def test_every_problem_is_named_with_its_row():
    with pytest.raises(sheets.SheetError) as caught:
        sheets.parse(lines(
            "test_id,prompt,output,aspect_ratio,score,status,templates,duration,video_input",
            "A,,image,,,,,,",                    # row 2: no prompt
            ",Prompt,image,,,,,,",               # row 3: no id
            "B,Prompt,image,,,,,,",
            "B,Prompt,image,,,,,,",              # row 5: the id again
            "C,Prompt,gif,,,,,,",                # row 6
            "D,Prompt,image,5:4,,,,,",           # row 7
            "E,Prompt,image,,7,,,,",             # row 8
            "F,Prompt,image,,,maybe,,,",         # row 9
            "G,Prompt,image,,,,hero poster!,,",  # row 10: tidied to hero_poster, fine
            "H,Prompt,video,,,,,soon,",          # row 11
            "I,Prompt,video,,,,,,sideways",      # row 12
        ))
    problems = caught.value.problems
    expected = [("row 2", "prompt is empty"), ("row 3", "test_id"), ("row 5", "already used on row 4"),
                ("row 6", "image or video"), ("row 7", "aspect_ratio"), ("row 8", "1 to 5"),
                ("row 9", "use, demo or off"), ("row 11", "seconds"), ("row 12", "video_input")]
    for row, words in expected:
        assert any(p.startswith(row + ":") and words in p for p in problems), (row, problems)
    assert not any(p.startswith("row 10:") for p in problems)


def test_a_template_id_that_cant_be_tidied_is_a_problem():
    with pytest.raises(sheets.SheetError) as caught:
        sheets.parse(lines("test_id,prompt,templates", "A,Prompt,!!!" + "x" * 50))
    assert "template id" in caught.value.problems[0]


def test_a_sheet_without_a_prompt_column_or_rows_is_refused():
    with pytest.raises(sheets.SheetError, match="no prompt column"):
        sheets.parse(lines("test_id,category", "A,Insta poster"))
    with pytest.raises(sheets.SheetError, match="empty"):
        sheets.parse("\n\n")
    with pytest.raises(sheets.SheetError, match="no prompts"):
        sheets.parse(lines("test_id,prompt"))


def test_off_rows_are_kept_but_never_searched_and_demo_rows_are_flagged():
    s = sheets.parse(lines("test_id,prompt,status", "A,One,use", "B,Two,off", "C,Three,demo"))
    assert [r.id for r in s.rows] == ["A", "B", "C"]
    assert [r.id for r in s.active()] == ["A", "C"]
    assert any("DEMO" in w for w in s.warnings)


def test_a_row_with_neither_industry_nor_category_gets_a_warning():
    s = sheets.parse(lines("test_id,prompt,industry", "A,Prompt,", "B,Prompt,Skincare"))
    assert any("row 2 (A)" in w for w in s.warnings)
    assert not any("(B)" in w for w in s.warnings)


def test_load_names_a_missing_file_and_one_that_isnt_utf8(tmp_path):
    with pytest.raises(sheets.SheetError, match="no prompt sheet"):
        sheets.load(tmp_path / "missing.csv")
    latin = tmp_path / "latin.csv"
    latin.write_bytes("test_id,prompt\nA,Caf\xe9 latte\n".encode("latin-1"))
    with pytest.raises(sheets.SheetError, match="CSV UTF-8"):
        sheets.load(latin)


def test_current_reads_the_sheet_again_once_it_changes(tmp_path):
    path = tmp_path / "sheet.csv"
    path.write_text("test_id,prompt\nA,First\n", encoding="utf-8")
    assert sheets.current(path).rows[0].prompt == "First"
    path.write_text("test_id,prompt\nA,Second\n", encoding="utf-8")
    later = path.stat().st_mtime + 10
    os.utime(path, (later, later))
    assert sheets.current(path).rows[0].prompt == "Second"


def test_the_sheet_in_the_repository_is_usable():
    # The demo now; Kalam's tested sheet later. Either way it must load, and have both
    # pictures and videos for the search to choose from.
    s = sheets.load()
    outputs = {r.output for r in s.active()}
    assert outputs == {"image", "video"}
    assert all(r.id and r.prompt for r in s.rows)

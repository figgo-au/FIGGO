"""About your business: the form's rules, the logo, and /api/business/profile and /logo.

The database and storage are FAKED (in memory); the logged-in business through FastAPI's
dependency_overrides. The SQL in business_profile.py and migrations/014 is checked by hand
against the development database.
"""

from __future__ import annotations

import io

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pydantic import ValidationError

import app as app_module
import business_profile
import storage

BIZ = "8c1d6f3e-1a2b-4c3d-9e8f-000000000001"


def png(size=(40, 20), mode="RGBA", colour=(14, 77, 60, 0)) -> bytes:
    out = io.BytesIO()
    Image.new(mode, size, colour).save(out, "PNG")
    return out.getvalue()


@pytest.fixture
def world(monkeypatch):
    rows: dict[str, dict] = {}
    files: dict[str, bytes] = {}

    def save(business_id, fields):
        rows[business_id] = {**rows.get(business_id, business_profile.EMPTY), **fields}
        return dict(rows[business_id])

    def set_logo(business_id, path):
        old = rows.get(business_id, {}).get("logo_path")
        rows[business_id] = {**rows.get(business_id, business_profile.EMPTY), "logo_path": path}
        return old

    monkeypatch.setattr(business_profile, "get", lambda b: dict(rows.get(b, business_profile.EMPTY)))
    monkeypatch.setattr(business_profile, "save", save)
    monkeypatch.setattr(business_profile, "set_logo", set_logo)
    monkeypatch.setattr(storage, "is_configured", lambda: True)
    monkeypatch.setattr(storage, "upload", lambda path, data, kind: files.__setitem__(path, data))
    monkeypatch.setattr(storage, "download", lambda path: files[path])
    monkeypatch.setattr(storage, "remove", lambda path: files.pop(path, None))
    app_module.app.dependency_overrides[app_module.current_business] = lambda: BIZ
    yield {"rows": rows, "files": files, "client": TestClient(app_module.app)}
    app_module.app.dependency_overrides.clear()


def test_every_field_may_be_empty():
    assert business_profile.ProfileIn().model_dump() == {k: v for k, v in business_profile.EMPTY.items()
                                                         if k != "logo_path"}


@pytest.mark.parametrize("field, value", [
    ("website", "not a website"), ("colours", ["green"]), ("colours", ["#000000"] * 4),
    ("tone", "sarcastic"), ("about", "x" * 1001), ("surprise", "extra"),
])
def test_the_form_refuses_what_it_cant_keep(field, value):
    with pytest.raises(ValidationError):
        business_profile.ProfileIn(**{field: value})


def test_colours_are_kept_in_one_spelling():
    assert business_profile.ProfileIn(colours=["#0E4D3C"]).colours == ["#0e4d3c"]


def test_the_planner_reads_only_what_was_filled_in():
    profile = {**business_profile.EMPTY, "about": "Wood-fired pizza", "tone": "playful", "colours": ["#ff0000"]}
    assert business_profile.for_planner(profile) == {"about": "Wood-fired pizza", "tone": "fun and playful",
                                                     "brand_colours": ["#ff0000"], "has_logo": False}


def test_a_logo_keeps_its_see_through_background_and_shrinks():
    data, width, height = business_profile.prepare_logo(png(size=(3000, 1500)))
    with Image.open(io.BytesIO(data)) as kept:
        assert kept.format == "PNG" and kept.mode == "RGBA" and kept.getpixel((0, 0))[3] == 0
    assert (width, height) == (1024, 512)


def test_a_file_that_isnt_a_picture_is_refused():
    with pytest.raises(business_profile.LogoRefused):
        business_profile.prepare_logo(b"%PDF-1.4 not a picture")


def test_save_and_read_the_about_section(world):
    client = world["client"]
    assert client.get("/api/business/profile").json()["has_logo"] is False
    saved = client.put("/api/business/profile", json={"about": "Cakes and coffee in Newtown",
                                                      "website": "littlefig.com.au", "tone": "friendly"})
    assert saved.status_code == 200 and saved.json()["about"] == "Cakes and coffee in Newtown"
    assert client.get("/api/business/profile").json()["website"] == "littlefig.com.au"


def test_a_new_logo_replaces_the_old_one(world):
    client = world["client"]
    first = client.post("/api/business/logo", content=png(), headers={"content-type": "image/png"})
    assert first.status_code == 201 and first.json()["has_logo"] is True
    second = client.post("/api/business/logo", content=png(colour=(255, 0, 0, 255)), headers={"content-type": "image/png"})
    assert second.status_code == 201
    assert len(world["files"]) == 1                         # the old file was removed
    assert client.get("/api/business/logo").headers["content-type"] == "image/png"
    assert client.delete("/api/business/logo").json() == {"has_logo": False}
    assert world["files"] == {} and client.get("/api/business/logo").status_code == 404


def test_a_logo_of_the_wrong_kind_is_refused(world):
    r = world["client"].post("/api/business/logo", content=b"GIF89a", headers={"content-type": "image/gif"})
    assert r.status_code == 415

"""agent/credits.py: the month (Sydney time), and what doesn't fit in it."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

import config
from agent import credits


@pytest.fixture(autouse=True)
def limits(monkeypatch):
    monkeypatch.setattr(config, "MONTHLY_PICTURES", 20)
    monkeypatch.setattr(config, "MONTHLY_REEL_SECONDS", 40)


def test_the_month_is_sydneys():
    # 31 Dec, 14:00 UTC is already 1 Jan in Sydney.
    assert credits.this_month(datetime(2026, 12, 31, 14, 0, tzinfo=timezone.utc)) == date(2027, 1, 1)
    assert credits.this_month(datetime(2026, 12, 5, 3, 0, tzinfo=timezone.utc)) == date(2026, 12, 1)
    assert credits.next_month(date(2026, 12, 1)) == date(2027, 1, 1)


def test_a_picture_is_one_credit_and_a_reel_its_seconds():
    assert credits.needed([("image", None), ("image", None), ("video", 8)]) == {"image": 2, "video": 8}


def test_what_fits_and_what_doesnt():
    assert credits.shortfall({"image": 2, "video": 6}, {"image": 18, "video": 34}) is None
    problem = credits.shortfall({"image": 3, "video": 0}, {"image": 18, "video": 0})
    assert "3 pictures, and you have 2 of your 20 left" in problem
    problem = credits.shortfall({"image": 0, "video": 10}, {"image": 0, "video": 35})
    assert "10 seconds of reel, and you have 5 of your 40 seconds left" in problem

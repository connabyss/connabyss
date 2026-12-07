"""Offline tests for Black sun, the living picture (.github/scripts/sun/paint.py). The numbers are made up here."""
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github" / "scripts" / "sun"))
import paint  # noqa: E402


def test_the_floor_is_a_number_that_is_its_own_square():
    digits = paint.own_square()
    x, m = int(digits), 10 ** len(digits)
    assert len(digits) == 140 and x * x % m == x
    assert digits.endswith("918212890625")  # what Past Forever prints for examples/own_square.txt


@pytest.mark.parametrize("layout", ["wide", "phone"])
def test_same_numbers_same_picture_and_each_number_shows(layout):
    a = paint.paint(47, 16, 3, layout)
    assert a.size == (paint.LAYOUTS[layout]["W"], paint.LAYOUTS[layout]["H"])
    assert paint.paint(47, 16, 3, layout).tobytes() == a.tobytes()  # seeded
    for changed in ((48, 16, 3), (47, 17, 3), (47, 16, 4)):
        assert paint.paint(*changed, layout).tobytes() != a.tobytes()


def test_the_sun_rises_with_the_streak():
    def sky_darkness(days):  # the black sun covers more of the sky above the floor as it rises
        img = np.asarray(paint.paint(10, days, 3).convert("L"))
        floor = paint.LAYOUTS["wide"]["H"] - paint.LAYOUTS["wide"]["floor"]
        return int((img[:floor] < 15).sum())
    assert sky_darkness(0) < sky_darkness(16) < sky_darkness(45)


@pytest.mark.parametrize("merged,days,terms", [(0, 0, 0), (1, None, 1), (400, 365, 8), (47, 0, 20)])
def test_odd_numbers_still_paint(merged, days, terms):
    for layout in ("wide", "phone"):
        assert paint.paint(merged, days, terms, layout).mode == "RGBA"


def test_numbers_read_from_wall_json():
    assert paint.numbers({"merged": 47, "projects": 25, "oeis_terms": 3, "pf": {"days": 16}}) == (47, 16, 3)
    assert paint.numbers({"merged": 47, "projects": 25, "oeis_terms": 3}) == (47, None, 3)


def test_tears_do_not_wrap_round_the_edge():
    a = np.zeros((4, 10, 3), np.uint8)
    a[:, 9] = 255
    out = paint.tears(a.copy(), [(0, 4, 3)])
    assert out[:, :3].max() == 0  # the bright right edge did not come back on the left


@pytest.mark.parametrize("layout", ["wide", "phone"])
def test_proof_strip_paints_and_follows_the_streak(layout):
    a = paint.paint_proof(16, layout)
    assert a.width == (1680 if layout == "wide" else 820)
    assert paint.paint_proof(16, layout).tobytes() == a.tobytes()
    assert paint.paint_proof(17, layout).tobytes() != a.tobytes()
    assert paint.paint_proof(None, layout).mode == "RGBA"

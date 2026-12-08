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


def test_cards_are_the_same_size_and_only_past_forever_follows_the_streak():
    a, b = paint.projects(16), paint.projects(17)
    tiles = [paint.paint_card(c) for c in a]
    assert len({t.size for t in tiles}) == 1  # equal cards, so the three line up at 33% each
    assert [c[0] for c in a] == ["bite", "pf", "trawl"]
    for old, new in zip(a, b):
        same = paint.paint_card(old).tobytes() == paint.paint_card(new).tobytes()
        assert same == (old[0] != "pf")
    assert paint.paint_card(paint.projects(None)[1]).mode == "RGBA"


def test_bite_card_shows_what_each_fix_claimed_next_to_its_verdict():
    rows = [t for row in paint.projects(16)[0][3] for t, _ in row]
    assert rows.index("fix: no negative prices") < rows.index("  ✓ undo it: a test fails")
    assert rows.index("fix: no 0.30000000000000004") < rows.index("  ⚠ UNDO IT: NO TEST FAILS")


def test_phone_cards_stack_and_main_writes_every_picture(tmp_path):
    phone = paint.paint_projects(16, "phone")
    card = paint.paint_card(paint.projects(16)[0], "phone")
    assert phone.width == card.width == 820 and phone.height > card.height * 3
    wall = tmp_path / "wall.json"
    wall.write_text('{"merged": 47, "projects": 25, "oeis_terms": 3, "pf": {"days": 16}}', encoding="utf-8")
    argv, sys.argv = sys.argv, ["paint.py", str(wall), str(tmp_path / "out")]
    try:
        paint.main()
    finally:
        sys.argv = argv
    names = sorted(p.name for p in (tmp_path / "out").iterdir())
    assert names == ["blank.png", "card-bite.png", "card-pf.png", "card-trawl.png", "cards-phone.png",
                     "sun-phone.png", "sun.png"]


@pytest.mark.parametrize("layout", ["wide", "phone"])
def test_the_past_forever_card_says_where_the_loop_starts(layout):
    """…918212890625 only comes from a start like x = 5 (x = 3 never settles), so the card must say it, and fit."""
    _, _, _, rows, _ = next(c for c in paint.projects(17) if c[0] == "pf")
    program = rows[0][0][0]
    assert program.startswith("x = 5") and "forever: x = x × x" in program
    width, fs, pad = (540, 26, 32) if layout == "wide" else (820, 36, 40)
    assert paint.font("Medium", fs).getlength(program) <= width - 2 * pad

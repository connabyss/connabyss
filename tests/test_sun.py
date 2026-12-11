"""Offline tests for Black sun, the living picture (.github/scripts/sun/paint.py). The numbers are made up here."""
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github" / "scripts" / "sun"))
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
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
    shift = sorted(f"shift-{k}{end}" for k in paint.SHIFT_KEYS for end in (".png", "-phone.png"))
    assert names == sorted(["blank.png", "card-bite.png", "card-pf.png", "card-trawl.png", "cards-phone.png",
                            "sun-phone.png", "sun.png"] + shift)


@pytest.mark.parametrize("layout", ["wide", "phone"])
def test_the_past_forever_card_says_where_the_loop_starts(layout):
    """…918212890625 only comes from a start like x = 5 (x = 3 never settles), so the card must say it, and fit."""
    _, _, _, rows, _ = next(c for c in paint.projects(17) if c[0] == "pf")
    program = rows[0][0][0]
    assert program.startswith("x = 5") and "forever: x = x × x" in program
    width, fs, pad = (540, 26, 32) if layout == "wide" else (820, 36, 40)
    assert paint.font("Medium", fs).getlength(program) <= width - 2 * pad


SHIFT = {"since": "2026-12-09T23:00:00Z", "at": "2026-12-10T23:00:00Z", "runs": 938, "failed": 2, "merged": 30,
         "repos": 6, "by_robots": 0, "robots": 56, "siege": {"loops": 25, "flagged": 0, "outside": 1, "days": 20},
         "hunt": {"cleared_to": 17890709825264, "issue": 127, "state": "running", "done": 17, "workers": 6}}


def shift_cases():
    quiet = {**SHIFT, "failed": 0, "merged": 0, "repos": 0, "siege": {"loops": 0, "flagged": 0, "outside": 0,
                                                                      "days": 3}}
    bare = {k: v for k, v in SHIFT.items() if k not in ("siege", "hunt")}
    flagged = {**SHIFT, "by_robots": 2, "siege": {"loops": 4, "flagged": 1, "outside": 4, "days": 0}}
    return [SHIFT, quiet, bare, flagged]


@pytest.mark.parametrize("shift", shift_cases())
def test_shift_tiles_match_what_the_readme_links(shift):
    import refresh
    tiles = paint.shift_tiles(shift)
    assert [t[0] for t in tiles] == refresh.shift_keys(shift)
    assert all(t[0] in paint.SHIFT_KEYS for t in tiles)
    for t in tiles:  # nothing made up: every number on a tile comes from the shift
        assert t[2] and t[3] and t[5].startswith("→")


def test_shift_tiles_say_the_real_numbers():
    tiles = {t[0]: t for t in paint.shift_tiles(SHIFT)}
    assert tiles["runs"][2:5] == ("938", "2 failed runs", "bad")
    assert tiles["merged"][2:4] == ("30", "across 6 repos")
    assert tiles["siege"][2:5] == ("25", "0 got through", "good")
    assert tiles["hunt"][2:4] == ("17.9T", "a(13) is past this")  # no percent of a made-up end
    flagged = {t[0]: t for t in paint.shift_tiles(shift_cases()[3])}
    assert flagged["merged"][3] == "2 merged by a robot" and flagged["siege"][3:5] == ("1 flagged for a look", "bad")
    quiet = {t[0]: t for t in paint.shift_tiles(shift_cases()[1])}
    assert quiet["runs"][3] == "none failed" and quiet["merged"][3] == "a quiet day"
    assert quiet["siege"][1:4] == ("Past Forever unbroken", "3 days", "no attacks today")
    assert paint.short(999) == "999" and paint.short(12345) == "12,345" and paint.short(2_500_000_000) == "2.5B"


def test_shift_tiles_paint_the_same_size_side_by_side_and_two_to_a_row_on_phones():
    tiles = paint.shift_tiles(SHIFT)
    wide = [paint.paint_shift_tile(t, "wide", i) for i, t in enumerate(tiles)]
    phone = [paint.paint_shift_tile(t, "phone", i) for i, t in enumerate(tiles)]
    assert len({im.size for im in wide}) == 1 and len({im.size for im in phone}) == 1
    w, h = wide[0].size
    assert h < w  # four in a row stay short on a desktop
    pw, ph = phone[0].size
    assert ph * 2 < pw * 2 * 1.0  # the 2x2 phone block is no taller than it is wide


def test_main_writes_every_shift_picture_even_on_a_bare_day(tmp_path):
    for shift, painted in ((SHIFT, 4), ({k: v for k, v in SHIFT.items() if k not in ("siege", "hunt")}, 2)):
        src = tmp_path / "wall.json"
        src.write_text(json.dumps({"merged": 49, "projects": 27, "oeis_terms": 3, "pf": {"days": 20},
                                   "shift": shift}), encoding="utf-8")
        out = tmp_path / f"out{painted}"
        sys.argv = ["paint.py", str(src), str(out)]
        paint.main()
        sizes = [Image.open(out / f"shift-{k}.png").size for k in paint.SHIFT_KEYS]
        assert sum(1 for s in sizes if s[1] > 1) == painted  # the rest are clear 1-pixel strips, never missing
        assert all((out / f"shift-{k}-phone.png").exists() for k in paint.SHIFT_KEYS)


def test_tiles_and_cards_are_12_px_or_more_where_readme_shows_them(monkeypatch):
    # CH 12-11: "no one should have to squint". README shows a tile at 25% of an ~830 px column (phones: 50% of
    # 358) and a card at 33%. The old 22 to 25 px type came out at 10 to 11 px there.
    used = []
    real = paint.font
    monkeypatch.setattr(paint, "font", lambda w, size: used.append(size) or real(w, size))
    for layout, shown in (("wide", 830 * 0.25), ("phone", 358 * 0.5)):
        for i, t in enumerate(paint.shift_tiles(SHIFT)):
            used.clear()
            im = paint.paint_shift_tile(t, layout, i)
            assert min(used) * shown / im.width >= 12, (layout, t[0], min(used))
    for c in paint.projects(12):
        used.clear()
        im = paint.paint_card(c, "wide")
        assert min(used) * 830 * 0.33 / im.width >= 12, (c[0], min(used))

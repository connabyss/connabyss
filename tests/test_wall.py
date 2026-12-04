"""Offline tests for the profile wall (.github/scripts/wall). No network: commits are made up here."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
sys.path.insert(0, str(ROOT / ".github" / "scripts" / "wall"))
import data  # noqa: E402
import paint  # noqa: E402


def test_short_drops_the_prefix_and_the_pr_number():
    assert data.short("feat(examples): amicable pairs (#95)") == "amicable pairs"
    assert data.short("fix: x\n\nbody") == "x"


def test_short_cuts_long_subjects_at_a_word():
    s = data.short("docs(examples): add sevenths, 1/7 through 6/7 side by side and then some more words (#104)")
    assert s.endswith("…") and len(s) <= data.WHAT_MAX + 1 and " " in s and not s[:-1].endswith(" ")


def test_shifts_newest_first_in_new_york_time_and_one_row_per_change():
    commits = [
        ("bite", "2026-12-04T08:18:55Z", "ci(welcome): no second thank-you (#320)"),
        ("trawl", "2026-12-04T08:20:56Z", "ci(welcome): no second thank-you (#96)"),
        ("past-forever", "2026-12-04T08:38:59Z", "ci: fast-check fuzzer (#106)"),
        ("trawl", "2026-12-04T02:01:24Z", "feat(examples): amicable pairs (#95)"),
    ]
    rows = data.shifts(commits)
    assert rows == [
        {"time": "03:38", "where": "PF", "what": "fast-check fuzzer"},
        {"time": "03:20", "where": "TRAWL·BITE", "what": "no second thank-you"},
        {"time": "21:01", "where": "TRAWL", "what": "amicable pairs"},
    ]


def test_shifts_keep_six_rows():
    commits = [("bite", f"2026-12-0{d}T12:00:00Z", f"change {d}") for d in range(1, 10)]
    assert len(data.shifts(commits)) == 6


def test_shift_does_not_wrap_a_shadow_round_the_edge():
    a = np.zeros((10, 10), np.float32)
    a[9, 9] = 1
    moved = paint.shift(a, 3, 3)
    assert moved.sum() == 0  # it fell off the bottom right, it didn't come back at the top left
    b = np.zeros((10, 10), np.float32)
    b[2, 2] = 1
    assert paint.shift(b, 3, 4)[5, 6] == 1


def test_paints_a_wall_with_and_without_the_sign(tmp_path):
    d = {"merged": 46, "projects": 24,
         "shifts": [{"time": "03:38", "where": "PF", "what": "add a loop that never settles"}]}
    a = paint.paint(d)
    assert a.size == paint.OUT
    sign = tmp_path / "sign.jpg"
    from PIL import Image
    Image.new("RGB", (1200, 750), (30, 90, 56)).save(sign)
    b = paint.paint(d, str(sign))
    assert np.asarray(a).tolist() != np.asarray(b).tolist()
    assert paint.paint(d).tobytes() == a.tobytes()  # seeded: the same numbers paint the same picture
    assert json.dumps(d)

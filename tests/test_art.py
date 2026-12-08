"""Offline tests for .github/scripts/art/paint.py (the profile art painted from the Machine Room's live.json)."""
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts" / "art"))
import paint as A  # noqa: E402

REPOS = ["connabyss/connabyss", "connabyss/connabyss.github.io", "connabyss/past-forever", "connabyss/bite",
         "connabyss/trawl"]


def live(runs, commits=(), at="2026-12-08T20:00:00Z", start="2026-12-07T20:00:00Z"):
    # 20:00Z = 3 pm ET, so "today" in ET started 15 h before "at", i.e. 9 h after "from"
    return {"at": at, "from": start, "repos": REPOS, "runs": [list(r) for r in runs], "commits": [list(c) for c in commits]}


def run(hours_after_from, dur=60, state="p", repo=3, run_id=1, name=0):
    return (1, int(hours_after_from * 3600), dur, state, repo, run_id, name)


def test_runs_split_into_today_and_yesterday_by_the_et_clock():
    now, today, before, commits = A.events(live([run(8.5, run_id=1), run(10, run_id=2)], [(3, 12 * 3600)]))
    assert now.hour == 15 and len(today) == 1 and len(before) == 1
    assert abs(today[0]["hour"] - 1.0) < 1e-6 and abs(before[0]["hour"] + 0.5) < 1e-6
    assert commits == [3.0]


def test_same_activity_same_picture_numbers_and_new_activity_changes_them():
    data = live([run(10 + i * 0.3, run_id=i) for i in range(10)])
    a = A.compose(*A.events(data))
    assert a == A.compose(*A.events(data))
    b = A.compose(*A.events(live([run(10 + i * 0.3, run_id=i) for i in range(11)])))
    assert a["seed"] != b["seed"]


def test_failures_roughen_the_currents_and_the_label_counts_them():
    calm = A.compose(*A.events(live([run(10, run_id=1), run(11, run_id=2)])))
    rough = A.compose(*A.events(live([run(10, run_id=1, state="f"), run(11, run_id=2, state="f")])))
    assert rough["turb"] > calm["turb"] and rough["fails"] == 2 and calm["fails"] == 0


def test_the_sun_shows_only_after_a_quiet_stretch():
    busy = [run(9 + i, run_id=i) for i in range(16)]  # a run every hour since midnight
    assert A.compose(*A.events(live(busy)))["sun"] is None
    quiet = [run(9.2, run_id=1), run(14, run_id=2)]  # nothing from 1 am to 5 am
    sun = A.compose(*A.events(live(quiet)))["sun"]
    assert sun is not None and 0 < sun["x"] < 1 and 0 < sun["y"] < 1


def test_matrix_jobs_make_one_ribbon_not_four():
    jobs = [run(10, dur=3000, run_id=i, state="f") for i in range(4)] + [run(12, dur=600, run_id=9)]
    heroes = A.compose(*A.events(live(jobs)))["heroes"]
    assert len(heroes) == 2 and heroes[0]["fail"] and heroes[0]["dur"] == 3000


def test_whirlpool_threads_stop_instead_of_burning_a_ring():
    class Spin:  # a field that only turns in circles
        w = h = 100

        def __call__(self, x, y):
            return -(y - 50), (x - 50), np.zeros(x.shape, bool)

    seen = []
    A.trace(Spin(), np.array([70.0]), np.array([50.0]), 5000, lambda x, y, a, alive, f, s: seen.append(alive[0]),
            2 * np.pi)
    # one turn of this circle is about 1,000 steps; without the stop each way would run all 5,000
    assert 0 < sum(seen) < 2 * 1100


def test_it_paints_a_small_picture_with_the_label(tmp_path):
    data = live([run(9 + i * 0.5, dur=30 + i * 40, run_id=i, state="f" if i % 7 == 0 else "p") for i in range(20)],
                [(3, 11 * 3600)])
    now, today, before, commits = A.events(data)
    c = A.compose(now, today, before, commits)
    im = A.paint(c, today, before, commits, (336, 152), ss=1)
    assert im.size == (336, 152)
    px = np.asarray(im.convert("RGB"), float)
    assert px.mean() > 3  # not a blank frame
    assert c["label"] == "dec 8" and c["runs"] == 20


def test_main_writes_every_file(tmp_path):
    src = tmp_path / "live.json"
    src.write_text(json.dumps(live([run(10, run_id=1), run(10.5, dur=900, run_id=2)])), encoding="utf-8")
    old = A.paint

    def tiny(c, today, before, commits, size, phase=None, ss=2):
        return old(c, today, before, commits, (84, 38), phase=phase, ss=1)

    A.paint = tiny
    try:
        assert A.main(["paint.py", str(src), str(tmp_path), "--frames", "2"]) == 0
    finally:
        A.paint = old
    for name in ("art.png", "art-phone.png", "art-pulse.webp", "art.json"):
        assert (tmp_path / name).stat().st_size > 0
    assert json.loads((tmp_path / "art.json").read_text(encoding="utf-8"))["runs"] == 2


def test_a_failed_run_never_gets_the_widest_ribbon():
    # 22 failures in 1,268 runs painted the whole picture pink when the day's longest run failed (audit 12-08)
    assert A.widest_ribbon([{"fail": True}, {"fail": False}, {"fail": False}]) == 1
    assert A.widest_ribbon([{"fail": False}, {"fail": True}]) == 0
    assert A.widest_ribbon([{"fail": True}]) is None


def test_the_day_so_far_fills_the_frame():
    # at 3 pm ET the bottom of the picture is 3 pm, not midnight, so the phone picture isn't two thirds empty
    now, today, before, commits = A.events(live([run(10, run_id=1)]))
    assert A.compose(now, today, before, commits)["span"] == 15.0
    early = live([run(23.5, run_id=1)], at="2026-12-08T06:00:00Z", start="2026-12-07T06:00:00Z")  # 1 am ET
    assert A.compose(*A.events(early))["span"] == 6.0

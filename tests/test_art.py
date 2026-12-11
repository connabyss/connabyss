"""Offline tests for .github/scripts/art/paint.py (the profile art painted from the Machine Room's live.json)."""
import json
import sys
from pathlib import Path

import numpy as np
from PIL import ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts" / "art"))
import paint as A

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


def test_main_writes_every_file_and_the_next_repaint_builds_on_it(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "SIZES", {"art.png": (84, 38), "art-phone.png": (50, 58)})
    first, second = tmp_path / "1", tmp_path / "2"
    first.mkdir(); second.mkdir()
    src = tmp_path / "live.json"
    src.write_text(json.dumps(live([run(10, run_id=1), run(10.5, dur=900, run_id=2)])), encoding="utf-8")
    assert A.main(["paint.py", str(src), str(first)]) == 0
    for name in ("pen.png", "pen-phone.png", "pen.webp", "pen-phone.webp", "art.png", "art-phone.png", "art-phone.webp", "art-pulse.webp", "art.json", "canvas.png", "canvas-phone.png", "genome.json",
                 "lineage.json", "DNA.md"):
        assert (first / name).stat().st_size > 0
    art = json.loads((first / "art.json").read_text(encoding="utf-8"))
    assert art["runs"] == 2 and art["painted"] == [1, 2]
    genome = json.loads((first / "genome.json").read_text(encoding="utf-8"))
    assert genome["generation"] > 0  # the history was replayed before the first picture

    # the next day (the real dec 8 already used up its mutations): one more run, a failure, laid on the saved canvas
    src.write_text(json.dumps(live([run(10, run_id=1), run(10.5, dur=900, run_id=2), run(30, run_id=3, state="f")],
                                   at="2026-12-09T20:30:00Z", start="2026-12-08T20:00:00Z")), encoding="utf-8")
    assert A.main(["paint.py", str(src), str(second), "--genome", str(first / "genome.json"),
                   "--lineage", str(first / "lineage.json"), "--last", str(first / "art.json"),
                   "--canvas-dir", str(first)]) == 0
    again = json.loads((second / "genome.json").read_text(encoding="utf-8"))
    lineage = json.loads((second / "lineage.json").read_text(encoding="utf-8"))
    assert again["generation"] == genome["generation"] + 1  # the failure mutated it, once
    assert lineage[-1]["url"].endswith("/actions/runs/3")
    assert json.loads((second / "art.json").read_text(encoding="utf-8"))["painted"] == [1, 2, 3]


def test_old_marks_fade_and_new_ones_add():
    old = np.full((10, 20, 3), 2.0, np.float32)
    faded = A.weather(old, A.HALF_LIFE, 1)
    assert 0.6 < faded.mean() < 1.4  # about half left after one half-life (some patches wear faster)
    assert A.weather(old, 24 * 10, 1).max() < 0.2  # ten days on, nearly gone
    assert np.allclose(A.lay(faded, np.ones_like(old)), np.minimum(faded + 1, A.EMAX))


def test_the_saved_canvas_comes_back_the_same():
    e = np.random.default_rng(0).uniform(0, 6, (20, 30, 3)).astype(np.float32)
    back = A.decode(A.encode(e))
    assert np.allclose(back, e, rtol=0.03, atol=0.002)


def test_weeks_of_repaints_level_off_instead_of_piling_up_into_mush():
    # the same busy day, every day for 20 days, laid on the canvas a day at a time: the light must level off
    # within days and stay there, with dark ground left between threads (the first try blew out to white)
    rng = np.random.default_rng(4)
    light = None
    lit = []
    for day in range(20):
        data = live([run(9 + rng.uniform(0, 24), dur=int(rng.uniform(10, 900)), run_id=day * 1000 + i,
                         state="f" if rng.random() < 0.03 else "p") for i in range(60)])
        now, today, before, commits = A.events(data)
        c = A.compose(now, today, before, commits)
        new = A.marks(c, today + before, [], (210, 95), ss=1, salt=day)
        light = new * (A.TAU / 24 * 0.75) if light is None else A.lay(A.weather(light, 24, day), new)
        tone = (1 - np.exp(-light * 24 / A.TAU)) ** 1.6
        lit.append(((tone > 0.95).mean(), (tone < 0.1).mean()))
    white = [w for w, _ in lit[5:]]
    assert max(white) - min(white) < 0.12  # level, not climbing
    assert max(white) < 0.35 and min(d for _, d in lit[5:]) > 0.08


def test_the_caption_counts_generations_and_sleeping_milestones():
    now, today, before, commits = A.events(live([run(10, run_id=1)]))
    g = A.dna.plant(A.dna.genesis(1), A.MILESTONES)
    c = A.compose(now, today, before, commits, g)
    assert c["generation"] == 0 and c["dormant"] == len(A.MILESTONES)


def test_only_other_peoples_merged_prs_are_gifts():
    gifts = [{"repo": "connabyss/bite", "number": 1, "login": "someone", "merged_at": "2026-12-08T10:00:00Z", "title": "t"},
             {"repo": "connabyss/bite", "number": 2, "login": "connabyss", "merged_at": "2026-12-08T10:00:00Z"},
             {"repo": "connabyss/trawl", "number": 3, "login": "claude[bot]", "merged_at": "2026-12-08T10:00:00Z"},
             {"repo": "elsewhere/x", "number": 4, "login": "someone", "merged_at": "2026-12-08T10:00:00Z"}]
    evs = A.dna_events(live([run(10, run_id=7, state="f")]), gifts)
    assert [e["key"] for e in evs] == ["run:7", "pr:connabyss/bite#1"]
    assert evs[1]["url"] == "https://github.com/connabyss/bite/pull/1" and evs[1]["shape"] == "knot"


def test_the_caption_never_runs_off_the_picture():
    # the first live phone picture cut "6 dormant" off at the right edge (12-08)
    c = {"label": "sep 30", "runs": 99999, "fails": 999, "generation": 99999, "dormant": 6}
    font = ImageFont.truetype(str(A.FONT), int(28 * 1.0))
    phone = A.caption(c, True)
    for parts in phone:
        assert font.getlength("".join(t for t, _ in parts)) <= 1000 - 2 * 40
    font = ImageFont.truetype(str(A.FONT), int(23 * 1.0))
    key, count = A.caption(c, False)
    used = font.getlength("".join(t for t, _ in key)) + font.getlength("".join(t for t, _ in count))
    assert used <= 1680 - 2 * 40 - 40  # with room between the two


def _lum(rgb):
    v = np.asarray(rgb, float) / 255
    v = np.where(v <= 0.03928, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
    return v @ [0.2126, 0.7152, 0.0722]


def test_the_caption_reads_even_over_solid_white_threads(monkeypatch):
    # CH 12-09: "pink failed" and the counts were hard to read where bright threads ran behind them (contrast 1.1:1).
    # Worst case: a picture that is white everywhere. The band under the words must still give 4.5:1 (WCAG AA).
    from PIL import Image
    now, today, before, commits = A.events(live([run(10, run_id=1, state="f")]))
    c = A.compose(now, today, before, commits)
    soft = tuple(int(v * 0.6 + 214 * 0.4) for v in c["colors"]["thread"])
    pink = tuple(int(v) for v in (np.array(c["colors"]["fail"], float) + 255) / 2)
    for W, H in ((1680, 760), (1000, 1150)):
        phone = H > W
        monkeypatch.setattr(A, "caption", lambda c, p, soft=0, pink=0: [[(" ", soft)]] * (3 if p else 2))
        bg = np.asarray(A.label(c, Image.new("RGB", (W, H), (255, 255, 255))).convert("RGB"), float)
        monkeypatch.undo()
        s = W / 1000 if phone else W / 1680
        pad, line, rows = int(40 * s), int((44 if phone else 40) * s), 3 if phone else 1
        behind = np.percentile(_lum(bg[H - pad - rows * line:H - pad, pad:W - pad].reshape(-1, 3)), 99)
        for col in (soft, pink):
            ratio = (_lum(col) + 0.05) / (behind + 0.05)
            assert ratio >= 4.5, f"{W}x{H}: caption colour {col} is only {ratio:.1f}:1 over white threads"


def test_the_sun_is_immune_to_the_paint():
    # CH 12-09: "it should always stay a perfectly round shape with nothing covering it". Worst case: a canvas that is
    # solid white light, and the biggest, lowest sun compose() can make. The disc must be one flat dark colour, whole,
    # above the caption band (and below the top 22% the Machine Room crops off on desktop).
    now, today, before, commits = A.events(live([run(10, run_id=1, state="f")]))
    c = A.compose(now, today, before, commits)
    for y, r in ((0.68, 0.20), (0.32, 0.20), (0.5, 0.09)):
        c["sun"] = {"x": 0.5, "y": y, "r": r}
        for W, H in ((1680, 760), (1000, 1150)):
            im = np.asarray(A.finish(c, np.full((H, W, 3), 50.0)).convert("RGB"), float)
            cx, cy, rad = c["sun_px"][f"{W}x{H}"]
            assert cy + rad * 1.1 <= A.band_top(W, H), f"{W}x{H}: the sun dips into the caption band"
            assert cy - rad * 1.1 >= (0.22 * H if W > H else 0), f"{W}x{H}: the sun is cut off at the top"
            yy, xx = np.mgrid[0:H, 0:W]
            inside = (xx - cx) ** 2 + (yy - cy) ** 2 < (rad - 2) ** 2
            quads = [im[inside & (xx < cx) & (yy < cy)], im[inside & (xx >= cx) & (yy < cy)],
                     im[inside & (xx < cx) & (yy >= cy)], im[inside & (xx >= cx) & (yy >= cy)]]
            means = np.array([q.mean(axis=0) for q in quads])  # only film grain inside: every quarter averages the same
            assert np.ptp(means, axis=0).max() < 1.5 and means.max() < 40, f"{W}x{H}: something shows inside the sun"


def test_a_robot_is_broken_until_its_newest_run_passes():
    # the ring's status: broken = a workflow whose newest finished run failed; hours count from its first failure
    fixed = [run(9, run_id=1, state="f"), run(10, run_id=2, state="p")]
    assert A.compose(*A.events(live(fixed)))["broken"] == []
    broken = [run(9, run_id=1, state="p"), run(10, run_id=2, state="f"), run(11, run_id=3, state="f")]
    b = A.compose(*A.events(live(broken)))["broken"]
    assert len(b) == 1 and b[0]["id"] == 3 and abs(b[0]["hours"] - 14) < 0.1  # broken since run 2, 14 h before now
    stopped = [run(10, run_id=2, state="c")]  # a check stopping a pull request isn't a broken robot
    assert A.compose(*A.events(live(stopped)))["broken"] == []


def test_the_photon_ring_is_made_of_the_threads_that_pass_close():
    # CH 12-09: a drawn outline looked "cheaply done". The ring is light from real threads skimming the sun:
    # bright on the side a thread passes, dim where nothing does, and the thread's own colour.
    now, today, before, commits = A.events(live([run(10, run_id=1)]))
    c = A.compose(now, today, before, commits)
    c["sun"] = {"x": 0.5, "y": 0.5, "r": 0.12}
    W, H = 1680, 760
    cx, cy, r = A.sun_at(c, W, H)
    light = np.zeros((H, W, 3))
    light[int(cy - 1.8 * r), :] = np.array(c["colors"]["fail"]) / 255 * 3  # one pink thread passing above
    _, ring = A.lens(c, light, (cx, cy, r))
    top, bottom = ring[int(cy - r - 2.2), int(cx)], ring[int(cy + r + 2.2), int(cx)]
    assert top.sum() > 2 * bottom.sum()  # the far side only gets the dimmer secondary image
    assert top[0] > top[1], "the ring takes the passing thread's pink"


def test_a_broken_robots_threads_fall_toward_the_sun():
    now, today, before, commits = A.events(live([run(10, run_id=1)]))
    c = A.compose(now, today, before, commits)
    c["sun"] = {"x": 0.3, "y": 0.4, "r": 0.1}
    W, H = 420, 190
    cx, cy, r = A.sun_at(c, W, H)
    calm, falls = A.Field(c, W, H, 1, sun=(cx, cy, r)), A.Field(c, W, H, 1, fall=3.0, sun=(cx, cy, r))
    x, y = np.array([cx + 4 * r]), np.array([cy + 2 * r])
    toward = lambda f: -(f.exact(x, y)[0] * (x - cx) + f.exact(x, y)[1] * (y - cy))[0]  # speed toward the sun
    assert toward(falls) > toward(calm) + 1


def test_the_sun_sits_beside_the_brightest_current():
    # CH 12-09: a sun in an empty patch looked cheap. It goes right next to the day's brightest current.
    now, today, before, commits = A.events(live([run(10, run_id=1)]))
    c = A.compose(now, today, before, commits)
    c["sun"] = {"x": 0.2, "y": 0.5, "r": 0.1}
    W, H = 1680, 760
    light = np.zeros((H, W, 3))
    light[400:412, :] = 1.0  # one bright current across the picture at y = 400-412
    cx, cy, r = A.place_sun(c, light)
    gap = min(abs(cy - 400), abs(cy - 412))
    assert r * 1.0 <= gap <= r * 2.2, f"sun {gap:.0f}px from the current, radius {r:.0f}"


def test_the_sun_goes_by_the_current_people_see_not_one_blown_out_thread():
    # CH 12-09, first try of the placement: the sun landed in an empty pocket by the left edge. The score read raw
    # light, so one thin ribbon 60x over full white beat a whole current. It now scores what the eye sees.
    now, today, before, commits = A.events(live([run(10, run_id=1)]))
    c = A.compose(now, today, before, commits)
    c["sun"] = {"x": 0.5, "y": 0.5, "r": 0.1}
    W, H = 1680, 760
    light = np.zeros((H, W, 3))
    light[300:420, 900:1500] = 1.0   # the day's big current, already full white to the eye
    light[150:154, 300:700] = 60.0   # one thin blown-out thread far from it
    cx, cy, r = A.place_sun(c, light)
    assert 900 - 2.2 * r <= cx <= 1500 + 2.2 * r, f"sun at x={cx:.0f}, not by the big current"


def test_a_busy_day_deepens_rivers_instead_of_piling_up_threads():
    # CH 12-10: "the art kinda looks like a mess on a busy day". Ten times the runs from the same 8 workflows must not
    # lay down ten times the light: each workflow is one river, brighter with more runs, on a fixed budget.
    def light_for(per_workflow):
        runs = [run(9 + (i % 24) * 0.5, run_id=w * 1000 + i, name=w) for w in range(8) for i in range(per_workflow)]
        now, today, before, commits = A.events(live(runs))
        c = A.compose(now, today, before, commits)
        return A.marks(c, today, [], (210, 95), ss=1).sum()
    quiet, busy = light_for(8), light_for(80)
    assert busy < quiet * 5, f"10x the runs gave {busy / quiet:.1f}x the light"


def test_pink_is_only_the_real_failures():
    # the pink layer holds the runs the caption counts as failed (live.py's "f"), and nothing for a red check on a
    # pull request ("c"), which stopped a change before it reached main
    def pink(states):
        runs = [run(10 + i * 0.1, run_id=i + 1, state=s, name=i) for i, s in enumerate(states)]
        now, today, before, commits = A.events(live(runs))
        c = A.compose(now, today, before, commits)
        return c["fails"], A.fail_marks(c, today, (210, 95), ss=1)
    fails, layer = pink(["p", "c", "c", "p"])
    assert fails == 0 and layer.max() == 0
    fails, layer = pink(["p", "f", "c", "f"])
    assert fails == 2 and layer.max() > 0
    assert A.fade_fails(np.ones((2, 2)), A.FAIL_HALF_LIFE).max() == 0.5  # pink fades faster than the rest

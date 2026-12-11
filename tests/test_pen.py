"""Offline tests for .github/scripts/art/pen.py (the chart recorder the profile shows)."""
import sys
from pathlib import Path

import numpy as np
from PIL import ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts" / "art"))
import pen as P

REPOS = ["connabyss/connabyss", "connabyss/connabyss.github.io", "connabyss/past-forever", "connabyss/bite",
         "connabyss/trawl"]
NAMES = [f"Workflow {k}" for k in range(40)] + [".github/workflows/copy-desk.yml"]


def live(runs, at="2026-12-08T20:00:00Z", start="2026-12-07T20:00:00Z"):
    return {"at": at, "from": start, "repos": REPOS, "names": NAMES, "runs": [list(r) for r in runs], "commits": []}


def run(hours, repo=3, state="p", name=0, dur=60, run_id=1):
    return (0, int(hours * 3600), dur, state, repo, run_id, name)


def gift(hours, who, repo="bite", num=1):
    h = 15 + hours  # live() starts at 20:00Z = 15:00 ET
    day, h = (7, h) if h < 24 else (8, h - 24)
    return {"event": "gift", "at": f"2026-12-{day:02d}T{int(h):02d}:{int(h % 1 * 60):02d}:00-05:00", "who": who,
            "url": f"https://github.com/connabyss/{repo}/pull/{num}"}


def busy():
    """A terrible day: 30 robots failing all over every row, and six strangers' pull requests."""
    runs = [run(h / 4, repo=r, run_id=k) for k, (h, r) in enumerate((h, r) for h in range(96) for r in (0, 2, 3, 4))]
    for k in range(30):
        runs.append(run(1 + k * 0.7, repo=(2, 3, 4, 0)[k % 4], state="f", name=k, run_id=1000 + k))
    gifts = [gift(2 + k * 3.5, f"stranger{k}", ("bite", "trawl", "past-forever")[k % 3], 100 + k) for k in range(6)]
    return live(runs), gifts


def words(monkeypatch, *args, **kw):
    said = []
    real = ImageDraw.ImageDraw.text
    monkeypatch.setattr(ImageDraw.ImageDraw, "text",
                        lambda self, xy, text, *a, **k: (said.append(text), real(self, xy, text, *a, **k))[1])
    im, _ = P.draw(*args, **kw)
    return im, " ".join(said)


def test_every_project_is_named_with_its_runs_and_failures(monkeypatch):
    data = live([run(3), run(4, state="f"), run(5, repo=2), run(6, repo=0)])
    for phone in (False, True):
        _, said = words(monkeypatch, data, {}, [], phone=phone)
        for lane in P.LANES:
            assert lane in said
        assert "1 failed" in said and "how busy" in said and ("someone else's pull request merged" in said or "other people's work merged" in said)


def test_time_is_relative_so_it_reads_the_same_in_every_time_zone(monkeypatch):
    _, said = words(monkeypatch, live([run(3), run(20)]), {}, [])
    assert "24 h ago" in said and "Now" in said
    assert not any(w in said for w in (" AM", " PM", "midnight", "noon", " ET", "UTC"))


def test_no_in_house_words(monkeypatch):
    # CH 12-11: plain words only; the old chart said "wiggle", "wobble", "genome" and "gene"
    data, gifts = busy()
    for phone in (False, True):
        _, said = words(monkeypatch, data, {"generation": 9}, gifts, phone=phone)
        assert not any(w in said.lower() for w in ("wiggle", "wobble", "genome", "gene", "pen", "lane", "seat"))


def test_failures_close_together_make_one_bigger_dot():
    assert P.group_fails([10, 15, 20, 100], 14) == [(15, 3), (100, 1)]


def test_diamonds_never_touch():
    xs = P.spread([50, 51, 52, 200], 13)
    assert xs == [50, 63, 76, 200]


def test_a_busy_repo_starts_its_line_where_githubs_1000_runs_start(monkeypatch):
    # GitHub lists at most the newest 1,000 runs, so before them we know nothing: no line, and "1,000+ runs"
    data = live([run(12 + k * 0.012, run_id=k) for k in range(1000)])
    im, said = words(monkeypatch, data, {}, [])
    assert "1,000+" in said
    w, h = P.SIZES["pen.png"]
    px = np.asarray(im.convert("RGB"), float)
    bite = px[int(h * .33):int(h * .48)]
    left = bite[:, int(w * .2):int(w * .45)]
    right = bite[:, int(w * .6):int(w * .8)]
    assert right.max() > 200 and left.max() < 120


def test_a_busy_repo_read_in_full_draws_its_whole_day_with_no_plus(monkeypatch):
    # connabyss PR 111: live.py now reads past GitHub's 1,000-run cap, so 1,700 runs are the whole day
    data = live([run(k * 24 / 1700, run_id=k) for k in range(1700)])
    im, said = words(monkeypatch, data, {}, [])
    assert "1,700 runs" in said or "1,700" in said and "1,700+" not in said
    w, h = P.SIZES["pen.png"]
    px = np.asarray(im.convert("RGB"), float)
    assert px[int(h * .33):int(h * .48), int(w * .2):int(w * .45)].max() > 200


def test_a_quiet_day_still_reads_as_a_chart():
    im, _ = P.draw(live([]), {}, [])
    px = np.asarray(im.convert("RGB"), float)
    assert px[100:-100, 300:-300].max() > 150  # the flat lines are still drawn


def test_corners_are_see_through_for_githubs_light_theme():
    for phone in (False, True):
        im, _ = P.draw(live([run(3)]), {}, [], phone=phone)
        a = np.asarray(im)[..., 3]
        assert a[0, 0] == 0 and a[-1, -1] == 0 and a[im.height // 2, im.width // 2] == 255


def test_every_word_is_12_px_or_more_where_readme_shows_it_and_stays_inside(monkeypatch):
    # CH 12-11: "no one should have to squint". README shows pen.png 830 px wide and pen-phone.png 358 px wide.
    data, gifts = busy()
    used, ends = [], []
    real, text = P.font, ImageDraw.ImageDraw.text

    def spy(self, xy, t, *a, **k):
        f = k.get("font")
        ends.append((xy[0] + self.textlength(t, font=f), xy[1] + f.size))
        return text(self, xy, t, *a, **k)
    monkeypatch.setattr(P, "font", lambda px, bold=False: used.append(px) or real(px, bold))
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", spy)
    for phone in (False, True):
        name = "pen-phone.png" if phone else "pen.png"
        used.clear()
        ends.clear()
        P.draw(data, {}, gifts, phone=phone)
        W, H = P.SIZES[name]
        assert min(used) / P.SS * P.SHOWN[name] / W >= 12, (phone, min(used))
        assert all(x <= W * P.SS and y <= H * P.SS for x, y in ends), phone

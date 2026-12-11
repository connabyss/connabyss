"""Offline tests for .github/scripts/art/pen.py (the chart recorder the profile shows)."""
import json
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


def overlaps(boxes):
    """Labels that touch each other, or a label that a stalk (marker down to the pen) runs through."""
    bad = [(a[4], b[4]) for i, a in enumerate(boxes) for b in boxes[i + 1:]
           if a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]]
    for a in boxes:
        if a[5] is None:
            continue
        x, y0, y1 = a[5]
        bad += [(a[4], b[4]) for b in boxes if b is not a and b[0] - 2 <= x <= b[2] + 2 and b[1] < y1 and b[3] > y0]
    return bad


def busy():
    """A terrible day: 30 different robots failing all over every lane, and six strangers' pull requests."""
    runs = [run(h / 4, repo=r, run_id=k) for k, (h, r) in enumerate((h, r) for h in range(96) for r in (0, 2, 3, 4))]
    for k in range(30):
        runs.append(run(1 + k * 0.7, repo=(2, 3, 4, 0)[k % 4], state="f", name=k, run_id=1000 + k))
    gifts = [gift(2 + k * 3.5, f"stranger{k}", ("bite", "trawl", "past-forever")[k % 3], 100 + k) for k in range(6)]
    return live(runs), gifts


def test_tags_never_overlap_and_stay_inside_on_a_terrible_day():
    data, gifts = busy()
    for phone in (False, True):
        im, boxes = P.draw(data, {}, gifts, phone=phone)
        assert not overlaps(boxes)
        W, H = im.size
        assert all(0 <= b[0] and b[2] <= W and 0 <= b[1] and b[3] <= H for b in boxes)


def test_the_real_day_whose_labels_crashed_on_the_live_profile_now_has_every_label_clear():
    # 12-11: "Copy Desk failed ×5" sat on PR 164's flag and "Copy Desk failed" crashed into PR 145's (CH's screenshot)
    fx = json.loads((Path(__file__).parent / "fixtures" / "pen_live_1211.json").read_text(encoding="utf-8"))
    for phone in (False, True):
        _, boxes = P.draw(fx["live"], {}, fx["lineage"], phone=phone)
        assert not overlaps(boxes)
        texts = " | ".join(b[4] for b in boxes)
        assert "more" not in texts  # nothing had to be left out today
        for who in ("200msEthan's PR 164", "200msEthan's PR 145", "dongheun89's PR 383", "chenxiaokeng666-prog's PR 382"):
            assert who in texts
        assert texts.count("failed") == 5


def test_ch_s_crowded_past_forever_corner_now_reads_as_one_line():
    # 12-11 05:24Z (CH's screenshot): "Welcome keeper failed ×4" and "Copy Desk failed ×5" stacked on each other and
    # on PR 164's flag at Past Forever's right edge, crosses touching the words
    fx = json.loads((Path(__file__).parent / "fixtures" / "pen_live_1211b.json").read_text(encoding="utf-8"))
    for phone in (False, True):
        _, boxes = P.draw(fx["live"], {}, fx["lineage"], phone=phone)
        assert not overlaps(boxes)
        texts = [b[4] for b in boxes]
        assert "failed: Copy Desk ×5, Welcome keeper ×4" in texts  # close failures share one tag
        assert not any(t.endswith(" more") for t in texts)  # and still every robot is named
        assert {"200msEthan's PR 164", "200msEthan's PR 145"} <= {t.split("gene: ")[-1] for t in texts}
        pf = [b for b in boxes if b[1] < (452 if phone else 242)]  # Past Forever's band
        assert len(pf) == 2  # one pink line, one gold flag: never a stack of three
    _, boxes = P.draw(fx["live"], {}, fx["lineage"])
    for b in boxes:  # the cross never touches its words: at least 8 px of air between them
        if b[5] is not None:
            assert b[5][0] < b[0] - 8 or b[5][0] > b[2] + 8, b[4]


def failing_robots(data):
    """(lane, robot) pairs that failed in a live.json: the number of names the chart owes, named or counted."""
    lanes = {}
    for r in data["runs"]:
        if r[3] == "f":
            repo = data["repos"][r[4]].split("/")[-1]
            lanes.setdefault(P.GIFT_LANE.get(repo, 3), set()).add(P.nice_name(data["names"][r[6]]))
    return sum(len(v) for v in lanes.values())


def owed(boxes):
    """Robots the chart names (one per plain tag, several per shared tag) plus the ones its "+N more" counts."""
    n = 0
    for b in boxes:
        s = b[4]
        if s.startswith("failed: "):
            n += len(s[len("failed: "):].split(", "))
        elif s.endswith(" failed") or " failed ×" in s:
            n += 1
        elif s.endswith(" more"):
            n += int(s.split()[0][1:])
    return n


def test_every_failing_robot_on_the_real_days_is_named_or_counted():
    # 12-11 05:43Z: on the phone, Trawl's two gold flags filled its rows and its 2 failures vanished: not named,
    # and no "+2 more" either, because the "+N more" tag only tried the far right, where a flag's stalk ran
    for name in ("pen_live_1211.json", "pen_live_1211b.json", "pen_live_1211c.json"):
        fx = json.loads((Path(__file__).parent / "fixtures" / name).read_text(encoding="utf-8"))
        for phone in (False, True):
            _, boxes = P.draw(fx["live"], {}, fx["lineage"], phone=phone)
            assert not overlaps(boxes), (name, phone)
            assert owed(boxes) == failing_robots(fx["live"]), (name, phone, [b[4] for b in boxes])


def test_every_failing_robot_is_named_or_counted_and_strangers_are_always_credited():
    data, gifts = busy()
    for phone in (False, True):
        _, boxes = P.draw(data, {}, gifts, phone=phone)
        named = sum(1 for b in boxes if b[4].endswith("failed") or " failed ×" in b[4])
        named += sum(len(b[4][len("failed: "):].split(", ")) for b in boxes if b[4].startswith("failed: "))
        counted = sum(int(b[4].split()[0][1:]) for b in boxes if b[4].endswith(" more"))
        assert named + counted == 30 and counted > 0  # 30 different robots failed: each named, or in "+N more"
        credited = [b[4] for b in boxes if "PR " in b[4]]
        assert len(credited) == 6 and all(f"stranger{k}" in " ".join(credited) for k in range(6))


def test_repeats_of_one_failing_robot_make_one_tag_with_a_count():
    data = live([run(3, state="f", name=40, run_id=k) for k in range(5)] + [run(4)])
    _, boxes = P.draw(data, {}, [])
    assert [b[4] for b in boxes] == ["Copy Desk failed ×5"]


def test_time_is_relative_so_it_reads_the_same_in_every_time_zone(monkeypatch):
    said = []
    real = ImageDraw.ImageDraw.text
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", lambda self, xy, text, *a, **k: (said.append(text), real(self, xy, text, *a, **k))[1])
    P.draw(live([run(3), run(20)]), {}, [])
    words = " ".join(said)
    assert "24 h ago" in words and "Now" in words and "as of 20:00 UTC" in words
    assert not any(w in words for w in (" AM", " PM", "midnight", "noon", " ET"))


def test_a_quiet_day_still_reads_as_a_chart_not_a_broken_picture(monkeypatch):
    said = []
    real = ImageDraw.ImageDraw.text
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", lambda self, xy, text, *a, **k: (said.append(text), real(self, xy, text, *a, **k))[1])
    im, boxes = P.draw(live([]), {}, [])
    assert boxes == [] and said.count("quiet: 0 runs") == 4
    px = np.asarray(im.convert("RGB"), float)
    assert px[100:-100, 300:-100].max() > 150  # the pens are still drawn, flat


def test_corners_are_see_through_for_githubs_light_theme():
    im, _ = P.draw(live([run(3)]), {}, [])
    a = np.asarray(im)[..., 3]
    assert a[0, 0] == 0 and a[-1, -1] == 0 and a[im.height // 2, im.width // 2] == 255


def test_the_genome_changes_the_pens_hand_and_only_that():
    data = live([run(h / 2) for h in range(40)])
    g1 = {"seed": 1, "genes": [{"kind": "wave", "params": {"kx": 0.5, "ky": 1, "phase": 0, "amp": 1}}]}
    g2 = {"seed": 1, "genes": [{"kind": "wave", "params": {"kx": 3.0, "ky": -2, "phase": 2, "amp": 1}}]}
    a, ba = P.draw(data, g1, [])
    b, bb = P.draw(data, g2, [])
    assert ba == bb and not np.array_equal(np.asarray(a), np.asarray(b))


def test_every_word_is_12_px_or_more_where_readme_shows_it_and_the_key_stays_inside(monkeypatch):
    # CH 12-11: "no one should have to squint". README shows pen.png 830 px wide and pen-phone.png 358 px wide.
    data, gifts = busy()
    used = []
    real = P.font
    monkeypatch.setattr(P, "font", lambda px, bold=False: used.append(px) or real(px, bold))
    for phone, shown in ((False, 830), (True, 358)):
        used.clear()
        im, _ = P.draw(data, {}, gifts, phone=phone)
        assert min(used) / P.SS * shown / P.SIZES["pen-phone.png" if phone else "pen.png"][0] >= 12, (phone, min(used))
    rows = P.wrap_parts([("each wiggle is a real run", "a"), ("  ·  ", "b"), ("pink = failed", "c")], 300,
                        lambda t: 20 * len(t))
    assert all(sum(20 * len(t) for t, _ in r) <= 300 for r in rows)
    assert all(r[0][0].strip() != "·" and r[-1][0].strip() != "·" for r in rows)

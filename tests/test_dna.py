"""Offline tests for .github/scripts/art/dna.py, the painting genome. No person, repo or network in here."""
import copy
import sys
from datetime import date, timedelta
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts" / "art"))
import dna


def fail(key, day="2026-01-01"):
    return {"kind": "fail", "key": key, "at": day + "T12:00", "url": f"https://example.com/run/{key}"}


def gift(key, who, day="2026-01-01", shape="knot"):
    return {"kind": "gift", "key": key, "at": day + "T13:00", "who": who, "anchor": who, "shape": shape,
            "url": f"https://example.com/pr/{key}", "title": f"pr {key}"}


def year(seed=0, fails_per_day=3.0, gifts_per_day=0.25, days=365):
    rng = np.random.default_rng(seed)
    g, log = dna.genesis(1), []
    start = date(2026, 1, 1)
    for i in range(days):
        d = (start + timedelta(i)).isoformat()
        evs = [fail(f"f{i}-{j}", d) for j in range(rng.poisson(fails_per_day))]
        if rng.random() < gifts_per_day:
            who = f"u{rng.integers(30)}"
            evs.append(gift(f"g{i}", who, d, dna.GIFT_KINDS[rng.integers(3)]))
        g, out = dna.step(g, evs, (start + timedelta(i + 1)).isoformat())
        log += out
    return g, log


def test_same_genome_and_events_give_the_same_result():
    evs = [fail("a"), fail("b"), gift("c", "ann")]
    assert dna.step(dna.genesis(5), evs) == dna.step(dna.genesis(5), evs)
    assert dna.step(dna.genesis(5), evs)[0] != dna.step(dna.genesis(6), evs)[0]


def test_an_event_already_seen_changes_nothing():
    g, _ = dna.step(dna.genesis(5), [fail("a"), gift("b", "ann")])
    again, more = dna.step(g, [fail("a"), gift("b", "ann")])
    assert again == g and more == []


def test_a_failure_mutates_once_and_says_why_with_a_link():
    g, log = dna.step(dna.genesis(5), [fail("x")])
    assert g["generation"] == 1 and len(log) == 1
    assert log[0]["event"] == "fail" and log[0]["url"] == "https://example.com/run/x" and log[0]["note"]


def test_a_gift_is_permanent_credited_and_survives_a_year_of_failures():
    g, _ = dna.step(dna.genesis(5), [gift("pr1", "ann")])
    mine = [x for x in g["genes"] if x.get("permanent")]
    assert len(mine) == 1 and mine[0]["origin"]["who"] == "ann" and mine[0]["origin"]["url"].endswith("pr1")
    start = date(2026, 1, 2)
    for i in range(200):
        g, _ = dna.step(g, [fail(f"f{i}-{j}", (start + timedelta(i)).isoformat()) for j in range(5)])
    assert any(x["id"] == mine[0]["id"] for x in g["genes"])
    assert any(gf["id"] == mine[0]["id"] for gf in dna.express(g)["gifts"])


def test_one_givers_genes_gather_together():
    g, _ = dna.step(dna.genesis(5), [gift(f"p{i}", "ann") for i in range(4)] + [gift("q", "bob")])
    ann = [(x["params"]["x"], x["params"]["y"]) for x in g["genes"] if x["origin"].get("who") == "ann"]
    spread = max(np.hypot(a[0] - b[0], a[1] - b[1]) for a in ann for b in ann)
    assert spread < 0.25


def test_a_year_of_events_keeps_the_picture_alive_and_the_genome_bounded():
    g, log = year()
    assert dna.healthy(dna.vitals(dna.express(g)))
    assert dna.healthy(dna.vitals(dna.express(g, {"fails": 9})))
    assert dna.MIN_EXPRESSED <= len(dna._drifters(g, True)) <= dna.MAX_EXPRESSED
    assert len(g["genes"]) <= dna.MAX_GENES + sum(1 for x in g["genes"] if x.get("permanent"))
    ops = {e["op"] for e in log}
    assert {"point", "duplicate", "new", "regulate", "gift"} <= ops  # it really does grow, not just tune knobs
    for e in log:  # every vital sign the lineage records was healthy when the change was kept
        if "vitals" in e:
            assert dna.healthy(e["vitals"])


def test_quiet_years_dont_starve_it_and_bad_years_dont_scramble_it():
    calm, _ = year(1, fails_per_day=0.05, days=200)
    assert len(dna._drifters(calm, True)) >= dna.MIN_EXPRESSED
    rough, log = year(2, fails_per_day=40, days=60)
    per_day = {}
    for e in log:
        if e["event"] == "fail":
            per_day[e["at"][:10]] = per_day.get(e["at"][:10], 0) + 1
    assert max(per_day.values()) <= dna.MAX_PER_DAY
    assert dna.healthy(dna.vitals(dna.express(rough)))


def test_the_health_check_catches_mush_noise_and_takeovers():
    p = dna.express(dna.genesis(3))
    assert dna.healthy(dna.vitals(p))
    mush = copy.deepcopy(p)
    mush.update(waves=[], vortices=[], shears=[], rings=[], gifts=[])  # every thread parallel
    assert not dna.healthy(dna.vitals(mush))
    noise = copy.deepcopy(p)
    noise["waves"] = [(30 * np.cos(i), 30 * np.sin(i), i, 1.2) for i in range(16)]  # tiny scribbles everywhere
    assert not dna.healthy(dna.vitals(noise))
    takeover = copy.deepcopy(p)
    takeover["vortices"] = [(0.5, 0.5, 1.0, 0.5)]  # one huge whirlpool rules the canvas
    assert not dna.healthy(dna.vitals(takeover))


def test_switched_genes_show_only_in_their_mood():
    g = dna.genesis(3)
    wave = next(x for x in g["genes"] if x["kind"] == "wave")
    wave["when"] = {"fails_at_least": 3}
    assert len(dna.express(g, {"fails": 0})["waves"]) == len(dna.express(g, {"fails": 5})["waves"]) - 1
    wave["when"] = {"hours": [22, 4]}
    assert len(dna.express(g, {"hour": 23})["waves"]) == len(dna.express(g, {"hour": 12})["waves"]) + 1


def test_a_quiet_day_puts_one_gene_to_sleep():
    g, _ = dna.step(dna.genesis(3), [fail("a", "2026-01-01")])
    awake = len(dna._drifters(g, True))
    g, log = dna.step(g, [], today="2026-01-03")  # jan 2 had nothing broken
    assert [e["op"] for e in log] == ["sleep"] and len(dna._drifters(g, True)) == awake - 1


def test_milestones_sleep_until_their_moment_then_wake_once():
    g = dna.plant(dna.genesis(3), [{"key": "big", "label": "the big day", "shape": "spiral"}])
    assert dna.plant(copy.deepcopy(g), [{"key": "big", "label": "again"}]) == g  # planting twice does nothing
    assert len(dna.dormant(g)) == 1
    ev = {"kind": "milestone", "key": "big", "at": "2026-02-01T10:00", "url": "https://example.com/big"}
    g, log = dna.step(g, [ev])
    assert dna.dormant(g) == [] and log[0]["op"] == "milestone"
    assert any(x["kind"] == "spiral" and x.get("permanent") for x in g["genes"])
    _, log2 = dna.step(g, [dict(ev, key="big")])
    assert log2 == []
    assert dna.healthy(dna.vitals(dna.express(g)))


def test_shiny_mutations_are_rare_but_real():
    _, log = year(7, fails_per_day=6, days=200)
    shiny = [e for e in log if e["op"] == "shiny"]
    fails = sum(1 for e in log if e["event"] == "fail")
    assert len(shiny) <= max(3, fails // 100)
    hits = sum(1 for i in range(3000) if dna._rng(1, f"k{i}").integers(dna.SHINY_ODDS) == 0)
    assert 3 <= hits <= 25  # about 1 in 250


def test_colour_schemes_presets_hex_and_a_picture(tmp_path):
    assert dna.scheme("black-sun")["base"] == [3, 14, 10]
    mine = dna.scheme(["#000000", "#ffffff", "#ffffff", "#ff0000", "#00ff00"])
    assert mine["fail"] == [255, 0, 0]
    pic = Image.new("RGB", (40, 40), (10, 10, 40))
    pic.paste((240, 200, 90), (0, 0, 20, 40))
    pic.paste((200, 30, 160), (20, 0, 30, 40))
    pic.save(tmp_path / "a.png")
    got = dna.scheme({"image": str(tmp_path / "a.png")})
    assert sum(got["base"]) < 60 and sum(got["thread"]) > 300


def test_the_palette_gene_only_mixes_the_schemes_own_colours():
    sch = dna.scheme("black-sun")
    g, _ = year(3, days=120)
    col = dna.colours(sch, dna.express(g))
    for key in ("thread", "fringe"):
        for ch in range(3):
            lo = min(sch["thread"][ch], sch["fringe"][ch])
            hi = max(sch["thread"][ch], sch["fringe"][ch])
            assert lo - 0.5 <= col[key][ch] <= hi + 0.5


def test_dna_page_credits_only_real_gifts():
    # 12-10: a shiny mutation (permanent, but nobody gave it) was listed as a gift "from @None", and counted as a person
    import importlib.util, sys
    from pathlib import Path
    art = Path(__file__).resolve().parent.parent / ".github" / "scripts" / "art"
    sys.path.insert(0, str(art))
    spec = importlib.util.spec_from_file_location("paint_for_dna_page", art / "paint.py")
    paint = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(paint)
    genome = {"generation": 3, "genes": [
        {"id": 1, "kind": "ring", "permanent": True, "on": True,
         "origin": {"kind": "gift", "who": "amy", "url": "https://github.com/connabyss/trawl/pull/1", "title": "t"}},
        {"id": 2, "kind": "spiral", "permanent": True, "on": True,
         "origin": {"kind": "shiny", "url": "https://github.com/connabyss/trawl/actions/runs/9"}}],
        "milestones": []}
    page = paint.dna_page(genome, [])
    assert "None" not in page
    assert "1 gifts from 1 people" in page
    assert "- spiral #2: [a rare shiny mutation from a failed run](https://github.com/connabyss/trawl/actions/runs/9)" in page

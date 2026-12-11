"""Offline tests for the numbers behind the profile picture (.github/scripts/wall/data.py). No network."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
sys.path.insert(0, str(ROOT / ".github" / "scripts" / "wall"))
import data  # noqa: E402

PRS = [{"name": "PraisonAI", "number": 1}, {"name": "PraisonAI", "number": 2}, {"name": "z88dk", "number": 3}]


def fake_prs():
    return [{"repo": f"o/{p['name']}", "name": p["name"], "number": p["number"], "url": "u", "title": "t",
             "closed": f"2026-12-0{p['number']}"} for p in PRS]


def test_gather_counts_prs_and_projects_and_reads_the_sign():
    d = data.gather(fake_prs(), '{"days": 14, "record": 2, "count": 8, "last": "X"}')
    assert d == {"merged": 3, "projects": 2, "oeis_terms": 3, "pf": {"days": 14, "record": 2, "count": 8, "last": "X"}}
    assert json.dumps(d)


def test_gather_takes_the_oeis_count():
    assert data.gather(fake_prs(), None, 4)["oeis_terms"] == 4


def test_oeis_falls_back_to_the_last_wall_then_the_constant(monkeypatch):
    def no_oeis():
        raise OSError("offline")
    monkeypatch.setattr(data.refresh, "oeis_found", no_oeis)
    monkeypatch.setattr(data.refresh, "fetch", lambda url: '{"oeis_terms": 5}')
    assert data.oeis_terms() == 5
    def no_net(url):
        raise OSError("offline")
    monkeypatch.setattr(data.refresh, "fetch", no_net)
    assert data.oeis_terms() == data.OEIS_TERMS


def test_gather_without_the_sign_leaves_it_out():
    assert "pf" not in data.gather(fake_prs(), None)


LIVE = {"from": "2026-12-09T23:00:00Z", "at": "2026-12-10T23:00:00Z", "count": {"runs": 938, "failed": 2},
        "siege": {"stats": {"days": 20}}, "hunt_issue": 127,
        "hunt": {"cleared_to": 17890709825264, "chunks_done": 410, "chunks": 2463, "state": "running", "workers": 6}}
ROOM = {"robots": [{"name": f"r{i}"} for i in range(56)]}
ATTACKS = "\n".join(json.dumps(a) for a in [
    {"at": "2026-12-09T22:59:59.000Z", "who": "the-house", "verdict": "flagged"},  # just before the window
    {"at": "2026-12-10T01:00:00.000Z", "who": "the-house", "verdict": "held"},
    {"at": "2026-12-10T02:00:00.000Z", "who": "someone", "verdict": "held (one check)"},
    {"at": "2026-12-10T03:00:00.000Z", "who": "someone", "verdict": "engine wrong"},
]) + "\n"
MERGES = [{"repo": "connabyss/bite", "number": 1, "by": "connabyss"},
          {"repo": "connabyss/bite", "number": 2, "by": "night-clerk-bite[bot]"},
          {"repo": "connabyss/trawl", "number": 3, "by": "connabyss"}]


def test_shift_reads_the_machine_rooms_window():
    s = data.shift(json.dumps(LIVE), json.dumps(ROOM), MERGES, ATTACKS)
    assert s["since"] == LIVE["from"] and s["at"] == LIVE["at"]
    assert (s["runs"], s["failed"], s["robots"]) == (938, 2, 56)
    # a merge Claude makes through CH's account is CH's, only a bot account counts as a robot
    assert (s["merged"], s["repos"], s["by_robots"]) == (3, 2, 1)
    # only loops thrown inside the window count, and only a verdict that isn't "held" is flagged
    assert s["siege"] == {"loops": 3, "flagged": 1, "outside": 2, "days": 20}
    assert s["hunt"] == {"cleared_to": 17890709825264, "issue": 127, "state": "running", "done": 17, "workers": 6}
    assert json.dumps(s)


def test_shift_leaves_out_what_it_cant_read():
    live = {k: v for k, v in LIVE.items() if k not in ("hunt", "hunt_issue")}
    s = data.shift(json.dumps(live), None, [], None)
    assert "hunt" not in s and "siege" not in s and "robots" not in s
    assert (s["merged"], s["by_robots"], s["repos"]) == (0, 0, 0)


def test_a_bad_hour_keeps_the_last_shift(monkeypatch):
    def fetch(url, token=False):
        if url.endswith("live.json"):
            raise OSError("offline")
        return json.dumps({"shift": {"runs": 5}})
    monkeypatch.setattr(data.refresh, "fetch", fetch)
    assert data.gather_shift() == {"runs": 5}
    assert data.gather(fake_prs(), None, 3, {"runs": 5})["shift"] == {"runs": 5}
    assert "shift" not in data.gather(fake_prs(), None, 3, None)


def test_shift_merges_asks_the_same_search_the_tile_links(monkeypatch):
    asked = []
    def fetch(url, token=False):
        asked.append(url)
        if "search/issues" in url:
            return json.dumps({"items": [{"repository_url": "https://api.github.com/repos/connabyss/bite",
                                          "number": 7}]})
        return json.dumps({"merged_by": {"login": "night-clerk-bite[bot]"}})
    monkeypatch.setattr(data.refresh, "fetch", fetch)
    got = data.shift_merges("2026-12-09T23:00:00Z", "2026-12-10T23:00:00Z")
    assert got == [{"repo": "connabyss/bite", "number": 7, "by": "night-clerk-bite[bot]"}]
    q = data.urllib.parse.quote_plus(data.refresh.merged_query("2026-12-09T23:00:00Z", "2026-12-10T23:00:00Z"))
    assert q in asked[0] and "is%3Apublic" in asked[0]

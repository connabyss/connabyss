"""Offline tests for the profile wall (.github/scripts/wall). No network: the numbers are made up here."""
import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
sys.path.insert(0, str(ROOT / ".github" / "scripts" / "wall"))
import data  # noqa: E402
import paint  # noqa: E402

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


def test_shift_does_not_wrap_a_shadow_round_the_edge():
    a = np.zeros((10, 10), np.float32)
    a[9, 9] = 1
    assert paint.shift(a, 3, 3).sum() == 0  # it fell off the bottom right, it didn't come back at the top left
    b = np.zeros((10, 10), np.float32)
    b[2, 2] = 1
    assert paint.shift(b, 3, 4)[5, 6] == 1


def test_paints_the_three_numbers_and_each_one_shows():
    d = {"merged": 46, "projects": 24, "oeis_terms": 3, "pf": {"days": 14, "record": 2, "count": 8}}
    a = paint.paint(d)
    assert a.size == paint.OUT
    assert paint.paint(d).tobytes() == a.tobytes()  # seeded: the same numbers paint the same picture
    for changed in ({**d, "merged": 47}, {**d, "pf": {**d["pf"], "days": 15}}, {**d, "oeis_terms": 4}):
        assert paint.paint(changed).tobytes() != a.tobytes()


def test_paints_without_the_sign_and_with_a_long_streak():
    d = {"merged": 46, "projects": 24, "oeis_terms": 3}
    assert paint.paint(d).size == paint.OUT
    assert paint.paint({**d, "pf": {"days": 365, "count": 8}}).size == paint.OUT
    assert paint.paint({**d, "pf": {"days": None, "count": 0}}).size == paint.OUT

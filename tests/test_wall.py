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

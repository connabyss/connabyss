"""Offline tests for refresh.py, the script that rewrites the auto parts of README.md and CONTRIBUTIONS.md."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
import refresh  # noqa: E402


def prs(names):
    return [{"repo": f"o/{n}", "name": n, "number": i, "url": f"https://github.com/o/{n}/pull/{i}", "title": "t",
             "closed": f"2026-12-{30 - i:02d}"} for i, n in enumerate(names)]


def test_merged_wall_is_one_short_line_with_the_count_a_few_names_and_one_link():
    line = refresh.merged_wall(prs(["A", "A", "B", "C", "D", "E", "F", "G"]))
    assert line.startswith("**8 pull requests merged into 7 other projects**: A, B, C, D, E and 2 more.")
    assert line.count("](") == 1 and "(CONTRIBUTIONS.md)" in line and "\n" not in line


def test_merged_wall_with_few_projects_names_them_all():
    assert "and" not in refresh.merged_wall(prs(["A", "B"])).split("**")[2].split("[")[0]


def test_sign_line_reads_the_days_and_the_count():
    s = refresh.sign_line(json.dumps({"days": 14, "record": 2, "count": 8, "last": "X"}))
    assert s.startswith("Past Forever has gone 14 days without anyone breaking it, and has been broken 8 times in all.")
    assert "BREAK_IT.md" in s
    one = refresh.sign_line(json.dumps({"days": 1, "record": None, "count": 1, "last": "X"}))
    assert "1 day without" in one and "broken once" in one
    assert refresh.sign_line(json.dumps({"days": None, "record": None, "count": 0})).startswith("Nobody has broken")


@pytest.mark.parametrize("name,file", [(n, f) for n, (f, _) in refresh.PARTS.items()])
def test_every_part_has_its_markers_once_in_its_file(name, file):
    text = (ROOT / file).read_text(encoding="utf-8")
    assert text.count(f"<!-- auto:{name} -->") == 1 and text.count(f"<!-- /auto:{name} -->") == 1
    assert refresh.replace(text, name, "NEW").count("NEW") == 1


def test_readme_keeps_the_hidden_note_and_no_wall_of_links():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "<!--\n*1 he says" in text
    assert len(re.findall(r"\]\(https?://", text)) < 30

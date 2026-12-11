"""Offline tests for .github/scripts/lesson.py, plus the real lessons list."""
import sys
import urllib.error
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts"))
import lesson as L  # noqa: E402

GOOD = {"date": "2026-12-01", "caught": "x", "why": "y", "receipt": "https://github.com/a/b/pull/1",
        "guard": "a/b:tests/t.py"}


def test_real_lessons_pass_and_page_is_built():
    lessons = L.load()
    assert lessons, "lessons/lessons.json is empty"
    assert L.problems(lessons, date.today()) == []
    assert L.PAGE.read_text(encoding="utf-8") == L.render(lessons), "run: python .github/scripts/lesson.py build"


def test_pending_guard_turns_red_after_seven_days():
    x = dict(GOOD, guard="pending")
    assert L.problems([x], date(2026, 12, 8)) == []
    assert "pending after 7 days" in L.problems([x], date(2026, 12, 9))[0]


def test_missing_fields_and_bad_guards():
    assert "missing why" in L.problems([dict(GOOD, why="")], date(2026, 12, 2))[0]
    assert "owner/repo:path" in L.problems([dict(GOOD, guard="tests/t.py")], date(2026, 12, 2))[0]
    assert "must be a link" in L.problems([dict(GOOD, receipt="PR 1")], date(2026, 12, 2))[0]


def test_remote_guard_must_exist_and_hold_its_text():
    def fetch(repo, path):
        if path == "gone.py":
            raise urllib.error.HTTPError(path, 404, "nope", None, None)
        return "rules: tap-44"
    ok = [dict(GOOD, guard="a/b:gate.json#tap-44")]
    assert L.remote_problems(ok, fetch) == []
    assert "no longer contains" in L.remote_problems([dict(GOOD, guard="a/b:gate.json#contrast")], fetch)[0]
    assert "not found" in L.remote_problems([dict(GOOD, guard="a/b:gone.py")], fetch)[0]


def test_a_guard_in_this_repo_is_read_from_the_checkout(tmp_path):
    # 12-11: connabyss PR 90 added a lesson and its guard test together, and the check read main (no test yet)
    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "t.py").write_text("def test_guard(): pass\n", encoding="utf-8")

    def fetch(repo, path):
        raise AssertionError("asked GitHub for a file this checkout has")
    mine = [dict(GOOD, guard="me/here:tests/t.py#test_guard")]
    assert L.remote_problems(mine, fetch, here="me/here", root=tmp_path) == []
    assert "not found in this repo" in L.remote_problems([dict(GOOD, guard="me/here:tests/no.py")], fetch,
                                                         here="me/here", root=tmp_path)[0]
    assert "no longer contains" in L.remote_problems([dict(GOOD, guard="me/here:tests/t.py#gone")], fetch,
                                                     here="me/here", root=tmp_path)[0]


def test_render_links_receipts_and_guards():
    page = L.render([GOOD, dict(GOOD, guard="pending", receipt="https://github.com/a/b/commit/abcdef123")])
    assert "[b #1](https://github.com/a/b/pull/1)" in page
    assert "[b abcdef1]" in page
    assert "[b/tests/t.py](https://github.com/a/b/blob/HEAD/tests/t.py)" in page
    assert "2 lessons · 1 guarded · 1 guard pending" in page

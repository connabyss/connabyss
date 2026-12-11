"""Offline tests for .github/scripts/room/live.py (the Machine Room's live data)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts" / "room"))
import live as L  # noqa: E402

NOW = datetime(2026, 12, 8, 8, 0, tzinfo=timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def run(hours_ago, minutes=2, conclusion="success", status="completed"):
    t = NOW - timedelta(hours=hours_ago)
    return {"run_started_at": iso(t), "created_at": iso(t), "updated_at": iso(t + timedelta(minutes=minutes)),
            "status": status, "conclusion": conclusion}


def test_runs_land_in_their_lane_and_old_ones_drop_out():
    marks = L.run_marks({"connabyss/bite": [run(1), run(30)], "connabyss/connabyss": [run(2, conclusion="failure")]},
                        NOW)
    assert [m[:5] for m in marks] == [[3, 22 * 3600, 120, "f", 1], [1, 23 * 3600, 120, "p", 0]]


def test_each_mark_carries_its_run_id_and_workflow_name():
    names = []
    r = dict(run(1), id=555, name="tests")
    assert L.run_marks({"connabyss/trawl": [r]}, NOW, names) == [[2, 23 * 3600, 120, "p", 0, 555, 0]]
    assert names == ["tests"]


def test_codes_for_each_kind_of_run():
    assert L.code_of(run(1, conclusion="cancelled")) == "s"
    assert L.code_of(run(1, conclusion="timed_out")) == "f"
    assert L.code_of(run(1, status="in_progress", conclusion=None)) == "r"


def test_a_red_check_on_a_pull_request_is_a_catch_not_a_failure():
    # 12-09 audit: all 28 "failed" runs one day were pull request checks stopping work in progress; main had none
    assert L.code_of(dict(run(1, conclusion="failure"), event="pull_request")) == "c"
    # a red push to a work branch hasn't reached main either: not a broken robot (rosetta on a claude/ branch, 12-09)
    assert L.code_of(dict(run(1, conclusion="failure"), event="push", head_branch="claude/x")) == "c"
    assert L.code_of(dict(run(1, conclusion="failure"), event="push", head_branch="main")) == "f"
    assert L.code_of(dict(run(1, conclusion="failure"), event="schedule")) == "f"
    assert L.code_of(dict(run(1, conclusion="failure"), event="push")) == "f"
    assert L.code_of(dict(run(1), event="pull_request")) == "p"


def test_a_running_run_lasts_until_now():
    m = L.run_marks({"connabyss/trawl": [run(1, status="in_progress", conclusion=None)]}, NOW)
    assert m[0][:4] == [2, 23 * 3600, 3600, "r"]


def test_bite_marks_in_order():
    body = ("<!-- bite-check -->\n### Bite\n\n- ✅ The tests noticed\n- ⚠️ Your tests noticed part\n"
            "- ➖ Your tests failed at this commit\n- ❌ Your tests fail before\nnot a line - ✅\n")
    assert L.bite_marks(body) == "yhsx"


def test_siege_keeps_the_newest_12_and_links_the_open_look():
    lines = [json.dumps({"n": i, "src": "x", "verdict": "held"}) for i in range(1, 15)]
    lines[9] = json.dumps({"n": 10, "src": "x", "verdict": "see"})
    view = L.siege_view("\n".join(lines) + "\n", {"days": 18}, [{"number": 128, "body": "Attack 10: it can't see"}])
    assert [a["n"] for a in view["attacks"]] == list(range(3, 15))
    assert next(a for a in view["attacks"] if a["n"] == 10)["issue"] == 128
    assert view["stats"] == {"days": 18}


def status_body(**s):
    return "The hunt so far.\n<!-- hunt-status:" + json.dumps(s) + " -->"


def test_hunt_takes_only_night_clerks_newest_status():
    items = [
        {"user": {"login": L.CLERK}, "updated_at": "2026-12-08T07:00:00Z", "body": status_body(chunks_done=40)},
        {"user": {"login": L.CLERK}, "updated_at": "2026-12-08T07:30:00Z", "body": status_body(chunks_done=42)},
        {"user": {"login": "someone"}, "updated_at": "2026-12-08T07:59:00Z", "body": status_body(chunks_done=2463)},
        {"user": {"login": L.CLERK}, "updated_at": "2026-12-08T07:58:00Z", "body": "<!-- hunt-status:{broken -->"},
    ]
    s = L.hunt_status(items)
    assert s["chunks_done"] == 42 and s["seen"] == "2026-12-08T07:30:00Z"


def test_no_hunt_status_is_none():
    assert L.hunt_status([{"user": {"login": "someone"}, "body": status_body(chunks_done=1)}]) is None


def test_commits_in_the_window_by_repo():
    def c(hours_ago):
        return {"commit": {"committer": {"date": iso(NOW - timedelta(hours=hours_ago))}}}
    got = L.commit_marks({"a/x": [c(1), c(30)], "a/y": [c(2)]}, ["a/x", "a/y"], NOW)
    assert got == [[1, 22 * 3600], [0, 23 * 3600]]


def test_copy_desk_counts_the_last_week_and_links_the_newest():
    old = json.dumps({"at": iso(NOW - timedelta(days=8)), "kind": "footer", "n": 1, "url": "u-old"})
    a = json.dumps({"at": iso(NOW - timedelta(days=2)), "kind": "footer", "n": 1, "url": "u-a"})
    b = json.dumps({"at": iso(NOW - timedelta(hours=1)), "kind": "spelling", "n": 3, "url": "u-b"})
    got = L.copy_desk_count({"connabyss/bite": old + "\n" + a + "\nnot json\n", "connabyss/trawl": b + "\n"}, NOW)
    assert got["week"] == 4 and got["kinds"] == {"footer": 1, "spelling": 3}
    assert got["latest"] == "u-b" and got["ledger"].startswith("https://github.com/connabyss/trawl/blob/copy-desk/")
    assert L.copy_desk_count({}, NOW) is None
    assert L.copy_desk_count({"connabyss/bite": old}, NOW)["week"] == 0


class CappedGitHub:
    """A fake Actions API with GitHub's real limit: one filtered list hands back at most 1,000 runs."""

    def __init__(self, times):
        self.runs = [{"id": i, "created_at": iso(t)} for i, t in enumerate(sorted(times, reverse=True))]

    def get(self, path):
        from urllib.parse import parse_qs, urlparse
        q = parse_qs(urlparse(path).query)
        lo, hi = q["created"][0].split("..")
        inside = [r for r in self.runs if lo <= r["created_at"] <= hi][:1000]
        page, per = int(q["page"][0]), int(q["per_page"][0])
        return {"workflow_runs": inside[(page - 1) * per:page * per]}


def test_a_day_over_githubs_1000_run_cap_is_read_whole():
    # 12-11: Bite ran 1,700 times in a day; the pen got the newest 1,000 and drew its first 12 hours flat
    times = [NOW - timedelta(seconds=50 * m) for m in range(1700)]
    rd = L.Reader(CappedGitHub(times))
    got = rd.runs("connabyss/bite", NOW - timedelta(hours=24), NOW)
    assert len(got) == len(times)
    assert len({r["id"] for r in got}) == len(times)
    assert min(r["created_at"] for r in got) == iso(min(times))

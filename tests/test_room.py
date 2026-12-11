"""Offline tests for .github/scripts/room (a fake GitHub stands in for the API)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts" / "room"))
import room as R  # noqa: E402

NOW = datetime(2026, 12, 8, 6, 0, tzinfo=timezone.utc)
WATCH = {"repos": ["me/pf"]}
ROBOTS = {"groups": ["PF", "On CH's PC"], "repo_group": {"me/pf": "PF"},
          "robots": {"me/pf/.github/workflows/fuzz.yml": ["Fuzzer", "finds crashes"]},
          "pc": [["Night Clerk", "explains PRs"]], "pc_bot": "clerk[bot]", "pc_repos": ["me/pf"],
          "issue_repos": ["me/pf"]}
DAILY = "on:\n  schedule:\n    - cron: '0 5 * * *'\n"


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeGH:
    def __init__(self, files, states=None):
        self.files, self.states = files, states or {}

    def default_branch(self, repo):
        return "main"

    def workflows(self, repo):
        return [{"id": i, "name": p, "path": p, "state": self.states.get(p, "active")}
                for i, p in enumerate(self.files)]

    def file(self, repo, path, ref):
        return self.files[path]


class FakeReader:
    def __init__(self, runs=None, comments=None, issues=None, labeled=None, closer=None, touched=False, closed=None,
                 blind=False, jobs=None):
        self._runs, self._comments, self._jobs = runs or {}, comments or [], jobs or {}
        self._issues, self._labeled, self._closer = issues or [], labeled or {}, closer
        self._touched, self._closed, self._blind, self.asked = touched, closed or [], blind, []

    def runs(self, repo, wf_id):
        return self._runs.get(wf_id, [])

    def jobs(self, repo, run_id):
        return self._jobs.get(run_id, [])

    def comments(self, repo):
        return self._comments

    def room_issues(self, repo):
        return self._issues

    def open_with_label(self, repo, label):
        return self._labeled.get(label, [])

    def closer(self, repo, number):
        return self._closer

    def touched_since(self, repo, path, ref, since):
        if self._blind:
            raise R.urllib.error.URLError("down")
        self.asked.append(("touched", path, since))
        return self._touched

    def closed_since(self, repo, text, since):
        self.asked.append(("closed", text, since))
        return self._closed


def run(conclusion, hours_ago, event="schedule"):
    return {"event": event, "status": "completed", "conclusion": conclusion,
            "created_at": iso(NOW - timedelta(hours=hours_ago)), "html_url": "https://run/1"}


def gather(files, reader, states=None):
    return R.gather(FakeGH(files, states), WATCH, ROBOTS, NOW, reader)


def fuzz(room):
    return next(r for r in room["robots"] if r["name"] == "Fuzzer")


def test_success_is_running_with_its_plain_name():
    room = gather({".github/workflows/fuzz.yml": DAILY}, FakeReader(runs={0: [run("success", 1)]}))
    r = fuzz(room)
    assert r["state"] == "running" and r["what"] == "finds crashes" and r["note"] == "ran 1 h ago"


def test_newest_failed_run_is_broken_and_cancelled_runs_say_nothing():
    runs = [run("failure", 3), run("cancelled", 1)]
    r = fuzz(gather({".github/workflows/fuzz.yml": DAILY}, FakeReader(runs={0: runs})))
    assert r["state"] == "broken" and r["run"] == "https://run/1"


def test_missed_slot_is_late():
    # the 05:00 slot is due 3 h + grace later; the last run was the day before
    now_late = NOW + timedelta(hours=4)
    room = R.gather(FakeGH({".github/workflows/fuzz.yml": DAILY}), WATCH, ROBOTS, now_late,
                    FakeReader(runs={0: [run("success", 25)]}))
    assert fuzz(room)["state"] == "late"


def test_switched_off_by_github_is_late_and_off_by_hand_is_left_out():
    files = {".github/workflows/fuzz.yml": DAILY, ".github/workflows/old.yml": DAILY}
    room = gather(files, FakeReader(), states={".github/workflows/fuzz.yml": "disabled_inactivity",
                                              ".github/workflows/old.yml": "disabled_manually"})
    assert fuzz(room)["state"] == "late"
    assert not any(r["path"] == ".github/workflows/old.yml" for r in room["robots"] if r.get("path"))


def test_workflow_without_a_schedule_is_not_a_robot():
    room = gather({".github/workflows/ci.yml": "on: push\n"}, FakeReader())
    assert [r["group"] for r in room["robots"]] == ["On CH's PC"]


def test_pc_robots_are_asleep_never_broken_when_night_clerk_is_quiet():
    old = [{"user": {"login": "clerk[bot]"}, "created_at": iso(NOW - timedelta(hours=3)),
            "updated_at": iso(NOW - timedelta(hours=3))}]
    pc = next(r for r in gather({}, FakeReader(comments=old))["robots"] if r["name"] == "Night Clerk")
    assert pc["state"] == "asleep" and pc["note"] == "PC asleep · seen 3 h ago"
    fresh = [dict(old[0], updated_at=iso(NOW - timedelta(minutes=5)))]
    pc = next(r for r in gather({}, FakeReader(comments=fresh))["robots"] if r["name"] == "Night Clerk")
    assert pc["state"] == "awake"


def test_broken_robot_shows_its_starter_issue_and_is_not_filed_again():
    issue = {"number": 7, "state": "open", "html_url": "https://i/7",
             "body": "x\n<!-- machine-room:me/pf/.github/workflows/fuzz.yml -->"}
    room = gather({".github/workflows/fuzz.yml": DAILY}, FakeReader(runs={0: [run("failure", 2)]}, issues=[issue]))
    assert fuzz(room)["issue"] == 7 and "starter issue #7" in fuzz(room)["note"]
    assert R.to_file(room, ROBOTS) == []


def test_broken_robot_with_its_own_known_issue_links_it_instead_of_filing():
    known = [{"number": 52, "html_url": "https://i/52"}]
    room = gather({".github/workflows/fuzz.yml": DAILY}, FakeReader(runs={0: [run("failure", 2)]},
                                                                    labeled={"fuzz": known}))
    assert fuzz(room)["issue"] == 52 and R.to_file(room, ROBOTS) == []


def test_fixed_robot_names_who_fixed_it():
    issue = {"number": 7, "state": "closed", "closed_at": iso(NOW - timedelta(days=1)), "html_url": "u",
             "body": "<!-- machine-room:me/pf/.github/workflows/fuzz.yml -->"}
    room = gather({".github/workflows/fuzz.yml": DAILY},
                  FakeReader(runs={0: [run("success", 1)]}, issues=[issue], closer="newcomer"))
    assert fuzz(room)["note"] == "running · fixed by @newcomer"


def test_filing_is_capped_at_one_per_run_and_goes_to_the_robots_own_repo():
    room = {"robots": [{"key": f"me/pf/.github/workflows/{n}.yml", "repo": "me/pf", "state": "broken",
                        "name": n, "what": "", "run": "r"} for n in ("a", "b")]}
    asked = []
    out = R.file_issues(room, ROBOTS, lambda repo, path, inputs: asked.append((repo, path, inputs)))
    assert len(asked) == 1 and asked[0][1] == ".github/workflows/room-issue.yml"
    assert asked[0][2]["robot"] == "me/pf/.github/workflows/a.yml" and len(out) == 1
    assert asked[0][2]["what"] == ""  # never the name again: "..., which welcome keeper." (PF issue 179)


def test_a_chained_run_counts_as_a_run():
    # the profile art runs right after the Machine Room (workflow_run), not on its own timer
    r = fuzz(gather({".github/workflows/fuzz.yml": DAILY}, FakeReader(runs={0: [run("success", 1, event="workflow_run")]})))
    assert r["note"] == "ran 1 h ago"


def test_every_named_robot_says_what_it_does_in_plain_words():
    robots = json.loads((Path(R.HERE) / "robots.json").read_text(encoding="utf-8"))
    rows = list(robots["robots"].values()) + robots["pc"]
    assert all(name and what for name, what in rows)
    # in-house nicknames confused first-time visitors (clarity audit, 12-08)
    for gone in ("house", "Claim keeper", "Starter shelf", "Fan radar", "Black sun"):
        assert not any(gone.lower() in name.lower() for name, _ in rows), gone
    for repo in ("past-forever", "bite", "trawl"):
        for wf in ("findability.yml", "docs-keeper.yml"):
            assert f"connabyss/{repo}/.github/workflows/{wf}" in robots["robots"]


def test_real_robots_file_parses_and_names_known_groups():
    robots = json.loads((Path(R.HERE) / "robots.json").read_text(encoding="utf-8"))
    assert set(robots["repo_group"].values()) <= set(robots["groups"])
    assert all(len(v) == 2 for v in robots["robots"].values())


def test_painter_draws_all_three_pictures(tmp_path):
    sys.path.insert(0, str(Path(R.HERE)))
    import draw as room_paint
    room = gather({".github/workflows/fuzz.yml": DAILY}, FakeReader(runs={0: [run("failure", 2)]}))
    assert room_paint.headline(room["count"]).startswith("2 robots keep these projects running: 0 running, 1 broken")
    for layout in ("wide", "phone"):
        assert room_paint.paint_room(room, layout).width in (1680, 820)
    assert room_paint.paint_strip(room).size == (1680, 120)


def test_a_failure_fixed_since_is_not_filed_again():
    # bite #386: the room filed a starter issue about run 48360036897 hours after #382 fixed it (#378 described it)
    files = {".github/workflows/fuzz.yml": DAILY}
    rd = FakeReader(runs={0: [run("failure", 5)]}, touched=True)
    room = gather(files, rd)
    r = fuzz(room)
    assert r["state"] == "broken" and r["hold"] == "fix merged" and "waiting for its next run" in r["note"]
    assert ("touched", ".github/workflows/fuzz.yml", iso(NOW - timedelta(hours=5))) in rd.asked
    assert R.to_file(room, ROBOTS) == []
    # an issue about that run, closed since it ran, holds it too (here: one naming the run id)
    room = gather(files, FakeReader(runs={0: [run("failure", 5)]}, closed=[378]))
    assert fuzz(room)["hold"] == "issue closed" and "#378" in fuzz(room)["note"] and R.to_file(room, ROBOTS) == []
    # so does the room's own issue for this robot, closed after the run
    mine = {"number": 9, "state": "closed", "closed_at": iso(NOW - timedelta(hours=1)), "html_url": "u",
            "body": "<!-- machine-room:me/pf/.github/workflows/fuzz.yml -->"}
    room = gather(files, FakeReader(runs={0: [run("failure", 5)]}, issues=[mine]))
    assert fuzz(room)["hold"] == "issue closed" and R.to_file(room, ROBOTS) == []


def test_a_failure_nobody_touched_is_still_filed_and_a_blind_check_holds_it():
    files = {".github/workflows/fuzz.yml": DAILY}
    old = {"number": 9, "state": "closed", "closed_at": iso(NOW - timedelta(hours=9)), "html_url": "u",
           "body": "<!-- machine-room:me/pf/.github/workflows/fuzz.yml -->"}  # closed BEFORE this failure
    room = gather(files, FakeReader(runs={0: [run("failure", 5)]}, issues=[old]))
    assert "hold" not in fuzz(room) and [r["name"] for r in R.to_file(room, ROBOTS)] == ["Fuzzer"]
    room = gather(files, FakeReader(runs={0: [run("failure", 5)]}, blind=True))
    assert fuzz(room)["hold"] == "couldn't check" and R.to_file(room, ROBOTS) == []


def test_a_run_github_never_gave_a_machine_is_not_broken():
    # trawl #148: Linux and Windows passed, macos-latest was cancelled with 0 steps waiting for a runner, and the
    # whole run still came back as a failure, so the room filed a starter issue about a robot that worked
    files = {".github/workflows/fuzz.yml": DAILY}
    jobs = [{"conclusion": "success", "steps": [{"name": "Run"}]},
            {"conclusion": "cancelled", "steps": []},
            {"conclusion": "success", "steps": [{"name": "Run"}]}]
    room = gather(files, FakeReader(runs={0: [dict(run("failure", 2), id=11)]}, jobs={11: jobs}))
    r = fuzz(room)
    assert r["state"] == "running" and "never gave a job a machine" in r["note"]
    assert R.to_file(room, ROBOTS) == []


def test_a_job_that_started_and_failed_or_was_cancelled_still_breaks_it():
    files = {".github/workflows/fuzz.yml": DAILY}
    for jobs in ([{"conclusion": "failure", "steps": [{"name": "Run"}]}, {"conclusion": "cancelled", "steps": []}],
                 [{"conclusion": "cancelled", "steps": [{"name": "Set up job"}]}],
                 []):  # no jobs at all (startup_failure) says nothing about runners
        room = gather(files, FakeReader(runs={0: [dict(run("failure", 2), id=11)]}, jobs={11: jobs}))
        assert fuzz(room)["state"] == "broken", jobs

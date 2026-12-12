"""Offline tests for .github/scripts/watchdog.py (a fake GitHub stands in for the API)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts"))
import watchdog as w  # noqa: E402

# Tuesday 2026-12-08 03:00 UTC
NOW = datetime(2026, 12, 8, 3, 0, tzinfo=timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class FakeGitHub(w.GitHub):
    def __init__(self, files, runs, releases=None, write=None, states=None):
        self.files, self.run_map, self.releases = files, runs, releases or {}
        self.write = write or {}
        self.states = states or {}
        self.started, self.enabled = [], []

    def default_branch(self, repo):
        return "main"

    def workflows(self, repo):
        return [{"id": i, "name": p.split("/")[-1], "path": p, "state": self.states.get((r, p), "active")}
                for i, (r, p) in enumerate(self.files) if r == repo]

    def file(self, repo, path, ref):
        return self.files[(repo, path)]

    def runs(self, repo, wf_id):
        return self.run_map.get(list(self.files)[wf_id], [])

    def latest_release(self, repo):
        return self.releases.get(repo)

    def start(self, repo, wf_id, ref):
        self.started.append((repo, list(self.files)[wf_id][1]))

    def enable(self, repo, wf_id):
        self.enabled.append((repo, list(self.files)[wf_id][1]))


WEEKLY = 'on:\n  schedule:\n    - cron: "23 21 * * 1"  # Mondays\n  workflow_dispatch:\n'
DAILY = "on:\n  schedule:\n    - cron: '41 10 * * *'\n"
HOURLY = 'on:\n  schedule:\n    - cron: "23 * * * *"\n'
MONDAY_SLOT = datetime(2026, 12, 7, 21, 23, tzinfo=timezone.utc)
WATCH = {"self": "me/a", "repos": ["me/a", "me/b"]}


def test_cron_fields_and_last_slot():
    assert w.crons_in(WEEKLY + DAILY) == ["23 21 * * 1", "41 10 * * *"]
    slot, frequent = w.last_slot(["23 21 * * 1"], NOW)
    assert slot == MONDAY_SLOT and not frequent
    slot, frequent = w.last_slot(["23 * * * *"], NOW)
    assert slot == datetime(2026, 12, 7, 23, 23, tzinfo=timezone.utc) and frequent  # later ones are inside the 3-hour wait
    slot, _ = w.last_slot(["17 6 * * 3"], NOW)  # Wednesdays: last one was 12-02
    assert slot == datetime(2026, 12, 2, 6, 17, tzinfo=timezone.utc)
    assert w.parse_cron("0 0 * * 7")["dow"] == {0}
    assert w.parse_cron("53 */2 * * *")["hour"] == set(range(0, 24, 2))


def test_slot_inside_the_grace_window_is_not_due_yet():
    slot, _ = w.last_slot(["30 1 * * *"], NOW)  # 01:30 is only 90 min ago: GitHub may still be late
    assert slot == datetime(2026, 12, 7, 1, 30, tzinfo=timezone.utc)
    slot, _ = w.last_slot(["30 1 * * *"], NOW, timedelta(minutes=45))
    assert slot == datetime(2026, 12, 8, 1, 30, tzinfo=timezone.utc)


def test_grace_minutes_in_watch_file_shortens_the_wait():
    # a daily 01:30 run that hasn't happened: missed after 45 min, not yet with the 3-hour default
    path = ".github/workflows/early.yml"
    yesterday = {"event": "schedule", "status": "completed", "created_at": "2026-12-07T01:31:00Z"}
    gh = FakeGitHub({("me/a", path): 'on:\n  schedule:\n    - cron: "30 1 * * *"\n'}, {("me/a", path): [yesterday]})
    assert w.check(gh, WATCH, NOW)[0][0]["state"] == "ok"
    fast = dict(WATCH, grace_minutes={"me/a/" + path: 45})
    assert w.check(gh, fast, NOW)[0][0]["state"] == "missed"


def test_missed_weekly_run_is_restarted_and_logged():
    gh = FakeGitHub({("me/a", ".github/workflows/fan.yml"): WEEKLY},
                    {("me/a", ".github/workflows/fan.yml"): [
                        {"event": "schedule", "status": "completed", "created_at": iso(MONDAY_SLOT - timedelta(days=7))},
                        {"event": "push", "status": "completed", "created_at": iso(MONDAY_SLOT + timedelta(hours=1))},
                    ]}, write={"me/a": "tok"})
    rows, actions = w.check(gh, WATCH, NOW)
    assert [r["state"] for r in rows] == ["missed"]
    log = w.act(gh, actions, NOW)
    assert gh.started == [("me/a", ".github/workflows/fan.yml")]
    assert log[0]["result"] == "restarted" and "Mon 21:23" in log[0]["why"]


def test_run_after_the_slot_or_running_now_is_ok():
    late = {"event": "schedule", "status": "completed", "created_at": iso(MONDAY_SLOT + timedelta(minutes=50))}
    by_hand = {"event": "workflow_dispatch", "status": "completed", "created_at": iso(MONDAY_SLOT + timedelta(hours=2))}
    running = {"event": "schedule", "status": "in_progress", "created_at": iso(MONDAY_SLOT - timedelta(days=7))}
    for run in (late, by_hand, running):
        gh = FakeGitHub({("me/a", ".github/workflows/f.yml"): WEEKLY},
                        {("me/a", ".github/workflows/f.yml"): [run]})
        rows, actions = w.check(gh, WATCH, NOW)
        assert rows[0]["state"] == "ok" and actions == []


def test_frequent_old_and_unscheduled_workflows_are_left_alone():
    files = {("me/a", ".github/workflows/hourly.yml"): HOURLY,
             ("me/a", ".github/workflows/ci.yml"): "on: [push]\n",
             ("me/b", ".github/workflows/wed.yml"): 'on:\n  schedule:\n    - cron: "17 6 * * 3"\n'}
    recent = {"event": "schedule", "status": "completed", "conclusion": "success", "created_at": iso(NOW - timedelta(hours=1))}
    gh = FakeGitHub(files, {("me/a", ".github/workflows/hourly.yml"): [recent]})
    rows, actions = w.check(gh, WATCH, NOW)
    states = {r["path"]: r["state"] for r in rows}
    assert states == {".github/workflows/hourly.yml": "ok (runs often)",
                      ".github/workflows/wed.yml": "slot too old to chase"}
    assert actions == []


def test_frequent_workflow_silent_for_hours_is_restarted():
    # 12-08: the Machine Room repaint (every 30 min) went 7 hours with no run and the watchdog skipped it
    path = ".github/workflows/hourly.yml"
    old = {"event": "schedule", "status": "completed", "conclusion": "success", "created_at": iso(NOW - timedelta(hours=7))}
    gh = FakeGitHub({("me/a", path): HOURLY}, {("me/a", path): [old]}, write={"me/a": "t"})
    rows, actions = w.check(gh, WATCH, NOW)
    assert rows[0]["state"] == "silent"
    log = w.act(gh, actions, NOW)
    assert gh.started == [("me/a", path)] and log[0]["result"] == "restarted"


def test_failed_last_run_is_flagged_for_a_person():
    path = ".github/workflows/daily.yml"
    bad = {"event": "schedule", "status": "completed", "conclusion": "failure",
           "created_at": "2026-12-07T10:42:00Z", "html_url": "https://github.com/me/a/actions/runs/1"}
    gh = FakeGitHub({("me/a", path): DAILY}, {("me/a", path): [bad]})
    rows, actions = w.check(gh, WATCH, NOW)
    assert rows[0]["state"] == "ok" and rows[0]["failed"]["url"].endswith("/runs/1") and actions == []
    found = w.problems(rows, [], [])
    assert len(found) == 1 and "last run failed" in found[0] and "/runs/1" in found[0]
    assert "FAILED" in w.summary(rows, [])
    # an older failure followed by a good run is fine
    good = dict(bad, conclusion="success", created_at="2026-12-07T12:00:00Z")
    gh = FakeGitHub({("me/a", path): DAILY}, {("me/a", path): [good, bad]})
    assert "failed" not in w.check(gh, WATCH, NOW)[0][0]


def test_problems_list_what_a_restart_cant_fix():
    log = [{"repo": "me/b", "workflow": "x", "why": "missed", "result": "can't restart: needs WATCHDOG_TOKEN"},
           {"repo": "me/a", "workflow": "y", "why": "missed", "result": "restarted"}]
    found = w.problems([], log, ["WATCHDOG_TOKEN: reaches me/b", "WATCHDOG_TOKEN: can't reach me/c (401)"])
    assert len(found) == 2 and "needs WATCHDOG_TOKEN" in found[0] and "expired" in found[1]


class IssueGitHub:
    def __init__(self, issues):
        self.issues, self.read, self.calls = issues, "t", []

    def get(self, path):
        return self.issues

    def fetch(self, url, token=None, data=None, method=None):
        self.calls.append((method or "POST", url.split("/repos/")[1], data))
        return {}


def test_one_issue_opened_edited_only_on_change_and_closed_when_clear():
    gh = IssueGitHub([])
    assert w.sync_issue(gh, "me/a", ["- broke"], NOW) == "opened"
    assert gh.calls[0][1] == "me/a/issues" and w.ISSUE_MARK in gh.calls[0][2]["body"]
    body = gh.calls[0][2]["body"]
    gh = IssueGitHub([{"number": 5, "body": body.replace("Tue", "Wed")}])
    assert w.sync_issue(gh, "me/a", ["- broke"], NOW + timedelta(hours=1)) == "unchanged" and gh.calls == []
    assert w.sync_issue(gh, "me/a", ["- broke", "- also"], NOW) == "updated"
    assert gh.calls[-1][:2] == ("PATCH", "me/a/issues/5")
    gh = IssueGitHub([{"number": 5, "body": body}])
    assert w.sync_issue(gh, "me/a", [], NOW) == "closed"
    assert gh.calls[-1] == ("PATCH", "me/a/issues/5", {"state": "closed"})
    assert w.sync_issue(IssueGitHub([]), "me/a", [], NOW) == "none"
    # someone else's issue with the same title is never touched
    gh = IssueGitHub([{"number": 9, "body": "a person's issue"}])
    assert w.sync_issue(gh, "me/a", [], NOW) == "none" and gh.calls == []


def test_other_repo_without_token_is_only_reported():
    gh = FakeGitHub({("me/b", ".github/workflows/repairs.yml"): DAILY}, {}, write={"me/a": "tok", "me/b": None})
    rows, actions = w.check(gh, WATCH, NOW)
    log = w.act(gh, actions, NOW)
    assert gh.started == [] and log[0]["result"] == "can't restart: needs WATCHDOG_TOKEN"


def test_dry_run_restarts_nothing():
    gh = FakeGitHub({("me/a", ".github/workflows/repairs.yml"): DAILY}, {}, write={"me/a": "tok"})
    _, actions = w.check(gh, WATCH, NOW)
    log = w.act(gh, actions, NOW, dry_run=True)
    assert gh.started == [] and log[0]["result"].startswith("dry run")


def test_watchdog_skips_itself():
    gh = FakeGitHub({("me/a", ".github/workflows/watchdog.yml"): DAILY}, {})
    rows, _ = w.check(gh, WATCH, NOW)
    assert rows == []


def test_release_without_a_demo_run_is_restarted():
    path = ".github/workflows/demos.yml"
    rel = {"tag_name": "v0.3.0", "published_at": iso(NOW - timedelta(hours=3))}
    watch = {"self": "me/a", "repos": [], "after_release": [{"repo": "me/b", "workflow": path}]}
    gh = FakeGitHub({("me/b", path): "on:\n  release:\n"}, {}, releases={"me/b": rel}, write={"me/b": "tok"})
    rows, actions = w.check(gh, watch, NOW)
    assert rows[0]["state"] == "missed" and "v0.3.0" in actions[0]["why"]
    gh2 = FakeGitHub({("me/b", path): ""}, {("me/b", path): [
        {"event": "release", "status": "completed", "created_at": iso(NOW - timedelta(hours=2, minutes=58))}]},
        releases={"me/b": rel})
    assert w.check(gh2, watch, NOW)[1] == []


def test_summary_lists_each_workflow():
    rows = [{"repo": "me/a", "workflow": "fan", "slot": MONDAY_SLOT, "state": "ok"}]
    text = w.summary(rows, [])
    assert "| me/a | fan | Mon Dec 07 21:23 | ok |" in text and "Nothing missed" in text


def test_real_watch_file_parses_every_workflow_it_names():
    import json
    root = Path(__file__).resolve().parents[1]
    watch = json.loads((root / "watchdog" / "watch.json").read_text(encoding="utf-8"))
    assert watch["self"] in watch["repos"]
    assert w.crons_in((root / ".github" / "workflows" / "fan-radar.yml").read_text(encoding="utf-8")) == ["23 21 * * 1"]


def test_listed_workflow_whose_file_is_gone_is_skipped():
    import urllib.error

    def fetch(url, token=None, data=None):
        if "/contents/" in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        if url.endswith("/repos/me/a"):
            return {"default_branch": "main"}
        return {"workflows": [{"id": 1, "name": "old", "path": ".github/workflows/old.yml", "state": "active"}]}

    gh = w.GitHub("tok", {}, fetch=fetch)
    assert w.check(gh, {"self": "me/a", "repos": ["me/a"]}, NOW) == ([], [])


def test_one_broken_repo_does_not_stop_the_others():
    import urllib.error

    def fetch(url, token=None, data=None):
        raise urllib.error.URLError("down")

    rows, actions = w.check(w.GitHub("tok", {}, fetch=fetch), {"repos": ["me/a"]}, NOW)
    assert rows[0]["state"].startswith("couldn't check") and actions == []


def test_a_miss_it_cant_restart_is_logged_once_not_every_hour():
    e = {"at": "2026-12-08T03:50Z", "repo": "me/b", "workflow": "stale", "why": "missed the Mon 15:23 UTC run",
         "result": "can't restart: needs WATCHDOG_TOKEN"}
    first = w.fresh_lines("", [e])
    assert len(first) == 1
    later = dict(e, at="2026-12-08T04:11Z")
    assert w.fresh_lines("".join(first), [later]) == []
    restarted = dict(later, result="restarted")  # once the token exists, the restart itself is news
    assert len(w.fresh_lines("".join(first), [restarted])) == 1


def test_token_report_names_each_repo_and_never_the_token():
    import urllib.error
    watch = {"repos": ["me/a", "me/b", "me/c"]}
    assert w.token_report(watch, "me/a", None) == ["WATCHDOG_TOKEN: not set, so other repos are only reported"]

    def fetch(url, token=None, data=None):
        if "/me/c/" in url:
            raise urllib.error.HTTPError(url, 404, "Not Found", None, None)
        return {}

    lines = w.token_report(watch, "me/a", "secret-value", fetch=fetch)
    assert lines == ["WATCHDOG_TOKEN: reaches me/b", "WATCHDOG_TOKEN: can't reach me/c (404)"]
    assert not any("secret-value" in x for x in lines)


def test_schedule_github_switched_off_for_inactivity_is_switched_back_on():
    fan = ("me/b", ".github/workflows/fan.yml")
    gh = FakeGitHub({fan: WEEKLY}, {}, write={"me/b": "tok"}, states={fan: "disabled_inactivity"})
    rows, actions = w.check(gh, WATCH, NOW)
    assert rows[0]["state"].startswith("switched off by GitHub")
    log = w.act(gh, actions, NOW)
    assert gh.enabled == [fan] and gh.started == []
    assert log[0]["result"] == "switched back on" and "60 quiet days" in log[0]["why"]


def test_switched_off_schedule_without_token_is_reported_not_dropped():
    fan = ("me/b", ".github/workflows/fan.yml")
    gh = FakeGitHub({fan: WEEKLY}, {}, states={fan: "disabled_inactivity"})
    log = w.act(gh, w.check(gh, WATCH, NOW)[1], NOW)
    assert log[0]["result"] == "can't switch back on: needs WATCHDOG_TOKEN" and gh.enabled == []


def test_workflow_turned_off_by_hand_is_listed_but_left_off():
    fan = ("me/a", ".github/workflows/fan.yml")
    gh = FakeGitHub({fan: WEEKLY}, {}, write={"me/a": "tok"}, states={fan: "disabled_manually"})
    rows, actions = w.check(gh, WATCH, NOW)
    assert rows[0]["state"] == "turned off by hand (left off)" and actions == []


def test_enable_is_a_put_to_the_enable_endpoint():
    calls = []

    def fetch(url, token=None, data=None, method=None):
        calls.append((url, token, method))
        return {}
    w.GitHub("r", {"me/b": "tok"}, fetch=fetch).enable("me/b", 7)
    assert calls == [(w.API + "/repos/me/b/actions/workflows/7/enable", "tok", "PUT")]


def test_workflows_in_the_ignore_list_are_left_alone():
    path = ".github/workflows/hourly.yml"
    gh = FakeGitHub({("me/a", path): HOURLY}, {})
    watch = dict(WATCH, ignore={"me/a/" + path: "restart is only a dry run"})
    assert w.check(gh, watch, NOW) == ([], [])


class WelcomeGitHub(w.GitHub):
    def __init__(self, repos, pulls, files):
        self.repos, self.pulls, self.files = repos, pulls, files

    def get(self, path):
        if path.startswith("/users/"):
            return self.repos if path.endswith("page=1") else []
        return self.pulls[path.split("/")[2] + "/" + path.split("/")[3]]

    def file(self, repo, path, ref):
        return self.files.get(repo, "")


def test_repo_with_an_outside_pull_request_and_no_welcome_bot_is_flagged():
    me = {"login": "me", "type": "User"}
    them = {"login": "them", "type": "User"}
    bot = {"login": "dependabot[bot]", "type": "Bot"}
    repos = [{"full_name": f"me/{n}", "default_branch": "main", **extra} for n, extra in [
        ("profile", {}), ("lang", {}), ("solo", {}), ("botsonly", {}), ("secret", {"private": True}),
        ("upstream", {"fork": True}), ("old", {"archived": True}), ("skipped", {})]]
    pulls = {f"me/{n}": [{"user": them}] for n in ("profile", "lang", "secret", "upstream", "old", "skipped")}
    pulls.update({"me/solo": [{"user": me}], "me/botsonly": [{"user": bot}]})
    gh = WelcomeGitHub(repos, pulls, {"me/lang": "name: welcome\n"})
    found = w.welcome_gaps(gh, {"owner": "me", "skip": {"me/skipped": "why"}})
    assert len(found) == 1 and "me/profile" in found[0] and "them" in found[0]
    assert "@them" not in found[0]  # a watchdog note must never ping the contributor it's about
    assert w.welcome_gaps(gh, None) == []


def test_real_watch_file_asks_for_the_welcome_check():
    import json
    watch = json.loads((Path(__file__).resolve().parents[1] / "watchdog" / "watch.json").read_text(encoding="utf-8"))
    assert watch["welcome"]["owner"] == "connabyss"


def test_a_repo_the_robot_manager_restarts_is_only_reported_here():
    # 12-12 restarts in one place: the Robot manager in bite restarts missed runs in bite, trawl and past-forever,
    # so this watchdog must not start the same run a second time there, and a hand-off is not a problem for a person
    path = ".github/workflows/hourly.yml"
    old = {"event": "schedule", "status": "completed", "conclusion": "success", "created_at": iso(NOW - timedelta(hours=7))}
    files = {("me/a", path): HOURLY, ("me/b", path): HOURLY}
    gh = FakeGitHub(files, {k: [old] for k in files}, write={"me/a": "t", "me/b": "t"})
    watch = dict(WATCH, restarted_elsewhere={"note": "why", "me/b": "the Robot manager"})
    rows, actions = w.check(gh, watch, NOW)
    log = w.act(gh, actions, NOW)
    assert gh.started == [("me/a", path)]
    assert [e["result"] for e in log] == ["restarted", "left to the Robot manager"]
    assert w.problems(rows, log, []) == []


def test_real_watch_file_hands_bite_trawl_and_past_forever_restarts_to_the_robot_manager():
    watch = json.loads((Path(__file__).resolve().parents[1] / "watchdog" / "watch.json").read_text(encoding="utf-8"))
    assert sorted(k for k in watch["restarted_elsewhere"] if k != "note") == [
        "connabyss/bite", "connabyss/past-forever", "connabyss/trawl"]
    assert "connabyss/connabyss" not in watch["restarted_elsewhere"]  # only this watchdog's token can start runs here

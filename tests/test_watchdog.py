"""Offline tests for .github/scripts/watchdog.py (a fake GitHub stands in for the API)."""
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
    gh = FakeGitHub(files, {})
    rows, actions = w.check(gh, WATCH, NOW)
    states = {r["path"]: r["state"] for r in rows}
    assert states == {".github/workflows/hourly.yml": "skipped (runs often; its next run is the fix)",
                      ".github/workflows/wed.yml": "slot too old to chase"}
    assert actions == []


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

"""The Machine Room: which of CH's robots are running, late, broken or asleep, written as room.json.

    python room.py gather room.json     # read GitHub, write room.json (no writes anywhere)
    python room.py file room.json       # for each broken robot in an issue repo, ask that repo's own
                                        # room-issue.yml to file (or find) a starter issue about it

Every workflow with a `schedule:` cron in the repos in watchdog/watch.json is a robot. Its state comes from its
newest finished scheduled or by-hand run:
- broken: that run failed (cancelled runs are skipped, they say nothing; so is a failed run whose only trouble was
  a job GitHub never gave a machine)
- late: it missed its last slot the way the watchdog counts a miss, or GitHub switched its schedule off
- running: anything else
Workflows turned off by hand are left out. The robots on CH's PC (robots.json "pc") share one "last seen": the
newest comment by Night Clerk on the three project repos. They are "awake" when that's recent and "asleep" (grey,
never red) otherwise, because the PC sleeps when CH does.

Filing goes through each repo's own workflow (room-issue.yml, which uses that repo's built-in token), so the only
secret this needs is WATCHDOG_TOKEN with Actions: read and write, the one the watchdog already has. The repo-side
workflow does the "already exists / claimed" checks and the cap. No AI, no API key, no packages.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import watchdog as w  # noqa: E402

AWAKE = timedelta(minutes=90)  # Night Clerk posts within minutes of new activity, and its digest daily
FAILED = ("failure", "timed_out", "startup_failure")
FIXED_WINDOW = timedelta(days=14)  # how long a fixed robot keeps its "fixed by" line
MARK = "machine-room:"


def ago(then, now):
    m = int((now - then).total_seconds() // 60)
    if m < 1:
        return "just now"
    if m < 60:
        return f"{m} min ago"
    if m < 48 * 60:
        return f"{m // 60} h ago"
    return f"{m // 1440} days ago"


def newest_finished(runs):
    """The newest scheduled, by-hand or chained run that finished with a verdict (cancelled and skipped runs say
    nothing). Chained (workflow_run) counts too: the profile art mostly runs right after the Machine Room."""
    done = [r for r in runs if r.get("event") in ("schedule", "workflow_dispatch", "workflow_run") and r.get("status") == "completed"
            and r.get("conclusion") not in ("cancelled", "skipped", "neutral", None)]
    return max(done, key=lambda r: r["created_at"], default=None)


def never_started(jobs):
    """A failed run that never really ran: every job that didn't pass was cancelled before it got a runner (no
    steps at all). GitHub calls the whole run a failure then, but the robot did nothing wrong (trawl #148: the
    macos-latest job waited 15 minutes for a machine that never came, while Linux and Windows passed)."""
    bad = [j for j in jobs if j.get("conclusion") not in ("success", "skipped", "neutral")]
    return bool(bad) and all(j.get("conclusion") == "cancelled" and not j.get("steps") for j in bad)


class Reader:
    """The few GitHub reads the room needs, on top of the watchdog's client."""

    def __init__(self, gh):
        self.gh = gh

    def runs(self, repo, wf_id):
        out = []
        for event in ("schedule", "workflow_dispatch", "workflow_run"):
            out += self.gh.get(f"/repos/{repo}/actions/workflows/{wf_id}/runs?event={event}&per_page=10")["workflow_runs"]
        return out

    def jobs(self, repo, run_id):
        return self.gh.get(f"/repos/{repo}/actions/runs/{run_id}/jobs?per_page=100")["jobs"]

    def comments(self, repo):
        return self.gh.get(f"/repos/{repo}/issues/comments?sort=updated&direction=desc&per_page=100")

    def room_issues(self, repo):
        """Issues room-issue.yml filed (label machine-room), open and recently closed."""
        return self.gh.get(f"/repos/{repo}/issues?labels=machine-room&state=all&per_page=50")

    def open_with_label(self, repo, label):
        return self.gh.get(f"/repos/{repo}/issues?labels={label}&state=open&per_page=5")

    def touched_since(self, repo, path, ref, since):
        """Did a commit on the default branch change this workflow file after `since` (the failed run)?"""
        return bool(self.gh.get(f"/repos/{repo}/commits?sha={ref}&path={path}&since={since}&per_page=1"))

    def closed_since(self, repo, text, since):
        """Closed issues that name `text` (the failed run's id) and were closed at or after `since`."""
        q = urllib.parse.quote(f'repo:{repo} is:issue is:closed "{text}" closed:>={since}')
        found = self.gh.get(f"/search/issues?q={q}&per_page=5")
        if found.get("incomplete_results"):
            raise urllib.error.URLError("search came back incomplete")
        return [i["number"] for i in found.get("items", [])]

    def closer(self, repo, number):
        """Who fixed a closed issue: the author of the commit that closed it, if a commit did."""
        for e in self.gh.get(f"/repos/{repo}/issues/{number}/timeline?per_page=100"):
            if e.get("event") == "closed" and e.get("commit_id"):
                c = self.gh.get(f"/repos/{repo}/commits/{e['commit_id']}")
                return (c.get("author") or {}).get("login")
        return None


def marker_of(body):
    """The robot key room-issue.yml writes into an issue as <!-- machine-room:repo/path -->."""
    body = body or ""
    i = body.find(MARK)
    if i < 0:
        return None
    return body[i + len(MARK):].split("-->")[0].strip()


def gather(gh, watch, robots, now, reader=None):
    rd = reader or Reader(gh)
    names = robots.get("robots", {})
    rows = []
    for repo in watch["repos"]:
        group = robots.get("repo_group", {}).get(repo, "Profile & site")
        try:
            ref = gh.default_branch(repo)
            listed = gh.workflows(repo)
        except (urllib.error.URLError, KeyError) as e:
            print(f"couldn't read {repo}: {e}")
            continue
        for wf in listed:
            state = wf.get("state")
            if state not in ("active", "disabled_inactivity") or not wf["path"].startswith(".github/workflows/"):
                continue
            try:
                crons = w.crons_in(gh.file(repo, wf["path"], ref))
            except urllib.error.URLError:
                continue
            if not crons:
                continue
            key = f"{repo}/{wf['path']}"
            name, what = names.get(key, [wf["name"], ""])
            row = {"key": key, "repo": repo, "path": wf["path"], "group": group, "name": name, "what": what}
            runs = rd.runs(repo, wf["id"])
            last = newest_finished(runs)
            if last:
                row["last"] = last["created_at"]
            no_runner = False
            if last and last["conclusion"] in FAILED and last.get("id"):
                try:
                    no_runner = never_started(rd.jobs(repo, last["id"]))
                except (urllib.error.URLError, KeyError) as e:
                    print(f"couldn't read the jobs of {key}'s last run: {e}")
            slot, frequent = w.last_slot(crons, now)
            if state == "disabled_inactivity":
                row.update(state="late", note="GitHub switched it off; the watchdog turns it back on")
            elif last and last["conclusion"] in FAILED and not no_runner:
                row.update(state="broken", run=last.get("html_url"), note=f"failed {ago(w.when(last['created_at']), now)}")
            elif slot and not frequent and now - slot <= w.TOO_OLD and not w.covered(runs, slot) \
                    and not any(r.get("event") == "workflow_run" and w.when(r["created_at"]) >= slot for r in runs):
                row.update(state="late", note=f"missed its {slot:%a %H:%M} UTC run")
            else:
                note = f"ran {ago(w.when(last['created_at']), now)}" if last else "waiting for its first scheduled run"
                if no_runner:
                    note += " · GitHub never gave a job a machine, so it's not counted as broken"
                row.update(state="running", note=note)
            rows.append(row)

    # The PC robots: one shared "last seen", from Night Clerk's newest comment.
    seen = None
    for repo in robots.get("pc_repos", []):
        try:
            for c in rd.comments(repo):
                if (c.get("user") or {}).get("login") == robots.get("pc_bot"):
                    t = w.when(c.get("updated_at") or c["created_at"])
                    seen = t if seen is None or t > seen else seen
        except (urllib.error.URLError, KeyError) as e:
            print(f"couldn't read comments on {repo}: {e}")
    awake = seen is not None and now - seen <= AWAKE
    for name, what in robots.get("pc", []):
        note = (f"awake · seen {ago(seen, now)}" if awake else
                f"PC asleep · seen {ago(seen, now)}" if seen else "PC asleep")
        rows.append({"key": f"pc/{name}", "repo": None, "group": "On CH's PC", "name": name, "what": what,
                     "state": "awake" if awake else "asleep", "note": note})

    # Starter issues about broken robots, and who fixed one lately.
    issues_by_repo = {}
    for repo in robots.get("issue_repos", []):
        try:
            issues = issues_by_repo[repo] = rd.room_issues(repo)
        except (urllib.error.URLError, KeyError):
            continue
        for iss in issues:
            if "pull_request" in iss:
                continue
            key = marker_of(iss.get("body"))
            row = next((r for r in rows if r["key"] == key), None)
            if not row:
                continue
            if iss["state"] == "open" and row["state"] == "broken":
                row.update(issue=iss["number"], issue_url=iss["html_url"],
                           note=f"broken · starter issue #{iss['number']}")
            elif (iss["state"] == "closed" and row["state"] == "running" and iss.get("closed_at")
                  and now - w.when(iss["closed_at"]) <= FIXED_WINDOW and "fixed_by" not in row):
                who = rd.closer(repo, iss["number"])
                if who:
                    row.update(fixed_by=who, note=f"running · fixed by @{who}")

    # A broken robot that already has its own open issue (PF's fuzzer files one labeled "fuzz"): show that one.
    for row in rows:
        if row["state"] != "broken" or "issue" in row:
            continue
        stem = row["path"].rsplit("/", 1)[-1].rsplit(".", 1)[0]
        try:
            known = [i for i in rd.open_with_label(row["repo"], stem) if "pull_request" not in i]
        except (urllib.error.URLError, KeyError):
            known = []
        if known:
            row.update(issue=known[0]["number"], issue_url=known[0]["html_url"], known=True,
                       note=f"broken · known, issue #{known[0]['number']}")

    # A failure someone already dealt with: the workflow changed after the failed run (a fix waiting for its next
    # run), or an issue about that run was closed since. Filing then hands a stranger a solved problem (bite #386
    # pointed at the run bite #378 described and #382 fixed). A check that can't look holds the filing too.
    for row in rows:
        if row["state"] != "broken" or "issue" in row or row["repo"] not in robots.get("issue_repos", []):
            continue
        since = row.get("last")
        run_id = (row.get("run") or "").rstrip("/").rsplit("/", 1)[-1]
        try:
            if since and rd.touched_since(row["repo"], row["path"], gh.default_branch(row["repo"]), since):
                row.update(hold="fix merged", note=f"{row['note']} · fix merged since, waiting for its next run")
                continue
            closed = rd.closed_since(row["repo"], run_id, since) if since and run_id.isdigit() else []
            mine = [i["number"] for i in issues_by_repo.get(row["repo"], []) if i["state"] == "closed"
                    and marker_of(i.get("body")) == row["key"] and since and i.get("closed_at")
                    and w.when(i["closed_at"]) >= w.when(since)]
            if closed or mine:
                n = (closed or mine)[0]
                row.update(hold="issue closed", note=f"{row['note']} · issue #{n} closed since, waiting for its next run")
        except (urllib.error.URLError, KeyError) as e:
            row.update(hold="couldn't check")
            print(f"couldn't check whether {row['key']} was already fixed: {e}")

    order = robots.get("groups", [])
    rows.sort(key=lambda r: (order.index(r["group"]) if r["group"] in order else len(order), r["name"]))
    count = {s: sum(1 for r in rows if r["state"] == s) for s in ("running", "late", "broken", "awake", "asleep")}
    return {"at": f"{now:%Y-%m-%dT%H:%M}Z", "count": count, "robots": rows}


def to_file(room, robots):
    """Broken robots in a repo that can file its own starter issues, with no open issue yet and nothing that says the
    failure was already dealt with (hold)."""
    return [r for r in room["robots"] if r["state"] == "broken" and r["repo"] in robots.get("issue_repos", [])
            and "issue" not in r and "hold" not in r]


def file_issues(room, robots, dispatch, cap=1):
    """Ask each repo's room-issue.yml to file one issue. At most `cap` per run, so a bad hour can't flood a repo;
    room-issue.yml checks for an existing or claimed issue and caps open ones per repo itself."""
    asked = []
    # No description means no "which ..." clause: falling back to the name wrote "welcome keeper, ..., which welcome
    # keeper." (PF issue 179, 12-11 structure audit). room-issue.yml drops the clause when "what" is empty.
    for r in to_file(room, robots)[:cap]:
        inputs = {"robot": r["key"], "name": r["name"], "what": r["what"] or "", "run": r.get("run") or ""}
        try:
            dispatch(r["repo"], ".github/workflows/room-issue.yml", inputs)
            asked.append(f"asked {r['repo']} to file an issue for {r['name']}")
        except urllib.error.HTTPError as e:
            asked.append(f"couldn't ask {r['repo']} about {r['name']}: HTTP {e.code}")
    return asked


def main(argv):
    if len(argv) != 2 or argv[0] not in ("gather", "file"):
        print(__doc__)
        return 2
    watch = json.loads((w.ROOT / "watchdog" / "watch.json").read_text(encoding="utf-8"))
    robots = json.loads((HERE / "robots.json").read_text(encoding="utf-8"))
    out = Path(argv[1])
    if argv[0] == "gather":
        gh = w.GitHub(os.environ.get("GITHUB_TOKEN"), {})
        room = gather(gh, watch, robots, datetime.now(timezone.utc))
        out.write_text(json.dumps(room, indent=1), encoding="utf-8")
        print(json.dumps(room["count"]))
        return 0
    token = os.environ.get("WATCHDOG_TOKEN")
    if not token:
        print("No WATCHDOG_TOKEN: nothing filed.")
        return 0
    room = json.loads(out.read_text(encoding="utf-8"))

    def dispatch(repo, path, inputs):
        ref = w.fetch(f"{w.API}/repos/{repo}", token)["default_branch"]
        w.fetch(f"{w.API}/repos/{repo}/actions/workflows/{path.split('/')[-1]}/dispatches", token,
                {"ref": ref, "inputs": inputs})

    for line in file_issues(room, robots, dispatch) or ["Nothing to file."]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""The Machine Room's live data: what the machine actually did in the last 24 hours, written as live.json.

    python live.py live.json        # read GitHub, write live.json (no writes anywhere)

The page at connabyss.github.io/room/ draws it:
- runs: every GitHub Actions run in the watched repos that started in the last 24 hours, one mark each.
- siege: the newest attacks on Past Forever from its Siege log (the `siege` branch of past-forever).
- bite: Bite's verdicts on the newest pull requests, read from its own comment ("<!-- bite-check -->").
- commits: every commit on each watched repo's default branch in the last 24 hours, as [repo index, seconds].
- copy_desk: slips Copy Desk (bite's .github/copy_desk.py) fixed in our own words in the last 7 days, read from
  each repo's ledger (caught.jsonl on its `copy-desk` branch): doubled sign-offs, UK spellings, stray "#N".
- hunt: the Trawl a(13) hunt's progress, from the issue Night Clerk keeps up to date from CH's PC. Only a
  comment or issue body written by Night Clerk counts, so nobody else can move the counter.
No AI, no API key, no packages.
"""
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import watchdog as w  # noqa: E402

SIEGE_REPO = "connabyss/past-forever"
BITE_REPOS = ["connabyss/bite", "connabyss/trawl", "connabyss/past-forever"]
HUNT_REPO = "connabyss/trawl"
HUNT_LABEL = "a13-hunt"
HUNT_MARK = "hunt-status:"
BITE_MARK = "<!-- bite-check -->"
CLERK = "night-clerk-bite[bot]"
WINDOW = timedelta(hours=24)
LANE_OF = {"connabyss/past-forever": 0, "connabyss/bite": 1, "connabyss/trawl": 2}  # anything else: the house
LANES = ["Past Forever", "Bite", "Trawl", "Profile & site"]
VERDICT = {"✅": "y", "⚠": "h", "➖": "s", "❌": "x"}  # guarded, half guarded, skipped, tests already red


PR_EVENTS = ("pull_request", "pull_request_target", "merge_group")
COPY_DESK_REPOS = ["connabyss/bite", "connabyss/trawl", "connabyss/past-forever", "connabyss/connabyss",
                   "connabyss/connabyss.github.io", "connabyss/trading-desk"]
WEEK = timedelta(days=7)


def code_of(run):
    """One letter per run: p passed, f failed, c a check stopped a pull request, s skipped or cancelled, r still
    going. A red check on a pull request is the check doing its job (it stops the change before it reaches main),
    not a broken machine, so it gets its own letter and doesn't count as a failure. A red push to a work branch
    (not main) is the same: the change hasn't reached main."""
    if run.get("status") != "completed":
        return "r"
    c = run.get("conclusion")
    if c == "success":
        return "p"
    if c in ("failure", "timed_out", "startup_failure"):
        on_branch = run.get("event") == "push" and run.get("head_branch") not in (None, "main", "master")
        return "c" if run.get("event") in PR_EVENTS or on_branch else "f"
    return "s"


def run_marks(runs_by_repo, now, names=None):
    """[[lane, seconds after the window opened, seconds it took, code, repo index, run id, name index]], oldest
    first. The page links each mark to github.com/<repos[i]>/actions/runs/<id>; names holds workflow names."""
    start = now - WINDOW
    marks = []
    names = [] if names is None else names
    for ri, (repo, runs) in enumerate(runs_by_repo.items()):
        lane = LANE_OF.get(repo, 3)
        for r in runs:
            t = w.when(r.get("run_started_at") or r["created_at"])
            if not start <= t <= now:
                continue
            end = w.when(r["updated_at"]) if r.get("status") == "completed" else now
            name = r.get("name") or "run"
            if name not in names:
                names.append(name)
            marks.append([lane, int((t - start).total_seconds()), max(1, int((end - t).total_seconds())), code_of(r),
                          ri, r.get("id", 0), names.index(name)])
    marks.sort(key=lambda m: m[1])
    return marks


def commit_marks(commits_by_repo, repos, now):
    """[[repo index, seconds after the window opened]] for each commit in the window, oldest first."""
    start = now - WINDOW
    out = []
    for repo, commits in commits_by_repo.items():
        for c in commits:
            t = w.when(((c.get("commit") or {}).get("committer") or {}).get("date") or "1970-01-01T00:00:00Z")
            if start <= t <= now:
                out.append([repos.index(repo), int((t - start).total_seconds())])
    out.sort(key=lambda m: m[1])
    return out


def siege_view(attacks_text, stats, looks):
    """The newest 12 attacks, with the open "needs a look" issue linked to the attack it names."""
    attacks = [json.loads(line) for line in attacks_text.splitlines() if line.strip()]
    newest = attacks[-12:]
    out = []
    for a in newest:
        row = {k: a.get(k) for k in ("n", "at", "who", "src", "engine", "py", "detail", "verdict", "issue")}
        if a.get("verdict") not in ("held", "held (one check)", "unchecked", "no claim") and not a.get("issue"):
            hit = next((i for i in looks if f"Attack {a.get('n')}:" in (i.get("body") or "")), None)
            if hit:
                row["issue"] = hit["number"]
        out.append(row)
    return {"attacks": out, "stats": stats}


def bite_marks(body):
    """Bite's verdict on each commit, in the order it lists them: y guarded, h half, s skipped, x tests red."""
    marks = ""
    for line in (body or "").splitlines():
        m = re.match(r"\s*-\s*(✅|⚠|➖|❌)", line)
        if m:
            marks += VERDICT[m.group(1)]
    return marks


def hunt_status(items):
    """The newest hunt status Night Clerk wrote (issue body or comment), or None."""
    best = None
    for it in items:
        if (it.get("user") or {}).get("login") != CLERK:
            continue
        body = it.get("body") or ""
        i = body.find("<!-- " + HUNT_MARK)
        if i < 0:
            continue
        try:
            s = json.loads(body[i + len("<!-- " + HUNT_MARK):].split("-->")[0])
        except ValueError:
            continue
        if not isinstance(s, dict) or "chunks_done" not in s:
            continue
        stamp = it.get("updated_at") or it.get("created_at") or ""
        if best is None or stamp > best[0]:
            best = (stamp, s)
    if not best:
        return None
    s = {k: best[1].get(k) for k in ("chunks_done", "chunks", "cleared_to", "base", "cap", "workers", "running",
                                     "per_hour", "state", "at")}
    s["seen"] = best[0]
    return s


def copy_desk_count(ledgers, now):
    """ledgers: {repo: caught.jsonl text}. Slips fixed in the last 7 days, by kind, with the newest one's link
    (every line is one fixed text; "n" is how many slips it had). None when no repo has a ledger yet."""
    if not ledgers:
        return None
    since = f"{now - WEEK:%Y-%m-%dT%H:%M:%SZ}"
    kinds, newest, ledger = {}, None, None
    for repo, text in ledgers.items():
        for line in text.splitlines():
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if not isinstance(row, dict) or row.get("at", "") < since:
                continue
            kinds[row.get("kind", "?")] = kinds.get(row.get("kind", "?"), 0) + int(row.get("n") or 1)
            if newest is None or row["at"] > newest["at"]:
                newest, ledger = row, repo
    return {"week": sum(kinds.values()), "kinds": kinds, "latest": newest and newest.get("url"),
            "ledger": f"https://github.com/{ledger or 'connabyss/bite'}/blob/copy-desk/caught.jsonl"}


class Reader:
    def __init__(self, gh):
        self.gh = gh

    CAP = 1000  # GitHub hands back at most 1,000 runs for one filtered list, however many pages you ask for

    def runs(self, repo, since, until=None):
        """Every run created in since..until (default: now). A busy repo can pass GitHub's 1,000-run cap in a day
        (12-11: Bite ran 1,700 and the pen drew only the newest 1,000, a flat line for its first 12 hours), so a
        window that hits the cap is split in half and each half read on its own."""
        until = until or datetime.now(timezone.utc)
        span = f"{since:%Y-%m-%dT%H:%M:%SZ}..{until:%Y-%m-%dT%H:%M:%SZ}"
        out = []
        for page in range(1, 11):
            got = self.gh.get(f"/repos/{repo}/actions/runs?per_page=100&page={page}&created={span}")
            out += got["workflow_runs"]
            if len(got["workflow_runs"]) < 100:
                break
        if len(out) >= self.CAP and until - since > timedelta(minutes=2):
            mid = since + (until - since) / 2
            newer = self.runs(repo, mid + timedelta(seconds=1), until)
            older = self.runs(repo, since, mid)
            seen = set()
            return [r for r in newer + older if not (r.get("id") in seen or seen.add(r.get("id")))]
        return out

    def commits(self, repo, since):
        return self.gh.get(f"/repos/{repo}/commits?per_page=100&since={since:%Y-%m-%dT%H:%M:%SZ}")

    def file(self, repo, path, ref):
        got = self.gh.get(f"/repos/{repo}/contents/{path}?ref={ref}")
        return base64.b64decode(got["content"]).decode("utf-8")

    def issues(self, repo, label, state="open"):
        return [i for i in self.gh.get(f"/repos/{repo}/issues?labels={urllib.parse.quote(label)}&state={state}&per_page=20")
                if "pull_request" not in i]

    def pulls(self, repo):
        return self.gh.get(f"/repos/{repo}/pulls?state=all&sort=updated&direction=desc&per_page=8")

    def comments(self, repo, number):
        return self.gh.get(f"/repos/{repo}/issues/{number}/comments?per_page=100")


def gather(rd, watch, now):
    data = {"at": f"{now:%Y-%m-%dT%H:%M:%SZ}", "from": f"{now - WINDOW:%Y-%m-%dT%H:%M:%SZ}", "lanes": LANES}
    runs = {}
    for repo in watch["repos"]:
        try:
            runs[repo] = rd.runs(repo, now - WINDOW)
        except (urllib.error.URLError, KeyError) as e:
            print(f"couldn't read runs of {repo}: {e}")
    data["repos"] = list(runs)
    data["names"] = []
    data["runs"] = run_marks(runs, now, data["names"])
    commits = {}
    for repo in data["repos"]:
        try:
            commits[repo] = rd.commits(repo, now - WINDOW)
        except (urllib.error.URLError, KeyError) as e:
            print(f"couldn't read commits of {repo}: {e}")
    data["commits"] = commit_marks(commits, data["repos"], now)
    data["count"] = {"runs": len(data["runs"]), "failed": sum(1 for m in data["runs"] if m[3] == "f")}

    try:
        attacks = rd.file(SIEGE_REPO, "attacks.jsonl", "siege")
        stats = json.loads(rd.file(SIEGE_REPO, "stats.json", "siege"))
        data["siege"] = siege_view(attacks, stats, rd.issues(SIEGE_REPO, "siege: needs a look"))
    except (urllib.error.URLError, KeyError, ValueError) as e:
        print(f"couldn't read the Siege log: {e}")
        data["siege"] = None

    rows = []
    for repo in BITE_REPOS:
        try:
            for pr in rd.pulls(repo):
                notes = [c for c in rd.comments(repo, pr["number"]) if BITE_MARK in (c.get("body") or "")]
                marks = bite_marks(notes[-1]["body"]) if notes else ""
                if marks:
                    rows.append({"repo": repo.split("/")[1], "n": pr["number"], "title": pr["title"][:80],
                                 "marks": marks, "at": pr["updated_at"]})
        except (urllib.error.URLError, KeyError) as e:
            print(f"couldn't read Bite's verdicts on {repo}: {e}")
    rows.sort(key=lambda r: r["at"], reverse=True)
    data["bite"] = rows[:10]

    ledgers = {}
    for repo in COPY_DESK_REPOS:
        try:
            ledgers[repo] = rd.file(repo, "caught.jsonl", "copy-desk")
        except (urllib.error.URLError, KeyError, ValueError):
            pass  # no ledger yet: nothing caught there
    data["copy_desk"] = copy_desk_count(ledgers, now)

    try:
        items = []
        for iss in rd.issues(HUNT_REPO, HUNT_LABEL, "all"):
            items.append(iss)
            items += rd.comments(HUNT_REPO, iss["number"])
            data["hunt_issue"] = iss["number"]
        data["hunt"] = hunt_status(items)
    except (urllib.error.URLError, KeyError) as e:
        print(f"couldn't read the hunt: {e}")
        data["hunt"] = None
    return data


def main(argv):
    if len(argv) != 1:
        print(__doc__)
        return 2
    watch = json.loads((w.ROOT / "watchdog" / "watch.json").read_text(encoding="utf-8"))
    rd = Reader(w.GitHub(os.environ.get("GITHUB_TOKEN"), {}))
    data = gather(rd, watch, datetime.now(timezone.utc))
    Path(argv[0]).write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps(data["count"]), "siege:", bool(data["siege"]), "bite rows:", len(data["bite"]),
          "hunt:", bool(data["hunt"]))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

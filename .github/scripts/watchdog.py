"""Missed-run watchdog.

GitHub sometimes skips a scheduled run when it's busy, and nothing tells you. Every hour
this script looks at each repo listed in watchdog/watch.json, finds every workflow with a
`schedule:` cron, works out when it last should have run, and checks that a scheduled or
by-hand run started after that. If none did, it starts the workflow by hand
(workflow_dispatch) and writes one line to watchdog/log.jsonl. In the repos listed under
"restarted_elsewhere" in watch.json, the Robot manager (connabyss/bite) does the restarting, so
two robots never both start the same run: there this script only lists the miss.

It also watches "after" rules: a workflow that should run after an event (Past Forever's
demo recorder after each release).

And it switches schedules back on when GitHub turns them off: in a public repo, GitHub disables
scheduled workflows after 60 days with no activity, with no error and no "missed" run to see.
A workflow someone turned off by hand is listed but left off.

Rules that keep it calm:
- Workflows that fire more than once every 6 hours aren't chased slot by slot. They count as
  silent only when nothing at all has run for 3 hours (the Machine Room repaint once went 7
  hours with no run on 12-08 and nothing noticed), and then they're restarted once.
- A slot counts as missed only 3 hours after it was due, because GitHub often starts
  scheduled runs hours late (stale-claims ran ~7 hours late all week). A workflow that
  something else waits on can get a shorter wait in watch.json (grace_minutes).
- Slots older than 2 days are left alone, so a long-dead workflow isn't woken up forever.
- A workflow that is already running, or that was started by hand after the slot, is fine.
- It can only start workflows in this repo with the built-in token. Other repos need a
  WATCHDOG_TOKEN secret (fine-grained, Actions: read and write); without it they are only
  reported.

And it makes sure a person hears about what it can't fix: a scheduled run that failed, a
restart that didn't work, a repo the WATCHDOG_TOKEN can't reach (it expires), all go in ONE
issue in this repo ("Watchdog: something needs a look"), edited in place, and closed with a
note once everything is fine again.

No AI, no API key, no packages.
"""
import base64
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://api.github.com"
GRACE = timedelta(hours=3)  # GitHub often starts scheduled runs hours late; see watch.json for faster ones
TOO_OLD = timedelta(days=2)
FREQUENT = timedelta(hours=6)
SILENT = timedelta(hours=3)  # a frequent workflow with no run at all for this long is restarted
ISSUE_MARK = "<!-- watchdog-issue -->"
ISSUE_TITLE = "Watchdog: something needs a look"
ROOT = Path(__file__).resolve().parents[2]


# ---------- cron ----------

def _field(text, low, high):
    """The set of numbers one cron field allows."""
    out = set()
    for part in text.split(","):
        step = 1
        if "/" in part:
            part, s = part.split("/")
            step = int(s)
        if part == "*":
            a, b = low, high
        elif "-" in part:
            a, b = (int(x) for x in part.split("-"))
        else:
            a = int(part)
            b = high if step > 1 else a
        out.update(range(a, b + 1, step))
    return out


def parse_cron(expr):
    m, h, dom, mon, dow = expr.split()
    days = _field(dow, 0, 7)
    if 7 in days:
        days = (days - {7}) | {0}
    return {
        "minute": _field(m, 0, 59), "hour": _field(h, 0, 23), "dom": _field(dom, 1, 31),
        "month": _field(mon, 1, 12), "dow": days,
        "dom_star": dom == "*", "dow_star": dow == "*",
    }


def matches(c, t):
    if t.minute not in c["minute"] or t.hour not in c["hour"] or t.month not in c["month"]:
        return False
    in_dom = t.day in c["dom"]
    in_dow = (t.isoweekday() % 7) in c["dow"]
    if c["dom_star"] or c["dow_star"]:
        return in_dom and in_dow
    return in_dom or in_dow  # cron: if both are set, either one is enough


def fire_times(crons, start, end):
    """Every minute in [start, end] when any of the crons fires (UTC)."""
    parsed = [parse_cron(c) for c in crons]
    t = start.replace(second=0, microsecond=0)
    out = []
    while t <= end:
        if any(matches(c, t) for c in parsed):
            out.append(t)
        t += timedelta(minutes=1)
    return out


def last_slot(crons, now, grace=GRACE):
    """The latest due slot (at least `grace` ago) and whether the schedule is frequent."""
    times = fire_times(crons, now - timedelta(days=8), now - grace)
    if not times:
        return None, False
    gaps = [b - a for a, b in zip(times, times[1:])]
    frequent = bool(gaps) and min(gaps) < FREQUENT
    return times[-1], frequent


CRON_LINE = re.compile(r"""^\s*-?\s*cron:\s*["']([^"']+)["']""", re.M)


def crons_in(text):
    return CRON_LINE.findall(text)


# ---------- GitHub ----------

def fetch(url, token=None, data=None, method=None):
    req = urllib.request.Request(url, headers={"User-Agent": "watchdog", "Accept": "application/vnd.github+json"})
    if token:
        req.add_header("Authorization", "Bearer " + token)
    if data is not None:
        req.data = json.dumps(data).encode()
        req.method = "POST"
    if method:
        req.method = method
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read()
    return json.loads(body) if body else {}


def when(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


class GitHub:
    def __init__(self, read_token, write_tokens, fetch=fetch):
        self.read, self.write, self.fetch = read_token, write_tokens, fetch

    def get(self, path):
        return self.fetch(API + path, self.read)

    def workflows(self, repo):
        return self.get(f"/repos/{repo}/actions/workflows?per_page=100")["workflows"]

    def file(self, repo, path, ref):
        try:
            d = self.get(f"/repos/{repo}/contents/{path}?ref={ref}")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return ""  # a workflow GitHub still lists whose file is gone
            raise
        return base64.b64decode(d["content"]).decode("utf-8", "replace")

    def runs(self, repo, wf_id):
        return self.get(f"/repos/{repo}/actions/workflows/{wf_id}/runs?per_page=30")["workflow_runs"]

    def default_branch(self, repo):
        return self.get(f"/repos/{repo}")["default_branch"]

    def latest_release(self, repo):
        try:
            return self.get(f"/repos/{repo}/releases/latest")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            raise

    def can_start(self, repo):
        return bool(self.write.get(repo))

    def start(self, repo, wf_id, ref):
        self.fetch(f"{API}/repos/{repo}/actions/workflows/{wf_id}/dispatches", self.write[repo], {"ref": ref})

    def enable(self, repo, wf_id):
        self.fetch(f"{API}/repos/{repo}/actions/workflows/{wf_id}/enable", self.write[repo], method="PUT")


# ---------- the check ----------

ACTIVE = ("queued", "in_progress", "waiting", "pending", "requested")


def failed_last(row, runs, now):
    """Mark the row when the newest finished scheduled or by-hand run (within 2 days) failed. A restart can't fix
    a broken workflow, so this is only reported, for a person to look at."""
    done = [r for r in runs if r.get("status") == "completed" and r.get("event") in ("schedule", "workflow_dispatch")]
    if not done:
        return
    last = max(done, key=lambda r: r["created_at"])
    if last.get("conclusion") in ("failure", "timed_out", "startup_failure") and now - when(last["created_at"]) <= TOO_OLD:
        row["failed"] = {"at": last["created_at"], "url": last.get("html_url", "")}


def covered(runs, since):
    """True if a scheduled or by-hand run started after `since`, or one is running now."""
    for r in runs:
        if r.get("status") in ACTIVE:
            return True
        if r.get("event") in ("schedule", "workflow_dispatch", "release") and when(r["created_at"]) >= since:
            return True
    return False


def check(gh, watch, now, self_path=".github/workflows/watchdog.yml"):
    """Return (rows, actions). rows: one dict per watched workflow. actions: restarts done/wanted."""
    rows, actions = [], []
    for repo in watch["repos"]:
        try:
            ref = gh.default_branch(repo)
            listed = gh.workflows(repo)
            # restarts in one place (12-12): where another robot already restarts missed runs, this one only reports
            elsewhere = watch.get("restarted_elsewhere", {}).get(repo)
        except (urllib.error.URLError, KeyError) as e:
            rows.append({"repo": repo, "workflow": "-", "path": "-", "slot": None, "state": f"couldn't check: {e}"})
            continue
        for wf in listed:
            state = wf.get("state")
            if state not in ("active", "disabled_inactivity", "disabled_manually"):
                continue
            if wf["path"] == self_path and repo == watch.get("self"):
                continue
            if not wf["path"].startswith(".github/workflows/"):
                continue  # dynamic workflows (CodeQL default setup, Dependabot) have no file
            if f"{repo}/{wf['path']}" in watch.get("ignore", {}):
                continue  # watch.json says why (e.g. a by-hand start would only be a dry run)
            crons = crons_in(gh.file(repo, wf["path"], ref))
            if not crons:
                continue
            if state == "disabled_inactivity":
                # GitHub switches off schedules in a public repo after 60 days with no activity. Nothing errors and
                # no run is "missed" (the workflow simply isn't listed as active), so switch it back on.
                row = {"repo": repo, "workflow": wf["name"], "path": wf["path"], "slot": None,
                       "state": "switched off by GitHub (60 days quiet)"}
                rows.append(row)
                actions.append(dict(row, ref=ref, wf_id=wf["id"], kind="enable",
                                    why="GitHub switched its schedule off after 60 quiet days"))
                continue
            if state == "disabled_manually":
                rows.append({"repo": repo, "workflow": wf["name"], "path": wf["path"], "slot": None,
                             "state": "turned off by hand (left off)"})
                continue
            grace = timedelta(minutes=watch.get("grace_minutes", {}).get(f"{repo}/{wf['path']}", GRACE.total_seconds() / 60))
            slot, frequent = last_slot(crons, now, grace)
            row = {"repo": repo, "workflow": wf["name"], "path": wf["path"], "slot": slot}
            if slot is None:
                row["state"] = "no slot in the last 8 days"
            elif frequent:
                runs = gh.runs(repo, wf["id"])
                if any(r.get("status") in ACTIVE or when(r["created_at"]) >= now - SILENT for r in runs):
                    row["state"] = "ok (runs often)"
                else:
                    row["state"] = "silent"
                    actions.append(dict(row, ref=ref, wf_id=wf["id"], elsewhere=elsewhere,
                                        why=f"no run at all for {SILENT.total_seconds() / 3600:.0f}+ hours"))
                failed_last(row, runs, now)
            elif now - slot > TOO_OLD:
                row["state"] = "slot too old to chase"
            else:
                runs = gh.runs(repo, wf["id"])
                if covered(runs, slot):
                    row["state"] = "ok"
                else:
                    row["state"] = "missed"
                    actions.append(dict(row, ref=ref, wf_id=wf["id"], elsewhere=elsewhere,
                                        why=f"missed the {slot:%a %H:%M} UTC run"))
                failed_last(row, runs, now)
            rows.append(row)
    for rule in watch.get("after_release", []):
        repo, path = rule["repo"], rule["workflow"]
        rel = gh.latest_release(repo)
        if not rel or not rel.get("published_at"):
            continue
        due = when(rel["published_at"])
        wf = next((w for w in gh.workflows(repo) if w["path"] == path), None)
        if wf is None or wf.get("state") != "active":
            continue
        row = {"repo": repo, "workflow": wf["name"], "path": path, "slot": due}
        if now - due < GRACE:
            row["state"] = "release just out, waiting"
        elif now - due > TOO_OLD:
            row["state"] = "release too old to chase"
        elif covered(gh.runs(repo, wf["id"]), due):
            row["state"] = "ok"
        else:
            row["state"] = "missed"
            actions.append(dict(row, ref=gh.default_branch(repo), wf_id=wf["id"],
                                why=f"no run after release {rel.get('tag_name', '?')}"))
        rows.append(row)
    return rows, actions


def act(gh, actions, now, dry_run=False):
    log = []
    for a in actions:
        enable = a.get("kind") == "enable"
        verb = "switch back on" if enable else "restart"
        if a.get("elsewhere") and not enable:
            result = f"left to {a['elsewhere']}"
        elif dry_run:
            result = f"dry run: would {verb}"
        elif not gh.can_start(a["repo"]):
            result = f"can't {verb}: needs WATCHDOG_TOKEN"
        else:
            try:
                if enable:
                    gh.enable(a["repo"], a["wf_id"])
                    result = "switched back on"
                else:
                    gh.start(a["repo"], a["wf_id"], a["ref"])
                    result = "restarted"
            except urllib.error.HTTPError as e:
                result = f"{verb} failed: HTTP {e.code}"
        log.append({"at": f"{now:%Y-%m-%dT%H:%M}Z", "repo": a["repo"], "workflow": a["workflow"],
                    "why": a["why"], "result": result})
    return log


def fresh_lines(old_text, log):
    """Log lines not already in the log. A miss it can't restart shows up every hour until it ages out; it
    goes in once, so the log (and the repo's history) doesn't grow a line an hour."""
    seen = set()
    for line in old_text.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        seen.add((e.get("repo"), e.get("workflow"), e.get("why"), e.get("result")))
    return [json.dumps(e) + "\n" for e in log if (e["repo"], e["workflow"], e["why"], e["result"]) not in seen]


def token_report(watch, own, extra, fetch=fetch):
    """One line per other repo: can WATCHDOG_TOKEN see its workflows? Never prints the token."""
    if not extra:
        return ["WATCHDOG_TOKEN: not set, so other repos are only reported"]
    out = []
    for repo in watch["repos"]:
        if repo == own:
            continue
        try:
            fetch(f"{API}/repos/{repo}/actions/workflows?per_page=1", extra)
            out.append(f"WATCHDOG_TOKEN: reaches {repo}")
        except urllib.error.URLError as e:
            out.append(f"WATCHDOG_TOKEN: can't reach {repo} ({getattr(e, 'code', e)})")
    return out


def summary(rows, log):
    lines = ["# Missed-run watchdog", "", "| repo | workflow | last due (UTC) | state |", "|---|---|---|---|"]
    for r in rows:
        slot = f"{r['slot']:%a %b %d %H:%M}" if r["slot"] else "-"
        state = r["state"] + (" (last run FAILED)" if r.get("failed") else "")
        lines.append(f"| {r['repo']} | {r['workflow']} | {slot} | {state} |")
    lines.append("")
    if log:
        lines += [f"- {e['repo']} / {e['workflow']}: {e['why']} -> {e['result']}" for e in log]
    else:
        lines.append("Nothing missed. Nothing restarted.")
    return "\n".join(lines) + "\n"


def problems(rows, log, tokens):
    """What a person has to look at: things the watchdog couldn't fix by itself."""
    out = []
    for r in rows:
        if r.get("failed"):
            out.append(f"- **{r['repo']} / {r['workflow']}**: its last run failed ({r['failed']['at'][:16]} UTC). "
                       f"[Open the run]({r['failed']['url']})")
        if str(r.get("state", "")).startswith("couldn't check"):
            out.append(f"- **{r['repo']}**: {r['state']}")
    for e in log:
        if e["result"] not in ("restarted", "switched back on") and not e["result"].startswith(("dry run", "left to")):
            out.append(f"- **{e['repo']} / {e['workflow']}**: {e['why']}, and {e['result']}")
    for t in tokens:
        if "can't reach" in t or "not set" in t:
            out.append(f"- {t} (the token may have expired: make a new fine-grained one with Actions read and write "
                       "and save it as the WATCHDOG_TOKEN secret here)")
    return out


def welcome_gaps(gh, cfg):
    """Every public repo that has had a pull request from someone else needs the welcome bot, or that person never
    gets a hello or a thank-you (connabyss PR 88, 12-11: a contributor's merge went unthanked because only bite,
    trawl and past-forever had it). A new repo is covered the day its first outside pull request opens."""
    if not cfg:
        return []
    owner, path, skip = cfg["owner"], cfg.get("file", ".github/workflows/welcome.yml"), cfg.get("skip", {})
    out = []
    try:
        repos, page = [], 1
        while True:
            batch = gh.get(f"/users/{owner}/repos?type=owner&per_page=100&page={page}")
            repos += batch
            if len(batch) < 100:
                break
            page += 1
        for r in repos:
            name = r["full_name"]
            if r.get("private") or r.get("fork") or r.get("archived") or name in skip:
                continue
            pulls = gh.get(f"/repos/{name}/pulls?state=all&per_page=100")
            others = sorted({p["user"]["login"] for p in pulls
                             if p["user"]["login"] != owner and p["user"].get("type") != "Bot"})
            if others and not gh.file(name, path, r.get("default_branch", "main")):
                out.append(f"- **{name}**: pull requests from {', '.join(others[:3])} but no "
                           f"welcome bot (`{path}`), so nobody there gets a hello or a thank-you. "
                           "Copy connabyss/trawl's welcome.yml and change its env lines.")
    except urllib.error.URLError as e:
        out.append(f"- couldn't check the welcome bots ({getattr(e, 'code', e)})")
    return out


def issue_body(found, now):
    return (f"{ISSUE_MARK}\nThe missed-run watchdog found things it can't fix by itself "
            f"(checked {now:%a %b %d %H:%M} UTC):\n\n" + "\n".join(found) +
            "\n\nThis issue is edited in place each hour and closes itself once everything is fine again. "
            "Full table: the latest [watchdog run](../actions/workflows/watchdog.yml).\n")


def same_problems(a, b):
    """Bodies match apart from the 'checked at' time, so the issue isn't edited every hour for nothing."""
    strip = lambda t: re.sub(r"\(checked [^)]*\)", "", t or "")  # noqa: E731
    return strip(a) == strip(b)


def sync_issue(gh, repo, found, now, dry_run=False):
    """Open, edit or close the ONE watchdog issue. Returns what it did, for the log."""
    issues = gh.get(f"/repos/{repo}/issues?state=open&creator=github-actions%5Bbot%5D&per_page=100")
    mine = next((i for i in issues if ISSUE_MARK in (i.get("body") or "") and "pull_request" not in i), None)
    if dry_run:
        return "dry run"
    if found:
        body = issue_body(found, now)
        if mine is None:
            gh.fetch(f"{API}/repos/{repo}/issues", gh.read, {"title": ISSUE_TITLE, "body": body})
            return "opened"
        if not same_problems(mine["body"], body):
            gh.fetch(f"{API}/repos/{repo}/issues/{mine['number']}", gh.read, {"body": body}, method="PATCH")
            return "updated"
        return "unchanged"
    if mine is not None:
        gh.fetch(f"{API}/repos/{repo}/issues/{mine['number']}/comments", gh.read,
                 {"body": f"All clear at {now:%a %b %d %H:%M} UTC: every watched workflow ran and nothing failed. Closing."})
        gh.fetch(f"{API}/repos/{repo}/issues/{mine['number']}", gh.read, {"state": "closed"}, method="PATCH")
        return "closed"
    return "none"


def main(argv):
    dry = "--dry-run" in argv
    watch = json.loads((ROOT / "watchdog" / "watch.json").read_text(encoding="utf-8"))
    own = os.environ.get("GITHUB_REPOSITORY", watch.get("self", ""))
    read = os.environ.get("GITHUB_TOKEN")
    extra = os.environ.get("WATCHDOG_TOKEN")
    write = {r: (read if r == own else extra) for r in watch["repos"]}
    gh = GitHub(read, write)
    now = datetime.now(timezone.utc)
    rows, actions = check(gh, watch, now)
    tokens = token_report(watch, own, extra)
    for line in tokens:
        print(line)
    log = act(gh, actions, now, dry_run=dry)
    text = summary(rows, log)
    found = problems(rows, log, tokens)
    found += welcome_gaps(gh, watch.get("welcome"))
    try:
        print("Watchdog issue:", sync_issue(gh, own, found, now, dry_run=dry))
    except urllib.error.URLError as e:
        print(f"Watchdog issue: couldn't update ({getattr(e, 'code', e)})")
    print(text)
    out = os.environ.get("GITHUB_STEP_SUMMARY")
    if out:
        with open(out, "a", encoding="utf-8") as f:
            f.write(text)
    if log and not dry:
        path = ROOT / "watchdog" / "log.jsonl"
        new = fresh_lines(path.read_text(encoding="utf-8") if path.exists() else "", log)
        if new:
            with open(path, "a", encoding="utf-8") as f:
                f.write("".join(new))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

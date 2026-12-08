"""Missed-run watchdog.

GitHub sometimes skips a scheduled run when it's busy, and nothing tells you. Every hour
this script looks at each repo listed in watchdog/watch.json, finds every workflow with a
`schedule:` cron, works out when it last should have run, and checks that a scheduled or
by-hand run started after that. If none did, it starts the workflow by hand
(workflow_dispatch) and writes one line to watchdog/log.jsonl.

It also watches "after" rules: a workflow that should run after an event (Past Forever's
demo recorder after each release).

And it switches schedules back on when GitHub turns them off: in a public repo, GitHub disables
scheduled workflows after 60 days with no activity, with no error and no "missed" run to see.
A workflow someone turned off by hand is listed but left off.

Rules that keep it calm:
- Workflows that fire more than once every 6 hours are skipped: their own next run is the fix.
- A slot counts as missed only 3 hours after it was due, because GitHub often starts
  scheduled runs hours late (stale-claims ran ~7 hours late all week). A workflow that
  something else waits on can get a shorter wait in watch.json (grace_minutes).
- Slots older than 2 days are left alone, so a long-dead workflow isn't woken up forever.
- A workflow that is already running, or that was started by hand after the slot, is fine.
- It can only start workflows in this repo with the built-in token. Other repos need a
  WATCHDOG_TOKEN secret (fine-grained, Actions: read and write); without it they are only
  reported.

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

def covered(runs, since):
    """True if a scheduled or by-hand run started after `since`, or one is running now."""
    for r in runs:
        if r.get("status") in ("queued", "in_progress", "waiting", "pending", "requested"):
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
                row["state"] = "skipped (runs often; its next run is the fix)"
            elif now - slot > TOO_OLD:
                row["state"] = "slot too old to chase"
            elif covered(gh.runs(repo, wf["id"]), slot):
                row["state"] = "ok"
            else:
                row["state"] = "missed"
                actions.append(dict(row, ref=ref, wf_id=wf["id"], why=f"missed the {slot:%a %H:%M} UTC run"))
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
        if dry_run:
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
        lines.append(f"| {r['repo']} | {r['workflow']} | {slot} | {r['state']} |")
    lines.append("")
    if log:
        lines += [f"- {e['repo']} / {e['workflow']}: {e['why']} -> {e['result']}" for e in log]
    else:
        lines.append("Nothing missed. Nothing restarted.")
    return "\n".join(lines) + "\n"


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
    for line in token_report(watch, own, extra):
        print(line)
    log = act(gh, actions, now, dry_run=dry)
    text = summary(rows, log)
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

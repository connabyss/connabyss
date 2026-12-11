"""Front desk: the robot that took over the routine half of three Claude jobs.

A Claude session used to do all of this on a schedule. None of it needs thinking, so now it runs here for $0
and Claude only reads the result:

1. Outside PR watch (was part of the GitHub check-in, 3 Claude runs a day). Every run it looks at every pull
   request connabyss opened on someone else's repo. When one changes it works out what happened: merged,
   closed without merging, a person commented or reviewed, a reviewer asked for changes, or CI went red.
   Merges go in merged_fixes.jsonl (the Repair log and the Monday digest read it), closes in closed.jsonl,
   and anything that needs words written back goes in QUEUE.md. Claude reads QUEUE.md and drafts the reply.
   Bot comments (CI, CLA, review-bot summaries) are left out.

2. Listings check (was done by hand after each release). Compares the version in each repo with what PyPI,
   npm, the MCP Registry, the VS Code Marketplace and Open VSX are serving. A gap that lasts past GRACE goes
   in ONE issue here ("Listings out of date"), edited in place and closed once everything matches again.

3. List scout (was the weekly Claude "listing scout", Thursdays). Once a week it searches GitHub for active
   awesome lists that fit Bite, Past Forever or Trawl, drops the ones we already tried or that already list
   us, reads each one's CONTRIBUTING and README for AI bans (CH: never pitch a list that bans AI help),
   counts recent merges, and writes the best few to scout.md. The Monday digest shows them to CH, and
   nothing is ever submitted without his OK.

Everything it writes lives on the `desk` branch of this repo (public: it only holds links to public pull
requests and public lists). No AI, no API key, no packages.
"""
import argparse
import json
import math
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

API = "https://api.github.com"
OWNER = "connabyss"
HOME = "connabyss/connabyss"
ROOT = Path(__file__).resolve().parents[2]
GRACE = timedelta(hours=12)  # a release takes a while to reach every store
ISSUE_MARK = "<!-- desk-listings -->"
ISSUE_TITLE = "Listings out of date"
# Open VSX namespace claims waiting on its staff (CH filed this one 12-11). Shown next to a hidden extension so
# nobody files a second claim or re-publishes; drop the line once the namespace shows as verified.
OPENVSX_CLAIMS = {}  # connabyss: granted 12-11 (https://github.com/EclipseFdn/open-vsx.org/issues/17081)
QUEUE_DAYS = 7
STATE_VERSION = 2  # v1 was filled by the Actions token, whose search hid most outside PRs
RED = {"failure", "timed_out", "startup_failure"}
BOT_LOGINS = {"coderabbitai", "codecov", "sonarqubecloud", "cla-bot", "claassistant", "netlify", "vercel",
              "changeset-bot", "allcontributors", "welcome", "stale", "mergify", "renovate", "dependabot"}

LISTINGS = [
    {"name": "Bite on PyPI", "repo": "connabyss/bite", "file": "pyproject.toml", "live": "pypi:bite-check",
     "url": "https://pypi.org/project/bite-check/"},
    {"name": "Bite on the MCP Registry", "repo": "connabyss/bite", "file": "server.json",
     "live": "mcp:io.github.connabyss/bite",
     "url": "https://registry.modelcontextprotocol.io/v0/servers?search=io.github.connabyss/bite"},
    {"name": "Trawl on PyPI", "repo": "connabyss/trawl", "file": "pyproject.toml", "live": "pypi:trawl-lang",
     "url": "https://pypi.org/project/trawl-lang/"},
    {"name": "Past Forever on npm", "repo": "connabyss/past-forever", "file": "package.json",
     "live": "npm:past-forever", "url": "https://www.npmjs.com/package/past-forever"},
    {"name": "Past Forever for VS Code", "repo": "connabyss/past-forever", "file": "editors/vscode/package.json",
     "live": "vsmarket:connabyss.past-forever",
     "url": "https://marketplace.visualstudio.com/items?itemName=connabyss.past-forever"},
    {"name": "Past Forever on Open VSX", "repo": "connabyss/past-forever", "file": "editors/vscode/package.json",
     "live": "openvsx:connabyss/past-forever", "url": "https://open-vsx.org/extension/connabyss/past-forever"},
    {"name": "Trawl for VS Code", "repo": "connabyss/trawl", "file": "editors/vscode/package.json",
     "live": "vsmarket:connabyss.trawl-lang",
     "url": "https://marketplace.visualstudio.com/items?itemName=connabyss.trawl-lang"},
    {"name": "Trawl on Open VSX", "repo": "connabyss/trawl", "file": "editors/vscode/package.json",
     "live": "openvsx:connabyss/trawl-lang", "url": "https://open-vsx.org/extension/connabyss/trawl-lang"},
]

# Topics a fitting awesome list would carry, per project. Searched as "awesome topic:<t>".
SCOUT_TOPICS = {
    "bite": ["testing", "test-automation", "mcp", "ai-coding", "code-review", "claude-code", "developer-tools"],
    "past-forever": ["programming-languages", "esolang", "esoteric-languages", "recreational-mathematics",
                     "interpreters"],
    "trawl": ["programming-languages", "recreational-mathematics", "number-theory", "mathematics"],
}
# A list must also say what it's about in its name or description, so a big but unrelated list doesn't win.
SCOUT_WORDS = {
    "bite": re.compile(r"\btest(s|ing)?\b|\bmcp\b|model context protocol|code review|devtool|developer tool|"
                       r"claude code|coding (agent|assistant|tool)|ai coding|vibe cod", re.I),
    "past-forever": re.compile(r"language|esolang|esoteric|interpreter|compiler|recreational math", re.I),
    "trawl": re.compile(r"language|interpreter|compiler|math|number theory|integer sequence", re.I),
}
AI_BAN = [
    re.compile(r"\b(no|not|never|don't|do not|won't|will not|reject\w*|ban\w*|prohibit\w*|disallow\w*)\b[^.\n]{0,50}"
               r"\b(ai|llms?|chatgpt|copilot|gpt|machine[- ]generated|ai[- ]generated|ai[- ]assisted)\b", re.I),
    re.compile(r"\b(ai|llm)[- ]?(generated|written|assisted|authored)\b[^.\n]{0,60}"
               r"\b(not (be )?accepted|rejected|banned|closed|prohibited|not allowed|will be closed)\b", re.I),
    re.compile(r"\b(written|generated|made|created|produced) (by|with) (an? )?(ai|llms?|chatgpt|copilot)\b[^.\n]{0,60}"
               r"\b(closed|rejected|banned|not (be )?accepted|not allowed|removed)\b", re.I),
    re.compile(r"\bhuman[- ](only|written|authored)\b", re.I),
]
AI_WORD = re.compile(r"\b(AI|LLMs?|ChatGPT|Copilot|generated)\b")


# ---------- small helpers ----------

def now():
    return datetime.now(timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_time(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc) if s else None


def fetch(url, token=None, method="GET", body=None, accept=None):
    """Returns (status, parsed JSON or text). Never raises for HTTP errors. GitHub's media type goes only to GitHub:
    Open VSX answers 406 to it (12-11: every Open VSX check failed, so both extensions read as hidden for a day)."""
    accept = accept or ("application/vnd.github+json" if url.startswith(API) else "application/json")
    headers = {"Accept": accept, "User-Agent": "connabyss-front-desk"}
    if token and url.startswith(API):
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read().decode("utf-8", "replace")
            status = r.status
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", "replace")
        status = e.code
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        return 0, str(e)
    try:
        return status, json.loads(raw)
    except ValueError:
        return status, raw


def is_person(user):
    login = (user or {}).get("login", "")
    if not login or login.lower() == OWNER or login.endswith("[bot]") or (user or {}).get("type") == "Bot":
        return False
    return login.lower() not in BOT_LOGINS


def repo_of(url):
    m = re.match(r"https://github\.com/([^/]+/[^/]+)/(?:pull|issues)/(\d+)", url)
    return (m.group(1), int(m.group(2))) if m else (None, None)


# ---------- 1. outside PR watch ----------

def search_outside_prs(get):
    items = []
    for page in (1, 2):
        q = urllib.parse.quote(f"is:pr author:{OWNER} -user:{OWNER}")
        status, data = get(f"{API}/search/issues?q={q}&sort=updated&order=desc&per_page=100&page={page}")
        if status != 200 or not isinstance(data, dict):
            raise RuntimeError(f"search failed ({status})")
        items += data.get("items", [])
        if len(data.get("items", [])) < 100:
            break
    out = []
    for it in items:
        pr = it.get("pull_request") or {}
        state = "merged" if pr.get("merged_at") else it.get("state", "open")
        out.append({"url": it["html_url"], "title": it.get("title", ""), "state": state,
                    "updated_at": it.get("updated_at", ""), "merged_at": pr.get("merged_at"),
                    "closed_at": it.get("closed_at"), "comments": it.get("comments", 0)})
    return out


def what_changed(pr, since, get):
    """For one outside PR that moved since `since`: who said what, and is CI red. Returns a list of reasons."""
    repo, n = repo_of(pr["url"])
    if not repo:
        return []
    reasons = []
    s = iso(since) if since else None
    people = set()
    status, comments = get(f"{API}/repos/{repo}/issues/{n}/comments?per_page=100" + (f"&since={s}" if s else ""))
    for c in comments if status == 200 and isinstance(comments, list) else []:
        if is_person(c.get("user")) and (not since or parse_time(c.get("created_at")) > since):
            people.add(c["user"]["login"])
    status, reviews = get(f"{API}/repos/{repo}/pulls/{n}/reviews?per_page=100")
    asked = False
    for r in reviews if status == 200 and isinstance(reviews, list) else []:
        when = parse_time(r.get("submitted_at")) if r.get("submitted_at") else None
        if not is_person(r.get("user")) or (since and (not when or when <= since)):
            continue
        people.add(r["user"]["login"])
        asked = asked or r.get("state") == "CHANGES_REQUESTED"
    status, line_comments = get(f"{API}/repos/{repo}/pulls/{n}/comments?per_page=100" + (f"&since={s}" if s else ""))
    for c in line_comments if status == 200 and isinstance(line_comments, list) else []:
        if is_person(c.get("user")) and (not since or parse_time(c.get("created_at")) > since):
            people.add(c["user"]["login"])
    if asked:
        reasons.append("a reviewer asked for changes")
    if people:
        reasons.append("new words from " + ", ".join(f"@{p}" for p in sorted(people)))
    if pr["state"] == "open":
        status, full = get(f"{API}/repos/{repo}/pulls/{n}")
        sha = (full.get("head") or {}).get("sha") if status == 200 and isinstance(full, dict) else None
        if sha:
            status, runs = get(f"{API}/repos/{repo}/commits/{sha}/check-runs?per_page=100")
            red = sorted({r.get("name", "?") for r in (runs.get("check_runs", []) if status == 200 and
                          isinstance(runs, dict) else []) if r.get("conclusion") in RED})
            if red:
                reasons.append("CI red: " + ", ".join(red[:4]))
    return reasons


def watch_outside_prs(state, get, at):
    """Updates state['prs'] and returns (events, merged rows, closed rows). The first run only takes a baseline,
    except that every PR already merged is written to the merged log so the log starts complete."""
    prs = search_outside_prs(get)
    if state.get("v") != STATE_VERSION:  # older state (or none): start over with a fresh baseline
        state.pop("prs", None)
    state["v"] = STATE_VERSION
    old = state.get("prs") or {}
    since = parse_time(state.get("checked_at"))
    first = not old
    events, merged, closed = [], [], []
    for pr in prs:
        repo, _ = repo_of(pr["url"])
        before = old.get(pr["url"])
        row = {"url": pr["url"], "repo": repo, "title": pr["title"]}
        if first:
            if pr["state"] == "merged":
                merged.append({**row, "merged_at": pr["merged_at"]})
            continue
        if before and before.get("updated_at") == pr["updated_at"]:
            continue
        if pr["state"] == "merged" and (not before or before.get("state") != "merged"):
            merged.append({**row, "merged_at": pr["merged_at"]})
            events.append({**row, "at": iso(at), "kind": "merged", "why": "merged"})
            continue
        if pr["state"] == "closed" and (not before or before.get("state") != "closed"):
            closed.append({**row, "closed_at": pr["closed_at"]})
            events.append({**row, "at": iso(at), "kind": "closed",
                           "why": "closed without merging: read the reason, add a lesson"})
            continue
        if not before:
            events.append({**row, "at": iso(at), "kind": "new", "why": "new pull request"})
        reasons = what_changed(pr, since if before else None, get) if pr["state"] == "open" or before else []
        if reasons:
            events.append({**row, "at": iso(at), "kind": "reply", "why": "; ".join(reasons)})
    state["prs"] = {p["url"]: {"state": p["state"], "updated_at": p["updated_at"]} for p in prs}
    state["checked_at"] = iso(at)
    return events, merged, closed


# ---------- 2. listings ----------

def repo_version(text, file):
    if file.endswith(".json"):
        try:
            return str(json.loads(text).get("version") or "") or None
        except ValueError:
            return None
    m = re.search(r'^version\s*=\s*"([^"]+)"', text, re.M)
    return m.group(1) if m else None


def live_version(live, get, post):
    kind, name = live.split(":", 1)
    if kind == "pypi":
        status, d = get(f"https://pypi.org/pypi/{name}/json")
        return (d.get("info") or {}).get("version") if status == 200 and isinstance(d, dict) else None
    if kind == "npm":
        status, d = get(f"https://registry.npmjs.org/{name}/latest")
        return d.get("version") if status == 200 and isinstance(d, dict) else None
    if kind == "mcp":
        status, d = get("https://registry.modelcontextprotocol.io/v0/servers?search=" + urllib.parse.quote(name))
        if status != 200 or not isinstance(d, dict):
            return None
        vs = [s["server"]["version"] for s in d.get("servers", []) if (s.get("server") or {}).get("name") == name]
        latest = [s["server"]["version"] for s in d.get("servers", []) if (s.get("server") or {}).get("name") == name
                  and ((s.get("_meta") or {}).get("io.modelcontextprotocol.registry/official") or {}).get("isLatest")]
        return (latest or sorted(vs, key=version_key) or [None])[-1]
    if kind == "openvsx":
        status, d = get(f"https://open-vsx.org/api/{name}")
        return d.get("version") if status == 200 and isinstance(d, dict) else None
    if kind == "vsmarket":
        body = {"filters": [{"criteria": [{"filterType": 7, "value": name}]}], "flags": 1}
        status, d = post("https://marketplace.visualstudio.com/_apis/public/gallery/extensionquery", body)
        try:
            return d["results"][0]["extensions"][0]["versions"][0]["version"]
        except (KeyError, IndexError, TypeError):
            return None
    return None


def openvsx_gap(name, want, get):
    """Open VSX hides extensions published under a namespace nobody has verified yet: they stay inactive, so its
    API answers 404 even though the owner's page lists them (12-11: Past Forever and Trawl, 0.1.0, ~85 downloads
    each, reported here as "not found"). Say which of the two it is, so nobody re-publishes what's already there."""
    ns = name.split("/", 1)[0]
    status, d = get(f"https://open-vsx.org/api/{ns}")
    print(f"open-vsx namespace {ns}: HTTP {status}, verified={d.get('verified') if isinstance(d, dict) else None}")
    claim = OPENVSX_CLAIMS.get(ns)
    # A filed claim settles it: its API hides an unverified namespace with a 404 of its own (12-11 live run).
    if claim or (status == 200 and isinstance(d, dict) and d.get("verified") is False):
        how = f"claim pending: {claim}" if claim else "claim it at open-vsx.org under Namespaces > Claim Ownership"
        return (f"hidden: the {ns} namespace isn't verified yet, so Open VSX keeps its extensions inactive "
                f"(repo says {want}; {how})")
    return f"not found (repo says {want}; if it was published, check the {ns} namespace is verified)"


def version_key(v):
    return [int(x) if x.isdigit() else 0 for x in re.split(r"[.\-+]", v or "0")]


def check_listings(state, get, post, read_file, at):
    """Returns (problems that lasted past GRACE, lines for every listing)."""
    seen = state.setdefault("listing_gaps", {})
    problems, lines = [], []
    for item in LISTINGS:
        want = repo_version(read_file(item["repo"], item["file"]) or "", item["file"])
        have = live_version(item["live"], get, post)
        if not want:
            lines.append(f"- {item['name']}: couldn't read the version in {item['repo']}/{item['file']}")
            continue
        if have is None:
            gap = f"not found (repo says {want})"
            if item["live"].startswith("openvsx:"):
                gap = openvsx_gap(item["live"].split(":", 1)[1], want, get)
        elif have != want:
            gap = f"serving {have}, repo says {want}"
        else:
            seen.pop(item["name"], None)
            lines.append(f"- [{item['name']}]({item['url']}): {have}, matches")
            continue
        first = parse_time(seen.setdefault(item["name"], iso(at)))
        lines.append(f"- [{item['name']}]({item['url']}): {gap}")
        if at - first >= GRACE:
            problems.append(f"[{item['name']}]({item['url']}) is {gap}, since {seen[item['name']]}")
    return problems, lines


def listings_issue_body(problems):
    # CH is pinged only when he can act right now. A gap waiting on someone else (a filed claim) gets no mention.
    his = [p for p in problems if "claim pending:" not in p]
    head = ("@connabyss a store is serving an old version (or none). Usually a release job failed or a publish step "
            "still needs a person." if his else
            "A store is serving an old version (or none). Each line below is waiting on someone else, so there's "
            "nothing to do yet.")
    lines = [ISSUE_MARK, head, "This issue updates itself and closes when they all match.", ""]
    lines += [f"- {p}" for p in problems]
    lines += ["", "_Front desk robot (.github/scripts/desk.py), no AI._"]
    return "\n".join(lines)


def sync_issue(problems, get, write, dry):
    q = urllib.parse.quote(f'repo:{HOME} is:issue in:title "{ISSUE_TITLE}"')
    status, data = get(f"{API}/search/issues?q={q}&per_page=20")
    found = [i for i in (data.get("items", []) if status == 200 and isinstance(data, dict) else [])
             if ISSUE_MARK in (i.get("body") or "")]
    open_one = next((i for i in found if i.get("state") == "open"), None)
    if dry:
        print(f"(dry run) listings issue: {'open/update' if problems else 'close if open'}")
        return
    # 12-11 structure audit: an open issue whose own text said "nothing to do yet" (connabyss issue 101) only added
    # noise. A gap waiting on someone else stays in QUEUE.md on the desk branch; the issue is for work a person can do.
    waiting = any("claim pending:" in p for p in problems)
    problems = [p for p in problems if "claim pending:" not in p]
    if problems:
        body = listings_issue_body(problems)
        if open_one:
            if open_one.get("body") != body:
                write("PATCH", f"{API}/repos/{HOME}/issues/{open_one['number']}", {"body": body})
        else:
            write("POST", f"{API}/repos/{HOME}/issues", {"title": ISSUE_TITLE, "body": body})
    elif open_one:
        write("POST", f"{API}/repos/{HOME}/issues/{open_one['number']}/comments",
              {"body": "Nothing here needs a person now: what's left waits on someone else and is tracked in "
                       "[QUEUE.md](https://github.com/connabyss/connabyss/blob/desk/QUEUE.md). Closing." if waiting
               else "Every store matches its repo again. Closing."})
        write("PATCH", f"{API}/repos/{HOME}/issues/{open_one['number']}", {"state": "closed"})


# ---------- 3. list scout ----------

def ai_rule(text):
    """'bans AI', 'mentions AI (read it)' or 'no AI rule found'."""
    for rx in AI_BAN:
        if rx.search(text or ""):
            return "bans AI"
    return "mentions AI (read it)" if AI_WORD.search(text or "") else "no AI rule found"


def lists_us(readme):
    return bool(re.search(r"connabyss/(bite|trawl|past-forever)|bite-check|trawl-lang", readme or "", re.I))


def scout(get, read_raw, tried, at, limit=6):
    cutoff = (at - timedelta(days=60)).strftime("%Y-%m-%d")
    month = (at - timedelta(days=30)).strftime("%Y-%m-%d")
    found = {}
    for project, topics in SCOUT_TOPICS.items():
        for t in topics:
            q = urllib.parse.quote(f"awesome topic:{t} stars:>=50 pushed:>={cutoff} archived:false fork:false")
            status, data = get(f"{API}/search/repositories?q={q}&sort=stars&order=desc&per_page=10")
            for r in data.get("items", []) if status == 200 and isinstance(data, dict) else []:
                full = r["full_name"]
                if full.lower() in tried or r["name"].lower() in tried or full.startswith(OWNER + "/"):
                    continue
                if "awesome" not in r["name"].lower():
                    continue
                if not SCOUT_WORDS[project].search(f"{r['name']} {r.get('description') or ''}"):
                    continue
                found.setdefault(full, {"full": full, "stars": r.get("stargazers_count", 0), "fits": set(),
                                        "branch": r.get("default_branch", "main"), "desc": r.get("description") or ""})
                found[full]["fits"].add(project)
    picks = []
    for c in sorted(found.values(), key=lambda c: -c["stars"])[:25]:
        readme = read_raw(c["full"], c["branch"], "README.md") or ""
        if lists_us(readme):
            continue
        rules = "".join(read_raw(c["full"], c["branch"], p) or "" for p in
                        ("CONTRIBUTING.md", ".github/CONTRIBUTING.md", "contributing.md", "docs/CONTRIBUTING.md"))
        rule = ai_rule(rules + "\n" + readme[-20000:])
        if rule == "bans AI":
            continue
        q = urllib.parse.quote(f"repo:{c['full']} is:pr is:merged merged:>={month}")
        status, data = get(f"{API}/search/issues?q={q}&per_page=1")
        merged = data.get("total_count", 0) if status == 200 and isinstance(data, dict) else 0
        if merged == 0:
            continue
        score = min(merged, 40) * math.log10(max(c["stars"], 10))
        picks.append({**c, "fits": sorted(c["fits"]), "rule": rule, "merged30": merged, "score": round(score, 1),
                      "has_rules": bool(rules)})
    return sorted(picks, key=lambda p: -p["score"])[:limit]


def scout_md(picks, at):
    out = [f"# List scout, {at.strftime('%Y-%m-%d')}", "",
           "Awesome lists that fit, are active (merges in the last 30 days), don't list us yet and don't ban AI",
           "help in their CONTRIBUTING or README. A robot made this list: read each one's rules before pitching.",
           "Nothing gets submitted without CH's OK.", ""]
    if not picks:
        return "\n".join(out + ["Nothing new this week."]) + "\n"
    out += ["| List | Stars | Merged, 30 days | Fits | AI rule |", "|---|---|---|---|---|"]
    for p in picks:
        out.append(f"| [{p['full']}](https://github.com/{p['full']}) | {p['stars']} | {p['merged30']} | "
                   f"{', '.join(p['fits'])} | {p['rule']}{'' if p['has_rules'] else ' (no CONTRIBUTING)'} |")
    return "\n".join(out) + "\n"


# ---------- queue ----------

def queue_md(events, listing_lines, problems, at):
    recent = [e for e in events if parse_time(e["at"]) >= at - timedelta(days=QUEUE_DAYS)]
    need = [e for e in recent if e["kind"] in ("reply", "closed", "new")]
    out = [f"# Front desk queue (updated {iso(at)})", "",
           "Read this first. A robot filled it; a Claude session only acts on what's here.", ""]
    out += [f"## Outside PRs that need words ({len(need)}, last {QUEUE_DAYS} days)", ""]
    out += [f"- {e['at'][:10]} [{e['repo']}]({e['url']}) {e['title']}: {e['why']}" for e in reversed(need)] or ["- none"]
    merged = [e for e in recent if e["kind"] == "merged"]
    out += ["", f"## Merged outside PRs ({len(merged)}, last {QUEUE_DAYS} days)", ""]
    out += [f"- {e['at'][:10]} [{e['repo']}]({e['url']}) {e['title']}" for e in reversed(merged)] or ["- none"]
    out += ["", f"## Listings ({'needs a look' if problems else 'all match'})", ""] + listing_lines
    out += ["", "## List scout", "", "See scout.md (weekly)."]
    return "\n".join(out) + "\n"


# ---------- main ----------

def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--state", default="state", help="folder holding the desk branch")
    ap.add_argument("--dry-run", action="store_true", help="print, write no issue")
    ap.add_argument("--scout", action="store_true", help="also run the weekly list scout")
    args = ap.parse_args(argv)
    token = os.environ.get("GITHUB_TOKEN", "")
    at = now()
    folder = Path(args.state)
    folder.mkdir(parents=True, exist_ok=True)

    # Search goes through a personal token (or none): the Actions token's search only sees a fraction of
    # connabyss's PRs on other repos (21 of 96 on 12-10). Without a token GitHub allows 10 searches a minute.
    search_token = os.environ.get("SEARCH_TOKEN", "")
    gap = 2.5 if search_token else 7.0
    last = [0.0]

    def get(url):
        if url.startswith(f"{API}/search/"):
            time.sleep(max(0.0, last[0] + gap - time.monotonic()))
            last[0] = time.monotonic()
            return fetch(url, search_token or None)
        return fetch(url, token)

    def post(url, body):
        return fetch(url, None, "POST", body, accept="application/json;api-version=7.2-preview.1")

    def write(method, url, body):
        status, data = fetch(url, token, method, body)
        if status >= 300 or status == 0:
            print(f"::warning::{method} {url} -> {status}")
        return status, data

    def read_file(repo, path):
        status, data = fetch(f"{API}/repos/{repo}/contents/{path}", token, accept="application/vnd.github.raw")
        return data if status == 200 and isinstance(data, str) else (json.dumps(data) if status == 200 else None)

    def read_raw(repo, branch, path):
        status, data = fetch(f"https://raw.githubusercontent.com/{repo}/{branch}/{path}")
        return data if status == 200 and isinstance(data, str) else None

    state_file = folder / "state.json"
    state = json.loads(state_file.read_text(encoding="utf-8")) if state_file.exists() else {}
    events_file = folder / "events.jsonl"
    events = [json.loads(x) for x in events_file.read_text(encoding="utf-8").splitlines() if x.strip()] \
        if events_file.exists() else []

    failed = []
    try:
        new, merged, closed = watch_outside_prs(state, get, at)
    except RuntimeError as e:
        failed.append(f"outside PR watch: {e}")
        new, merged, closed = [], [], []
    for name, rows in (("merged_fixes.jsonl", merged), ("closed.jsonl", closed)):
        if rows:
            with open(folder / name, "a", encoding="utf-8") as fh:
                for r in rows:
                    fh.write(json.dumps(r) + "\n")
    events += new
    keep = [e for e in events if parse_time(e["at"]) >= at - timedelta(days=30)]
    events_file.write_text("".join(json.dumps(e) + "\n" for e in keep), encoding="utf-8")

    problems, lines = check_listings(state, get, post, read_file, at)
    sync_issue(problems, get, write, args.dry_run)

    if args.scout:
        tried = {x.lower() for x in json.loads((ROOT / "desk" / "tried_lists.json").read_text(encoding="utf-8"))}
        tried |= {(repo_of(u)[0] or "").lower() for u in (state.get("prs") or {})}
        picks = scout(get, read_raw, tried, at)
        (folder / "scout.md").write_text(scout_md(picks, at), encoding="utf-8")
        print(scout_md(picks, at))

    state_file.write_text(json.dumps(state, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    md = queue_md(keep, lines, problems, at)
    if failed:
        md += "\n## Couldn't check\n\n" + "\n".join(f"- {f}" for f in failed) + "\n"
    (folder / "QUEUE.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"{len(new)} new events, {len(merged)} merged, {len(closed)} closed, {len(problems)} listing problems")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

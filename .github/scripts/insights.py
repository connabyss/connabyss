"""Insights: where visitors come from, kept forever.

GitHub keeps a repo's traffic (views, clones, the sites that sent people, the pages they
read) for 14 days, then throws it away. Once a day this saves it on the `insights` branch,
so nothing is lost and every growth bet can be judged on real numbers:

- traffic/<repo>.json   daily views and clones (exact, per day), plus each day's
                        14-day snapshot of referrers and popular pages
- experiments.json      every merged pull request that changed a front door (README, page,
                        listing). 14 days after the merge it gets a verdict: did daily visitors
                        go up compared with the 14 days before? It says "moved", "no clear change"
                        or "fewer", and names other front-door changes in the same window,
                        because two changes at once can't be told apart.
- answers.json          what first-time visitors said when the welcome bot asked
                        "what brought you here?" (their words, linked, already public on GitHub)
- week.json             the short summary the Machine Room shows

Traffic needs a token with Administration: read on each repo (INSIGHTS_TOKEN, else
WATCHDOG_TOKEN). A repo the token can't read is listed as "can't read", and the run fails if
it can read none, so the watchdog flags it. Everything else (pull requests, comments) is
public and uses the Actions token. No AI, no API key, standard library only.

    python insights.py <data dir>            gather and save
    python insights.py <data dir> --dry-run  gather and print week.json, save nothing
"""
import fnmatch
import json
import os
import re
import sys
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

API = "https://api.github.com"
HERE = Path(__file__).resolve().parents[2]
CONFIG = HERE / "insights" / "config.json"
ASK_MARK = "<!-- welcome:asked-door -->"
ASKER = "github-actions[bot]"  # the welcome workflow posts with the Actions token
WINDOW = 14  # days on each side of a front-door change
DOOR_WORDS = re.compile(r"(?i)\b(brought|found|came|come|saw|seen|heard|via|from|search\w*|google\w*|link\w*|friend|"
                        r"agent|ai|reddit|hacker ?news|hn|twitter|x\.com|bluesky|mastodon|youtube|deepwiki|awesome|"
                        r"pypi|npm|oeis|rosetta|marketplace|registry|blog|post|newsletter|recommend\w*)\b")
MOVED = 1.25  # visitors a day up 25% or more (and by at least MIN_GAIN) = moved
MIN_GAIN = 1.0


class GitHub:
    def __init__(self, traffic_token=None, token=None, opener=urllib.request.urlopen):
        self.traffic_token, self.token, self.opener = traffic_token, token, opener

    def get(self, path, token=None):
        req = urllib.request.Request(API + path, headers={"User-Agent": "insights",
                                                          "Accept": "application/vnd.github+json"})
        if token:
            req.add_header("Authorization", "Bearer " + token)
        with self.opener(req, timeout=30) as r:
            return json.loads(r.read().decode("utf-8"))

    def traffic(self, repo, what):
        return self.get(f"/repos/{repo}/traffic/{what}", self.traffic_token)

    def pages(self, path, limit=10):
        out = []
        for page in range(1, limit + 1):
            sep = "&" if "?" in path else "?"
            batch = self.get(f"{path}{sep}per_page=100&page={page}", self.token)
            out += batch
            if len(batch) < 100:
                break
        return out


def day(ts):
    return ts[:10]


# ---------- traffic archive ----------

def merge_traffic(old, views, clones, referrers, paths, today):
    """Fold today's reading into a repo's archive. Daily counts: the newest reading wins
    (GitHub's last day is still filling up). Referrers and pages: one 14-day snapshot a day."""
    arc = {"views": dict(old.get("views", {})), "clones": dict(old.get("clones", {})),
           "referrers": dict(old.get("referrers", {})), "paths": dict(old.get("paths", {})),
           "uniques14": dict(old.get("uniques14", {}))}
    for key, data, field in (("views", views, "views"), ("clones", clones, "clones")):
        for d in data.get(field, []):
            arc[key][day(d["timestamp"])] = {"count": d["count"], "uniques": d["uniques"]}
    arc["uniques14"][today] = {"views": views.get("uniques", 0), "clones": clones.get("uniques", 0)}
    arc["referrers"][today] = [{"from": r["referrer"], "count": r["count"], "uniques": r["uniques"]}
                               for r in referrers]
    arc["paths"][today] = [{"path": p["path"], "title": p.get("title", ""), "count": p["count"],
                            "uniques": p["uniques"]} for p in paths]
    for key in arc:
        arc[key] = dict(sorted(arc[key].items()))
    return arc


def daily(arc, key, start, end, field="uniques"):
    """{date: value} for start <= date < end (missing days count as 0 only inside the archive's span)."""
    days = arc.get(key, {})
    if not days:
        return {}
    first = min(days)
    out, d = {}, start
    while d < end:
        s = d.isoformat()
        if s >= first:
            out[s] = days.get(s, {}).get(field, 0)
        d += timedelta(days=1)
    return out


# ---------- front-door experiments ----------

def is_front_door(files, patterns):
    return [f for f in files if any(fnmatch.fnmatch(f, p) for p in patterns)]


def verdict(arc, merged, today):
    """Compare visitors a day in the 14 days before a merge with the 14 days after it.
    Returns (state, before, after): waiting until 14 full days have passed."""
    m = date.fromisoformat(merged)
    if today < m + timedelta(days=WINDOW + 1):
        return "waiting", None, None
    before = daily(arc, "views", m - timedelta(days=WINDOW), m)
    after = daily(arc, "views", m + timedelta(days=1), m + timedelta(days=WINDOW + 1))
    if len(before) < WINDOW // 2 or len(after) < WINDOW:
        return "not enough data", None, None
    b = sum(before.values()) / len(before)
    a = sum(after.values()) / len(after)
    if a >= b * MOVED and a - b >= MIN_GAIN:
        state = "moved"
    elif a <= b / MOVED and b - a >= MIN_GAIN:
        state = "fewer"
    else:
        state = "no clear change"
    return state, round(b, 1), round(a, 1)


def update_experiments(old, found, archives, today):
    """found: [{repo, number, title, url, merged, files}] newly seen front-door PRs."""
    ex = {e["url"]: e for e in old}
    for f in found:
        if f["url"] not in ex:
            ex[f["url"]] = dict(f, state="waiting", before=None, after=None,
                                verdict_on=(date.fromisoformat(f["merged"]) + timedelta(days=WINDOW + 1)).isoformat())
    for e in ex.values():
        if e["state"] in ("waiting", "not enough data"):
            e["state"], e["before"], e["after"] = verdict(archives.get(e["repo"], {}), e["merged"], today)
    out = sorted(ex.values(), key=lambda e: (e["merged"], e["url"]))
    for e in out:  # other front-door changes in the same repo within the window muddy the verdict
        m = date.fromisoformat(e["merged"])
        e["same_window"] = [o["url"] for o in out if o is not e and o["repo"] == e["repo"]
                            and abs((date.fromisoformat(o["merged"]) - m).days) <= WINDOW]
    return out


def find_front_doors(gh, repo, patterns, known, since):
    found = []
    for pr in gh.pages(f"/repos/{repo}/pulls?state=closed&sort=updated&direction=desc", limit=3):
        if not pr.get("merged_at") or pr["merged_at"] < since or pr["html_url"] in known:
            continue
        if pr["user"].get("type") == "Bot":  # dependency bumps and robot chores aren't growth bets
            continue
        files = [f["filename"] for f in gh.pages(f"/repos/{repo}/pulls/{pr['number']}/files", limit=3)]
        doors = is_front_door(files, patterns)
        if doors:
            found.append({"repo": repo, "number": pr["number"], "title": pr["title"], "url": pr["html_url"],
                          "merged": day(pr["merged_at"]), "files": doors[:5]})
    return found


# ---------- "what brought you here?" answers ----------

def clean(text, limit=160):
    text = re.sub(r"```.*?```", " ", text, flags=re.S)
    text = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    text = re.sub(r"(?m)^>.*$", " ", text)  # quoted lines are the bot's words, not theirs
    text = " ".join(text.split())
    return text if len(text) <= limit else text[: limit - 1].rstrip() + "…"


def find_answers(comments, authors):
    """comments: one repo's issue comments, oldest first. authors: {issue_url: login}.
    After the welcome bot asks, the author's first reply that talks about how they got here is their answer
    (a reply that's only about the issue itself doesn't count)."""
    asked, out = {}, []
    for c in comments:
        url, login = c["issue_url"], c["user"]["login"]
        # only the welcome bot's own comment counts as the question: anyone can paste the marker
        if ASK_MARK in (c.get("body") or "") and login == ASKER:
            asked[url] = True
        elif asked.get(url) and login == authors.get(url):
            text = clean(c.get("body") or "")
            if text and DOOR_WORDS.search(text):
                asked[url] = False  # one answer per person
                out.append({"login": login, "at": day(c["created_at"]), "said": text, "url": c["html_url"]})
    return out


# ---------- the week ----------

def summarize(archives, status, experiments, answers, today):
    start = today - timedelta(days=7)
    repos, refs = [], {}
    for repo, arc in sorted(archives.items()):
        views7 = sum(daily(arc, "views", start, today + timedelta(days=1), "count").values())
        clones7 = sum(daily(arc, "clones", start, today + timedelta(days=1), "count").values())
        last = max(arc.get("referrers", {}) or [""])
        snap = arc.get("referrers", {}).get(last, [])
        u14 = arc.get("uniques14", {}).get(last, {}).get("views", 0)
        top_paths = arc.get("paths", {}).get(last, [])[:3]
        repos.append({"repo": repo, "views7": views7, "clones7": clones7, "visitors14": u14,
                      "referrers14": snap[:5], "pages14": top_paths, "status": status.get(repo, "ok")})
        for r in snap:
            t = refs.setdefault(r["from"], {"from": r["from"], "uniques": 0, "count": 0, "repos": []})
            t["uniques"] += r["uniques"]
            t["count"] += r["count"]
            t["repos"].append(repo)
    for repo, st in status.items():
        if repo not in archives:
            repos.append({"repo": repo, "status": st})
    return {"updated": today.isoformat(),
            "note": "Views count everyone, us included. Referrers and pages are GitHub's last 14 days; "
                    "views7/clones7 are the last 7 days, added up from daily counts.",
            "repos": repos,
            "referrers14": sorted(refs.values(), key=lambda r: (-r["uniques"], -r["count"], r["from"]))[:10],
            "experiments": [e for e in experiments if e["state"] not in ("waiting", "not enough data")][-5:][::-1],
            "waiting": [e for e in experiments if e["state"] == "waiting"][-5:][::-1],
            "answers": answers[-5:][::-1]}


def load(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def run(out, gh, config, now, dry=False):
    today = now.date()
    archives, status = {}, {}
    for repo in config["repos"]:
        f = out / "traffic" / (repo.replace("/", "__") + ".json")
        old = load(f, {})
        try:
            got = [gh.traffic(repo, w) for w in ("views", "clones", "popular/referrers", "popular/paths")]
        except urllib.error.HTTPError as e:
            status[repo] = f"can't read (HTTP {e.code}): the token needs Administration: read"
            if old:
                archives[repo] = old
            continue
        archives[repo] = merge_traffic(old, *got, today.isoformat())
        if not dry:
            save(f, archives[repo])
    exp_file, ans_file = out / "experiments.json", out / "answers.json"
    old_ex, old_ans = load(exp_file, []), load(ans_file, [])
    since = (now - timedelta(days=config.get("look_back_days", 30))).strftime("%Y-%m-%dT%H:%M:%SZ")
    known, found = {e["url"] for e in old_ex}, []
    seen_ans, answers = {a["url"] for a in old_ans}, list(old_ans)
    for repo in config["repos"]:
        try:
            found += find_front_doors(gh, repo, config["front_doors"], known, since)
        except urllib.error.HTTPError as e:
            print(f"{repo}: couldn't list pull requests ({e.code})", file=sys.stderr)
        if repo not in config.get("asks", []):
            continue
        try:
            comments = gh.pages(f"/repos/{repo}/issues/comments?sort=created&direction=asc&since={since}", limit=10)
            urls = {c["issue_url"] for c in comments if ASK_MARK in (c.get("body") or "") and c["user"]["login"] == ASKER}
            authors = {u: gh.get(u.replace(API, ""), gh.token)["user"]["login"] for u in urls}
            for a in find_answers(comments, authors):
                if a["url"] not in seen_ans:
                    answers.append(dict(a, repo=repo))
        except urllib.error.HTTPError as e:
            print(f"{repo}: couldn't read comments ({e.code})", file=sys.stderr)
    experiments = update_experiments(old_ex, found, archives, today)
    answers.sort(key=lambda a: (a["at"], a["url"]))
    week = summarize(archives, status, experiments, answers, today)
    if dry:
        print(json.dumps(week, indent=1, ensure_ascii=False))
    else:
        save(exp_file, experiments)
        save(ans_file, answers)
        save(out / "week.json", week)
    for repo, st in status.items():
        print(f"{repo}: {st}", file=sys.stderr)
    return 0 if dry or len(status) < len(config["repos"]) else 1


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    gh = GitHub(traffic_token=os.environ.get("INSIGHTS_TOKEN") or os.environ.get("WATCHDOG_TOKEN"),
                token=os.environ.get("GITHUB_TOKEN"))
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    return run(Path(argv[1]), gh, config, datetime.now(timezone.utc), dry="--dry-run" in argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv))

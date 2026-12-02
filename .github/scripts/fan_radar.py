"""Weekly fan radar: who starred or followed, and when.

GitHub only keeps star dates; it doesn't say when someone followed. So once a week
this saves a snapshot to fans/history.json:

- every public repo's stargazers, with the date each one starred
- the follower list, with the first week each follower was seen here
- DEV posts with their publish date and reactions, so a jump in stars can be lined
  up with the post that probably caused it

It also writes fans/WEEK.md: new stars per repo and new followers in the last 7
days. Only logins and dates, all already public on GitHub. The "who are they" part
is done privately in CH's Monday digest, not here. No AI, no API key, standard
library only. Run it by hand with --dry-run to print WEEK.md without saving.
"""
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

OWNER = "connabyss"
API = "https://api.github.com"
OUT = Path(__file__).resolve().parents[2] / "fans"
STAR_JSON = "application/vnd.github.star+json"  # adds starred_at to each stargazer


def fetch(url, accept="application/vnd.github+json", opener=urllib.request.urlopen):
    """GET JSON. The Actions token only covers this repo, so GitHub answers 403 for
    other repos' stargazers. Those lists are public, so retry once without the token."""
    token = os.environ.get("GITHUB_TOKEN") if url.startswith(API) else None
    for use_token in ([True, False] if token else [False]):
        req = urllib.request.Request(url, headers={"User-Agent": "fan-radar", "Accept": accept})
        if use_token:
            req.add_header("Authorization", "Bearer " + token)
        try:
            with opener(req, timeout=30) as r:
                return json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            if not (use_token and e.code in (401, 403)):
                raise


def pages(url, fetch=fetch, accept="application/vnd.github+json"):
    """Every item from a paged GitHub list (100 a page, stops at the first short page)."""
    out, page = [], 1
    while True:
        sep = "&" if "?" in url else "?"
        batch = fetch(f"{url}{sep}per_page=100&page={page}", accept)
        out += batch
        if len(batch) < 100:
            return out
        page += 1


def snapshot(fetch=fetch, now=None):
    """Read the live numbers: {repo: [{login, at}]}, follower logins, DEV posts."""
    repos = [r for r in pages(f"{API}/users/{OWNER}/repos?type=owner", fetch)
             if not r.get("fork") and not r.get("private")]
    stars = {}
    for r in repos:
        if r.get("stargazers_count", 0) == 0:
            continue
        try:
            got = pages(f"{API}/repos/{OWNER}/{r['name']}/stargazers", fetch, STAR_JSON)
        except urllib.error.HTTPError as e:  # one bad repo shouldn't sink the whole week
            body = e.read().decode("utf-8", "replace")[:200] if e.fp else ""
            print(f"stars for {r['name']}: couldn't read (HTTP {e.code}) {body}", file=sys.stderr)
            stars[r["name"]] = None
            continue
        stars[r["name"]] = sorted(({"login": s["user"]["login"], "at": s["starred_at"]} for s in got),
                                  key=lambda s: s["at"])
    followers = sorted(u["login"] for u in pages(f"{API}/users/{OWNER}/followers", fetch))
    try:
        posts = [{"title": p["title"], "url": p["url"], "at": p["published_at"],
                  "reactions": p.get("public_reactions_count", 0)}
                 for p in fetch(f"https://dev.to/api/articles?username={OWNER}&per_page=30")]
    except Exception as e:  # DEV being down shouldn't lose the GitHub numbers
        print(f"DEV posts: couldn't check ({e})", file=sys.stderr)
        posts = None
    return stars, followers, posts


def merge(history, stars, followers, posts, now):
    """Fold a snapshot into the saved history. Followers keep the date first seen;
    ones who left move to `unfollowed` with the date they were last missing."""
    today = now.strftime("%Y-%m-%d")
    seen = dict(history.get("followers", {}))
    gone = dict(history.get("unfollowed", {}))
    for login in followers:
        seen.setdefault(login, today)
        gone.pop(login, None)
    for login in list(seen):
        if login not in followers:
            gone[login] = today
            del seen[login]
    old_stars = history.get("stars", {})
    missed = sorted(k for k, v in stars.items() if v is None)
    stars = {k: (old_stars.get(k, []) if v is None else v) for k, v in stars.items()}
    out = {"checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "stars": stars, "missed": missed,
           "followers": dict(sorted(seen.items())), "unfollowed": dict(sorted(gone.items())),
           "posts": posts if posts is not None else history.get("posts", [])}
    out["first_run"] = history.get("first_run", today)
    return out


def week_report(history, now):
    """Plain summary of the last 7 days."""
    since = now - timedelta(days=7)
    cut = since.strftime("%Y-%m-%dT%H:%M:%SZ")
    day_cut = since.strftime("%Y-%m-%d")
    lines = [f"# Fan radar, week ending {now:%Y-%m-%d}", ""]
    total = sum(len(v) for v in history["stars"].values())
    lines.append(f"Stars on all repos: {total}. Followers: {len(history['followers'])}.")
    if history.get("missed"):
        lines.append(f"Couldn't read stars this week for: {', '.join(history['missed'])} (kept last week's).")
    lines += ["", "## New stars"]
    new_any = False
    for repo, people in sorted(history["stars"].items()):
        fresh = [s for s in people if s["at"] >= cut]
        if fresh:
            new_any = True
            names = ", ".join(f"{s['login']} ({s['at'][:10]})" for s in fresh)
            lines.append(f"- {repo}: +{len(fresh)} ({names})")
    if not new_any:
        lines.append("- none")
    lines += ["", "## New followers"]
    if history["first_run"] >= day_cut:
        lines.append("- first week of tracking: everyone counts as seen today, so no list yet")
    else:
        fresh = [u for u, d in history["followers"].items() if d >= day_cut]
        lines.append("- " + (", ".join(fresh) if fresh else "none"))
        left = [u for u, d in history["unfollowed"].items() if d >= day_cut]
        if left:
            lines.append(f"- unfollowed: {', '.join(left)}")
    lines += ["", "## DEV posts this week"]
    recent = [p for p in history["posts"] if p["at"] >= cut]
    lines += [f"- {p['at'][:10]} {p['title']} ({p['reactions']} reactions) {p['url']}" for p in recent] or ["- none"]
    return "\n".join(lines) + "\n"


def main(argv):
    now = datetime.now(timezone.utc)
    path = OUT / "history.json"
    history = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    history = merge(history, *snapshot(), now)
    report = week_report(history, now)
    print(report)
    if "--dry-run" in argv:
        return 0
    OUT.mkdir(exist_ok=True)
    path.write_text(json.dumps(history, indent=1) + "\n", encoding="utf-8")
    (OUT / "WEEK.md").write_text(report, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

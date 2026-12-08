"""Weekly fan radar: stars, followers and DEV posts over time.

GitHub doesn't say when someone followed, and won't list stargazers to an Action.
So once a week this saves a snapshot to fans/history.json:

- every public repo's star count (who starred, with dates, needs a signed-in
  account, so the digest pulls that part; a free Action's token gets 401/403)
- the follower list, with the first week each follower was seen here
- DEV posts with their publish date and reactions, so a jump in stars can be lined
  up with the post that probably caused it

It also writes fans/WEEK.md: star changes per repo and new followers in the last
7 days. Only logins and dates, all already public on GitHub. The "who are they" part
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


def fetch(url, accept="application/vnd.github+json", opener=urllib.request.urlopen):
    """GET JSON. If GitHub refuses the Actions token (401/403) on a public list,
    retry once without it."""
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


def snapshot(fetch=fetch):
    """Read the live numbers: {repo: star count}, follower logins, DEV posts."""
    repos = [r for r in pages(f"{API}/users/{OWNER}/repos?type=owner", fetch)
             if not r.get("fork") and not r.get("private")]
    stars = {r["name"]: r.get("stargazers_count", 0) for r in repos if r.get("stargazers_count", 0)}
    followers = sorted(u["login"] for u in pages(f"{API}/users/{OWNER}/followers", fetch))
    try:
        posts = [{"title": p["title"], "url": p["url"], "at": p["published_at"],
                  "reactions": p.get("public_reactions_count", 0)}
                 for p in fetch(f"https://dev.to/api/articles?username={OWNER}&per_page=30")]
    except Exception as e:  # DEV being down shouldn't lose the GitHub numbers
        print(f"DEV posts: couldn't check ({e})", file=sys.stderr)
        posts = None
    return dict(sorted(stars.items())), followers, posts


def merge(history, stars, followers, posts, now):
    """Fold a snapshot into the saved history. Star counts are kept per week; followers
    keep the date first seen, and ones who left move to `unfollowed`."""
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
    weeks = dict(history.get("star_weeks", {}))
    weeks[today] = stars
    return {"checked_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "first_run": history.get("first_run", today),
            "star_weeks": weeks, "followers": dict(sorted(seen.items())),
            "unfollowed": dict(sorted(gone.items())),
            "posts": posts if posts is not None else history.get("posts", [])}


def week_report(history, now):
    """Plain summary: star changes since the last snapshot, followers and posts of the last 7 days."""
    cut = (now - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")
    day_cut = cut[:10]
    dates = sorted(history["star_weeks"])
    stars = history["star_weeks"][dates[-1]]
    before = history["star_weeks"][dates[-2]] if len(dates) > 1 else None
    lines = [f"# Fan radar, week ending {now:%Y-%m-%d}", "",
             f"Stars on all repos: {sum(stars.values())}. Followers: {len(history['followers'])}.",
             "", "## Star changes"]
    if before is None:
        lines.append("- first week of tracking: counts saved, changes start next week")
    else:
        moved = [f"- {r}: {before.get(r, 0)} -> {n} ({n - before.get(r, 0):+d})"
                 for r, n in stars.items() if n != before.get(r, 0)]
        moved += [f"- {r}: {n} -> 0 ({-n:+d})" for r, n in before.items() if r not in stars]
        lines += moved or ["- none"]
    lines += ["", "## New followers"]
    if history["first_run"] >= f"{now:%Y-%m-%d}":
        lines.append("- first week of tracking: everyone counts as seen today, so no list yet")
    else:
        # everyone seen on the first run was already there, so only later dates are new
        fresh = [u for u, d in history["followers"].items() if d >= day_cut and d > history["first_run"]]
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

"""Gathers what the profile wall shows and writes it as wall.json for paint.py, and saves the Past Forever sign
picture next to it when its workflow has painted one.

    python data.py wall.json sign.jpg

- merged / projects: pull requests merged into other people's projects, counted the same way as refresh.py.
- shifts: the newest commits on main in the three project repos, as rows on a time card (New York time).
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import refresh  # noqa: E402

REPOS = {"bite": "BITE", "past-forever": "PF", "trawl": "TRAWL"}
SIGN = "https://raw.githubusercontent.com/connabyss/past-forever/sign/sign.jpg"
NY = ZoneInfo("America/New_York")
WHAT_MAX = 42  # two lines on the card


def short(subject):
    """'docs(examples): add sevenths, 1/7 through 6/7 side by side (#104)' -> 'add sevenths, 1/7 through 6/7 side…'"""
    s = re.sub(r"^\w+(\([^)]*\))?!?: ", "", subject.split("\n")[0])
    s = re.sub(r"\s*\(#\d+\)$", "", s).strip()
    if len(s) <= WHAT_MAX:
        return s
    cut = s[:WHAT_MAX].rsplit(" ", 1)[0].rstrip(",;:-")
    return (cut if len(cut) >= 8 else s[:WHAT_MAX - 1]) + "…"


def shifts(commits, rows=6):
    """commits: [(repo, iso date, subject)]. Newest first; the same change landing in several repos is one row."""
    out = []
    for repo, when, subject in sorted(commits, key=lambda c: c[1], reverse=True):
        what = short(subject)
        if out and out[-1]["what"] == what:
            if REPOS[repo] not in out[-1]["where"].split("·"):
                out[-1]["where"] += "·" + REPOS[repo]
            continue
        t = datetime.fromisoformat(when.replace("Z", "+00:00")).astimezone(NY)
        out.append({"time": t.strftime("%H:%M"), "where": REPOS[repo], "what": what})
    return out[:rows]


def commits():
    found = []
    for repo in REPOS:
        url = f"https://api.github.com/repos/connabyss/{repo}/commits?per_page=8"
        for c in json.loads(refresh.fetch(url, token=True)):
            found.append((repo, c["commit"]["committer"]["date"], c["commit"]["message"]))
    return found


def main():
    out, sign_out = Path(sys.argv[1]), Path(sys.argv[2])
    prs = refresh.prs()
    data = {"merged": len(prs), "projects": len(refresh.by_project(prs)), "shifts": shifts(commits())}
    out.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    try:
        import urllib.request
        req = urllib.request.Request(SIGN, headers={"User-Agent": "profile-wall"})
        with urllib.request.urlopen(req, timeout=30) as r:
            sign_out.write_bytes(r.read())
    except OSError as err:
        print(f"No Past Forever sign yet ({err}); the wall goes up without it.")
    print(json.dumps(data))


if __name__ == "__main__":
    main()

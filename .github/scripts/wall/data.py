"""Gathers the numbers the profile picture shows and writes them as wall.json for ../sun/paint.py.

    python data.py wall.json

- merged / projects: pull requests merged into other people's projects, counted the same way as refresh.py.
- pf: Past Forever's sign numbers, from the stats.json its sign workflow publishes (left out if it can't be read).
- shift: the night shift, last 24 hours (shift() below): robots on the crew, robot runs, pull requests merged on
  my repos and how many a robot merged, loops thrown at Past Forever's Siege, and the Trawl a(13) hunt. Read from the
  Machine Room's live.json and room.json, the Siege log and a GitHub search. Left out if the Machine Room can't be read.
- oeis_terms: the terms Trawl's searches added to the OEIS, read live from oeis.org (refresh.oeis_found). If the OEIS
  can't be read, the number on the last wall stays up (it only ever changes when a new term is approved).
"""
import json
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import refresh  # noqa: E402

SIGN_STATS = f"{refresh.RAW}/past-forever/sign/stats.json"
LAST_WALL = f"{refresh.RAW}/connabyss/wall/wall.json"
OEIS_TERMS = 3  # only if neither the OEIS nor the last wall can be read
ROOM = f"{refresh.RAW}/connabyss/room"
SIEGE_LOG = f"{refresh.RAW}/past-forever/siege/attacks.jsonl"
# Who counts as "a robot merged it": bots, never a person's account (a merge Claude makes through CH's account counts
# as CH's, so the robot number only ever undersells).
ROBOT_MERGERS = {"night-clerk-bite[bot]", "github-actions[bot]", "connabyss-bots[bot]", "dependabot[bot]"}
HELD = ("held", "held (one check)", "unchecked", "no claim")  # Siege verdicts that mean "it didn't get through"


def oeis_terms():
    try:
        return refresh.oeis_found()
    except (OSError, ValueError, KeyError) as err:
        print(f"Couldn't read the OEIS ({err}); keeping the last wall's number.")
    try:
        return int(json.loads(refresh.fetch(LAST_WALL))["oeis_terms"])
    except (OSError, ValueError, KeyError):
        return OEIS_TERMS


def shift(live_text, room_text, merges, attacks_text):
    """The night shift's last 24 hours, from the Machine Room's own window (live.json "from" .. "at").
    merges = [{"number", "repo", "by"}] from shift_merges(); attacks_text = the Siege log, one JSON line per loop."""
    live = json.loads(live_text)
    since, at = live["from"], live["at"]
    out = {"since": since, "at": at, "runs": live["count"]["runs"], "failed": live["count"]["failed"],
           "merged": len(merges), "repos": len({m["repo"] for m in merges}),
           "by_robots": sum(1 for m in merges if m["by"] in ROBOT_MERGERS)}
    if room_text:
        out["robots"] = len(json.loads(room_text)["robots"])
    if attacks_text is not None:
        start = datetime.strptime(since, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)
        recent = []
        for line in attacks_text.splitlines():
            if not line.strip():
                continue
            a = json.loads(line)
            when = datetime.fromisoformat(a["at"].replace("Z", "+00:00"))
            if when >= start:
                recent.append(a)
        stats = (live.get("siege") or {}).get("stats") or {}
        out["siege"] = {"loops": len(recent), "flagged": sum(1 for a in recent if a.get("verdict") not in HELD),
                        "outside": sum(1 for a in recent if a.get("who") != "the-house"),
                        "days": stats.get("days")}
    hunt = live.get("hunt") or {}
    if hunt.get("cleared_to") and live.get("hunt_issue"):
        out["hunt"] = {"cleared_to": hunt["cleared_to"], "issue": live["hunt_issue"], "state": hunt.get("state"),
                       "done": round(100 * hunt["chunks_done"] / hunt["chunks"]) if hunt.get("chunks") else None,
                       "workers": hunt.get("workers")}
    return out


def shift_merges(since, at):
    """Pull requests merged on my public repos in the window, and who pressed merge (the search leaves that out)."""
    url = ("https://api.github.com/search/issues?"
           + urllib.parse.urlencode({"q": refresh.merged_query(since, at), "per_page": 100}))
    out = []
    for item in json.loads(refresh.fetch(url, token=True))["items"]:
        repo = item["repository_url"].split("/repos/", 1)[1]
        pr = json.loads(refresh.fetch(f"https://api.github.com/repos/{repo}/pulls/{item['number']}", token=True))
        out.append({"repo": repo, "number": item["number"], "by": (pr.get("merged_by") or {}).get("login", "")})
    return out


def last_shift():
    """The last wall's shift numbers, so a bad hour repaints yesterday's report instead of dropping it."""
    try:
        return json.loads(refresh.fetch(LAST_WALL)).get("shift")
    except (OSError, ValueError):
        return None


def gather_shift():
    try:
        live_text = refresh.fetch(f"{ROOM}/live.json")
    except OSError as err:
        print(f"No Machine Room numbers ({err}); the shift report keeps its last numbers.")
        return last_shift()
    def quiet(url):
        try:
            return refresh.fetch(url)
        except OSError as err:
            print(f"Couldn't read {url} ({err}); that part is left out.")
            return None
    live = json.loads(live_text)
    try:
        merges = shift_merges(live["from"], live["at"])
    except (OSError, ValueError, KeyError) as err:
        print(f"Couldn't search merged pull requests ({err}); the shift report keeps its last numbers.")
        return last_shift()
    return shift(live_text, quiet(f"{ROOM}/room.json"), merges, quiet(SIEGE_LOG))


def gather(prs, sign_text, oeis=OEIS_TERMS, shift_data=None):
    data = {"merged": len(prs), "projects": len(refresh.by_project(prs)), "oeis_terms": oeis}
    if sign_text:
        data["pf"] = json.loads(sign_text)
    if shift_data:
        data["shift"] = shift_data
    return data


def main():
    try:
        sign_text = refresh.fetch(SIGN_STATS)
    except OSError as err:
        print(f"No Past Forever sign numbers ({err}); the wall goes up without the sign.")
        sign_text = None
    data = gather(refresh.prs(), sign_text, oeis_terms(), gather_shift())
    Path(sys.argv[1]).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(data))


if __name__ == "__main__":
    main()

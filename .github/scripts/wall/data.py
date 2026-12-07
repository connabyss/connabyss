"""Gathers the numbers the profile picture shows and writes them as wall.json for ../sun/paint.py.

    python data.py wall.json

- merged / projects: pull requests merged into other people's projects, counted the same way as refresh.py.
- pf: Past Forever's sign numbers, from the stats.json its sign workflow publishes (left out if it can't be read).
- oeis_terms: the terms Trawl's searches added to the OEIS, read live from oeis.org (refresh.oeis_found). If the OEIS
  can't be read, the number on the last wall stays up (it only ever changes when a new term is approved).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import refresh  # noqa: E402

SIGN_STATS = f"{refresh.RAW}/past-forever/sign/stats.json"
LAST_WALL = f"{refresh.RAW}/connabyss/wall/wall.json"
OEIS_TERMS = 3  # only if neither the OEIS nor the last wall can be read


def oeis_terms():
    try:
        return refresh.oeis_found()
    except (OSError, ValueError, KeyError) as err:
        print(f"Couldn't read the OEIS ({err}); keeping the last wall's number.")
    try:
        return int(json.loads(refresh.fetch(LAST_WALL))["oeis_terms"])
    except (OSError, ValueError, KeyError):
        return OEIS_TERMS


def gather(prs, sign_text, oeis=OEIS_TERMS):
    data = {"merged": len(prs), "projects": len(refresh.by_project(prs)), "oeis_terms": oeis}
    if sign_text:
        data["pf"] = json.loads(sign_text)
    return data


def main():
    try:
        sign_text = refresh.fetch(SIGN_STATS)
    except OSError as err:
        print(f"No Past Forever sign numbers ({err}); the wall goes up without the sign.")
        sign_text = None
    data = gather(refresh.prs(), sign_text, oeis_terms())
    Path(sys.argv[1]).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(data))


if __name__ == "__main__":
    main()

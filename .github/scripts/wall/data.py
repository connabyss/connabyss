"""Gathers the three numbers the profile wall shows and writes them as wall.json for paint.py.

    python data.py wall.json

- merged / projects: pull requests merged into other people's projects, counted the same way as refresh.py.
- pf: Past Forever's sign numbers, from the stats.json its sign workflow publishes (left out if it can't be read).
- oeis_terms: the terms Trawl's searches added to OEIS A343507 (a(10) to a(12)); changes only by hand.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import refresh  # noqa: E402

SIGN_STATS = f"{refresh.RAW}/past-forever/sign/stats.json"
OEIS_TERMS = 3


def gather(prs, sign_text):
    data = {"merged": len(prs), "projects": len(refresh.by_project(prs)), "oeis_terms": OEIS_TERMS}
    if sign_text:
        data["pf"] = json.loads(sign_text)
    return data


def main():
    try:
        sign_text = refresh.fetch(SIGN_STATS)
    except OSError as err:
        print(f"No Past Forever sign numbers ({err}); the wall goes up without the sign.")
        sign_text = None
    data = gather(refresh.prs(), sign_text)
    Path(sys.argv[1]).write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(data))


if __name__ == "__main__":
    main()

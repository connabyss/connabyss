"""Refresh the parts of the profile that change on their own.

Each part lives between two markers, like <!-- auto:sponsors --> and <!-- /auto:sponsors -->.
Only the text between them is rewritten. If a source can't be read, that part is left as it was.
"""
import json
import os
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = "https://raw.githubusercontent.com/connabyss"


def fetch(url, token=False):
    req = urllib.request.Request(url, headers={"User-Agent": "profile-refresh"})
    if token and os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


def bite_version(data):
    v = json.loads(data)["info"]["version"]
    return f"[v{v} on PyPI](https://pypi.org/project/bite-check/)"


def sponsors(text):
    """Monthly sponsors listed in Bite's README go on this page too (the $10 tier promises it)."""
    m = re.search(r"^Monthly sponsors:(.*)$", text, re.M)
    if not m:
        raise ValueError("no 'Monthly sponsors:' line")
    names = m.group(1).strip()
    link = "https://github.com/sponsors/connabyss"
    if not names or "none yet" in names.lower():
        return ""  # nothing to thank yet; the Bite section already links Sponsor
    return f"Bite is kept going by {names.rstrip('.')}. Thank you. [Sponsor it]({link})."


def latest_post(data):
    """The newest DEV post, so the profile always points at it."""
    posts = json.loads(data)
    if not posts:
        raise ValueError("no DEV posts found")
    return f"Latest post: [{posts[0]['title']}]({posts[0]['url']})"


# A friendlier name where the bare repo name says too little.
NAMES = {"west": "Zephyr west", "teamai-cli": "Tencent teamai-cli", "h2": "h2 (HTTP/2)"}


def merged_prs(pages):
    """Every pull request merged into someone else's project, newest first (awesome-lists left out)."""
    items = [i for page in pages for i in json.loads(page)["items"]]
    prs = []
    for item in items:
        repo = item["repository_url"].split("/repos/", 1)[1]
        if "awesome" in repo.lower():
            continue
        title = re.sub(r"^\w+(\([^)]*\))?!?: ", "", item["title"])  # drop "fix(x): "
        prs.append({"repo": repo, "name": NAMES.get(repo.split("/")[1], repo.split("/")[1]),
                    "number": item["number"], "url": item["html_url"], "closed": item["closed_at"],
                    "title": title[:1].upper() + title[1:]})
    if not prs:
        raise ValueError("no merged pull requests found")
    return sorted(prs, key=lambda pr: pr["closed"], reverse=True)


def by_project(prs):
    """Group pull requests by project, the project with the newest merge first."""
    groups = {}
    for pr in prs:  # already newest first, and dicts keep insertion order
        groups.setdefault(pr["repo"], []).append(pr)
    return list(groups.values())


def merged_wall(prs, names=5):
    """The profile's short version: the count, the newest few projects by name, and one link to the full list."""
    groups = by_project(prs)
    shown = ", ".join(g[0]["name"] for g in groups[:names])
    more = f" and {len(groups) - names} more" if len(groups) > names else ""
    return (f"**{len(prs)} pull requests merged into {len(groups)} other projects**: {shown}{more}. "
            f"[Every one, with what it fixed](CONTRIBUTIONS.md)")


def sign_line(data):
    """One plain line about Past Forever's sign, read from the stats its sign workflow publishes."""
    s = json.loads(data)
    dare = "[Try to break it](https://github.com/connabyss/past-forever/blob/main/BREAK_IT.md)"
    if s.get("days") is None:
        return f"Nobody has broken Past Forever yet. {dare}."
    days = "1 day" if s["days"] == 1 else f"{s['days']} days"
    times = "once" if s["count"] == 1 else f"{s['count']} times"
    return f"Past Forever has gone {days} without anyone breaking it, and has been broken {times} in all. {dare}."


# OEIS terms Trawl's searches found: the sequence and the first index that was ours. a(10) onward of A343507 came
# from Trawl (OEIS edit approved 2026-11-15). Read live from the OEIS, so a new approved term shows up by itself.
OEIS_FINDS = {"A343507": 10}
WORDS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"]


def oeis_url(anum):
    return f"https://oeis.org/search?q=id:{anum}&fmt=json"


def oeis_terms(anum, first, data):
    """How many terms from a(first) on are in the OEIS entry right now."""
    results = json.loads(data)
    if isinstance(results, dict):  # older answer shape: {"results": [...]}
        results = results.get("results") or []
    entry = next((r for r in results if f"A{r['number']:06d}" == anum), None)
    if entry is None:
        raise ValueError(f"{anum} not found on the OEIS")
    terms = [x for x in entry["data"].split(",") if x.strip()]
    offset = int(str(entry.get("offset", "1")).split(",")[0])
    count = len(terms) - (first - offset)
    if count < 1:
        raise ValueError(f"{anum} has no terms from a({first}) on")
    return count


_oeis = None


def oeis_found():
    """All the OEIS terms Trawl found, read live (cached for one run)."""
    global _oeis
    if _oeis is None:
        _oeis = sum(oeis_terms(a, first, fetch(oeis_url(a))) for a, first in OEIS_FINDS.items())
    return _oeis


def oeis_line(count):
    word = WORDS[count] if count < len(WORDS) else str(count)
    terms = "term" if count == 1 else "terms"
    links = ", ".join(f"[OEIS {a}](https://oeis.org/{a})" for a in OEIS_FINDS)
    return (f"**[Trawl](https://github.com/connabyss/trawl)** is a stack language for hunting patterns in the integers. "
            f"Its searches found {word} new {terms} of {links}.")


WALL_URL = "https://raw.githubusercontent.com/connabyss/connabyss/wall/wall.jpg"
WALL_ALT = ("A machine room wall with three numbers on it, repainted by GitHub Actions: pull requests merged "
            "into other people's projects, the days since anyone broke Past Forever, and the new OEIS terms Trawl found. "
            "The same numbers are written out below.")


def wall_img(data):
    """The wall picture's tag. GitHub's phone app keeps a picture by its address, so the address carries the numbers
    (?v=47-25-16-3): when a number changes, the address changes and the app fetches the new picture."""
    d = json.loads(data)
    days = (d.get("pf") or {}).get("days")
    v = f"{d['merged']}-{d['projects']}-{'x' if days is None else days}-{d['oeis_terms']}"
    return f'<p align="center"><img src="{WALL_URL}?v={v}" width="100%" alt="{WALL_ALT}"></p>'


def merged_list(prs):
    """The full list on CONTRIBUTIONS.md: every merged pull request with its title, by project."""
    lines = []
    for g in by_project(prs):
        lines.append(f"- **{g[0]['name']}**")
        lines += [f"  - {pr['title']} ([#{pr['number']}]({pr['url']}))" for pr in g]
    return "\n".join(lines)


def search_pages():
    """All pages of the search, 100 at a time (the search API stops at 1,000)."""
    q = "author:connabyss is:pr is:merged -user:connabyss"
    pages = []
    for page in range(1, 11):
        url = ("https://api.github.com/search/issues?"
               + urllib.parse.urlencode({"q": q, "sort": "updated", "order": "desc",
                                         "per_page": 100, "page": page}))
        data = fetch(url, token=True)
        pages.append(data)
        if len(json.loads(data)["items"]) < 100:
            break
    return pages


_prs = None


def prs():
    global _prs
    if _prs is None:
        _prs = merged_prs(search_pages())
    return _prs


PARTS = {
    "latest-post": ("README.md", lambda: latest_post(fetch("https://dev.to/api/articles?username=connabyss&per_page=1"))),
    "bite-version": ("README.md", lambda: bite_version(fetch("https://pypi.org/pypi/bite-check/json"))),
    "sponsors": ("README.md", lambda: sponsors(fetch(f"{RAW}/bite/main/README.md"))),
    "merged-wall": ("README.md", lambda: merged_wall(prs())),
    "sign-line": ("README.md", lambda: sign_line(fetch(f"{RAW}/past-forever/sign/stats.json"))),
    "merged-all": ("CONTRIBUTIONS.md", lambda: merged_list(prs())),
    "oeis-line": ("README.md", lambda: oeis_line(oeis_found())),
    "wall-img": ("README.md", lambda: wall_img(fetch(f"{RAW}/connabyss/wall/wall.json"))),
}


def replace(text, name, body):
    pattern = re.compile(rf"(<!-- auto:{name} -->\n).*?(<!-- /auto:{name} -->)", re.S)
    if not pattern.search(text):
        raise ValueError(f"markers for {name} not found")
    return pattern.sub(lambda m: m.group(1) + body + "\n" + m.group(2), text)


def main():
    failed = False
    for name, (file, make) in PARTS.items():
        path = ROOT / file
        try:
            body = make()
            text = path.read_text(encoding="utf-8")
            new = replace(text, name, body)
        except Exception as e:  # leave that part as it was
            print(f"{name}: skipped ({e})")
            failed = True
            continue
        if new != text:
            path.write_text(new, encoding="utf-8")
            print(f"{name}: updated")
        else:
            print(f"{name}: no change")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())

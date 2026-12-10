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


def sponsors(text):
    """Monthly sponsors listed in Bite's README go on this page too (the $10 tier promises it)."""
    m = re.search(r"^Monthly sponsors:(.*)$", text, re.M)
    if not m:
        raise ValueError("no 'Monthly sponsors:' line")
    names = m.group(1).strip()
    link = "https://github.com/sponsors/connabyss"
    if not names or "none yet" in names.lower():
        return ""  # nothing to thank yet
    return f"Bite is kept going by {names.rstrip('.')}. Thank you. [Sponsor it]({link})."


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


# OEIS terms Trawl's searches found: the sequence and the first index that was ours. a(10) onward of A343507 came
# from Trawl (OEIS edit approved 2026-11-15). Read live from the OEIS, so a new approved term shows up by itself.
OEIS_FINDS = {"A343507": 10}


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


SUN = "https://raw.githubusercontent.com/connabyss/connabyss/wall"
SUN_ALT = ("Black sun, a picture repainted every hour from real numbers: a black sun rising over a green grid, "
           "small lights for merged pull requests, stars for new OEIS terms, and a floor of digits. "
           "What each part means is written right under it.")
PF = "https://github.com/connabyss/past-forever"


def sun_numbers(data):
    d = json.loads(data)
    return d["merged"], d["projects"], (d.get("pf") or {}).get("days"), d["oeis_terms"]


def sun_img(data):
    """The picture's tag, on one line (GitHub breaks a <picture> split over lines). Phones get the tall version.
    GitHub's phone app keeps a picture by its address, so the address carries the numbers (?v=47-25-16-3): when a
    number changes, the address changes and the app fetches the new picture."""
    merged, projects, days, terms = sun_numbers(data)
    v = f"{merged}-{projects}-{'x' if days is None else days}-{terms}"
    return (f'<picture><source media="(max-width: 600px)" srcset="{SUN}/sun-phone.png?v={v}">'
            f'<img src="{SUN}/sun.png?v={v}" width="100%" alt="{SUN_ALT}"></picture>')


def sun_caption(data):
    """One small line right under the picture saying what it shows (the numbers are in the picture)."""
    sun_numbers(data)  # same input as the picture; fails the same way if wall.json is broken
    return ("<sub>Repainted hourly: the sun rises each day nobody breaks Past Forever, each light is a merged pull "
            "request, each star is a new OEIS term.</sub>")


def merged_line(prs, names=5):
    """The upstream count, up top: how many pull requests, into how many projects, the newest few by name."""
    groups = by_project(prs)
    shown = ", ".join(g[0]["name"] for g in groups[:names])
    more = f" and {len(groups) - names} more" if len(groups) > names else ""
    return (f"**{len(prs)} pull requests merged into {len(groups)} other people's projects**: {shown}{more}. "
            f"[Every one, with what it fixed](CONTRIBUTIONS.md)")


SHIFT_REPOS = ("connabyss/bite", "connabyss/trawl", "connabyss/past-forever")
ROBOT_MERGERS = {"night-clerk-bite[bot]", "github-actions[bot]", "connabyss-bots[bot]"}
HIRE = "https://github.com/connabyss/night-shift"


def fmt_big(n):
    """16610709825264 -> "16.6 trillion"; small numbers with commas."""
    for size, word in ((10**12, "trillion"), (10**9, "billion"), (10**6, "million")):
        if n >= size:
            return f"{n / size:.1f} {word}"
    return f"{n:,}"


def shift_line(live, merges):
    """Last 24 hours of the robot crew, one line, every number linked to its receipt. live = the Machine Room's
    live.json; merges = pull requests merged in the window on SHIFT_REPOS, as {"repo", "number", "url", "by"}.
    "$0" is robot wages only (Actions on public repos, a local model on my PC), never the whole operation."""
    data = json.loads(live)
    count = data["count"]
    parts = [f"[{count['runs']:,} runs](https://connabyss.github.io/room/)"
             + (f" ({count['failed']} failed)" if count["failed"] else "")]
    robots = [m for m in merges if m["by"] in ROBOT_MERGERS]
    if merges:
        line = f"{len(merges)} pull request{'s' if len(merges) != 1 else ''} merged"
        if robots:
            links = ", ".join(f"[{m['repo'].split('/')[1]} {m['number']}]({m['url']})" for m in robots[:3])
            line += f", {len(robots)} by robots with no human ({links}{', ...' if len(robots) > 3 else ''})"
        parts.append(line)
    hunt = data.get("hunt") or {}
    if hunt.get("cleared_to") and data.get("hunt_issue"):
        parts.append(f"[a(13) hunt cleared to {fmt_big(hunt['cleared_to'])}]"
                     f"(https://github.com/connabyss/trawl/issues/{data['hunt_issue']})")
    parts.append("$0 in robot wages")
    return (f"🌙 **The night shift, last 24 hours:** {' · '.join(parts)}. "
            f"**[Hire the night shift for your repo →]({HIRE})**")


def shift_merges():
    """Pull requests merged in the last 24 hours on SHIFT_REPOS, and who merged each (the list leaves that out)."""
    from datetime import datetime, timedelta, timezone
    since = (datetime.now(timezone.utc) - timedelta(hours=24)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = []
    for repo in SHIFT_REPOS:
        url = f"https://api.github.com/repos/{repo}/pulls?state=closed&sort=updated&direction=desc&per_page=50"
        for p in json.loads(fetch(url, token=True)):
            if p.get("merged_at") and p["merged_at"] >= since:
                full = json.loads(fetch(p["url"], token=True))
                out.append({"repo": repo, "number": p["number"], "url": p["html_url"],
                            "by": (full.get("merged_by") or {}).get("login", "")})
    return out


CARDS = [  # (picture name, where the card goes, alt text); {streak} is filled in live
    ("bite", "https://github.com/connabyss/bite",
     "Bite: did your fix really fix it? Two fixes from bite --demo, each taken back out: the tests fail without the "
     "no-negative-prices fix, and no test fails without the no-0.30000000000000004 fix. pip install bite-check."),
    ("pf", "https://connabyss.github.io/past-forever/",
     "Past Forever: start at x = 5, forever x = x × x gives …918212890625, and show x × x = x says yes (proved). "
     "4,311 random loops checked against plain arithmetic, 0 wrong. {streak} Try to break it in your browser."),
    ("trawl", "https://github.com/connabyss/trawl#where-it-came-from-erdős-problem-727",
     "Trawl: three new terms of OEIS A343507, a(10) = 19295451536, a(11) = 91328826321, a(12) = 1490709825264."),
]


def cards_img(data):
    """The three project cards, each linked to its own try-it page. Desktops see the three side by side (width 33%
    each) and phones see blank.png there; phones get the same three cards again, full width and one under another,
    each with its own link, which desktops see as a 1-pixel blank.png. Every card stays tappable on a phone (the old
    single stacked picture had no link). The ?v= carries the streak so phones fetch a fresh Past Forever card."""
    _, _, days, _ = sun_numbers(data)
    v = "x" if days is None else days
    streak = "Nobody has broken it yet." if days is None else f"Unbroken {days} day{'' if days == 1 else 's'}."
    phone = '<source media="(max-width: 600px)" srcset="{src}">'
    desk = "".join(
        f'<a href="{url}"><picture>{phone.format(src=f"{SUN}/blank.png")}'
        f'<img src="{SUN}/card-{key}.png?v={v}" width="33%" alt="{alt.format(streak=streak)}"></picture></a>'
        for key, url, alt in CARDS)
    stacked = "".join(
        f'<a href="{url}"><picture>{phone.format(src=f"{SUN}/card-{key}.png?v={v}")}'
        f'<img src="{SUN}/blank.png" width="100%" alt=""></picture></a>'
        for key, url, _ in CARDS)
    return desk + stacked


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


ART = "https://raw.githubusercontent.com/connabyss/connabyss/art"
ART_ALT = ("Black Sun currents: abstract light on dark green, an evolving painting of my bots' real GitHub activity. "
           "Every thread is one real automated run; every half hour the newest are laid on top while older days fade "
           "and wear away. White passed, pink failed. The way the threads flow comes from a genome of painting rules: "
           "failed runs mutate it, and every merged pull request from someone else adds a permanent gene. The key in "
           "the corner gives today's run count, failures, the generation and how many milestone genes still sleep. "
           "Opens the Machine Room, where each run links to its log.")


def art_img(data):
    """The profile art's tag, on one line. GitHub's phone app keeps a picture by its address, and the art keeps its
    file names, so the address carries the day (?v=2026-12-08): phones fetch a fresh picture at least once a day
    (once a phone had it cached, a fix to the picture never reached it)."""
    day = json.loads(data)["now"][:10]
    return (f'<a href="https://connabyss.github.io/room/"><picture><source media="(max-width: 600px)" '
            f'srcset="{ART}/art-phone.png?v={day}"><img src="{ART}/art.png?v={day}" width="100%" alt="{ART_ALT}">'
            f'</picture></a>')


WALL_JSON = f"{RAW}/connabyss/wall/wall.json"
PARTS = {
    "art-img": ("README.md", lambda: art_img(fetch(f"{ART}/art.json"))),
    "cards-img": ("README.md", lambda: cards_img(fetch(WALL_JSON))),
    "merged-line": ("README.md", lambda: merged_line(prs())),
    "shift-line": ("README.md", lambda: shift_line(fetch(f"{RAW}/connabyss/room/live.json"), shift_merges())),
    "sponsors": ("README.md", lambda: sponsors(fetch(f"{RAW}/bite/main/README.md"))),
    "merged-all": ("CONTRIBUTIONS.md", lambda: merged_list(prs())),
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

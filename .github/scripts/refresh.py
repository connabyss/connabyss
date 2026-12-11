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


ROOM_PAGE = "https://connabyss.github.io/room/"
HIRE = "https://github.com/connabyss/night-shift"
SIEGE = "https://github.com/connabyss/past-forever/blob/main/siege/README.md"


def merged_query(since, at):
    """The GitHub search behind the "merged" tile (wall/data.py counts it, the tile links it): pull requests merged
    on my public repos inside the shift's window, so a visitor sees exactly the list the number counted."""
    return f"is:pr is:merged is:public user:connabyss merged:{since}..{at}"


def shift_head(data):
    """The line at the very top: one person, how many robots, what they cost. Each claim links to its receipt."""
    robots = json.loads(data)["shift"]["robots"]
    return (f"### One person. [{robots} robots]({ROOM_PAGE}). [$0 in robot wages](CREW.md).")


def shift_links(shift):
    """Where each tile's number can be checked."""
    q = urllib.parse.quote(merged_query(shift["since"], shift["at"]))
    links = {"runs": ROOM_PAGE, "merged": f"https://github.com/search?type=pullrequests&q={q}", "siege": SIEGE}
    if shift.get("hunt"):
        links["hunt"] = f"https://github.com/connabyss/trawl/issues/{shift['hunt']['issue']}"
    return links


def shift_keys(shift):
    """Which tiles the painter drew, in order (sun/paint.py shift_tiles leaves out the same parts)."""
    keys = ["runs", "merged"]
    siege = shift.get("siege")
    if siege is not None and (siege["loops"] or siege.get("days") is not None):
        keys.append("siege")
    if shift.get("hunt"):
        keys.append("hunt")
    return keys


def shift_alt(key, s):
    """What a tile says, for screen readers."""
    if key == "runs":
        return f"{s['runs']:,} robot runs in the last 24 hours, {s['failed']} failed. Opens the Machine Room."
    if key == "merged":
        robots = f", {s['by_robots']} merged by a robot" if s.get("by_robots") else ""
        return f"{s['merged']} pull requests merged on my public repos in the last 24 hours{robots}. Opens the list."
    if key == "siege":
        g = s["siege"]
        if not g["loops"]:
            return f"Past Forever unbroken {g['days']} days, no tries to break it in the last 24 hours. Opens the break-it game."
        return (f"{g['loops']} tries to break Past Forever (make it give a wrong answer) in the last 24 hours, "
                f"{g['flagged']} flagged for a look. Opens the break-it game.")
    return (f"The hunt for the 13th term of OEIS A343507 has cleared every number up to {s['hunt']['cleared_to']:,}. "
            "Opens its live status.")


def utc_time(stamp):
    """2026-12-10T23:13:12Z -> "23:13 UTC": one clock for readers everywhere (CH 12-11)."""
    return f"{stamp[11:16]} UTC"


def et_hour(stamp):
    """2026-12-10T23:13:12Z -> "6 PM ET" (US Eastern, daylight time included)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    t = datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=ZoneInfo("UTC"))
    t = t.astimezone(ZoneInfo("America/New_York"))
    return f"{t.hour % 12 or 12} {'AM' if t.hour < 12 else 'PM'} ET"


def is_public(url):
    """True once a repo can be opened by a stranger (a private repo answers 404 even with this token)."""
    try:
        return not json.loads(fetch(url.replace("https://github.com/", "https://api.github.com/repos/"),
                                    token=True)).get("private", True)
    except (OSError, ValueError):
        return False


def shift_img(data, hire=False):
    """The shift report's tiles, one line, each tile linked to its receipt. Desktops see the tiles side by side,
    phones see bigger-type tiles two to a row (the cards' blank.png swap; two to a row also keeps the empty lines
    the hidden phone copies leave on a desktop to two). The small line explaining them sits right above them. The address carries
    the hour of the window's end, so GitHub's phone app fetches fresh tiles. Once the night shift kit is public,
    the small line also links to hiring it."""
    shift = json.loads(data)["shift"]
    keys = shift_keys(shift)
    links = shift_links(shift)
    v = shift["at"][:13]
    width = f"{100 // len(keys)}%"
    phone = '<source media="(max-width: 600px)" srcset="{src}">'
    desk = "".join(
        f'<a href="{links[k]}"><picture>{phone.format(src=f"{SUN}/blank.png")}'
        f'<img src="{SUN}/shift-{k}.png?v={v}" width="{width}" alt="{shift_alt(k, shift)}"></picture></a>'
        for k in keys)
    stacked = "".join(
        f'<a href="{links[k]}"><picture>{phone.format(src=f"{SUN}/shift-{k}-phone.png?v={v}")}'
        f'<img src="{SUN}/blank.png" width="50%" alt=""></picture></a>'
        for k in keys)
    note = (f"What my robots did in the last 24 hours, as of {utc_time(shift['at'])}. A GitHub Actions job redraws "
            "these tiles through the day; tap one to see where its number comes from.")
    if hire:
        note += f' <a href="{HIRE}">Hire the night shift for your repo →</a>'
    return f"<sub>{note}</sub>\n\n" + desk + stacked


ART = "https://raw.githubusercontent.com/connabyss/connabyss/art"
ART_ALT = ("A chart of my robots' last 24 hours, one row per project: the line shows how many automated runs started, "
           "pink dots are failures and gold diamonds are pull requests other people got merged. "
           "Opens the Machine Room, where each run links to its log.")

ART_CAPTION = ("<p><sub>A robot redraws this chart from the last 24 hours of real runs. "
               "<a href=\"https://connabyss.github.io/room/\">Every run, with its log →</a></sub></p>")


def art_img(data):
    """The profile art's tag, on one line, and the caption under it. GitHub's phone app keeps a picture by its address, so the address carries
    the hour the chart was drawn (?v=2026-12-08T18): every repaint a reader sees is a fresh picture, never a chart
    whose "now" is hours old."""
    art = json.loads(data)
    stamp = str(art.get("canvas_at") or art["now"])[:13].replace(" ", "T")
    return (f'<a href="https://connabyss.github.io/room/"><picture><source media="(max-width: 600px)" '
            f'srcset="{ART}/pen-phone.png?v={stamp}"><img src="{ART}/pen.png?v={stamp}" width="100%" alt="{ART_ALT}">'
            f'</picture></a>\n' + ART_CAPTION)


WALL_JSON = f"{RAW}/connabyss/wall/wall.json"


def own(branch, path):
    """A file this repo's robots just pushed, read through the API: the raw CDN can serve a copy up to 5 minutes old,
    and the heartbeat refreshes about a minute after the wall and the art push, so the tiles used to say "as of" one
    beat behind the chart (12-11: chart 06:44 UTC, tiles 06:15). Raw is the fallback with no token."""
    if not os.environ.get("GITHUB_TOKEN"):
        return fetch(f"{RAW}/connabyss/{branch}/{path}")
    req = urllib.request.Request(f"https://api.github.com/repos/connabyss/connabyss/contents/{path}?ref={branch}",
                                 headers={"User-Agent": "profile-refresh", "Accept": "application/vnd.github.raw",
                                          "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"]})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read().decode("utf-8")


PARTS = {
    "shift-head": ("README.md", lambda: shift_head(own("wall", "wall.json"))),
    "shift-img": ("README.md", lambda: shift_img(own("wall", "wall.json"), is_public(HIRE))),
    "art-img": ("README.md", lambda: art_img(own("art", "art.json"))),
    "cards-img": ("README.md", lambda: cards_img(own("wall", "wall.json"))),
    "merged-line": ("README.md", lambda: merged_line(prs())),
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

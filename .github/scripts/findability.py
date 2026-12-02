"""Weekly findability check for CH's public repos and site.

Checks the things that help people find a project on GitHub, Google and AI search
(Google says AI search needs nothing extra beyond normal SEO:
https://developers.google.com/search/docs/appearance/ai-features):

- each repo has a description, a working homepage link, enough topics and a custom
  social preview image (without one, shared links show only the owner's avatar)
- each page in the site's sitemap loads and has a title, a description and a working
  preview image (canonical links aren't checked: each page has one address, so Google
  picks it anyway); each sitemap entry has a <lastmod> date
- links in the main READMEs aren't dead (404/410 only, so flaky sites don't cry wolf)

It keeps ONE issue, "Findability report", up to date: opened or reopened when something
is wrong, closed when everything passes. No AI, no API key, standard library only.
Run it by hand with --dry-run to print the report without touching issues.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

OWNER = "connabyss"
HOME_REPO = "connabyss"  # where the report issue lives
SITEMAP = "https://connabyss.github.io/sitemap.xml"
TITLE = "Findability report"
MARK = "<!-- findability-report -->"

# repo -> what it should have. Main projects get the full check.
REPOS = {
    "bite": {"topics": 8, "preview": True, "homepage": True, "readme": False},  # Bite has its own link check
    "trawl": {"topics": 8, "preview": True, "homepage": True, "readme": True},
    "past-forever": {"topics": 8, "preview": True, "homepage": True, "readme": True},
    "connabyss.github.io": {"topics": 0, "preview": False, "homepage": True, "readme": False},
    "connabyss": {"topics": 0, "preview": False, "homepage": False, "readme": True},
}
STALE_WORDS = ("verification file", "todo", "tbd", "lorem")
DEFAULT_PREVIEW = "opengraph.githubassets.com"


# ---- fetching (swapped out in tests) ----------------------------------------

def http(url, method="GET", data=None, token=False):
    """Return (status, text). Never raises for HTTP errors; status 0 means unreachable."""
    req = urllib.request.Request(url, method=method, data=data,
                                 headers={"User-Agent": "findability-check",
                                          "Accept": "application/vnd.github+json, text/html, */*"})
    if token and os.environ.get("GITHUB_TOKEN"):
        req.add_header("Authorization", "Bearer " + os.environ["GITHUB_TOKEN"])
    if data is not None:
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except Exception:
        return 0, ""


# ---- checks (pure: take fetched text, return a list of problems) ------------

def check_repo(name, info, want):
    problems = []
    desc = (info.get("description") or "").strip()
    if not desc:
        problems.append("no description")
    elif any(w in desc.lower() for w in STALE_WORDS):
        problems.append(f"description looks stale: \"{desc}\"")
    if want["homepage"] and not (info.get("homepage") or "").strip():
        problems.append("no homepage link")
    n = len(info.get("topics") or [])
    if n < want["topics"]:
        problems.append(f"only {n} topics (aim for {want['topics']} or more, max 20)")
    return problems


def preview_is_default(repo_html):
    m = re.search(r'property="og:image" content="([^"]+)"', repo_html)
    return bool(m) and DEFAULT_PREVIEW in m.group(1)


def meta(html, attr, value):
    """Content of <meta {attr}="{value}" content="..."> in either attribute order."""
    for pat in (rf'<meta\s+{attr}="{re.escape(value)}"\s+content="([^"]*)"',
                rf'<meta\s+content="([^"]*)"\s+{attr}="{re.escape(value)}"'):
        m = re.search(pat, html, re.I)
        if m:
            return m.group(1).strip()
    return ""


def check_page(html):
    problems = []
    if not re.search(r"<title>\s*\S[^<]*</title>", html, re.I):
        problems.append("no <title>")
    if not meta(html, "name", "description"):
        problems.append("no meta description")
    if not meta(html, "property", "og:image"):
        problems.append("no og:image (shared links show no picture)")
    return problems


def sitemap_entries(xml):
    """[(url, lastmod or '')] from a sitemap."""
    out = []
    for block in re.findall(r"<url>(.*?)</url>", xml, re.S):
        loc = re.search(r"<loc>\s*([^<\s]+)\s*</loc>", block)
        lastmod = re.search(r"<lastmod>\s*([^<\s]+)\s*</lastmod>", block)
        if loc:
            out.append((loc.group(1), lastmod.group(1) if lastmod else ""))
    return out


def readme_links(markdown):
    links = set(re.findall(r"\]\((https?://[^)\s]+)\)", markdown))
    links |= set(re.findall(r'href="(https?://[^"]+)"', markdown))
    # badges and shields change their answers often; they aren't what readers click
    return sorted(u for u in links if "img.shields.io" not in u and "/badge" not in u)


# ---- the run ----------------------------------------------------------------

def gather(fetch=http):
    """Return {section: [problem lines]} for everything that's wrong."""
    report = {}

    def add(section, line):
        report.setdefault(section, []).append(line)

    for name, want in REPOS.items():
        status, body = fetch(f"https://api.github.com/repos/{OWNER}/{name}", token=True)
        if status != 200:
            add(name, f"couldn't read the repo (HTTP {status})")
            continue
        info = json.loads(body)
        for p in check_repo(name, info, want):
            add(name, p)
        home = (info.get("homepage") or "").strip()
        if home:
            s, _ = fetch(home)
            if s != 200:
                add(name, f"homepage {home} answers HTTP {s}")
        if want["preview"]:
            s, html = fetch(f"https://github.com/{OWNER}/{name}")
            if s == 200 and preview_is_default(html):
                add(name, "no custom social preview (Settings > Social preview, 1280x640 PNG)")
        if want["readme"]:
            branch = info.get("default_branch", "main")
            s, md = fetch(f"https://raw.githubusercontent.com/{OWNER}/{name}/{branch}/README.md")
            for url in readme_links(md) if s == 200 else []:
                ls, _ = fetch(url)
                if ls in (404, 410):
                    add(name, f"dead link in README: {url} (HTTP {ls})")

    s, xml = fetch(SITEMAP)
    if s != 200:
        add("site", f"sitemap {SITEMAP} answers HTTP {s}")
        return report
    for url, lastmod in sitemap_entries(xml):
        if not lastmod:
            add("site", f"{url}: no <lastmod> in the sitemap")
        ps, html = fetch(url)
        if ps != 200:
            add("site", f"{url} answers HTTP {ps}")
            continue
        for p in check_page(html):
            add("site", f"{url}: {p}")
        img = meta(html, "property", "og:image")
        if img:
            is_, _ = fetch(img)
            if is_ != 200:
                add("site", f"{url}: preview image {img} answers HTTP {is_}")
    return report


def render(report):
    if not report:
        return f"{MARK}\nAll clear: every repo and page passed this week's check.\n"
    lines = [MARK, "This week's findability check found these. Each line is one fix.", ""]
    for section, problems in report.items():
        lines.append(f"**{section}**")
        lines += [f"- [ ] {p}" for p in problems]
        lines.append("")
    lines.append("_Updated weekly by `.github/workflows/findability.yml`. "
                 "It closes this issue by itself once everything passes._")
    return "\n".join(lines) + "\n"


def find_issue(fetch=http):
    """The report issue (open or closed), or None."""
    s, body = fetch(f"https://api.github.com/repos/{OWNER}/{HOME_REPO}/issues"
                    f"?state=all&creator=github-actions%5Bbot%5D&per_page=100", token=True)
    if s != 200:
        return None
    for issue in json.loads(body):
        if issue.get("title") == TITLE and "pull_request" not in issue and MARK in (issue.get("body") or ""):
            return issue
    return None


def publish(report, fetch=http):
    """Create, update, reopen or close the one report issue. Returns what it did."""
    text = render(report)
    issue = find_issue(fetch)
    api = f"https://api.github.com/repos/{OWNER}/{HOME_REPO}/issues"
    if issue is None:
        if not report:
            return "all clear, no issue needed"
        data = json.dumps({"title": TITLE, "body": text}).encode()
        s, _ = fetch(api, method="POST", data=data, token=True)
        return f"opened the report issue (HTTP {s})"
    state = "open" if report else "closed"
    if issue.get("body") == text and issue.get("state") == state:
        return "report unchanged"
    data = json.dumps({"body": text, "state": state}).encode()
    s, _ = fetch(f"{api}/{issue['number']}", method="PATCH", data=data, token=True)
    return f"report issue #{issue['number']} now {state} (HTTP {s})"


def main(argv):
    report = gather()
    print(render(report))
    if "--dry-run" in argv:
        return 0
    print(publish(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

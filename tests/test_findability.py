"""Offline tests for .github/scripts/findability.py (no network: a fake fetch stands in)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts"))
import findability as f  # noqa: E402

GOOD_PAGE = ('<title>X</title><meta name="description" content="d">'
             '<link rel="canonical" href="https://connabyss.github.io/x/">'
             '<meta property="og:image" content="https://connabyss.github.io/x/og.png">')


def test_repo_checks():
    want = f.REPOS["trawl"]
    assert f.check_repo("trawl", {"description": "A language", "homepage": "https://x", "topics": ["a"] * 9}, want) == []
    probs = f.check_repo("x", {"description": "Site verification files", "homepage": "", "topics": []}, want)
    assert any("stale" in p for p in probs) and "no homepage link" in probs and any("only 0 topics" in p for p in probs)


def test_default_social_preview_is_spotted():
    assert f.preview_is_default('<meta property="og:image" content="https://opengraph.githubassets.com/abc/connabyss/trawl" />')
    assert not f.preview_is_default('<meta property="og:image" content="https://repository-images.githubusercontent.com/1/2" />')


def test_page_checks():
    assert f.check_page(GOOD_PAGE) == []
    probs = f.check_page("<title>Trawl Playground</title><meta name=\"description\" content=\"d\">")
    assert probs == ["no og:image (shared links show no picture)"]


def test_sitemap_and_readme_parsing():
    xml = ("<urlset><url><loc>https://a/</loc><lastmod>2026-12-01</lastmod></url>"
           "<url><loc>https://b/</loc></url></urlset>")
    assert f.sitemap_entries(xml) == [("https://a/", "2026-12-01"), ("https://b/", "")]
    md = "[x](https://ok.example/a) ![b](https://img.shields.io/x) <a href=\"https://c.example/\">"
    assert f.readme_links(md) == ["https://c.example/", "https://ok.example/a"]


GOOD_SCORECARD = {"score": 6.1, "checks": [
    {"name": "Pinned-Dependencies", "score": 10, "reason": "all dependencies are pinned"},
    {"name": "Code-Review", "score": 0, "reason": "solo maintainer"},  # needs other people: not reported
    {"name": "Branch-Protection", "score": -1, "reason": "internal error"},
]}

BITE_TOP = """<div align="center">
<picture><img alt="Bite" src="https://raw.githubusercontent.com/connabyss/bite/main/assets/bite-header-light.png"></picture>

### Would your tests catch it if the bug came back?

[![Tests](https://img.shields.io/github/actions/workflow/status/connabyss/bite/tests.yml)](x)
[![Open in GitHub Codespaces](https://github.com/codespaces/badge.svg)](https://codespaces.new/connabyss/bite?quickstart=1)
"""


def test_five_second_test_spots_what_is_missing():
    # Bite today: a hook and a Codespace link, but its only picture is a still logo
    assert f.hook_line(f.top_of(BITE_TOP)) == "Would your tests catch it if the bug came back?"
    assert f.check_front(f.top_of(BITE_TOP)) == [
        "README: no moving picture near the top (GIF, video or animated SVG of it working)"]
    # Past Forever style: a GIF linked to the playground
    pf = ('# Past Forever\n<p><a href="https://connabyss.github.io/past-forever/"><img src="media/playground.gif"></a></p>\n'
          "**Write a loop that never ends.**\n")
    assert f.check_front(pf) == []
    # an animated SVG counts as moving, a still one doesn't
    svg = '# T\n**A small language.**\n<img src="media/search.svg">\n[open the playground](https://connabyss.github.io/trawl/)\n'
    assert f.check_front(svg, lambda src: "<svg><animate attributeName='opacity'/></svg>") == []
    assert "moving picture" in f.check_front(svg, lambda src: "<svg><rect/></svg>")[0]
    # nothing at all
    assert len(f.check_front("# X\n```\ncode\n```\n")) == 3


def test_top_of_stops_at_the_second_section():
    md = "# T\nhook\n## Try it\nlink\n## Install\n![x](late.gif)\n"
    assert "late.gif" not in f.top_of(md) and "Try it" in f.top_of(md)


def test_scorecard_reports_only_fixable_checks_below_10():
    assert f.check_scorecard(GOOD_SCORECARD) == []
    bad = {"checks": [{"name": "Token-Permissions", "score": 0, "reason": "detected GitHub workflow tokens with excessive permissions"},
                      {"name": "Maintained", "score": 3, "reason": "few commits"}]}
    assert f.check_scorecard(bad) == [
        "Scorecard Token-Permissions: 0/10 (detected GitHub workflow tokens with excessive permissions)"]


def fake_web(pages):
    calls = []

    def fetch(url, method="GET", data=None, token=False):
        calls.append((method, url, json.loads(data) if data else None))
        return pages.get((method, url), pages.get(url, (404, "")))
    return fetch, calls


def test_publish_opens_updates_and_closes_one_issue():
    api = "https://api.github.com/repos/connabyss/connabyss/issues"
    listing = api + "?state=all&creator=github-actions%5Bbot%5D&per_page=100"
    # nothing wrong, no issue yet: stay quiet
    fetch, calls = fake_web({listing: (200, "[]")})
    assert f.publish({}, fetch) == "all clear, no issue needed"
    assert [c for c in calls if c[0] != "GET"] == []
    # something wrong, no issue yet: open one
    fetch, calls = fake_web({listing: (200, "[]"), ("POST", api): (201, "{}")})
    f.publish({"trawl": ["no custom social preview"]}, fetch)
    assert calls[-1][0] == "POST" and calls[-1][2]["title"] == f.TITLE
    # all fixed, issue open: close it, never open a second one
    old = [{"number": 7, "title": f.TITLE, "state": "open", "body": f.MARK + "\nold"}]
    fetch, calls = fake_web({listing: (200, json.dumps(old)), ("PATCH", api + "/7"): (200, "{}")})
    assert "closed" in f.publish({}, fetch)
    assert calls[-1][0] == "PATCH" and calls[-1][2]["state"] == "closed"
    # same report as last week: no write at all
    same = [{"number": 7, "title": f.TITLE, "state": "closed", "body": f.render({})}]
    fetch, calls = fake_web({listing: (200, json.dumps(same))})
    assert f.publish({}, fetch) == "report unchanged"


def test_gather_flags_a_page_missing_preview_tags():
    repo = {"description": "ok", "homepage": "", "topics": ["t"] * 9, "default_branch": "main"}
    pages = {f"https://api.github.com/repos/connabyss/{n}": (200, json.dumps(dict(repo, homepage="https://h/" if v["homepage"] else "")))
             for n, v in f.REPOS.items()}
    pages["https://h/"] = (200, "")
    for n, v in f.REPOS.items():
        if v["front"]:
            pages[f.SCORECARD.format(owner="connabyss", name=n)] = (200, json.dumps(GOOD_SCORECARD))
    pages[f.LLMS] = (200, "# CH\n- [Bite](https://github.com/connabyss/bite): checks fixes")
    pages["https://github.com/connabyss/bite"] = (200, "")
    pages[f.SITEMAP] = (200, "<url><loc>https://p/</loc><lastmod>2026-12-01</lastmod></url>")
    pages["https://p/"] = (200, "<title>T</title><meta name=\"description\" content=\"d\">")
    fetch, _ = fake_web(pages)
    report = f.gather(fetch)
    assert report["site"] == ["https://p/: no og:image (shared links show no picture)"]
    assert "bite" not in report


def test_gather_flags_missing_llms_txt_scorecard_and_dead_llms_links():
    repo = {"description": "ok", "homepage": "", "topics": ["t"] * 9, "default_branch": "main"}
    pages = {f"https://api.github.com/repos/connabyss/{n}": (200, json.dumps(repo)) for n in f.REPOS}
    pages[f.SITEMAP] = (200, "")
    fetch, _ = fake_web(pages)
    report = f.gather(fetch)
    assert f"{f.LLMS} answers HTTP 404 (AI assistants read it to find the projects)" in report["site"]
    assert "no OpenSSF Scorecard result yet (run .github/workflows/scorecard.yml once)" in report["bite"]
    pages[f.LLMS] = (200, "- [Gone](https://gone.example/)")
    pages["https://gone.example/"] = (410, "")
    fetch, _ = fake_web(pages)
    assert "dead link in llms.txt: https://gone.example/ (HTTP 410)" in f.gather(fetch)["site"]


def test_hourly_run_redoes_the_report_only_after_a_new_scorecard_result():
    import datetime as dt
    now = dt.datetime(2026, 12, 2, 10, 17, tzinfo=dt.timezone.utc)

    def runs(*minutes_ago):
        return (200, json.dumps({"workflow_runs": [
            {"updated_at": (now - dt.timedelta(minutes=m)).isoformat().replace("+00:00", "Z")} for m in minutes_ago]}))
    url = f.RUNS.format(owner="connabyss", name="trawl")
    for ago, expect in [(30, True), (10, True), (5, False), (69, True), (70, False), (300, False)]:
        fetch, _ = fake_web({url: runs(ago)})
        assert f.scorecard_changed(fetch, now) is expect, ago
    fetch, _ = fake_web({})  # no runs anywhere (or the API refused): nothing new
    assert f.scorecard_changed(fetch, now) is False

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
    pages[f.SITEMAP] = (200, "<url><loc>https://p/</loc><lastmod>2026-12-01</lastmod></url>")
    pages["https://p/"] = (200, "<title>T</title><meta name=\"description\" content=\"d\">")
    fetch, _ = fake_web(pages)
    report = f.gather(fetch)
    assert report["site"] == ["https://p/: no og:image (shared links show no picture)"]
    assert "bite" not in report

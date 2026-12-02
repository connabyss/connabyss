"""Offline tests for .github/scripts/fan_radar.py (a fake fetch stands in for GitHub and DEV)."""
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts"))
import fan_radar as f  # noqa: E402

NOW = datetime(2026, 12, 6, 15, 0, tzinfo=timezone.utc)


def fake_web(routes):
    calls = []

    def fetch(url, accept="application/vnd.github+json"):
        calls.append((url, accept))
        for prefix, value in routes.items():
            if url.startswith(prefix):
                return value(url) if callable(value) else value
        raise AssertionError("unexpected url " + url)
    fetch.calls = calls
    return fetch


def test_pages_keeps_going_until_a_short_page():
    def lst(url):
        page = int(url.rsplit("page=", 1)[1])
        return [{"n": i} for i in range(100 if page < 3 else 7)]
    got = f.pages("https://api.github.com/x", fake_web({"https://api.github.com/x": lst}))
    assert len(got) == 207


def test_snapshot_skips_forks_and_starless_repos_and_asks_for_star_dates():
    fetch = fake_web({
        "https://api.github.com/users/connabyss/repos": [
            {"name": "bite", "stargazers_count": 2}, {"name": "forked", "fork": True, "stargazers_count": 9},
            {"name": "quiet", "stargazers_count": 0}],
        "https://api.github.com/repos/connabyss/bite/stargazers": [
            {"user": {"login": "zed"}, "starred_at": "2026-12-05T01:00:00Z"},
            {"user": {"login": "amy"}, "starred_at": "2026-11-01T01:00:00Z"}],
        "https://api.github.com/users/connabyss/followers": [{"login": "b"}, {"login": "a"}],
        "https://dev.to/api/articles": [{"title": "T", "url": "u", "published_at": "2026-12-04T00:00:00Z",
                                         "public_reactions_count": 3}],
    })
    stars, followers, posts = f.snapshot(fetch)
    assert list(stars) == ["bite"]
    assert [s["login"] for s in stars["bite"]] == ["amy", "zed"]  # oldest first
    assert followers == ["a", "b"]
    assert posts == [{"title": "T", "url": "u", "at": "2026-12-04T00:00:00Z", "reactions": 3}]
    star_calls = [a for u, a in fetch.calls if "stargazers" in u]
    assert star_calls == [f.STAR_JSON]


def test_dev_outage_keeps_the_old_posts():
    def down(url):
        raise OSError("DEV is down")
    fetch = fake_web({"https://api.github.com/users/connabyss/repos": [],
                      "https://api.github.com/users/connabyss/followers": [], "https://dev.to/": down})
    _, _, posts = f.snapshot(fetch)
    assert posts is None
    old = {"posts": [{"title": "kept"}]}
    assert f.merge(old, {}, [], None, NOW)["posts"] == [{"title": "kept"}]


def test_followers_keep_first_seen_date_and_leavers_are_noted():
    old = {"first_run": "2026-11-01", "followers": {"old": "2026-11-01", "leaver": "2026-11-01"},
           "unfollowed": {"back": "2026-11-20"}}
    h = f.merge(old, {}, ["old", "new", "back"], [], NOW)
    assert h["followers"] == {"back": "2026-12-06", "new": "2026-12-06", "old": "2026-11-01"}
    assert h["unfollowed"] == {"leaver": "2026-12-06"}
    assert h["first_run"] == "2026-11-01"


def test_week_report_lists_only_the_last_7_days():
    h = {"first_run": "2026-11-01", "checked_at": "", "unfollowed": {"gone": "2026-12-05"},
         "stars": {"bite": [{"login": "amy", "at": "2026-11-01T00:00:00Z"},
                            {"login": "zed", "at": "2026-12-05T01:00:00Z"}],
                   "trawl": [{"login": "amy", "at": "2026-10-01T00:00:00Z"}]},
         "followers": {"old": "2026-11-01", "new": "2026-12-06"},
         "posts": [{"title": "Fresh", "url": "u", "at": "2026-12-04T00:00:00Z", "reactions": 3},
                   {"title": "Stale", "url": "v", "at": "2026-10-04T00:00:00Z", "reactions": 1}]}
    r = f.week_report(h, NOW)
    assert "Stars on all repos: 3. Followers: 2." in r
    assert "- bite: +1 (zed (2026-12-05))" in r and "trawl" not in r
    assert "- new\n" in r and "old" not in r.split("## New followers")[1].split("##")[0]
    assert "unfollowed: gone" in r
    assert "Fresh" in r and "Stale" not in r


def test_first_week_does_not_call_everyone_new():
    h = f.merge({}, {}, ["a", "b"], [], NOW)
    r = f.week_report(h, NOW)
    assert "first week of tracking" in r and "- a, b" not in r


def test_fetch_retries_without_the_token_when_github_says_403(monkeypatch):
    import io
    import urllib.error
    monkeypatch.setenv("GITHUB_TOKEN", "t")
    seen = []

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def opener(req, timeout):
        has_token = req.has_header("Authorization")
        seen.append(has_token)
        if has_token:
            raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, None)
        return Resp(b'[{"ok": 1}]')
    assert f.fetch(f.API + "/repos/connabyss/bite/stargazers", opener=opener) == [{"ok": 1}]
    assert seen == [True, False]


def test_fetch_does_not_hide_other_errors(monkeypatch):
    import urllib.error
    monkeypatch.setenv("GITHUB_TOKEN", "t")

    def opener(req, timeout):
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, None)
    try:
        f.fetch(f.API + "/repos/connabyss/gone/stargazers", opener=opener)
    except urllib.error.HTTPError as e:
        assert e.code == 404
    else:
        raise AssertionError("404 should not be swallowed")


def test_one_unreadable_repo_keeps_last_weeks_stars_and_says_so():
    import urllib.error

    def refuse(url):
        raise urllib.error.HTTPError(url, 401, "Unauthorized", {}, None)
    fetch = fake_web({
        "https://api.github.com/users/connabyss/repos": [{"name": "bite", "stargazers_count": 1},
                                                         {"name": "odd", "stargazers_count": 1}],
        "https://api.github.com/repos/connabyss/bite/stargazers": [
            {"user": {"login": "zed"}, "starred_at": "2026-12-05T01:00:00Z"}],
        "https://api.github.com/repos/connabyss/odd/stargazers": refuse,
        "https://api.github.com/users/connabyss/followers": [], "https://dev.to/": [],
    })
    stars, followers, posts = f.snapshot(fetch)
    assert stars["odd"] is None
    old = {"stars": {"odd": [{"login": "amy", "at": "2026-11-01T00:00:00Z"}]}}
    h = f.merge(old, stars, followers, posts, NOW)
    assert h["stars"]["odd"] == old["stars"]["odd"] and h["missed"] == ["odd"]
    assert "Couldn't read stars this week for: odd" in f.week_report(h, NOW)

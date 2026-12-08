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


def test_snapshot_counts_stars_and_skips_forks_and_starless_repos():
    fetch = fake_web({
        "https://api.github.com/users/connabyss/repos": [
            {"name": "trawl", "stargazers_count": 1}, {"name": "bite", "stargazers_count": 7},
            {"name": "forked", "fork": True, "stargazers_count": 9}, {"name": "quiet", "stargazers_count": 0}],
        "https://api.github.com/users/connabyss/followers": [{"login": "b"}, {"login": "a"}],
        "https://dev.to/api/articles": [{"title": "T", "url": "u", "published_at": "2026-12-04T00:00:00Z",
                                         "public_reactions_count": 3}],
    })
    stars, followers, posts = f.snapshot(fetch)
    assert stars == {"bite": 7, "trawl": 1}
    assert followers == ["a", "b"]
    assert posts == [{"title": "T", "url": "u", "at": "2026-12-04T00:00:00Z", "reactions": 3}]
    assert not any("stargazers" in u for u, _ in fetch.calls)  # Actions tokens get 401/403 there


def test_star_counts_are_kept_per_week():
    h = f.merge({"first_run": "2026-11-29", "star_weeks": {"2026-11-29": {"bite": 5}}}, {"bite": 7}, [], [], NOW)
    assert h["star_weeks"] == {"2026-11-29": {"bite": 5}, "2026-12-06": {"bite": 7}}


def test_week_report_shows_star_changes_and_the_last_7_days():
    h = {"first_run": "2026-11-01", "unfollowed": {"gone": "2026-12-05"},
         "star_weeks": {"2026-11-29": {"bite": 5, "trawl": 2, "old": 1}, "2026-12-06": {"bite": 7, "trawl": 2}},
         "followers": {"old": "2026-11-01", "new": "2026-12-06"},
         "posts": [{"title": "Fresh", "url": "u", "at": "2026-12-04T00:00:00Z", "reactions": 3},
                   {"title": "Stale", "url": "v", "at": "2026-10-04T00:00:00Z", "reactions": 1}]}
    r = f.week_report(h, NOW)
    assert "Stars on all repos: 9. Followers: 2." in r
    assert "- bite: 5 -> 7 (+2)" in r and "- old: 1 -> 0 (-1)" in r and "trawl" not in r
    assert "- new\n" in r and "old" not in r.split("## New followers")[1].split("##")[0]
    assert "unfollowed: gone" in r
    assert "Fresh" in r and "Stale" not in r


def test_first_week_has_no_changes_yet():
    r = f.week_report(f.merge({}, {"bite": 7}, ["a"], [], NOW), NOW)
    assert "changes start next week" in r and "first week of tracking: everyone" in r


def test_second_run_six_days_later_lists_the_new_follower():
    # 12-08: the scheduled run was dropped, a manual run came 6 days after the first, and the report still said
    # "first week of tracking", hiding a real new follower.
    now = datetime(2026, 12, 8, 0, 48, tzinfo=timezone.utc)
    h = {"first_run": "2026-12-02", "unfollowed": {}, "posts": [],
         "followers": {"old": "2026-12-02", "harshita": "2026-12-08"},
         "star_weeks": {"2026-12-02": {"trawl": 0}, "2026-12-08": {"trawl": 1}}}
    r = f.week_report(h, now)
    assert "first week of tracking: everyone" not in r
    assert "- harshita" in r and "old" not in r.split("## New followers")[1].split("##")[0]

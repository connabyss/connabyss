"""Offline tests for .github/scripts/insights.py (a fake GitHub stands in for the API)."""
import json
import sys
import urllib.error
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts"))
import insights as I  # noqa: E402

NOW = datetime(2026, 12, 9, 6, 0, tzinfo=timezone.utc)


def views(days, per_day, start=date(2026, 11, 26)):
    return {"count": per_day * days, "uniques": per_day,
            "views": [{"timestamp": f"{start + timedelta(days=i)}T00:00:00Z", "count": per_day * 2, "uniques": per_day}
                      for i in range(days)]}


class Fake(I.GitHub):
    def __init__(self, traffic=None, denied=(), prs=None, files=None, comments=None, issues=None):
        self.t, self.denied = traffic or {}, set(denied)
        self.prs, self.files, self.comments, self.issues = prs or {}, files or {}, comments or {}, issues or {}
        self.token = None

    def traffic(self, repo, what):
        if repo in self.denied:
            raise urllib.error.HTTPError(repo, 403, "no", None, None)
        return self.t.get((repo, what), [] if what.startswith("popular") else {"count": 0, "uniques": 0})

    def pages(self, path, limit=10):
        repo = "/".join(path.split("/")[2:4])
        if "/files" in path:
            return self.files.get((repo, int(path.split("/")[5])), [])
        if "/pulls" in path:
            return self.prs.get(repo, [])
        return self.comments.get(repo, [])

    def get(self, path, token=None):
        return self.issues[path]


def test_archive_keeps_old_days_and_takes_newest_reading():
    old = {"views": {"2026-11-20": {"count": 9, "uniques": 3}, "2026-11-26": {"count": 1, "uniques": 1}}}
    arc = I.merge_traffic(old, views(3, 4), {"clones": []}, [{"referrer": "deepwiki.com", "count": 2, "uniques": 1}],
                          [], "2026-12-09")
    assert arc["views"]["2026-11-20"] == {"count": 9, "uniques": 3}  # gone from GitHub, still here
    assert arc["views"]["2026-11-26"] == {"count": 8, "uniques": 4}  # newest reading wins
    assert arc["referrers"]["2026-12-09"][0]["from"] == "deepwiki.com"


def test_front_door_patterns():
    pats = ["README.md", "*/index.html", "docs/*.html"]
    assert I.is_front_door(["README.md", "bite.py"], pats) == ["README.md"]
    assert I.is_front_door(["room/index.html"], pats) == ["room/index.html"]
    assert I.is_front_door(["tests/test_x.py", "src/README.txt"], pats) == []


def arc_with(before, after, merged="2026-11-20"):
    m = date.fromisoformat(merged)
    v = {}
    for i in range(1, 15):
        v[(m - timedelta(days=i)).isoformat()] = {"count": before, "uniques": before}
        v[(m + timedelta(days=i)).isoformat()] = {"count": after, "uniques": after}
    return {"views": v}


def test_verdicts():
    today = date(2026, 12, 9)
    assert I.verdict(arc_with(4, 8), "2026-11-20", today)[0] == "moved"
    assert I.verdict(arc_with(4, 4.5), "2026-11-20", today)[0] == "no clear change"
    assert I.verdict(arc_with(8, 4), "2026-11-20", today)[0] == "fewer"
    assert I.verdict(arc_with(0.2, 0.5), "2026-11-20", today)[0] == "no clear change"  # tiny numbers aren't a move
    assert I.verdict(arc_with(4, 8, "2026-12-01"), "2026-12-01", today)[0] == "waiting"  # 14 days not up yet
    assert I.verdict({"views": {}}, "2026-11-20", today)[0] == "not enough data"


def test_experiments_flag_changes_in_the_same_window():
    found = [{"repo": "a/b", "number": n, "title": "t", "url": f"u{n}", "merged": m, "files": ["README.md"]}
             for n, m in ((1, "2026-11-01"), (2, "2026-11-05"), (3, "2026-11-30"))]
    ex = I.update_experiments([], found, {"a/b": {}}, date(2026, 12, 9))
    by = {e["number"]: e for e in ex}
    assert by[1]["same_window"] == ["u2"] and by[3]["same_window"] == []
    assert by[3]["state"] == "waiting" and by[3]["verdict_on"] == "2026-12-15"


def comment(issue, login, body, at, bot=False, n=0):
    return {"issue_url": f"{I.API}/repos/a/b/issues/{issue}", "user": {"login": login, "type": "Bot" if bot else "User"},
            "body": body, "created_at": at, "html_url": f"https://github.com/a/b/issues/{issue}#c{n}"}


def test_a_pasted_marker_from_anyone_else_is_not_a_question():
    c = [comment(2, "mallory", "fake ask " + I.ASK_MARK, "2026-12-01T00:00:00Z", n=1),
         comment(2, "other-bot[bot]", "also fake " + I.ASK_MARK, "2026-12-01T00:00:30Z", True, n=3),
         comment(2, "mallory", "found it via my own spam link", "2026-12-01T00:01:00Z", n=2)]
    assert I.find_answers(c, {f"{I.API}/repos/a/b/issues/2": "mallory"}) == []


def test_answers_take_the_authors_first_reply_after_the_ask():
    c = [comment(1, "dana", "my issue text", "2026-12-01T00:00:00Z", n=1),
         comment(1, "github-actions[bot]", "Hi! what brought you here?\n" + I.ASK_MARK, "2026-12-01T00:01:00Z", True, 2),
         comment(1, "someone", "drive-by", "2026-12-01T00:02:00Z", n=3),
         comment(1, "dana", "here's the stack trace", "2026-12-01T00:02:30Z", n=6),  # about the issue, not a door
         comment(1, "dana", "> what brought you here?\nFound it on deepwiki <!-- x -->", "2026-12-01T00:03:00Z", n=4),
         comment(1, "dana", "second reply", "2026-12-01T00:04:00Z", n=5)]
    got = I.find_answers(c, {f"{I.API}/repos/a/b/issues/1": "dana"})
    assert [a["said"] for a in got] == ["Found it on deepwiki"]
    assert got[0]["url"].endswith("#c4")


def test_run_saves_and_fails_only_when_nothing_is_readable(tmp_path):
    cfg = {"repos": ["a/b", "a/c"], "front_doors": ["README.md"], "asks": ["a/b"]}
    gh = Fake(traffic={("a/b", "views"): views(5, 3), ("a/b", "popular/referrers"):
                       [{"referrer": "news.ycombinator.com", "count": 5, "uniques": 4}]},
              denied={"a/c"},
              prs={"a/b": [{"number": 7, "title": "docs: new hero", "html_url": "https://github.com/a/b/pull/7",
                            "merged_at": "2026-12-08T10:00:00Z", "user": {"type": "User"}},
                           {"number": 8, "title": "bump", "html_url": "https://github.com/a/b/pull/8",
                            "merged_at": "2026-12-08T10:00:00Z", "user": {"type": "Bot"}}]},
              files={("a/b", 7): [{"filename": "README.md"}], ("a/b", 8): [{"filename": "README.md"}]})
    assert I.run(tmp_path, gh, cfg, NOW) == 0
    week = json.loads((tmp_path / "week.json").read_text(encoding="utf-8"))
    assert week["referrers14"][0]["from"] == "news.ycombinator.com"
    assert [r for r in week["repos"] if r["repo"] == "a/c"][0]["status"].startswith("can't read")
    assert [e["number"] for e in week["waiting"]] == [7]  # the bot's bump isn't a growth bet
    assert (tmp_path / "traffic" / "a__b.json").exists()
    assert I.run(tmp_path / "x", Fake(denied={"a/b", "a/c"}), cfg, NOW) == 1

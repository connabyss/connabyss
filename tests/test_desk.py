"""Offline tests for .github/scripts/desk.py (no network: fake GitHub and store answers)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts"))
import desk as d  # noqa: E402

T0 = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)
PR = "https://github.com/cc65/cc65/pull/3066"
PR2 = "https://github.com/foo/bar/pull/7"


def item(url, state="open", updated="2026-12-10T10:00:00Z", merged=None, closed=None):
    return {"html_url": url, "title": "t", "state": "closed" if merged or closed else state, "updated_at": updated,
            "closed_at": closed or merged, "comments": 0, "pull_request": {"merged_at": merged}}


def fake_get(search_items, extra=None):
    extra = extra or {}

    def get(url):
        if "/search/issues" in url:
            return 200, {"items": search_items}
        for key, val in extra.items():
            if key in url:
                return 200, val
        return 200, []
    return get


def test_first_run_is_a_baseline_but_logs_old_merges():
    state = {}
    items = [item(PR), item(PR2, merged="2026-12-01T00:00:00Z")]
    events, merged, closed = d.watch_outside_prs(state, fake_get(items), T0)
    assert events == [] and closed == []
    assert [m["url"] for m in merged] == [PR2]
    assert state["prs"][PR]["state"] == "open" and state["checked_at"] == "2026-12-10T12:00:00Z"


def test_merge_and_close_are_logged_once():
    state = {"v": d.STATE_VERSION, "checked_at": "2026-12-10T08:00:00Z",
             "prs": {PR: {"state": "open", "updated_at": "a"}, PR2: {"state": "open", "updated_at": "a"}}}
    items = [item(PR, merged="2026-12-10T11:00:00Z"), item(PR2, closed="2026-12-10T11:00:00Z")]
    events, merged, closed = d.watch_outside_prs(state, fake_get(items), T0)
    assert [e["kind"] for e in events] == ["merged", "closed"]
    assert merged[0]["repo"] == "cc65/cc65" and closed[0]["url"] == PR2
    again = d.watch_outside_prs(state, fake_get(items), T0 + timedelta(hours=4))
    assert again == ([], [], [])


def test_person_reply_and_changes_requested_but_not_bots_or_me():
    state = {"v": d.STATE_VERSION, "checked_at": "2026-12-10T08:00:00Z", "prs": {PR: {"state": "open", "updated_at": "old"}}}
    extra = {
        "/issues/3066/comments": [
            {"user": {"login": "avolkov76", "type": "User"}, "created_at": "2026-12-10T09:00:00Z"},
            {"user": {"login": "coderabbitai", "type": "User"}, "created_at": "2026-12-10T09:00:00Z"},
            {"user": {"login": "github-actions[bot]", "type": "Bot"}, "created_at": "2026-12-10T09:00:00Z"},
            {"user": {"login": "connabyss", "type": "User"}, "created_at": "2026-12-10T09:00:00Z"},
            {"user": {"login": "oldtimer", "type": "User"}, "created_at": "2026-12-09T09:00:00Z"}],
        "/pulls/3066/reviews": [{"user": {"login": "mrdudz", "type": "User"}, "state": "CHANGES_REQUESTED",
                                 "submitted_at": "2026-12-10T09:30:00Z"}],
        "/pulls/3066/comments": [],
        "/check-runs": {"check_runs": [{"name": "build", "conclusion": "failure"},
                                       {"name": "lint", "conclusion": "success"}]},
        "/pulls/3066": {"head": {"sha": "abc"}},
    }
    events, _, _ = d.watch_outside_prs(state, fake_get([item(PR)], extra), T0)
    assert len(events) == 1 and events[0]["kind"] == "reply"
    why = events[0]["why"]
    assert "asked for changes" in why and "@avolkov76" in why and "@mrdudz" in why and "CI red: build" in why
    assert "coderabbit" not in why and "connabyss" not in why and "oldtimer" not in why


def test_own_push_alone_makes_no_event():
    state = {"v": d.STATE_VERSION, "checked_at": "2026-12-10T08:00:00Z", "prs": {PR: {"state": "open", "updated_at": "old"}}}
    events, _, _ = d.watch_outside_prs(state, fake_get([item(PR)]), T0)
    assert events == []


def test_repo_version_reads_toml_and_json():
    assert d.repo_version('name = "x"\nversion = "1.0.13"\n', "pyproject.toml") == "1.0.13"
    assert d.repo_version('{"version": "0.2.2"}', "package.json") == "0.2.2"
    assert d.repo_version("junk", "package.json") is None


def test_mcp_registry_picks_latest():
    servers = [{"server": {"name": "io.github.connabyss/bite", "version": v}, "_meta": {}} for v in
               ("1.0.9", "1.0.13", "1.0.10")]
    get = lambda url: (200, {"servers": servers})  # noqa: E731
    assert d.live_version("mcp:io.github.connabyss/bite", get, None) == "1.0.13"


def test_listing_gap_waits_for_grace_then_clears(monkeypatch):
    monkeypatch.setattr(d, "LISTINGS", [{"name": "Bite on PyPI", "repo": "connabyss/bite", "file": "pyproject.toml",
                      "live": "pypi:bite-check", "url": "https://pypi.org/project/bite-check/"}])
    served = {"v": "1.0.12"}
    get = lambda url: (200, {"info": {"version": served["v"]}})  # noqa: E731
    read = lambda repo, path: 'version = "1.0.13"'  # noqa: E731
    state = {}
    probs, lines = d.check_listings(state, get, None, read, T0)
    assert probs == [] and "serving 1.0.12" in lines[0]
    probs, _ = d.check_listings(state, get, None, read, T0 + timedelta(hours=13))
    assert len(probs) == 1 and "Bite on PyPI" in probs[0]
    served["v"] = "1.0.13"
    probs, lines = d.check_listings(state, get, None, read, T0 + timedelta(hours=14))
    assert probs == [] and "matches" in lines[0] and state["listing_gaps"] == {}


def test_open_vsx_extension_hidden_by_an_unverified_namespace_says_so(monkeypatch):
    # 12-11: both extensions were live on Open VSX (0.1.0) but inactive, because the connabyss namespace wasn't
    # verified. Its API answered 404, and issue 101 told CH they were "not found", as if never published.
    monkeypatch.setattr(d, "LISTINGS", [{"name": "Trawl on Open VSX", "repo": "connabyss/trawl",
                      "file": "editors/vscode/package.json", "live": "openvsx:connabyss/trawl-lang",
                      "url": "https://open-vsx.org/extension/connabyss/trawl-lang"}])
    verified = {"v": False}
    monkeypatch.setattr(d, "OPENVSX_CLAIMS", {"connabyss": "https://github.com/EclipseFdn/open-vsx.org/issues/17081"})

    def get(url):
        if url.endswith("/api/connabyss"):
            return 200, {"name": "connabyss", "verified": verified["v"], "extensions": {}}
        return 404, {"error": "Extension not found: connabyss.trawl-lang"}
    read = lambda repo, path: '{"version": "0.1.0"}'  # noqa: E731
    _, lines = d.check_listings({}, get, None, read, T0)
    assert "hidden: the connabyss namespace isn't verified" in lines[0] and "not found" not in lines[0]
    assert "claim pending: https://github.com/EclipseFdn/open-vsx.org/issues/17081" in lines[0]
    verified["v"] = True
    monkeypatch.setattr(d, "OPENVSX_CLAIMS", {})
    _, lines = d.check_listings({}, get, None, read, T0)
    assert "not found" in lines[0] and "namespace is verified" in lines[0]
    # the live 12-11 run: the namespace API answered 404 too, so a filed claim is what tells them apart
    monkeypatch.setattr(d, "OPENVSX_CLAIMS", {"connabyss": "https://github.com/EclipseFdn/open-vsx.org/issues/17081"})
    _, lines = d.check_listings({}, lambda url: (404, {"error": "Namespace not found: connabyss"}), None, read, T0)
    assert "hidden" in lines[0] and "issues/17081" in lines[0]


def test_listings_issue_pings_ch_only_when_he_can_act():
    waiting = "[Trawl on Open VSX](u) is hidden: ... (repo says 0.1.0; claim pending: https://x/17081), since t"
    assert "@connabyss" not in d.listings_issue_body([waiting])
    assert "@connabyss" in d.listings_issue_body([waiting, "[Bite on PyPI](u) is serving 1.0.12, repo says 1.0.13"])


def test_ai_rule():
    assert d.ai_rule("We do not accept AI-generated pull requests.") == "bans AI"
    assert d.ai_rule("PRs written by an LLM will be closed.") == "bans AI"
    assert d.ai_rule("Submissions must be human-written.") == "bans AI"
    assert d.ai_rule("Using AI tools is fine, just test your links.") == "mentions AI (read it)"
    assert d.ai_rule("Add one line, keep alphabetical order.") == "no AI rule found"


def test_scout_skips_tried_listed_banned_dead_and_off_topic():
    repos = {"items": [
        {"full_name": "a/awesome-good", "name": "awesome-good", "stargazers_count": 900, "default_branch": "main",
         "description": "Testing tools"},
        {"full_name": "g/awesome-video", "name": "awesome-video", "stargazers_count": 950, "default_branch": "main",
         "description": "AI video prompts"},
        {"full_name": "b/awesome-ban", "name": "awesome-ban", "stargazers_count": 800, "default_branch": "main",
         "description": "MCP servers"},
        {"full_name": "c/awesome-us", "name": "awesome-us", "stargazers_count": 700, "default_branch": "main",
         "description": "test tools"},
        {"full_name": "d/awesome-dead", "name": "awesome-dead", "stargazers_count": 600, "default_branch": "main",
         "description": "test tools"},
        {"full_name": "e/awesome-tried", "name": "awesome-tried", "stargazers_count": 500, "default_branch": "main",
         "description": "test tools"},
        {"full_name": "f/not-a-list", "name": "not-a-list", "stargazers_count": 400, "default_branch": "main"}]}

    def get(url):
        if "search/repositories" in url:
            return 200, repos
        if "awesome-dead" in url:
            return 200, {"total_count": 0}
        return 200, {"total_count": 12}

    def raw(repo, branch, path):
        if repo == "b/awesome-ban" and path == "CONTRIBUTING.md":
            return "No AI-generated submissions."
        if repo == "c/awesome-us" and path == "README.md":
            return "- [Bite](https://github.com/connabyss/bite)"
        return None

    picks = d.scout(get, raw, {"e/awesome-tried"}, T0)
    assert [p["full"] for p in picks] == ["a/awesome-good"]
    assert picks[0]["merged30"] == 12 and "bite" in picks[0]["fits"]
    md = d.scout_md(picks, T0)
    assert "a/awesome-good" in md and "no CONTRIBUTING" in md


def test_queue_lists_recent_needs():
    events = [{"url": PR, "repo": "cc65/cc65", "title": "t", "at": "2026-12-10T11:00:00Z", "kind": "reply",
               "why": "new words from @x"},
              {"url": PR2, "repo": "foo/bar", "title": "u", "at": "2026-11-01T11:00:00Z", "kind": "reply",
               "why": "old"}]
    md = d.queue_md(events, ["- x"], [], T0)
    assert "new words from @x" in md and "old" not in md and "all match" in md


def test_tried_list_is_valid_json():
    names = json.loads((Path(d.ROOT) / "desk" / "tried_lists.json").read_text(encoding="utf-8"))
    assert "punkpeye/awesome-mcp-servers" in names


def test_old_state_starts_a_fresh_baseline_and_issue_urls_work():
    state = {"checked_at": "2026-12-10T08:00:00Z", "prs": {"https://github.com/x/y/issues/1": {"state": "open",
                                                                                         "updated_at": "a"}}}
    items = [item(PR2, merged="2026-12-01T00:00:00Z")]
    events, merged, _ = d.watch_outside_prs(state, fake_get(items), T0)
    assert events == [] and [m["url"] for m in merged] == [PR2] and state["v"] == d.STATE_VERSION
    assert d.repo_of("https://github.com/a/b/issues/5") == ("a/b", 5)


def test_a_listing_gap_that_only_waits_on_someone_else_opens_no_issue_and_closes_an_open_one():
    # 12-11 structure audit: connabyss issue 101 stayed open saying "nothing to do yet"
    waiting = "[Trawl on Open VSX](u) is hidden: ... (repo says 0.1.0; claim pending: https://x/17081), since t"
    for found, want in (([], []), ([{"state": "open", "number": 101, "body": d.ISSUE_MARK}], ["POST", "PATCH"])):
        writes = []
        d.sync_issue([waiting], lambda url: (200, {"items": found}), lambda m, url, body: writes.append((m, body)), False)
        assert [w[0] for w in writes] == want
        if want:
            assert "QUEUE.md" in writes[0][1]["body"] and writes[1][1] == {"state": "closed"}
    writes = []  # a gap CH can act on still opens it
    d.sync_issue(["[Bite on PyPI](u) is serving 1.0.12, repo says 1.0.13"], lambda url: (200, {"items": []}),
                 lambda m, url, body: writes.append((m, body)), False)
    assert writes[0][0] == "POST" and "@connabyss" in writes[0][1]["body"]


def test_open_vsx_gets_plain_json_and_github_keeps_its_own_media_type(monkeypatch):
    # 12-11: every Open VSX check sent GitHub's "application/vnd.github+json" and got 406 Not Acceptable, so both
    # extensions read as hidden for a day after the namespace claim was granted
    sent = []

    class Reply:
        status = 200

        def read(self):
            return b"{}"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def urlopen(req, timeout=None):
        sent.append((req.full_url, req.get_header("Accept")))
        return Reply()

    monkeypatch.setattr(d.urllib.request, "urlopen", urlopen)
    d.fetch("https://open-vsx.org/api/connabyss/trawl-lang")
    d.fetch(f"{d.API}/repos/connabyss/trawl", "t")
    assert sent == [("https://open-vsx.org/api/connabyss/trawl-lang", "application/json"),
                    (f"{d.API}/repos/connabyss/trawl", "application/vnd.github+json")]

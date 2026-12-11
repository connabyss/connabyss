"""Never again: every problem CH catches becomes a lesson with a guard.

lessons/lessons.json is the list; LESSONS.md is built from it. Each lesson has:
  date     when it was caught
  caught   what went wrong, in plain words (blameless: what happened, not who)
  why      why it got past us
  receipt  a link to the fix (PR, commit, issue)
  guard    what stops it coming back: "owner/repo:path" (a test or check file that must exist)
           or "owner/repo:path#text" (that file must contain the text, e.g. a ship-gate rule id),
           or "pending" while the guard is being built

The rule with teeth: a "pending" guard is allowed for 7 days. After that `check` fails, so a lesson
can't be written down and then forgotten. `check --remote` also asks GitHub that every guard file
really exists (public repos, any token).

    python lesson.py add --caught "..." --why "..." --receipt URL [--guard owner/repo:path] [--date YYYY-MM-DD]
    python lesson.py build            rewrite LESSONS.md from lessons.json
    python lesson.py check [--remote] fail on a missing field, an overdue pending guard, or a stale LESSONS.md
No AI, no API key, standard library only.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "lessons" / "lessons.json"
PAGE = ROOT / "LESSONS.md"
PENDING_DAYS = 7
FIELDS = ("date", "caught", "why", "receipt", "guard")

HEAD = """# Lessons

Every time something slips past us and CH (the maintainer) catches it, it goes here: what happened, why it got
past us, the fix, and the **guard** that stops it coming back. A guard is a test or a check that runs in CI. No
blame, just the fix and the guard.

A lesson with no guard yet may say "pending" for {days} days. After that, CI goes red until it has one. So a
lesson can't be written down and forgotten.

Add one: `python .github/scripts/lesson.py add --caught "..." --why "..." --receipt <PR link> --guard owner/repo:path`.
Built from [lessons/lessons.json](lessons/lessons.json); don't edit this page by hand.

**{n} lessons · {g} guarded · {p} guard pending**

| Date | What got past us | Why | Fix | Guard |
|---|---|---|---|---|
"""


def load():
    return json.loads(DATA.read_text(encoding="utf-8"))


def save(lessons):
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.write_text(json.dumps(lessons, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def guard_link(guard):
    if guard == "pending":
        return "pending"
    repo, _, rest = guard.partition(":")
    path, _, needle = rest.partition("#")
    url = f"https://github.com/{repo}/blob/HEAD/{path}"
    label = f"{repo.split('/')[-1]}/{path}" + (f" ({needle})" if needle else "")
    return f"[{label}]({url})"


def receipt_label(url):
    parts = url.rstrip("/").split("/")
    if len(parts) >= 7 and parts[5] in ("pull", "issues", "commit"):
        return f"{parts[4]} #{parts[6]}" if parts[5] != "commit" else f"{parts[4]} {parts[6][:7]}"
    return "link"


def cell(text):
    return text.replace("|", "\\|").replace("\n", " ")


def render(lessons):
    rows = sorted(lessons, key=lambda x: (x["date"], x["caught"]), reverse=True)
    pend = sum(1 for x in lessons if x["guard"] == "pending")
    out = HEAD.format(days=PENDING_DAYS, n=len(lessons), g=len(lessons) - pend, p=pend)
    for x in rows:
        out += (f"| {x['date']} | {cell(x['caught'])} | {cell(x['why'])} | "
                f"[{receipt_label(x['receipt'])}]({x['receipt']}) | {guard_link(x['guard'])} |\n")
    return out


def problems(lessons, today):
    out = []
    for i, x in enumerate(lessons, 1):
        miss = [f for f in FIELDS if not str(x.get(f, "")).strip()]
        if miss:
            out.append(f"lesson {i}: missing {', '.join(miss)}")
            continue
        try:
            d = date.fromisoformat(x["date"])
        except ValueError:
            out.append(f"lesson {i}: date {x['date']!r} isn't YYYY-MM-DD")
            continue
        if not x["receipt"].startswith("https://"):
            out.append(f"lesson {i}: the receipt must be a link")
        g = x["guard"]
        if g == "pending":
            if today > d + timedelta(days=PENDING_DAYS):
                out.append(f"lesson {i} ({x['caught'][:50]}): guard still pending after {PENDING_DAYS} days")
        elif ":" not in g or g.count("/") < 2:
            out.append(f"lesson {i}: guard {g!r} should look like owner/repo:path or owner/repo:path#text")
    return out


def fetch_file(repo, path, opener=urllib.request.urlopen):
    req = urllib.request.Request(f"https://api.github.com/repos/{repo}/contents/{urllib.parse.quote(path)}",
                                 headers={"User-Agent": "lessons", "Accept": "application/vnd.github.raw"})
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        req.add_header("Authorization", "Bearer " + token)
    with opener(req, timeout=30) as r:
        return r.read().decode("utf-8", "replace")


def remote_problems(lessons, fetch=fetch_file, here=None, root=ROOT):
    """Every guard file must exist (and hold its text). A guard in THIS repo is read from the checkout, so a pull
    request can add a lesson and its guard test together (on GitHub's main the test isn't there yet)."""
    here = (here or os.environ.get("GITHUB_REPOSITORY") or "connabyss/connabyss").lower()
    out = []
    for x in lessons:
        g = x.get("guard", "")
        if g == "pending" or ":" not in g:
            continue
        repo, _, rest = g.partition(":")
        path, _, needle = rest.partition("#")
        if repo.lower() == here:
            local = Path(root) / path
            if not local.is_file():
                out.append(f"guard {g}: {path} not found in this repo")
                continue
            text = local.read_text(encoding="utf-8", errors="replace")
        else:
            try:
                text = fetch(repo, path)
            except urllib.error.HTTPError as e:
                out.append(f"guard {g}: {path} not found in {repo} (HTTP {e.code})")
                continue
        if needle and needle not in text:
            out.append(f"guard {g}: {path} no longer contains {needle!r}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="Never-again lessons")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("add")
    a.add_argument("--caught", required=True)
    a.add_argument("--why", required=True)
    a.add_argument("--receipt", required=True)
    a.add_argument("--guard", default="pending")
    a.add_argument("--date", default=date.today().isoformat())
    sub.add_parser("build")
    c = sub.add_parser("check")
    c.add_argument("--remote", action="store_true")
    args = ap.parse_args(argv)
    lessons = load() if DATA.exists() else []
    if args.cmd == "add":
        lessons.append({"date": args.date, "caught": args.caught, "why": args.why,
                        "receipt": args.receipt, "guard": args.guard})
        bad = problems(lessons[-1:], date.today())
        if bad:
            print("\n".join(bad), file=sys.stderr)
            return 1
        save(lessons)
        PAGE.write_text(render(lessons), encoding="utf-8")
        print(f"Added lesson {len(lessons)}. Commit lessons/lessons.json and LESSONS.md.")
        return 0
    if args.cmd == "build":
        PAGE.write_text(render(lessons), encoding="utf-8")
        return 0
    bad = problems(lessons, date.today())
    if not PAGE.exists() or PAGE.read_text(encoding="utf-8") != render(lessons):
        bad.append("LESSONS.md is out of date: run python .github/scripts/lesson.py build")
    if args.remote:
        bad += remote_problems(lessons)
    print("\n".join(bad) if bad else f"{len(lessons)} lessons, all fine.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

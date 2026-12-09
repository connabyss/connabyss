"""Retired wording stays retired. CH 12-09: the art's docstring still said "top = midnight ET, bottom = 11 pm",
which we had dropped from the README and caption on 12-08 because it reads as if a thread's height tells its time
(the currents carry threads anywhere). This scans every tracked text file, so the phrase can't come back anywhere:
README, scripts, docstrings, and the code that writes DNA.md and the captions."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RETIRED = {  # pattern: why it's gone
    r"top\s*=\s*midnight": "a thread's height doesn't tell its time",
    r"bottom\s*=\s*11\s*pm": "a thread's height doesn't tell its time",
    r"band of the hour": "a thread's height doesn't tell its time",
}
SKIP = {"tests/test_wording.py", "tests/test_refresh.py"}  # these two name the phrases to check they're absent


def test_retired_phrases_never_come_back():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    hits = []
    for name in files:
        if name in SKIP or Path(name).suffix in {".png", ".webp", ".ttf", ".gif", ".jpg", ".ico"}:
            continue
        try:
            text = (ROOT / name).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        for pat, why in RETIRED.items():
            for m in re.finditer(pat, text, re.I):
                line = text.count("\n", 0, m.start()) + 1
                hits.append(f"{name}:{line}: '{m.group(0)}' ({why})")
    assert not hits, "retired wording is back:\n" + "\n".join(hits)

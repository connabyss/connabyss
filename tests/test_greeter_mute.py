"""The Greeter stays muted toward outside contributors while ROBOTS_QUIET is "true" (CH 12-12 "ok mute")."""
import re
from pathlib import Path

FLOW = (Path(__file__).resolve().parents[1] / ".github" / "workflows" / "welcome.yml").read_text(encoding="utf-8")


def test_the_greeter_is_muted_and_says_no_hello_while_it_is():
    assert re.search(r"\n  ROBOTS_QUIET: \"true\"\n", FLOW.split("\njobs:", 1)[0])
    first_issue = FLOW.split("\n  first-issue:\n", 1)[1].split("\n  pull-requests:\n", 1)[0]
    assert first_issue.index("\"${ROBOTS_QUIET:-}\" = \"true\"") < first_issue.index("/comments\" -f body=")
    hello = FLOW.split("elif [ \"$state\" = \"open\" ]; then\n", 1)[1].split("\n", 1)[0]
    assert "\"${ROBOTS_QUIET:-}\" = \"true\"" in hello and "continue" in hello

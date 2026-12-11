# Lessons

Every time something slips past us and CH (the maintainer) catches it, it goes here: what happened, why it got
past us, the fix, and the **guard** that stops it coming back. A guard is a test or a check that runs in CI. No
blame, just the fix and the guard.

A lesson with no guard yet may say "pending" for 7 days. After that, CI goes red until it has one. So a
lesson can't be written down and forgotten.

Add one: `python .github/scripts/lesson.py add --caught "..." --why "..." --receipt <PR link> --guard owner/repo:path`.
Built from [lessons/lessons.json](lessons/lessons.json); don't edit this page by hand.

**11 lessons · 7 guarded · 4 guard pending**

| Date | What got past us | Why | Fix | Guard |
|---|---|---|---|---|
| 2026-12-11 | Trawl PR 157 thanked a contributor by first name for his issue 151 feedback, with no link to the issue and no @mention, so he never saw the credit. | Copy Desk checked spelling and footers, not whether the people and issues we name are linked. | [trawl #157](https://github.com/connabyss/trawl/pull/157) | pending |
| 2026-12-11 | The pinned welcome posts on bite, trawl and past-forever offered starter issues that had been closed for days (trawl 84 and 82, past-forever 91 and 49) and a claude.ai link strangers can't open. | Posts were checked once when written; nothing re-read them after the issues they offer closed. | [link](https://github.com/connabyss/trawl/discussions/89) | pending |
| 2026-12-11 | The night shift's ping on an outside contributor's PR (connabyss PR 88) told CH it was 'opened as you'. The contributor opened it. | The ping's default reason assumed every profile PR was CH's and never read the real author; its tests only used CH's own PRs, and no robot read what our bots said about people. | [bite #398](https://github.com/connabyss/bite/pull/398) | pending |
| 2026-12-11 | The Findability report (connabyss issue 36) kept reopening with Scorecard pinning findings on trawl and past-forever, and nobody picked it up until CH did. | A robot report issue with no assignee looks handled; no one was named to own robot reports. | [connabyss #36](https://github.com/connabyss/connabyss/issues/36) | pending |
| 2026-12-11 | A first-time contributor's PR here (connabyss PR 88) was merged with no thank-you. | The welcome and thank-you bot only lived in bite, trawl and past-forever, and nothing listed which repos take outside PRs without it. | [connabyss #89](https://github.com/connabyss/connabyss/pull/89) | [connabyss/tests/test_watchdog.py (test_repo_with_an_outside_pull_request_and_no_welcome_bot_is_flagged)](https://github.com/connabyss/connabyss/blob/HEAD/tests/test_watchdog.py) |
| 2026-12-09 | Wording fixed on 12-08 (the old line saying a thread's height tells its hour was wrong) was changed in the README and the caption but survived in paint.py's docstring. | We fixed the copies we were looking at and never searched every repo for the old phrase. | [connabyss #59](https://github.com/connabyss/connabyss/pull/59) | [connabyss/tests/test_wording.py (test_retired_phrases_never_come_back)](https://github.com/connabyss/connabyss/blob/HEAD/tests/test_wording.py) |
| 2026-12-09 | The run timeline's marks and the phone headline lines were too small to tap (27 px; a thumb needs 44), and the page ran 60 px wider than the window. | Nobody measured tap sizes or page width; it looked fine with a mouse. | [connabyss.github.io #22](https://github.com/connabyss/connabyss.github.io/pull/22) | [connabyss.github.io/tests/room_use.js](https://github.com/connabyss/connabyss.github.io/blob/HEAD/tests/room_use.js) |
| 2026-12-09 | The profile art's caption couldn't be read where it sat over bright white and pink threads. | Contrast was checked against the dark background, not against the picture under the text. | [connabyss #63](https://github.com/connabyss/connabyss/pull/63) | [connabyss/.github/workflows/art.yml (ship-gate/gate.py picture)](https://github.com/connabyss/connabyss/blob/HEAD/.github/workflows/art.yml) |
| 2026-12-09 | A Scorecard code scanning alert on Trawl sat for 18 hours until CH spotted it. | No robot could read code scanning alerts, so nobody owned them. | [trawl #132](https://github.com/connabyss/trawl/pull/132) | [trawl/.github/workflows/scorecard.yml (scorecard-sarif)](https://github.com/connabyss/trawl/blob/HEAD/.github/workflows/scorecard.yml) |
| 2026-12-08 | The Machine Room's first phone screen was crowded: too many lines and numbers before you could tell what the page is. | We checked the page on a desktop screen and only glanced at the phone. | [connabyss.github.io #20](https://github.com/connabyss/connabyss.github.io/pull/20) | [connabyss.github.io/tests/room_phone.js](https://github.com/connabyss/connabyss.github.io/blob/HEAD/tests/room_phone.js) |
| 2026-12-08 | The Machine Room's art key said which height means which hour, but the threads run diagonally, so a visitor couldn't read it. | We wrote the key from how the code lays threads out, not from what a viewer sees, and never had a fresh reader explain it back. | [connabyss.github.io #19](https://github.com/connabyss/connabyss.github.io/pull/19) | [connabyss.github.io/tests/room_use.js (retired wording is back on the page)](https://github.com/connabyss/connabyss.github.io/blob/HEAD/tests/room_use.js) |

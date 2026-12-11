## Ship gate

**No new problems.** Nothing this pull request adds failed a check.
11 older problem(s) were already on the base branch (listed below, not blocking).

| page | phone (390 px) | PC (1280 px) |
|---|---|---|
| profile | <img src="https://raw.githubusercontent.com/connabyss/connabyss/gate-shots/pr-110/profile-phone.jpg" width="195"> | <img src="https://raw.githubusercontent.com/connabyss/connabyss/gate-shots/pr-110/profile-desktop.jpg" width="420"> |

### Already on the base branch

| page | size | problem | what | details |
|---|---|---|---|---|
| profile | phone | too small to tap | How they work, and how sure they are | 358 x 24 px, needs 44 x 44 |
| profile | phone | text too small | text in picture shift-runs-phone.png | too small to read: "robot" 9.0 px, "runs" 9.0 px |
| profile | phone | text too small | text in picture shift-merged-phone.png | too small to read: "across" 9.0 px, "repos" 9.0 px |
| profile | phone | text too small | text in picture shift-siege-phone.png | too small to read: "attacks" 9.0 px, "Past" 9.0 px, "Forever" 9.0 px |
| profile | phone | hard to read | text in picture card-bite.png | hard to read against what's behind it: "no" 3.2:1, "undo" 2.4:1, "test" 3.4:1, "no" 3.2:1, "UNDO" 1.7:1, "NO" 1.7:1 |
| profile | phone | hard to read | text in picture card-pf.png | hard to read against what's behind it: "Past" 3.4:1, "xX" 2.7:1, "«918212890625" 3.3:1, "yes" 3.1:1, "random" 3.2:1, "wrong" 3.4:1 |
| profile | phone | hard to read | text in picture card-trawl.png | hard to read against what's behind it: "Trawl" 3.1:1, "1490709825264" 3.2:1, "new" 2.2:1, "how" 2.1:1, "were" 1.7:1, "found" 2.6:1 |
| profile | desktop | hard to read | text in picture shift-siege.png | hard to read against what's behind it: "on" 3.4:1 |
| profile | desktop | hard to read | text in picture card-bite.png | hard to read against what's behind it: "no" 3.0:1, "UNDO" 1.8:1, "NO" 1.5:1 |
| profile | desktop | hard to read | text in picture card-pf.png | hard to read against what's behind it: "Past" 2.9:1 |
| profile | desktop | hard to read | text in picture card-trawl.png | hard to read against what's behind it: "Trawl" 3.1:1, "new" 2.1:1, "how" 3.0:1, "were" 1.4:1 |


<sub>Checks: contrast (WCAG AA, also text inside pictures via OCR), tap size, sideways scroll and cut-off text, words on the first phone screen, tiny text. Settings and exceptions: `.github/ship-gate.json`.</sub>

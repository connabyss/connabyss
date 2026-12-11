## Ship gate

**No new problems.** Nothing this pull request adds failed a check.
10 older problem(s) were already on the base branch (listed below, not blocking).

| page | phone (390 px) | PC (1280 px) |
|---|---|---|
| profile | <img src="https://raw.githubusercontent.com/connabyss/connabyss/gate-shots/pr-81/profile-phone.jpg" width="195"> | <img src="https://raw.githubusercontent.com/connabyss/connabyss/gate-shots/pr-81/profile-desktop.jpg" width="420"> |

### Already on the base branch

| page | size | problem | what | details |
|---|---|---|---|---|
| profile | phone | too small to tap | Bite: did your fix really fix it? Two fixes from b (and 2 more like it) | 118.1 x 17 px, needs 44 x 44 |
| profile | phone | too small to tap | How they work, and how sure they are | 358 x 24 px, needs 44 x 44 |
| profile | phone | crowded | first phone screen | 97 words on the first screen, max 70 |
| profile | phone | hard to read | text in picture card-bite.png | hard to read against what's behind it: "undo" 2.6:1, "test" 3.2:1, "UNDO" 2.1:1, "NO" 1.8:1, "TEST" 2.9:1, "FAILS" 2.9:1 |
| profile | phone | hard to read | text in picture card-pf.png | hard to read against what's behind it: "end" 3.0:1, "xX" 3.0:1, "yes" 3.0:1, "unbroken" 3.4:1, "break" 2.6:1 |
| profile | phone | hard to read | text in picture card-trawl.png | hard to read against what's behind it: "numbers" 3.3:1, "new" 2.2:1, "how" 2.4:1, "were" 1.8:1, "found" 2.9:1 |
| profile | desktop | too small to tap | a (and 2 more like it) | 830 x 17 px, needs 24 x 24 |
| profile | desktop | hard to read | text in picture card-bite.png | hard to read against what's behind it: "undo" 2.6:1, "UNDO" 1.8:1, "NO" 1.5:1 |
| profile | desktop | hard to read | text in picture card-pf.png | hard to read against what's behind it: "Past" 2.9:1, "break" 3.4:1 |
| profile | desktop | hard to read | text in picture card-trawl.png | hard to read against what's behind it: "Trawl" 3.0:1, "new" 2.5:1, "how" 2.7:1, "were" 1.5:1 |


<sub>Checks: contrast (WCAG AA, also text inside pictures via OCR), tap size, sideways scroll and cut-off text, words on the first phone screen, tiny text. Settings and exceptions: `.github/ship-gate.json`.</sub>

# The crew, and what it costs

The top of my profile says **one person, a crew of robots, $0 in robot wages**. Here is what that means, so you can
check it instead of taking my word for it.

## The robots

Every robot is a scheduled job you can open and read. The [Machine Room](https://connabyss.github.io/room/) lists
them all, live, with each one's last run and its log. Almost all are GitHub Actions workflows in my public repos:
they review pull requests, run tests and fuzzers, throw loops at Past Forever, check the docs still match the code,
greet newcomers, repaint this profile and watch each other for missed runs. A few run on my own PC: Night Clerk, a
small open model in LM Studio that explains pull requests in plain words and answers `/pf` and `/trawl` questions.

The shift report's numbers come from the same places: runs from the Machine Room, merged pull requests from a GitHub
search (the tile links it), attacks from the [Siege log](https://github.com/connabyss/past-forever/blob/main/siege/README.md),
and the a(13) hunt from [the issue Night Clerk keeps up to date](https://github.com/connabyss/trawl/issues/127).

## What "$0 in robot wages" covers

- **GitHub Actions** minutes are free on public repos (see Actions on [GitHub's pricing page](https://github.com/pricing)).
- **Night Clerk** is an open model on my own graphics card. No API, no per-call bill. My power bill is real, though.
- None of the robots calls a paid AI API.

## What it doesn't cover

I pay for a Claude plan. Claude and I write most of the code together, and Claude opens most of the pull requests
and merges them under my account once every check is green and every bot comment is handled. That's me plus a paid
AI doing the building. The robots are the shift that keeps it running while I'm at work, and the robots are
the $0 part. A pull request a robot merged on its own counts as "merged by a robot" on the tile; one Claude merged
through my account doesn't, so that number only ever undersells.

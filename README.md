## CH

I build programming languages and developer tools, mostly in Python, JavaScript and C. I work with AI coding agents, and every fix ships with a test that fails without it.

<!--
*1 he says "I". the build log says otherwise.
   word 1 of 12: he
   next: he never reads response headers. i live in them.
         curl -I https://above-your-pay-grade.connabyss.workers.dev
-->

### Projects

**[Bite](https://github.com/connabyss/bite)**: checks whether commits that say "fixed" are actually guarded by a test. It takes each fix back out of a copy of the project and reruns the tests; if they still pass, nothing guards the fix. Free, no API key needed.
`pip install bite-check` · [Docs](https://github.com/connabyss/bite#readme) · <!-- auto:bite-version -->
[v1.0.9 on PyPI](https://pypi.org/project/bite-check/)
<!-- /auto:bite-version -->
Listed on the [official MCP Registry](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.connabyss/bite) as `io.github.connabyss/bite` and on [mcpservers.org](https://mcpservers.org/servers/connabyss/bite).
[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/connabyss/bite)

**[Past Forever](https://github.com/connabyss/past-forever)**: a language that evaluates infinite loops in 10-adic arithmetic. It prints `proved` only when a rule in the engine proves the answer.
[Playground](https://connabyss.github.io/past-forever/) · [Hall of Fame](https://github.com/connabyss/past-forever/blob/main/HALL_OF_FAME.md)

<a href="https://connabyss.github.io/past-forever/"><img src="https://raw.githubusercontent.com/connabyss/past-forever/main/media/playground.gif" width="420" alt="Recorded in the Past Forever playground: x = 1 / 7 gives …857142857143, and x × 7 gives exactly 1. Then x = 5, forever: x = x × x gives …918212890625."></a>

**[Trawl](https://github.com/connabyss/trawl)**: a stack language for searching the integers, with a Python reference interpreter and a native compiler through C. Its searches found three new terms of [OEIS A343507](https://oeis.org/A343507).
[Playground](https://connabyss.github.io/trawl/) · [Benchmark](https://github.com/connabyss/trawl/blob/main/docs/BENCHMARK.md)

### Merged upstream

- [z88dk #3344](https://github.com/z88dk/z88dk/pull/3344): three peephole rules in the zsdcc C compiler read register A after it was reloaded
- [Zephyr west #1013](https://github.com/zephyrproject-rtos/west/pull/1013): crash on a reserved project name in a manifest
- [Tencent teamai-cli #1669](https://github.com/Tencent/teamai-cli/pull/1669), [#1671](https://github.com/Tencent/teamai-cli/pull/1671): secrets in tool arguments leaked into session logs
- [django-modeltranslation #832](https://github.com/deschler/django-modeltranslation/pull/832): deleting a related row left translated columns set
- [prosemirror-py #336](https://github.com/fellowapp/prosemirror-py/pull/336): a memory leak a commit said was fixed, and wasn't
- [h2 #1343](https://github.com/python-hyper/h2/pull/1343), [LightRAG #4664](https://github.com/HKUDS/LightRAG/pull/4664), [PraisonAI #6900](https://github.com/MervinPraison/PraisonAI/pull/6900), [#6901](https://github.com/MervinPraison/PraisonAI/pull/6901)

[Full list](CONTRIBUTIONS.md)

### Other

- [OEIS A402223](https://oeis.org/A402223), my own integer sequence
- [Unknown Process](https://connabyss.itch.io/unknown-process), a browser game: ranked #1 for Creative use of AI in the Official AI Game Jam ([results](https://itch.io/jam/official-ai-game-jam/results))
- [The Shifting House](https://connabyss.itch.io/the-shifting-house), a browser puzzle-horror game for GitHub Game Off 2026: a house that rewrites its own code to keep you in ([source](https://github.com/connabyss/shift-change))

<!-- auto:sponsors -->

<!-- /auto:sponsors -->

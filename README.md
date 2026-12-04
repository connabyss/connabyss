## CH

<p align="center"><img src="https://raw.githubusercontent.com/connabyss/connabyss/wall/wall.jpg" width="100%" alt="A machine room wall, repainted every hour by GitHub Actions: a counter of pull requests merged into other people's code, the Past Forever sign counting the days since anyone broke it, and a time card stamped with my newest commits."></p>

I build programming languages and developer tools, mostly in Python, JavaScript and C. I work with AI coding agents, and every fix ships with a test that fails without it.

Hire me on Fiverr. Every fix comes with a test that proves it:

- [Fix your Lovable, Bolt or Replit app](https://www.fiverr.com/s/L3vKXm0)
- [Fix bugs in your Python or JavaScript app](https://www.fiverr.com/s/WeodboX)
- [Add automated tests to your project](https://www.fiverr.com/s/NedpW4p)
- [Build a three.js 3D scene, with photoreal Blender renders](https://www.fiverr.com/s/jyobyzv)

<!-- auto:latest-post -->
Latest post: [Claude said it fixed a memory leak. 20,000 documents later, the cache still had all 20,000.](https://dev.to/connabyss/claude-said-it-fixed-a-memory-leak-20000-documents-later-the-cache-still-had-all-20000-4g37)
<!-- /auto:latest-post -->

<!--
*1 he says "I". the build log says otherwise.
   word 1 of 12: he
   next: he never reads response headers. i live in them.
         curl -I https://above-your-pay-grade.connabyss.workers.dev
-->

### Projects

**[Bite](https://github.com/connabyss/bite)**: checks whether commits that say "fixed" are actually guarded by a test. It takes each fix back out of a copy of the project and reruns the tests; if they still pass, nothing guards the fix. Free, no API key needed.
`pip install bite-check` · [Docs](https://github.com/connabyss/bite#readme) · <!-- auto:bite-version -->
[v1.0.12 on PyPI](https://pypi.org/project/bite-check/)
<!-- /auto:bite-version -->
Listed on the [official MCP Registry](https://registry.modelcontextprotocol.io/v0/servers?search=io.github.connabyss/bite) as `io.github.connabyss/bite` and on [mcpservers.org](https://mcpservers.org/servers/connabyss/bite).
[![Listed on mcpservers.org](https://mcpservers.org/badge.svg)](https://mcpservers.org/servers/connabyss/bite)

**[Past Forever](https://github.com/connabyss/past-forever)**: a language that evaluates infinite loops in 10-adic arithmetic. It prints `proved` only when a rule in the engine proves the answer.
[Playground](https://connabyss.github.io/past-forever/) · [Hall of Fame](https://github.com/connabyss/past-forever/blob/main/HALL_OF_FAME.md)

<a href="https://connabyss.github.io/past-forever/"><img src="https://raw.githubusercontent.com/connabyss/past-forever/main/media/playground.gif" width="420" alt="Recorded in the Past Forever playground: x = 1 / 7 gives …857142857143, and x × 7 gives exactly 1. Then x = 5, forever: x = x × x gives …918212890625."></a>

**[Trawl](https://github.com/connabyss/trawl)**: a stack language for searching the integers, with a Python reference interpreter and a native compiler through C. Its searches found three new terms of [OEIS A343507](https://oeis.org/A343507).
[Playground](https://connabyss.github.io/trawl/) · [Benchmark](https://github.com/connabyss/trawl/blob/main/docs/BENCHMARK.md)

### Merged upstream

Fixes and tests I've sent to other projects, most found with [Bite](https://github.com/connabyss/bite). This list updates itself every day.

<!-- auto:merged-wall -->
**46 pull requests merged into 24 other projects**, newest first:

**PraisonAI** [#6928](https://github.com/MervinPraison/PraisonAI/pull/6928) [#6902](https://github.com/MervinPraison/PraisonAI/pull/6902) [#6901](https://github.com/MervinPraison/PraisonAI/pull/6901) [#6900](https://github.com/MervinPraison/PraisonAI/pull/6900) [#6772](https://github.com/MervinPraison/PraisonAI/pull/6772) · **z88dk** [#3344](https://github.com/z88dk/z88dk/pull/3344) · **pr-agent** [#5174](https://github.com/The-PR-Agent/pr-agent/pull/5174) · **LightRAG** [#4664](https://github.com/HKUDS/LightRAG/pull/4664) · **spantruth** [#71](https://github.com/Plexito-de/spantruth/pull/71) · **django-modeltranslation** [#832](https://github.com/deschler/django-modeltranslation/pull/832) [#831](https://github.com/deschler/django-modeltranslation/pull/831) · **docling-pipelines** [#686](https://github.com/docling-project/docling-pipelines/pull/686) · **wardeniq** [#215](https://github.com/adlerqa/wardeniq/pull/215) [#216](https://github.com/adlerqa/wardeniq/pull/216) · **claude-seo** [#392](https://github.com/AgriciDaniel/claude-seo/pull/392) · **pydynox** [#573](https://github.com/ferrumio/pydynox/pull/573) · **pyclibrary** [#103](https://github.com/MatthieuDartiailh/pyclibrary/pull/103) [#104](https://github.com/MatthieuDartiailh/pyclibrary/pull/104) [#100](https://github.com/MatthieuDartiailh/pyclibrary/pull/100) [#101](https://github.com/MatthieuDartiailh/pyclibrary/pull/101) [#99](https://github.com/MatthieuDartiailh/pyclibrary/pull/99) [#97](https://github.com/MatthieuDartiailh/pyclibrary/pull/97) [#96](https://github.com/MatthieuDartiailh/pyclibrary/pull/96) [#95](https://github.com/MatthieuDartiailh/pyclibrary/pull/95) [#94](https://github.com/MatthieuDartiailh/pyclibrary/pull/94) [#98](https://github.com/MatthieuDartiailh/pyclibrary/pull/98) [#93](https://github.com/MatthieuDartiailh/pyclibrary/pull/93) · **cachetools** [#458](https://github.com/tkem/cachetools/pull/458) · **prosemirror-py** [#336](https://github.com/fellowapp/prosemirror-py/pull/336) [#337](https://github.com/fellowapp/prosemirror-py/pull/337) · **h2 (HTTP/2)** [#1343](https://github.com/python-hyper/h2/pull/1343) · **Tencent teamai-cli** [#1671](https://github.com/Tencent/teamai-cli/pull/1671) [#1669](https://github.com/Tencent/teamai-cli/pull/1669) · **mkdocs-htmlproofer-plugin** [#126](https://github.com/manuzhang/mkdocs-htmlproofer-plugin/pull/126) · **kin-openapi** [#1412](https://github.com/getkin/kin-openapi/pull/1412) · **drf-pydantic** [#55](https://github.com/georgebv/drf-pydantic/pull/55) [#52](https://github.com/georgebv/drf-pydantic/pull/52) [#56](https://github.com/georgebv/drf-pydantic/pull/56) [#54](https://github.com/georgebv/drf-pydantic/pull/54) [#53](https://github.com/georgebv/drf-pydantic/pull/53) · **pamqp** [#86](https://github.com/gmr/pamqp/pull/86) · **mizani** [#90](https://github.com/has2k1/mizani/pull/90) · **midea-lan** [#251](https://github.com/wuwentao/midea-lan/pull/251) · **Zephyr west** [#1013](https://github.com/zephyrproject-rtos/west/pull/1013) · **text-to-cad** [#708](https://github.com/earthtojake/text-to-cad/pull/708) · **django-tailwind-cli** [#232](https://github.com/django-commons/django-tailwind-cli/pull/232)
<!-- /auto:merged-wall -->

[Every one with what it fixed](CONTRIBUTIONS.md)

### Other

- [OEIS A402223](https://oeis.org/A402223), my own integer sequence
- [Unknown Process](https://connabyss.itch.io/unknown-process), a browser game: ranked #1 for Creative use of AI in the Official AI Game Jam ([results](https://itch.io/jam/official-ai-game-jam/results))
- [The Shifting House](https://connabyss.itch.io/the-shifting-house), a browser puzzle-horror game for GitHub Game Off 2026: a house that rewrites its own code to keep you in ([source](https://github.com/connabyss/shift-change))

<!-- auto:sponsors -->

<!-- /auto:sponsors -->

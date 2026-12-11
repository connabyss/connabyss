# Contributions

Fixes and tests I've sent to other projects, most found with [Bite](https://github.com/connabyss/bite).

## Merged

Every pull request of mine merged into another project, newest first. This list updates itself every day.

<!-- auto:merged-all -->
- **indexmap**
  - Add tests for get_key_value_mut and split_at_checked ([#455](https://github.com/indexmap-rs/indexmap/pull/455))
- **PyBoy**
  - Emulate the DMG STAT write quirk ([#453](https://github.com/Baekalfen/PyBoy/pull/453))
- **pldb**
  - Add Trawl and Past Forever ([#700](https://github.com/breck7/pldb/pull/700))
- **lumibot**
  - Pin the clock for the daily gap marker age check ([#1344](https://github.com/Lumiwealth/lumibot/pull/1344))
- **PraisonAI**
  - Convert Enum, date, UUID, Decimal and Path tool arguments ([#6928](https://github.com/MervinPraison/PraisonAI/pull/6928))
  - Remove the redundant guarded shared-memory loop ([#6902](https://github.com/MervinPraison/PraisonAI/pull/6902))
  - Log tool files that fail to load instead of dropping them ([#6901](https://github.com/MervinPraison/PraisonAI/pull/6901))
  - Record usage and skip empty chunks in the verbose stream ([#6900](https://github.com/MervinPraison/PraisonAI/pull/6900))
  - Pin that a drive-relative id is never read as a legacy artifact dir ([#6772](https://github.com/MervinPraison/PraisonAI/pull/6772))
- **z88dk**
  - Zsdcc - stop 606e, 397k3 and 414d from reading A after it is reloaded ([#3344](https://github.com/z88dk/z88dk/pull/3344))
- **pr-agent**
  - Cover undecodable diffs on --stdin and --diff-file ([#5174](https://github.com/The-PR-Agent/pr-agent/pull/5174))
- **LightRAG**
  - Pin the UNKNOWN placeholder kept as the only type vote ([#4664](https://github.com/HKUDS/LightRAG/pull/4664))
- **spantruth**
  - Print the note for a fixed-upstream finding ([#71](https://github.com/Plexito-de/spantruth/pull/71))
- **django-modeltranslation**
  - Clear every column of a translated SET_NULL relation on delete (#823) ([#832](https://github.com/deschler/django-modeltranslation/pull/832))
  - Restore the outer mode when auto_populate or fallbacks exits ([#831](https://github.com/deschler/django-modeltranslation/pull/831))
- **docling-pipelines**
  - Guard log helpers against missing files/unknown types; escape Drive folder names ([#686](https://github.com/docling-project/docling-pipelines/pull/686))
- **wardeniq**
  - Count distinct cases in the editor's "shared by N testcases" note ([#215](https://github.com/adlerqa/wardeniq/pull/215))
  - Store one priority vocabulary, High/Medium/Low ([#216](https://github.com/adlerqa/wardeniq/pull/216))
- **claude-seo**
  - Reject a trailing newline in --release ([#392](https://github.com/AgriciDaniel/claude-seo/pull/392))
- **pydynox**
  - Keep big integers exact in NumberSetAttribute ([#573](https://github.com/ferrumio/pydynox/pull/573))
- **pyclibrary**
  - Read a name starting with two underscores as the declared name (#53) ([#103](https://github.com/MatthieuDartiailh/pyclibrary/pull/103))
  - Divide integers like C, truncating toward zero (#65) ([#104](https://github.com/MatthieuDartiailh/pyclibrary/pull/104))
  - Don't read digits inside a name as an integer literal ([#100](https://github.com/MatthieuDartiailh/pyclibrary/pull/100))
  - Accept path-like objects such as pathlib.Path in CLibrary (#42) ([#101](https://github.com/MatthieuDartiailh/pyclibrary/pull/101))
  - Fix function macro arguments that contain parentheses ([#99](https://github.com/MatthieuDartiailh/pyclibrary/pull/99))
  - Fix hex and suffixed integer literals in #if conditions ([#97](https://github.com/MatthieuDartiailh/pyclibrary/pull/97))
  - Fix #if conditions using != always evaluating to false ([#96](https://github.com/MatthieuDartiailh/pyclibrary/pull/96))
  - Fix NameError when looking up a cached name without its prefix ([#95](https://github.com/MatthieuDartiailh/pyclibrary/pull/95))
  - Search the system include directories on Linux in find_header ([#94](https://github.com/MatthieuDartiailh/pyclibrary/pull/94))
  - Fix building a typedef of an array typedef altering the parent typedef ([#98](https://github.com/MatthieuDartiailh/pyclibrary/pull/98))
  - Fix lock_calls=True raising NameError on every function call ([#93](https://github.com/MatthieuDartiailh/pyclibrary/pull/93))
- **cachetools**
  - Tests for #451: Forward self keyword arguments in cached methods ([#458](https://github.com/tkem/cachetools/pull/458))
- **prosemirror-py**
  - Keep the resolve cache on the doc so dropped docs can be freed ([#336](https://github.com/fellowapp/prosemirror-py/pull/336))
  - Don't share an empty maps list passed to Mapping ([#337](https://github.com/fellowapp/prosemirror-py/pull/337))
- **h2 (HTTP/2)**
  - Test duplicate Host headers that the mismatch check misses ([#1343](https://github.com/python-hyper/h2/pull/1343))
- **Tencent teamai-cli**
  - Mask secrets inside tool arguments in the transcript a judge reads ([#1671](https://github.com/Tencent/teamai-cli/pull/1671))
  - Mask key=value secrets inside tool argument strings ([#1669](https://github.com/Tencent/teamai-cli/pull/1669))
- **mkdocs-htmlproofer-plugin**
  - Cover ignore_pages, ignore_urls and warn_on_ignored_urls ([#126](https://github.com/manuzhang/mkdocs-htmlproofer-plugin/pull/126))
- **kin-openapi**
  - Test deepObject array index limits ([#1412](https://github.com/getkin/kin-openapi/pull/1412))
- **drf-pydantic**
  - Backpopulate models inside lists, tuples and dicts as dicts ([#55](https://github.com/georgebv/drf-pydantic/pull/55))
  - Keep decimal_places=0 on Decimal fields ([#52](https://github.com/georgebv/drf-pydantic/pull/52))
  - Accept aliased fields when validate_pydantic is on ([#56](https://github.com/georgebv/drf-pydantic/pull/56))
  - Call default_factory per serializer, not once at class build ([#54](https://github.com/georgebv/drf-pydantic/pull/54))
  - Allow blank strings when only max_length is constrained ([#53](https://github.com/georgebv/drf-pydantic/pull/53))
- **pamqp**
  - Add regression tests for requeue=False, internal=True and naive timestamps ([#86](https://github.com/gmr/pamqp/pull/86))
- **mizani**
  - Use the smallest gap between values in precision ([#90](https://github.com/has2k1/mizani/pull/90))
- **midea-lan**
  - Count the signature in the 8370 length when no padding is needed ([#251](https://github.com/wuwentao/midea-lan/pull/251))
- **Zephyr west**
  - Fix crash on a reserved project name in from_data() ([#1013](https://github.com/zephyrproject-rtos/west/pull/1013))
- **text-to-cad**
  - Catch same-quote nested f-strings in the 3.11 floor check ([#708](https://github.com/earthtojake/text-to-cad/pull/708))
- **django-tailwind-cli**
  - Show the watcher's output with a single stylesheet ([#232](https://github.com/django-commons/django-tailwind-cli/pull/232))
<!-- /auto:merged-all -->

## Reports behind the fixes

- **prosemirror-py**: a commit said a memory leak was fixed, and it wasn't ([#335](https://github.com/fellowapp/prosemirror-py/issues/335))
- **drf-pydantic**: five conversion bugs ([#51](https://github.com/georgebv/drf-pydantic/issues/51))
- **pyclibrary**: nine bugs ([#92](https://github.com/MatthieuDartiailh/pyclibrary/issues/92))

## Reported and fixed by the maintainers

- **srptools**: four bugs ([#13](https://github.com/idlesign/srptools/issues/13))
- **resolve-robotics-uri-py**: which match counts as "first" ([#26](https://github.com/gbionics/resolve-robotics-uri-py/issues/26))

## Open

- [Everything waiting on review](https://github.com/search?q=author%3Aconnabyss+is%3Apr+is%3Aopen+-user%3Aconnabyss&type=pullrequests)

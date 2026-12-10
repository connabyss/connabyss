"""Offline tests for refresh.py, the script that rewrites the auto parts of README.md and CONTRIBUTIONS.md."""
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / ".github" / "scripts"))
import refresh  # noqa: E402


def prs(names):
    return [{"repo": f"o/{n}", "name": n, "number": i, "url": f"https://github.com/o/{n}/pull/{i}", "title": "t",
             "closed": f"2026-12-{30 - i:02d}"} for i, n in enumerate(names)]


@pytest.mark.parametrize("name,file", [(n, f) for n, (f, _) in refresh.PARTS.items()])
def test_every_part_has_its_markers_once_in_its_file(name, file):
    text = (ROOT / file).read_text(encoding="utf-8")
    assert text.count(f"<!-- auto:{name} -->") == 1 and text.count(f"<!-- /auto:{name} -->") == 1
    assert refresh.replace(text, name, "NEW").count("NEW") == 1


def test_readme_keeps_the_hidden_note_and_no_wall_of_links():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "<!--\n*1 he says" in text
    assert len(re.findall(r"\]\(https?://", text)) < 30


def oeis_json(data, offset="1,2", number=343507):
    return json.dumps([{"number": number, "data": data, "offset": offset}])


def test_oeis_terms_counts_from_our_first_index_on():
    twelve = ",".join(str(i) for i in range(12))
    assert refresh.oeis_terms("A343507", 10, oeis_json(twelve)) == 3  # a(10), a(11), a(12)
    assert refresh.oeis_terms("A343507", 10, oeis_json(twelve + ",99")) == 4  # a new term approved
    assert refresh.oeis_terms("A343507", 10, json.dumps({"results": json.loads(oeis_json(twelve))})) == 3
    with pytest.raises(ValueError):
        refresh.oeis_terms("A343507", 10, oeis_json("1,2,3"))
    with pytest.raises(ValueError):
        refresh.oeis_terms("A343507", 10, oeis_json(twelve, number=1))


WALL = {"merged": 47, "projects": 25, "oeis_terms": 3, "pf": {"days": 16, "count": 8}}


def test_sun_img_is_one_line_and_its_address_changes_with_the_numbers():
    tag = refresh.sun_img(json.dumps(WALL))
    assert "\n" not in tag and tag.count("?v=47-25-16-3") == 2
    assert 'media="(max-width: 600px)"' in tag and "sun-phone.png" in tag and "sun.png" in tag
    assert refresh.sun_img(json.dumps({**WALL, "merged": 48})) != tag
    assert "?v=47-25-x-3" in refresh.sun_img(json.dumps({k: v for k, v in WALL.items() if k != "pf"}))


def test_sun_caption_is_one_small_line():
    cap = refresh.sun_caption(json.dumps(WALL))
    assert cap.startswith("<sub>") and cap.endswith("</sub>") and "\n" not in cap and len(cap) < 200


def test_merged_line_is_bold_count_a_few_names_and_one_link():
    line = refresh.merged_line(prs(["A", "A", "B", "C", "D", "E", "F", "G"]))
    assert line.startswith("**8 pull requests merged into 7 other people's projects**: A, B, C, D, E and 2 more.")
    assert line.count("](") == 1 and "(CONTRIBUTIONS.md)" in line and "\n" not in line
    assert " and " not in refresh.merged_line(prs(["A", "B"])).split("**")[2].split("[")[0]


def test_cards_are_one_line_each_linked_to_its_own_page_with_a_phone_swap():
    tag = refresh.cards_img(json.dumps(WALL))
    assert "\n" not in tag and tag.count("<a href=") == 6 and tag.count("<picture>") == 6
    for key, url, _ in refresh.CARDS:
        assert tag.count(f'<a href="{url}"><picture>') == 2  # once for desktops, once for phones
        assert tag.count(f"card-{key}.png?v=16") == 2
        assert f'srcset="{refresh.SUN}/card-{key}.png?v=16"' in tag  # the phone copy shows the card itself
    assert tag.count('width="33%"') == 3 and tag.count('width="100%"') == 3
    assert tag.count('media="(max-width: 600px)"') == 6 and tag.count("blank.png") == 6  # phones swap both ways
    # every picture a phone shows sits inside a link (the old stacked phone picture had none)
    assert "<picture>" not in tag.replace('"><picture>', "")
    assert "Unbroken 16 days." in tag and "…918212890625" in tag and "0.30000000000000004" in tag
    assert "Unbroken 1 day." in refresh.cards_img(json.dumps({**WALL, "pf": {"days": 1}}))
    none = refresh.cards_img(json.dumps({k: v for k, v in WALL.items() if k != "pf"}))
    assert "?v=x" in none and "Nobody has broken it yet." in none


def test_art_comes_first_links_to_the_room_and_the_long_text_is_folded():
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    assert text.index("art/art.png") < text.index("Machine Room →") < text.index("**CH**")
    assert "art/art-phone.png" in text and 'media="(max-width: 600px)"' in text.split("**CH**")[0]
    fold = text[text.index("<details>"):text.index("</details>")]
    assert "10-adic" in fold and "can't see the end" in fold and "pip install bite-check" in fold


def test_art_img_is_one_line_and_its_address_changes_each_day():
    # GitHub's phone app kept showing an old art picture (with a clipped caption) after the fix went live, 12-08
    tag = refresh.art_img(json.dumps({"now": "2026-12-08 18:30"}))
    assert "\n" not in tag and tag.count("?v=2026-12-08") == 2
    assert refresh.art_img(json.dumps({"now": "2026-12-09 00:30"})) != tag
    assert "top = midnight" not in tag and "11 pm" not in tag


LIVE = json.dumps({"count": {"runs": 1653, "failed": 2}, "hunt": {"cleared_to": 16610709825264}, "hunt_issue": 127})


def test_shift_line_links_every_number_and_the_hire_button():
    merges = [{"repo": "connabyss/bite", "number": 381, "url": "https://github.com/connabyss/bite/pull/381",
               "by": "night-clerk-bite[bot]"},
              {"repo": "connabyss/trawl", "number": 9, "url": "u9", "by": "connabyss"}]
    line = refresh.shift_line(LIVE, merges)
    assert "\n" not in line
    assert "[1,653 runs](https://connabyss.github.io/room/) (2 failed)" in line
    assert "2 pull requests merged, 1 by robots with no human ([bite 381](" in line
    assert "[a(13) hunt cleared to 16.6 trillion](https://github.com/connabyss/trawl/issues/127)" in line
    assert "$0 in robot wages" in line and line.endswith("(https://github.com/connabyss/night-shift)**")
    assert not re.search(r"(?<![\w/\[])#\d", line)  # no bare #N: GitHub would link it to this repo


def test_shift_line_with_a_quiet_day_says_less_not_zero_merges():
    line = refresh.shift_line(json.dumps({"count": {"runs": 40, "failed": 0}}), [])
    assert "failed" not in line and "merged" not in line and "hunt" not in line
    assert "[40 runs]" in line

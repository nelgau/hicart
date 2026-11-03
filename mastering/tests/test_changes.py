"""The review page's writes: only the lines changed differ."""

import difflib
import shutil
from pathlib import Path

import pytest
import yaml

from mastering import cuts, treatments

PROJECT = Path(__file__).resolve().parents[1]

ENTRIES = '''# a comment that stays

"a":
  pal: rife-4.25
  ntsc: pass
  by: guess
  note: "seeded"

"b":
  pal:
    - {frames: 0-83, method: rife-4.25}   # a comment in a rule
    - {frames: 84-, method: blend}
  ntsc: rife-4.25
  by: guess

"c":
  pal: nearest
  ntsc: pass
  by: guess
'''


def changed(before, after):
    return [line for line in difflib.ndiff(before.splitlines(), after.splitlines()) if line[:1] in "+-"]


def test_a_rule_and_its_author_change_and_nothing_else(tmp_path):
    path = tmp_path / "treatments.yaml"
    path.write_text(ENTRIES)
    treatments.change(path, "b", pal="nearest")
    treatments.change(path, "a", by="nelson", cuts="blend")
    treatments.change(path, "c", note="looked at: the hold at 40 is Alex's")
    assert path.read_text() == ENTRIES.replace(
        "  by: guess\n  note: \"seeded\"", "  cuts: blend\n  by: nelson\n  note: \"seeded\"").replace(
        "  pal:\n    - {frames: 0-83, method: rife-4.25}   # a comment in a rule\n    - {frames: 84-, method: blend}\n",
        "  pal: nearest\n") + '  note: "looked at: the hold at 40 is Alex\'s"\n'
    treatments.change(path, "a", cuts=None)
    assert yaml.safe_load(path.read_text())["a"] == {"pal": "rife-4.25", "ntsc": "pass", "by": "nelson",
                                                     "note": "seeded"}


def test_a_bad_change_leaves_the_file(tmp_path):
    path = tmp_path / "treatments.yaml"
    path.write_text(ENTRIES)
    for bad in ({"cuts": "smear"}, {"colour": "red"}):
        with pytest.raises(SystemExit):
            treatments.change(path, "a", **bad)
    assert path.read_text() == ENTRIES


def test_the_real_file_goes_through_untouched_but_for_the_change(tmp_path):
    path = tmp_path / "treatments.yaml"
    shutil.copy(PROJECT / "treatments.yaml", path)
    before = path.read_text()
    clip = next(iter(treatments.load(path)))
    was = treatments.load(path)[clip]["by"]     # every clip's nelson since 11-01; guess before
    now = "guess" if was == "nelson" else "nelson"
    treatments.change(path, clip, by=now)
    assert changed(before, path.read_text()) == [f"-   by: {was}", f"+   by: {now}"]


CUTS = '''# the cuts

"a":
  - 37      # layouts -0.11, change 82.6
  - 73      # layouts +0.47, change 75.6, borderline
  - 106     # layouts +0.27, change 65.7

"b": []

"c":
  - 5       # layouts +0.10, change 30.0
'''


def test_cuts_taken_out_looked_at_and_added(tmp_path):
    path = tmp_path / "cuts.yaml"
    path.write_text(CUTS)
    cuts.change(path, "a", remove=[37], confirm=[73], add=[90])
    cuts.change(path, "b", add=[12])
    cuts.change(path, "c", remove=[5])
    assert path.read_text() == '''# the cuts

"a":
  - 73      # layouts +0.47, change 75.6, looked at
  - 90      # added on the review page
  - 106     # layouts +0.27, change 65.7

"b":
  - 12      # added on the review page

"c": []
'''
    assert cuts.notes(path)["a"][0] == (73, "layouts +0.47, change 75.6, looked at")
    with pytest.raises(SystemExit):
        cuts.change(path, "a", remove=[1])


def test_the_real_cuts_file_goes_through_untouched_but_for_the_change(tmp_path):
    path = tmp_path / "cuts.yaml"
    shutil.copy(PROJECT / "cuts.yaml", path)
    before = path.read_text()
    found = cuts.load(path)
    clip = next(c for c, v in found.items() if v)
    cuts.change(path, clip, remove=[found[clip][0]])
    assert len(changed(before, path.read_text())) == 1
    assert cuts.load(path)[clip] == found[clip][1:]
    assert {c: [i for i, _ in v] for c, v in cuts.notes(path).items()} == cuts.load(path)


def test_an_entry_edited_as_text(tmp_path):
    path = tmp_path / "treatments.yaml"
    path.write_text(ENTRIES)
    b = ('"b":\n  pal:\n    - {frames: 0-83, method: rife-4.25}   # a comment in a rule\n'
         '    - {frames: 84-, method: blend}\n  ntsc: rife-4.25\n  by: guess\n')
    assert treatments.entry_text(path, "b") == b
    edited = ('"b":\n  pal:\n    - {frames: 0-49, method: nearest}   # the hold is Alex\'s\n'
              '    - {frames: 50-, method: rife-4.25}\n  ntsc: pass\n  by: nelson\n')
    treatments.replace(path, "b", edited, 100)
    assert path.read_text() == ENTRIES.replace(b, edited)
    for bad in ('"a":\n  pal: nearest\n',                               # another clip
                '"b":\n  pal: smear\n',                                 # no such method
                '"b": [',                                                # not YAML
                '"b":\n  pal:\n    - {frames: 0-10, method: nearest}\n',  # frames 11 to 99 left out
                '"b":\n  colour: red\n'):
        with pytest.raises(SystemExit):
            treatments.replace(path, "b", bad, 100)
    assert path.read_text() == ENTRIES.replace(b, edited)


def test_a_clips_cuts_checked(tmp_path):
    path = tmp_path / "cuts.yaml"
    path.write_text(CUTS)
    cuts.change(path, "a", checked=True)
    cuts.change(path, "b", checked=True)
    assert cuts.checked(path) == {"a", "b"}
    cuts.change(path, "a", remove=[37])            # the mark stays through a change
    assert cuts.checked(path) == {"a", "b"}
    assert '"a":  # checked\n  - 73 ' in path.read_text() and '"b": []  # checked\n' in path.read_text()
    assert cuts.load(path)["b"] == [] and [i for i, _ in cuts.notes(path)["a"]] == [73, 106]
    cuts.change(path, "b", checked=False)
    assert cuts.checked(path) == {"a"}


def test_a_method_for_one_shot(tmp_path):
    path = tmp_path / "treatments.yaml"
    path.write_text(ENTRIES)
    rule = treatments.with_shot("rife-4.25", 100, 40, 69, "nearest", "test")
    treatments.change(path, "a", pal=rule)
    assert '  pal:\n    - {frames: 0-39, method: rife-4.25}\n    - {frames: 40-69, method: nearest}\n' \
           '    - {frames: 70-, method: rife-4.25}\n  ntsc: pass\n' in path.read_text()
    entry = treatments.load(path)["a"]
    assert treatments.segments(entry["pal"], 100, "test") == [(0, 39, "rife-4.25"), (40, 69, "nearest"),
                                                               (70, 99, "rife-4.25")]
    # The shot given back: one method again.
    assert treatments.with_shot(entry["pal"], 100, 40, 69, "rife-4.25", "test") == "rife-4.25"
    # The last shot: to the end.
    assert [dict(s) for s in treatments.with_shot("blend", 100, 80, 99, "nearest", "test")] == \
        [{"frames": "0-79", "method": "blend"}, {"frames": "80-", "method": "nearest"}]


def test_each_region_accepted_in_its_own_pass(tmp_path):
    path = tmp_path / "treatments.yaml"
    path.write_text(ENTRIES)
    entry = lambda: treatments.load(str(path))["a"]
    assert treatments.accepted(entry()) == set()

    treatments.change(str(path), "a", by=treatments.by_value(entry(), {"pal"}))
    after = path.read_text()
    assert changed(ENTRIES, after) == ["-   by: guess", "+   by: {pal: nelson, ntsc: guess}"]
    assert treatments.accepted(entry()) == {"pal"}

    treatments.change(str(path), "a", by=treatments.by_value(entry(), {"pal", "ntsc"}))
    assert changed(ENTRIES, path.read_text()) == ["-   by: guess", "+   by: nelson"]
    assert treatments.accepted(entry()) == {"pal", "ntsc"}

    treatments.change(str(path), "a", by=treatments.by_value(entry(), set()))
    assert path.read_text() == ENTRIES


def test_a_by_that_isnt_one_is_refused():
    with pytest.raises(SystemExit):
        treatments.check({"a": {"pal": "pass", "by": {"pal": "someone"}}}, "t")
    with pytest.raises(SystemExit):
        treatments.check({"a": {"pal": "pass", "by": {"secam": "nelson"}}}, "t")
    treatments.check({"a": {"pal": "pass", "by": {"pal": "nelson"}}}, "t")


def test_ratings_one_line_at_a_time(tmp_path):
    from mastering import ratings
    path = str(tmp_path / "ratings.yaml")
    assert ratings.load(path) == {"weights": [1, 2, 3, 4, 5], "ratings": {}}
    ratings.rate(path, "2014-01-01.b", 4)
    ratings.rate(path, "2013-01-01.a", 5)
    ratings.rate(path, "2015-01-01.c", 1)
    before = open(path).read()
    assert ratings.load(path)["ratings"] == {"2013-01-01.a": 5, "2014-01-01.b": 4, "2015-01-01.c": 1}
    assert list(ratings.load(path)["ratings"]) == sorted(ratings.load(path)["ratings"])
    ratings.rate(path, "2014-01-01.b", 2)
    assert changed(before, open(path).read()) == ['-   "2014-01-01.b": 4', '+   "2014-01-01.b": 2']
    ratings.rate(path, "2014-01-01.b", None)
    assert "2014-01-01.b" not in ratings.load(path)["ratings"]
    ratings.set_weights(path, [1, 2, 4, 8, 16])
    assert ratings.load(path)["weights"] == [1, 2, 4, 8, 16]
    with pytest.raises(SystemExit):
        ratings.set_weights(path, [1, 2, 3, 4, 0])
    assert ratings.load(path)["weights"] == [1, 2, 4, 8, 16]      # refused: the file as it was
    with pytest.raises(ValueError):
        ratings.rate(path, "2013-01-01.a", 6)


def test_a_cards_ratings_for_the_cards_step(tmp_path):
    from mastering import ratings
    doc = {"weights": [1, 2, 4, 8, 16], "ratings": {"b": 4, "a": 5, "c": 1, "elsewhere": 2}}
    path = tmp_path / "masters" / "test" / "ratings.txt"
    ratings.write_card(str(path), doc, ["c", "a", "b", "not-rated"])
    assert path.read_text() == "weights 1 2 4 8 16\na 5\nb 4\nc 1\n"


def test_a_trim_keeps_source_frames():
    from mastering.treatments import trimmed
    assert trimmed(None, 170, "t") == (0, 169)
    assert trimmed("0-168", 170, "t") == (0, 168)
    assert trimmed("3-", 170, "t") == (3, 169)
    for bad in ("0-170", "5-5", "169-"):
        with pytest.raises(SystemExit):
            trimmed(bad, 170, "t")
    treatments.check({"a": {"pal": "pass", "trim": "0-168"}}, "t")
    for bad in ("168", "-168", "a-b", "9-3", 12):
        with pytest.raises(SystemExit):
            treatments.check({"a": {"pal": "pass", "trim": bad}}, "t")

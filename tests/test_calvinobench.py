import pytest
from PIL import Image

from atelier.bench import calvino


def test_every_brief_builds_a_packet_with_its_size_and_media_rule():
    found = calvino.cities()
    assert len(found) == 55
    for _, slug in found:
        brief = calvino.brief_path(slug).read_text(encoding="utf-8")
        text = calvino.packet(brief)
        w, h = calvino._field(brief, "Size").split()[0].split("x")
        assert f"Make one picture at {w}x{h}" in text
        assert calvino._section(brief, "The feeling") in text
        assert '"picture_seed": N' in text
        invented = calvino._field(brief, "Invented medium").lower().startswith("yes")
        assert ("Invented media are allowed" in text) == invented


def _entry(root, name, slugs):
    for slug in slugs:
        d = root / name / slug
        d.mkdir(parents=True)
        Image.new("RGB", (8, 6), (len(name) * 20, 0, 0)).save(d / "picture.png")
    return root / name


def test_blind_votes_unblind_to_the_painter_shown(tmp_path):
    a = _entry(tmp_path, "ann", ["zoe", "trude", "irene"])
    b = _entry(tmp_path, "bob", ["zoe", "trude"])
    rows = calvino.blind_rows({"ann": a, "bob": b}, seed=3)
    assert [slug for slug, _ in rows] == ["zoe", "trude"]  # book order; irene has one entrant
    assert rows == calvino.blind_rows({"ann": a, "bob": b}, seed=3)
    key = {slug: {letter: name for letter, name, _ in r} for slug, r in rows}
    votes = {slug: next(l for l, n in key[slug].items() if n == "bob") for slug in key}
    board = calvino.tally(votes, key)
    assert board["board"][0] == {"painter": "bob", "wins": 2, "judged": 2, "win_rate": 1.0}
    assert board["head_to_head"] == {"bob over ann": 2}
    sheet = calvino.labelled_sheet(rows, width=400)
    assert sheet.width == 400 and sheet.height > 0


def test_unvoted_cities_count_for_no_one():
    key = {"zoe": {"A": "ann", "B": "bob"}, "trude": {"A": "bob", "B": "ann"}}
    board = calvino.tally({"zoe": "A"}, key)["board"]
    assert board == [{"painter": "ann", "wins": 1, "judged": 1, "win_rate": 1.0},
                     {"painter": "bob", "wins": 0, "judged": 1, "win_rate": 0.0}]


def test_check_reports_missing_pictures_and_ledgers_without_passing(tmp_path):
    d = tmp_path / "trude"
    d.mkdir()
    (d / "draw.py").write_text("print('hi')\n")
    Image.new("RGB", (4, 4)).save(d / "picture.png")
    assert calvino.check_entry(tmp_path, ["zoe", "trude"]) == {"zoe": "missing",
                                                               "trude": "no ledger"}


@pytest.mark.parametrize("ledger_name", ["picture.passes.json", "picture.png.passes.json"])
def test_check_requires_both_pixels_and_pass_digests_to_match(tmp_path, ledger_name):
    entry = _entry(tmp_path, "ann", ["zoe"])
    city = entry / "zoe"
    (city / "draw.py").write_text(f"""
import argparse
from pathlib import Path
from PIL import Image

parser = argparse.ArgumentParser()
parser.add_argument("--out")
parser.add_argument("--seed", action="append")
args = parser.parse_args()
Image.new("RGB", (8, 6), (60, 0, 0)).save(args.out)
Path({ledger_name!r}).write_text(
    '{{"picture_seed": 1, "passes": [{{"name": "ink", "seed": 17, "digest": "same"}}]}}'
)
""", encoding="utf-8")
    ledger = city / ledger_name
    recorded = '{"picture_seed": 1, "passes": [{"name": "ink", "seed": 17, "digest": "same"}]}'
    ledger.write_text(recorded, encoding="utf-8")
    assert calvino.check_entry(entry, ["zoe"]) == {"zoe": "pass"}
    ledger.write_text(recorded.replace('"same"', '"different"'), encoding="utf-8")
    assert calvino.check_entry(entry, ["zoe"]) == {"zoe": "mismatch"}


def test_tally_refuses_votes_it_cannot_place():
    key = {"zoe": {"A": "ann", "B": "bob"}}
    with pytest.raises(ValueError):
        calvino.tally({"zoe": "C"}, key)
    with pytest.raises(ValueError):
        calvino.tally({"zeo": "A"}, key)


def test_elo_orders_painters_by_results_whatever_the_vote_order():
    pairs = [("ann", "bob")] * 3 + [("bob", "cy")] * 3 + [("ann", "cy")] * 2 + [("cy", "ann")]
    ratings = calvino.elo(pairs)
    assert ratings["ann"] > ratings["bob"] > ratings["cy"]
    assert calvino.elo(list(reversed(pairs))) == ratings


def test_human_and_auto_votes_share_one_format(tmp_path, capsys):
    key = {"zoe": {"A": "ann", "B": "bob", "C": "cy"}}
    auto = tmp_path / "neon.json"
    auto.write_text('{"judge": "neon", "kind": "auto", "votes": {"zoe": "C"}}')
    human = tmp_path / "owner.json"
    human.write_text('{"zoe": "A"}')
    a, h = calvino.read_votes(auto), calvino.read_votes(human)
    assert (a["kind"], h["kind"], h["judge"]) == ("auto", "human", "owner")
    assert sorted(calvino.matches(a["votes"], key)) == [("cy", "ann"), ("cy", "bob")]
    assert calvino.agreement(a["votes"], h["votes"], key) == (0, 1)
    key_path = tmp_path / "key.json"
    key_path.write_text('{"zoe": {"A": "ann", "B": "bob", "C": "cy"}}')
    assert calvino.main(["tally", str(auto), str(key_path)]) == 0
    assert "| cy | 100% | 1 | 1 |" in capsys.readouterr().out


def test_a_tie_is_judged_but_gives_no_one_a_win():
    key = {"zoe": {"A": "ann", "B": "bob"}, "trude": {"A": "bob", "B": "ann"}}
    votes = {"zoe": "tie", "trude": "A"}
    assert calvino.matches(votes, key) == [("bob", "ann")]
    assert calvino.tally(votes, key)["head_to_head"] == {"bob over ann": 1}
    assert calvino.tally(votes, key)["board"][0] == {
        "painter": "bob", "wins": 1, "judged": 2, "win_rate": 0.5,
    }


def test_agreement_handles_ties():
    key = {"zoe": {"A": "x", "B": "y"}, "irene": {"A": "x", "B": "y"}}
    a = {"zoe": calvino.TIE, "irene": "A"}
    assert calvino.agreement(a, {"zoe": calvino.TIE, "irene": "B"}, key) == (1, 2)
    assert calvino.agreement(a, {"zoe": "A", "irene": "A"}, key) == (1, 2)

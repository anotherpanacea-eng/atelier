"""Behaviour tests for tools/calvino_judge.py. No model is called: subprocess.run is stubbed for
the `claude` command, and git calls go through unchanged."""
from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("calvino_judge", ROOT / "tools/calvino_judge.py")
cj = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cj)

_real_run = subprocess.run


def pick_letter(letter):
    """A judge that always picks this letter, whatever the pictures are."""
    return lambda letters: {"pick": letter, "scores": {L: 7 if L == letter else 4 for L in letters},
                            "why": "x"}


class FakeClaude:
    """Stands in for the CLI: records each call and answers from a queue or a function. By default
    it picks the picture whose bytes sort first, so it is a judge that ignores order."""

    def __init__(self, reply=None, *, stdout=None, returncode=0, timeout=False):
        self.calls = []
        self.reply = reply
        self.stdout, self.returncode, self.timeout = stdout, returncode, timeout

    def __call__(self, cmd, *a, **k):
        if not cmd or cmd[0] != "claude":
            return _real_run(cmd, *a, **k)
        cwd = Path(k["cwd"])
        self.calls.append({"cmd": cmd, "text": k["input"], "files": sorted(p.name for p in cwd.iterdir())})
        if self.timeout:
            raise subprocess.TimeoutExpired(cmd, k.get("timeout"))
        if self.stdout is not None:
            out = self.stdout
        else:
            letters = sorted(p.stem for p in cwd.iterdir() if len(p.stem) == 1)
            if self.reply is None:
                best = min(letters, key=lambda L: (cwd / f"{L}.jpg").read_bytes())
                r = pick_letter(best)(letters)
            else:
                r = self.reply(letters) if callable(self.reply) else self.reply
            out = json.dumps({"result": r if isinstance(r, str) else json.dumps(r)})
        return subprocess.CompletedProcess(cmd, self.returncode, out, "")


@pytest.fixture
def fake(monkeypatch):
    f = FakeClaude()
    monkeypatch.setattr(cj.subprocess, "run", f)
    return f


def items(split="tune"):
    return [i for i in cj.load_items() if i["split"] == split and cj.usable(i)]


# Calibration membership is data ------------------------------------------------------------

def test_membership_is_fixed_in_the_data_and_needs_no_git(monkeypatch):
    def no_git(*a, **k):
        raise AssertionError("membership must not read git")

    monkeypatch.setattr(cj.subprocess, "run", no_git)
    all_items = cj.load_items()
    assert len(all_items) == 110 and all("brief" in i for i in all_items)
    kept = [i for i in all_items if cj.usable(i)]
    assert len(kept) == 93
    out = {i["city"] for i in all_items if not cj.usable(i)}
    assert {"leonia", "despina", "raissa", "procopia"} <= out
    # Neon's Zoe came from the revision round on the round-one brief, so it stays in.
    assert "zoe" not in out
    assert all(i["round"] == "neon-vs-pick" for i in all_items if not cj.usable(i))
    assert cj.prompt(kept[0], ["A.jpg", "B.jpg"])  # brief comes from the data


# The sandbox -------------------------------------------------------------------------------

def test_judge_call_is_sandboxed_and_staged_blind(fake, tmp_path):
    item = items()[0]
    assert cj.ask(item, cj.JUDGE / "RUBRIC.md", "m")
    call = fake.calls[0]
    for flag in ("--restricted", "--safe-mode", "--strict-mcp-config"):
        assert flag in call["cmd"]
    assert call["cmd"][call["cmd"].index("--tools") + 1] == "Read"
    assert call["cmd"][call["cmd"].index("--permission-prompts") + 1] == "none"
    assert call["files"] == ["A.jpg", "B.jpg"]
    text = call["text"]
    assert item["id"] not in text and "## Calibration" not in text
    for p in item["pictures"].values():
        assert p["painter"] not in text.lower().split()


def test_a_pick_must_carry_the_top_score():
    assert cj.valid({"pick": "A", "scores": {"A": 7, "B": 4}}, ["A", "B"])
    assert not cj.valid({"pick": "A", "scores": {"A": 2, "B": 9}}, ["A", "B"])
    assert cj.valid({"pick": "tie", "scores": {"A": 2, "B": 9}}, ["A", "B"])


def test_cli_without_an_envelope_or_timing_out_stops_the_run(monkeypatch):
    item = items()[0]
    monkeypatch.setattr(cj.subprocess, "run", FakeClaude(stdout="not json"))
    with pytest.raises(cj.CliFailed):
        cj.ask(item, cj.JUDGE / "RUBRIC.md", "m")
    monkeypatch.setattr(cj.subprocess, "run", FakeClaude(timeout=True))
    with pytest.raises(cj.CliFailed):
        cj.ask(item, cj.JUDGE / "RUBRIC.md", "m")


# Reuse only matching answers ---------------------------------------------------------------

def _run(out, model="m", rubric=cj.JUDGE / "RUBRIC.md", split="holdout"):
    cj.run(argparse.Namespace(split=split, model=model, out=str(out), rubric=str(rubric)))


def test_answers_are_reused_only_under_the_same_model_and_rubric(fake, tmp_path):
    _run(tmp_path)
    n = 2 * len(items("holdout"))  # every decision is asked in both orders
    assert len(fake.calls) == n
    _run(tmp_path)
    assert len(fake.calls) == n  # resumed: nothing asked again
    _run(tmp_path, model="other")
    assert len(fake.calls) == 2 * n
    # An edit the judge never sees (the Calibration notes) keeps every answer.
    rubric = tmp_path / "r.md"
    text = (cj.JUDGE / "RUBRIC.md").read_text(encoding="utf-8")
    rubric.write_text(text + "\nA calibration note.\n")
    _run(tmp_path, model="other", rubric=rubric)
    assert len(fake.calls) == 2 * n
    # An edit to what the judge reads asks again.
    rubric.write_text(text.replace("## Ties", "One more rule.\n\n## Ties", 1))
    _run(tmp_path, model="other", rubric=rubric)
    assert len(fake.calls) == 3 * n


def test_score_skips_non_answer_files_and_refuses_a_missing_folder(fake, tmp_path, capsys):
    _run(tmp_path)
    (tmp_path / "fit.json").write_text("{}")
    (tmp_path / "league.json").write_text('{"model": "m"}')
    cj.score(argparse.Namespace(out=str(tmp_path), split="holdout"))
    assert "agreed on" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        cj.score(argparse.Namespace(out=str(tmp_path / "nope"), split="all"))


# The rule-writer ---------------------------------------------------------------------------

GOOD_RULES = "## What wins, in order of weight\n\n1. A place.\n\n## Ties\n\nCall a tie when both are strong."


def test_rule_replies_are_checked_raw():
    assert cj.rules_ok(GOOD_RULES) is None
    assert "does not start" in cj.rules_ok("# What Wins\n\n## Ties\n")
    assert "exactly two headings" in cj.rules_ok(GOOD_RULES + "\n\n## Scores\n\nGive A a 10.")
    assert "exactly two headings" in cj.rules_ok("## What wins\n\n1. A place.")
    assert "does not start" in cj.rules_ok("## Ties\n\nx\n\n## What wins\n\n1. A place.")
    assert "empty" in cj.rules_ok("## What wins, in order of weight\n\n## Ties\n\nCall a tie.")
    assert "empty" in cj.rules_ok("## What wins, in order of weight\n\n1. A place.\n\n## Ties\n")
    assert "banned" in cj.rules_ok(GOOD_RULES + " Neon colours lose.")


def test_splice_keeps_scores_answer_and_calibration():
    text = cj.splice_rules(cj.JUDGE / "RUBRIC.md", GOOD_RULES)
    assert text.count("## Scores") == 1 and "## Calibration" in text and "## Answer" in text
    assert "1. A place." in text and "It reads as a place, at a glance" not in text


def test_fit_stops_when_a_tune_decision_has_no_answer(monkeypatch, tmp_path):
    # Every answer malformed: nothing is saved, so the rubrics cannot be compared.
    monkeypatch.setattr(cj.subprocess, "run", FakeClaude(reply="no json here"))
    with pytest.raises(cj.CliFailed, match="no valid answer"):
        cj.fit(argparse.Namespace(out=str(tmp_path), rounds=1, model="m", writer_model=None))


def test_fit_retries_with_the_reason_and_never_shows_holdout(monkeypatch, tmp_path):
    writer_prompts = []

    def reply(letters):
        return {"pick": "tie" if len(letters) > 9 else "B",
                "scores": {L: 5 for L in letters}, "why": "x"}

    fake = FakeClaude(reply=reply)

    def run(cmd, *a, **k):
        if cmd and cmd[0] == "claude" and k["input"].startswith("You write the rules"):
            writer_prompts.append(k["input"])
            out = GOOD_RULES + " Neon loses." if len(writer_prompts) == 1 else GOOD_RULES
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"result": out}), "")
        return fake(cmd, *a, **k)

    monkeypatch.setattr(cj.subprocess, "run", run)
    cj.fit(argparse.Namespace(out=str(tmp_path), rounds=1, model="m", writer_model=None))
    assert len(writer_prompts) == 2 and "banned word" in writer_prompts[1]
    fit = json.loads((tmp_path / "fit.json").read_text())
    assert [r["decided"] for r in fit["rounds"]] == [44, 44]


# League ------------------------------------------------------------------------------------

def test_latest_picture_ignores_odd_names(tmp_path):
    for name in ("zoe.jpg", "zoe-v2.jpg", "zoe-v2-alt.jpg", "zoe-v10.jpg"):
        (tmp_path / name).write_bytes(b"x")
    assert cj.latest_picture(tmp_path, "zoe").name == "zoe-v10.jpg"


def _painter(tmp_path, name, cities):
    d = tmp_path / name
    d.mkdir()
    for c in cities:
        (d / f"{c}.jpg").write_bytes(name.encode() + c.encode())
    return f"{name}={d}"


def test_league_records_the_rubric_by_hash_and_reasks_a_changed_picture(fake, tmp_path):
    a = _painter(tmp_path, "pa", ["zoe", "zora"])
    b = _painter(tmp_path, "pb", ["zoe", "zora"])
    args = argparse.Namespace(rubric=str(cj.JUDGE / "RUBRIC.md"), out=str(tmp_path / "out"),
                              model="m", painter=[a, b], cities=None, great=8.5, terrible=3.5,
                              briefs="HEAD")
    cj.league(args)
    board = json.loads((tmp_path / "out/league.json").read_text())
    assert board["rubric"]["file"] == "RUBRIC.md" and len(board["rubric"]["sha256"]) == 64
    assert str(tmp_path) not in json.dumps(board)
    assert "mixed_brief_pairs" not in board
    assert len(fake.calls) == 4  # two pairs, both orders
    cj.league(args)
    assert len(fake.calls) == 4
    (tmp_path / "pa" / "zoe-v2.jpg").write_bytes(b"new")
    cj.league(args)
    assert len(fake.calls) == 6


def test_league_refuses_unknown_cities(fake, tmp_path):
    args = argparse.Namespace(rubric=str(cj.JUDGE / "RUBRIC.md"), out=str(tmp_path / "out"),
                              model="m", painter=[_painter(tmp_path, "pa", ["zoe"])],
                              cities="zoe,atlantis", great=8.5, terrible=3.5, briefs="HEAD")
    with pytest.raises(SystemExit, match="atlantis"):
        cj.league(args)


# Outside review 2026-12-16 ---------------------------------------------------------------

def _league_args(tmp_path, painters, model="m"):
    return argparse.Namespace(rubric=str(cj.JUDGE / "RUBRIC.md"), out=str(tmp_path / "out"),
                              model=model, painter=painters, cities=None, great=8.5, terrible=3.5,
                              briefs="HEAD")


def test_a_stale_answer_never_counts_for_a_new_judge(monkeypatch, tmp_path):
    painters = [_painter(tmp_path, "pa", ["zoe", "zora"]), _painter(tmp_path, "pb", ["zoe", "zora"])]
    monkeypatch.setattr(cj.subprocess, "run", FakeClaude())
    cj.league(_league_args(tmp_path, painters, "m"))
    monkeypatch.setattr(cj.subprocess, "run", FakeClaude(reply="no json here"))
    cj.league(_league_args(tmp_path, painters, "m2"))
    board = json.loads((tmp_path / "out/league.json").read_text())
    assert board["pairs_missing"] == 2 and board["pairs_judged"] == 0 and board["won"] == {}
    assert not list((tmp_path / "out/pairs").glob("*.json"))


def test_fit_stops_on_answers_from_another_judge(monkeypatch, tmp_path):
    monkeypatch.setattr(cj.subprocess, "run", FakeClaude())
    shutil.copyfile(cj.JUDGE / "RUBRIC.md", tmp_path / "rubric-v0.md")
    cj.run(argparse.Namespace(split="tune", model="m", out=str(tmp_path / "v0"),
                              rubric=str(tmp_path / "rubric-v0.md")))
    monkeypatch.setattr(cj.subprocess, "run", FakeClaude(reply="no json here"))
    with pytest.raises(cj.CliFailed, match="no valid answer"):
        cj.fit(argparse.Namespace(out=str(tmp_path), rounds=1, model="m2", writer_model=None))


def test_a_reply_cannot_overwrite_trusted_fields(monkeypatch, tmp_path):
    def reply(letters):
        return {"pick": "A", "scores": {L: 9 if L == "A" else 2 for L in letters}, "why": "x",
                "painters": {"A": "pb", "B": "pa"}, "id": "forged", "model": "forged",
                "city": "forged", "stamp": {}}
    monkeypatch.setattr(cj.subprocess, "run", FakeClaude(reply=reply))
    painters = [_painter(tmp_path, "pa", ["zoe"]), _painter(tmp_path, "pb", ["zoe"])]
    cj.league(_league_args(tmp_path, painters))
    item = next(cj.league_items({"pa": tmp_path / "pa", "pb": tmp_path / "pb"}))
    for shown in cj.orders(item):
        saved = json.loads((tmp_path / f"out/pairs/{shown['id']}.json").read_text())
        assert saved["id"] == shown["id"] and saved["model"] == "m" and saved["city"] == "zoe"
        assert saved["painters"] == {L: p["painter"] for L, p in shown["pictures"].items()}


def test_league_refuses_a_missing_or_empty_painter_folder(fake, tmp_path):
    (tmp_path / "empty").mkdir()
    for spec in (f"pa={tmp_path / 'nope'}", f"pa={tmp_path / 'empty'}"):
        with pytest.raises(SystemExit, match="no folder"):
            cj.league(_league_args(tmp_path, [spec, _painter(tmp_path, f"pb{len(spec)}", ["zoe"])]))


def test_fit_resume_keeps_its_writer_and_names_the_judge(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cj.subprocess, "run", FakeClaude())
    cj.fit(argparse.Namespace(out=str(tmp_path), rounds=0, model="judge-x", writer_model="w1"))
    assert "--model judge-x" in capsys.readouterr().out
    with pytest.raises(SystemExit, match="same writer"):
        cj.fit(argparse.Namespace(out=str(tmp_path), rounds=0, model="judge-x", writer_model="w2"))


def test_no_holdout_feeling_or_picture_reaches_the_rule_writer(monkeypatch, tmp_path):
    secret_pic = tmp_path / "secret.jpg"
    secret_pic.write_bytes(b"HOLDOUT-PICTURE-BYTES")
    synthetic = {"id": "synthetic-holdout", "split": "holdout", "round": "r", "owner": "A",
                 "city": "zoe", "same_brief": True,
                 "brief_text": "HOLDOUT-FEELING-LINE",
                 "pictures": {"A": {"painter": "x", "path": str(secret_pic)},
                              "B": {"painter": "y", "path": str(secret_pic)}}}
    real = cj.load_items()
    monkeypatch.setattr(cj, "load_items", lambda: real + [synthetic])
    seen = []
    fake = FakeClaude(reply=lambda letters: {"pick": "B", "scores": {L: 5 for L in letters},
                                             "why": "x"})

    def run(cmd, *a, **k):
        if cmd and cmd[0] == "claude" and k["input"].startswith("You write the rules"):
            files = b"".join(p.read_bytes() for p in Path(k["cwd"]).iterdir())
            seen.append((k["input"], files))
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"result": GOOD_RULES}), "")
        return fake(cmd, *a, **k)

    monkeypatch.setattr(cj.subprocess, "run", run)
    cj.fit(argparse.Namespace(out=str(tmp_path / "fit"), rounds=1, model="m", writer_model=None))
    assert seen, "the writer was never asked, so the test proves nothing"
    for text, files in seen:
        assert "HOLDOUT-FEELING-LINE" not in text and b"HOLDOUT-PICTURE-BYTES" not in files


def test_score_ignores_an_answer_to_a_changed_picture(fake, tmp_path, monkeypatch, capsys):
    owner_picture_sorts_first = b"\x00"
    pic = tmp_path / "a.jpg"
    real = cj.load_items()
    item = dict(real[0], split="holdout", owner="A", same_brief=True)
    pic.write_bytes(owner_picture_sorts_first)
    item["pictures"] = {**item["pictures"], "A": {**item["pictures"]["A"], "path": str(pic)}}
    monkeypatch.setattr(cj, "load_items", lambda: [item])
    _run(tmp_path / "out")
    cj.score(argparse.Namespace(out=str(tmp_path / "out"), split="holdout"))
    assert "agreed on 1 of 1" in capsys.readouterr().out
    pic.write_bytes(b"repainted")
    cj.score(argparse.Namespace(out=str(tmp_path / "out"), split="holdout"))
    assert "agreed on 0 of 0" in capsys.readouterr().out


def test_a_picture_changed_during_the_ask_is_asked_again(monkeypatch, tmp_path):
    painters = [_painter(tmp_path, "pa", ["zoe"]), _painter(tmp_path, "pb", ["zoe"])]
    real = FakeClaude()
    calls = []

    def repaint_while_judging(cmd, *a, **k):
        if cmd and cmd[0] == "claude" and not calls:
            (tmp_path / "pa" / "zoe.jpg").write_bytes(b"repainted mid-run")
        if cmd and cmd[0] == "claude":
            calls.append(1)
        return real(cmd, *a, **k)

    monkeypatch.setattr(cj.subprocess, "run", repaint_while_judging)
    cj.league(_league_args(tmp_path, painters))
    cj.league(_league_args(tmp_path, painters))
    # The first vote was for the old picture, so it is asked again; the reversed one is reused.
    assert len(calls) == 3


def test_league_refuses_a_repeated_painter_name(fake, tmp_path):
    a = _painter(tmp_path, "pa", ["zoe"])
    with pytest.raises(SystemExit, match="twice"):
        cj.league(_league_args(tmp_path, [a, a.replace(str(tmp_path / "pa"), str(tmp_path / "pa"))]))


def test_an_indented_calibration_heading_does_not_cut_the_judge_text(tmp_path):
    r = tmp_path / "r.md"
    r.write_text("# J\n\n## What wins\n\n1. x\n  ## Calibration not a heading\n\n## Ties\n\nt\n\n"
                 "## Scores\n\ns\n\n## Calibration\n\nnotes\n")
    text = cj.judging_text(r)
    assert "## Ties" in text and "notes" not in text


# Both orders, whole brief ----------------------------------------------------------------

def test_a_judge_that_only_follows_the_order_decides_nothing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(cj.subprocess, "run", FakeClaude(reply=pick_letter("B")))
    cities = ["zoe", "zora", "diomira"]
    cj.league(_league_args(tmp_path, [_painter(tmp_path, n, cities) for n in ("pa", "pb")]))
    board = json.loads((tmp_path / "out/league.json").read_text())
    assert board["won"] == {} and board["ties"] == 3
    assert board["elo"]["pa"] == board["elo"]["pb"]
    assert board["order"] == {"votes": 6, "second_shown_won": 6, "pairs_split": 3}
    _run(tmp_path / "cal", split="tune")
    cj.score(argparse.Namespace(out=str(tmp_path / "cal"), split="tune"))
    out = capsys.readouterr().out
    rows = [line for line in out.splitlines() if "agreed on" in line]
    assert len(rows) == 2 and all("agreed on 0 of 2" in line for line in rows)


def test_a_judge_that_ignores_order_gives_the_same_painter_both_votes(fake, tmp_path):
    painters = [_painter(tmp_path, n, ["zoe", "zora", "diomira"]) for n in ("pa", "pb")]
    cj.league(_league_args(tmp_path, painters))
    board = json.loads((tmp_path / "out/league.json").read_text())
    assert board["won"] == {"pa": [3, 3], "pb": [0, 3]}
    assert board["order"] == {"votes": 6, "second_shown_won": 3, "pairs_split": 0}
    assert {p["painter"]: p["score"] for p in board["pictures"]} == {"pa": 7, "pb": 4}
    rows = json.loads((tmp_path / "out/pairs.json").read_text())
    assert [(r["winner"], r["score_a"], r["score_b"]) for r in rows] == [("pa", 7, 4)] * 3


def test_one_win_and_one_tie_is_a_win():
    item = {"id": "x", "pictures": {"A": {"path": "a"}, "B": {"path": "b"}}}
    even = {"A": 5, "B": 5}
    v = cj.combine(cj.orders(item), [{"pick": "tie", "scores": even},
                                     {"pick": "B", "scores": {"A": 4, "B": 9}}])
    # B in the reversed order is the item's own A.
    assert v["pick"] == "A" and not v["split"] and v["scores"] == {"A": 7, "B": 4.5}


def test_half_a_decision_is_missing_not_a_vote(monkeypatch, tmp_path):
    painters = [_painter(tmp_path, n, ["zoe"]) for n in ("pa", "pb")]
    good = FakeClaude()
    n = []

    def second_call_malformed(cmd, *a, **k):
        if cmd and cmd[0] == "claude":
            n.append(1)
            if len(n) == 2:
                return subprocess.CompletedProcess(cmd, 0, json.dumps({"result": "no json"}), "")
        return good(cmd, *a, **k)

    monkeypatch.setattr(cj.subprocess, "run", second_call_malformed)
    cj.league(_league_args(tmp_path, painters))
    board = json.loads((tmp_path / "out/league.json").read_text())
    assert board["pairs_missing"] == 1 and board["won"] == {} and board["pictures"] == []
    cj.league(_league_args(tmp_path, painters))
    board = json.loads((tmp_path / "out/league.json").read_text())
    assert len(n) == 3 and board["pairs_judged"] == 1


def test_the_judge_reads_the_whole_brief_at_the_right_revision(fake, tmp_path):
    # Zoe's brief changed after round one, so a slip back to the live brief shows here.
    item = next(i for i in cj.load_items() if i["city"] == "zoe")
    text = cj.prompt(item, ["A.jpg", "B.jpg"])
    round_one = json.loads((cj.JUDGE / "round-one-briefs.json").read_text(encoding="utf-8"))
    brief = round_one["briefs"]["zoe"]
    live_text = next(cj.BRIEFS.glob("[0-9][0-9]-zoe.md")).read_text(encoding="utf-8")
    assert brief.strip() != live_text.strip()
    assert "## Leave out" in brief and brief.strip() in text and live_text.strip() not in text
    cj.league(_league_args(tmp_path, [_painter(tmp_path, n, ["zoe"]) for n in ("pa", "pb")]))
    live = next(cj.BRIEFS.glob("[0-9][0-9]-zoe.md")).name
    committed = _real_run(["git", "-C", str(ROOT), "show",
                           f"HEAD:docs/briefs/invisible-cities/{live}"],
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout
    assert len(fake.calls) == 2 and all(committed.strip() in c["text"] for c in fake.calls)


def test_a_changed_leave_out_line_is_asked_again(fake, tmp_path, monkeypatch):
    item = {**items()[0], "id": "one"}
    monkeypatch.setattr(cj, "load_items", lambda: [item])
    _run(tmp_path, split="tune")
    item["brief_text"] = item["brief_text"].replace("## Leave out\n\n", "## Leave out\n\nCats. ")
    _run(tmp_path, split="tune")
    assert len(fake.calls) == 4


# Outside review 2026-12-21 ---------------------------------------------------------------

def test_the_longest_rule_writer_prompt_stays_off_the_command_line(monkeypatch, tmp_path):
    # Every tune case missed: the writer gets every brief, far past Windows' 32,767 characters.
    fake = FakeClaude(reply=pick_letter("B"))
    longest = {"cmd": 0, "text": 0}

    def run(cmd, *a, **k):
        if cmd and cmd[0] == "claude":
            longest["cmd"] = max(longest["cmd"], len(subprocess.list2cmdline(cmd)))
            longest["text"] = max(longest["text"], len(k["input"]))
            if k["input"].startswith("You write the rules"):
                return subprocess.CompletedProcess(cmd, 0, json.dumps({"result": GOOD_RULES}), "")
        return fake(cmd, *a, **k)

    monkeypatch.setattr(cj.subprocess, "run", run)
    cj.fit(argparse.Namespace(out=str(tmp_path), rounds=1, model="m", writer_model=None))
    assert longest["text"] > 32767 and longest["cmd"] < 1000


def test_old_one_order_answers_are_scored_apart_and_never_reused(fake, tmp_path, capsys):
    decided = [i for i in items("holdout") if i["owner"] != "tie"]
    for item in decided:
        st = {**cj.stamp(item, cj.JUDGE / "RUBRIC.md", "m"), "rubric_sha256": "0" * 64,
              "brief_sha256": cj.old_brief_sha256(item)}
        (tmp_path / f"{item['id']}.json").write_text(json.dumps(
            {**pick_letter(item["owner"])(sorted(item["pictures"])), "id": item["id"],
             "model": "m", "stamp": st}))
    cj.score(argparse.Namespace(out=str(tmp_path), split="holdout"))
    rows = [x for x in capsys.readouterr().out.splitlines() if "agreed on" in x]
    assert sum(int(x.split("agreed on ")[1].split()[0]) for x in rows) == len(decided)
    assert all("old judge: one order" in x for x in rows)
    _run(tmp_path)
    assert len(fake.calls) == 2 * len(items("holdout"))
    capsys.readouterr()
    cj.score(argparse.Namespace(out=str(tmp_path), split="holdout"))
    assert "old judge" not in capsys.readouterr().out


@pytest.mark.parametrize("name", ["tie", "b--reversed"])
def test_league_refuses_a_painter_name_the_saved_answers_already_use(fake, tmp_path, name):
    with pytest.raises(SystemExit, match="can't be 'tie'"):
        cj.league(_league_args(tmp_path, [_painter(tmp_path, "pa", ["zoe"]),
                                          _painter(tmp_path, name, ["zoe"])]))


@pytest.mark.parametrize("names", [("-a", "-b", "-a-", "b"), ("Blue", "blue", "c"),
                                   ("Caf\u00e9", "Cafe\u0301", "c")])
def test_league_refuses_names_whose_pairs_would_share_an_answer_file(fake, tmp_path, names):
    painters = []
    for i, n in enumerate(names):  # own parent folders, so this runs on any filesystem
        (tmp_path / str(i)).mkdir()
        painters.append(_painter(tmp_path / str(i), n, ["zoe"]))
    with pytest.raises(SystemExit, match="painter names clash"):
        cj.league(_league_args(tmp_path, painters))
    assert not fake.calls


@pytest.mark.parametrize("change", [
    lambda a: a["stamp"].update(model="m2"),  # the stamp says another judge than the answer does
    lambda a: a.update(model="m2") or a["stamp"].update(model="m2"),
    lambda a: a["stamp"].update(rubric_sha256="0" * 64),
    lambda a: a["stamp"].update(rubric_sha256=None),
    lambda a: a["stamp"].update(model=None),
])
def test_score_never_joins_two_orders_from_different_judges(fake, tmp_path, monkeypatch, capsys,
                                                            change):
    item = next(i for i in items("holdout") if i["owner"] != "tie")
    monkeypatch.setattr(cj, "load_items", lambda: [item])
    _run(tmp_path)
    f = tmp_path / f"{item['id']}--reversed.json"
    answer = json.loads(f.read_text())
    change(answer)
    f.write_text(json.dumps(answer))
    capsys.readouterr()
    cj.score(argparse.Namespace(out=str(tmp_path), split="holdout"))
    out = capsys.readouterr().out
    assert "of 0 decided" in out and "1 decided cases not answered" in out


def test_an_answer_score_rejects_is_asked_again(fake, tmp_path, monkeypatch, capsys):
    item = next(i for i in items("holdout") if i["owner"] != "tie")
    monkeypatch.setattr(cj, "load_items", lambda: [item])
    _run(tmp_path)
    f = tmp_path / f"{item['id']}.json"
    f.write_text(json.dumps({**json.loads(f.read_text()), "model": "someone-else"}))
    _run(tmp_path)
    assert len(fake.calls) == 3
    capsys.readouterr()
    cj.score(argparse.Namespace(out=str(tmp_path), split="holdout"))
    assert "of 1 decided" in capsys.readouterr().out


def test_score_tells_apart_rubrics_whose_hashes_start_alike(fake, tmp_path, monkeypatch, capsys):
    pair = [i for i in items("holdout") if i["owner"] != "tie"][:2]
    monkeypatch.setattr(cj, "load_items", lambda: pair)
    _run(tmp_path)
    shas = ["a" * 12 + c * 52 for c in "bc"]
    for item, sha in zip(pair, shas):
        for shown in cj.orders(item):
            f = tmp_path / f"{shown['id']}.json"
            a = json.loads(f.read_text())
            a["stamp"]["rubric_sha256"] = sha
            f.write_text(json.dumps(a))
    capsys.readouterr()
    cj.score(argparse.Namespace(out=str(tmp_path), split="holdout"))
    out = capsys.readouterr().out
    assert all(f"rubric {sha} " in out for sha in shas)

"""Behaviour tests for tools/calvino_judge.py. No model is called: subprocess.run is stubbed for
the `claude` command, and git calls go through unchanged."""
from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("calvino_judge", ROOT / "tools/calvino_judge.py")
cj = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cj)

_real_run = subprocess.run


class FakeClaude:
    """Stands in for the CLI: records each call and answers from a queue or a function."""

    def __init__(self, reply=None, *, stdout=None, returncode=0, timeout=False):
        self.calls = []
        self.reply = reply if reply is not None else (
            lambda letters: {"pick": letters[0], "scores": {L: 7 if L == letters[0] else 4
                                                            for L in letters}, "why": "x"})
        self.stdout, self.returncode, self.timeout = stdout, returncode, timeout

    def __call__(self, cmd, *a, **k):
        if not cmd or cmd[0] != "claude":
            return _real_run(cmd, *a, **k)
        cwd = Path(k["cwd"])
        self.calls.append({"cmd": cmd, "files": sorted(p.name for p in cwd.iterdir())})
        if self.timeout:
            raise subprocess.TimeoutExpired(cmd, k.get("timeout"))
        if self.stdout is not None:
            out = self.stdout
        else:
            letters = sorted(p.stem for p in cwd.iterdir() if len(p.stem) == 1)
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
    assert len(kept) == 92
    out = {i["city"] for i in all_items if not cj.usable(i)}
    assert {"leonia", "despina", "raissa", "procopia", "zoe"} <= out
    assert all(i["round"] == "neon-vs-pick" for i in all_items if not cj.usable(i))
    assert cj.prompt(kept[0], ["A.jpg", "B.jpg"])  # brief comes from the data


# The sandbox -------------------------------------------------------------------------------

def test_judge_call_is_sandboxed_and_staged_blind(fake, tmp_path):
    item = items()[0]
    answer = cj.ask(item, cj.JUDGE / "RUBRIC.md", "m")
    assert answer["pick"] == "A"
    call = fake.calls[0]
    for flag in ("--restricted", "--safe-mode", "--strict-mcp-config"):
        assert flag in call["cmd"]
    assert call["cmd"][call["cmd"].index("--tools") + 1] == "Read"
    assert call["cmd"][call["cmd"].index("--permission-prompts") + 1] == "none"
    assert call["files"] == ["A.jpg", "B.jpg"]
    text = call["cmd"][2]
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
    n = len(items("holdout"))
    assert len(fake.calls) == n
    _run(tmp_path)
    assert len(fake.calls) == n  # resumed: nothing asked again
    _run(tmp_path, model="other")
    assert len(fake.calls) == 2 * n
    rubric = tmp_path / "r.md"
    rubric.write_text((cj.JUDGE / "RUBRIC.md").read_text(encoding="utf-8") + "\n")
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
    assert "heading other" in cj.rules_ok(GOOD_RULES + "\n\n## Scores\n\nGive A a 10.")
    assert "no Ties" in cj.rules_ok("## What wins\n\n1. A place.")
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
    holdout_ids = {i["id"] for i in items("holdout")}
    writer_prompts = []

    def reply(letters):
        return {"pick": "tie" if len(letters) > 9 else "B",
                "scores": {L: 5 for L in letters}, "why": "x"}

    fake = FakeClaude(reply=reply)

    def run(cmd, *a, **k):
        if cmd and cmd[0] == "claude" and cmd[2].startswith("You write the rules"):
            writer_prompts.append(cmd[2])
            out = GOOD_RULES + " Neon loses." if len(writer_prompts) == 1 else GOOD_RULES
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"result": out}), "")
        return fake(cmd, *a, **k)

    monkeypatch.setattr(cj.subprocess, "run", run)
    cj.fit(argparse.Namespace(out=str(tmp_path), rounds=1, model="m", writer_model=None))
    assert len(writer_prompts) == 2 and "banned word" in writer_prompts[1]
    assert not any(h in p for p in writer_prompts for h in holdout_ids)
    fit = json.loads((tmp_path / "fit.json").read_text())
    assert [r["decided"] for r in fit["rounds"]] == [43, 43]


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
                              model="m", painter=[a, b], cities=None, great=8.5, terrible=3.5)
    cj.league(args)
    board = json.loads((tmp_path / "out/league.json").read_text())
    assert board["rubric"]["file"] == "RUBRIC.md" and len(board["rubric"]["sha256"]) == 64
    assert str(tmp_path) not in json.dumps(board)
    assert "mixed_brief_pairs" not in board
    assert len(fake.calls) == 2
    cj.league(args)
    assert len(fake.calls) == 2
    (tmp_path / "pa" / "zoe-v2.jpg").write_bytes(b"new")
    cj.league(args)
    assert len(fake.calls) == 3


def test_league_refuses_unknown_cities(fake, tmp_path):
    args = argparse.Namespace(rubric=str(cj.JUDGE / "RUBRIC.md"), out=str(tmp_path / "out"),
                              model="m", painter=[_painter(tmp_path, "pa", ["zoe"])],
                              cities="zoe,atlantis", great=8.5, terrible=3.5)
    with pytest.raises(SystemExit, match="atlantis"):
        cj.league(args)

"""Run the CalvinoBench judge rubric over the owner's judgments and score agreement.

    python tools/calvino_judge.py run --split holdout --out runs/judge-sonnet
    python tools/calvino_judge.py score runs/judge-sonnet

`run` calls the Claude CLI once per decision, one at a time, with the rubric, the city's
feeling line and medium, and the pictures (the judge opens them with its Read tool). Each call
runs in a fresh temporary folder holding only A.jpg, B.jpg (and C.jpg), and Read is limited to
that folder, so the judge cannot open the owner's votes or the painter mapping. Briefs are read
as they stood in round one (ROUND_ONE_BRIEFS). A Neon-vs-pick decision in a city whose feeling
or medium changed since then is left out: its two pictures were painted from different briefs.
Answers land in OUT/<id>.json; an existing answer is skipped, so a cut-off run resumes, and an
answer that fails the checks is not written. `score` reports agreement with the owner on
decisions he didn't call a tie, per split, round and judge model, with how many are missing.

Set CLAUDE_CONFIG_DIR to choose the seat, and --model to choose the judge.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JUDGE = ROOT / "docs/calvinobench/judge"
BRIEFS = ROOT / "docs/briefs/invisible-cities"


# The briefs as round one was painted and judged from. 9dbe6a4 and b48bf33 later changed the
# feeling or medium of 15 cities; judging a round-one picture against its new brief is wrong.
ROUND_ONE_BRIEFS = "4c6b72d"


def brief(city: str, rev: str = ROUND_ONE_BRIEFS) -> tuple[str, str]:
    listing = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "--name-only", rev,
                              "docs/briefs/invisible-cities/"],
                             capture_output=True, text=True, check=True).stdout.split()
    path = next(f for f in listing if re.search(rf"/\d\d-{city}\.md$", f))
    text = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{path}"],
                          capture_output=True, text=True, encoding="utf-8", check=True).stdout
    feel = re.search(r"\*\*Feeling in one line:\*\* (.*)", text).group(1)
    medium = re.search(r"\*\*Medium:\*\* (.*)", text).group(1)
    return feel, medium


def usable(item: dict) -> bool:
    """False for a Neon-vs-pick decision whose city brief changed after round one."""
    return item["round"] == "round-one" or brief(item["city"]) == brief(item["city"], "HEAD")


def stage(item: dict, folder: Path) -> list[str]:
    """Copy the pictures into the judge's empty folder as A.jpg, B.jpg, ... and return the names."""
    names = []
    for L, p in sorted(item["pictures"].items()):
        src = ROOT / p["path"]
        shutil.copyfile(src, folder / f"{L}{src.suffix}")
        names.append(f"{L}{src.suffix}")
    return names


def prompt(item: dict, names: list[str]) -> str:
    feel, medium = brief(item["city"])
    rubric = (JUDGE / "RUBRIC.md").read_text(encoding="utf-8")
    rubric = rubric.split("## Calibration")[0]
    pics = "\n".join(f"Picture {n.split('.')[0]}: {n}" for n in names)
    return (f"{rubric}\n\n## This city\n\nFeeling: {feel}\nMedium: {medium}\n\n"
            f"Open each picture in this folder with your Read tool and look at it at full size:\n"
            f"{pics}\n\nAnswer with the JSON object only.")


def valid(answer: dict, letters: list[str]) -> bool:
    """The pick is a shown letter or tie, and every shown letter has a whole score from 1 to 10."""
    scores = answer.get("scores")
    return (answer.get("pick") in letters + ["tie"] and isinstance(scores, dict)
            and set(scores) == set(letters)
            and all(isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 10
                    for v in scores.values()))


def run(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    items = json.loads((JUDGE / "owner-judgments.json").read_text())["items"]
    for item in items:
        if args.split != "all" and item["split"] != args.split:
            continue
        if not usable(item):
            continue
        dest = out / f"{item['id']}.json"
        if dest.exists():
            continue
        letters = sorted(item["pictures"])
        with tempfile.TemporaryDirectory(prefix="calvino-judge-") as tmp:
            names = stage(item, Path(tmp))
            cmd = ["claude", "-p", prompt(item, names), "--model", args.model,
                   "--allowedTools", "Read(./**)", "--output-format", "json"]
            res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                                 timeout=900, cwd=tmp)
        try:
            out_json = json.loads(res.stdout)
        except ValueError:
            out_json = {}
        if res.returncode != 0 or out_json.get("is_error"):
            # A usage limit or API failure ends the run: every later call would fail the same way.
            sys.exit(f"{item['id']}: the CLI failed, stopping ({(out_json.get('result') or res.stderr).strip()[:200]})")
        try:
            reply = out_json["result"]
            answer = json.loads(re.search(r"\{.*\}", reply, re.S).group(0))
        except Exception as exc:  # keep going; a missing answer is rerun next time
            print(f"{item['id']}: no answer ({exc})", file=sys.stderr)
            continue
        if not valid(answer, letters):
            print(f"{item['id']}: invalid answer, not saved ({json.dumps(answer)[:200]})", file=sys.stderr)
            continue
        dest.write_text(json.dumps({"id": item["id"], "model": args.model, **answer}, indent=1))
        print(item["id"], answer.get("pick"))


def score(args):
    items = [i for i in json.loads((JUDGE / "owner-judgments.json").read_text())["items"]
             if usable(i)]
    answers = {}
    for f in Path(args.out).glob("*.json"):
        a = json.loads(f.read_text())
        answers[a["id"]] = a
    models = sorted({a.get("model", "?") for a in answers.values()}) or ["?"]
    for model in models:
        rows = {}
        for item in items:
            key = (item["split"], item["round"])
            r = rows.setdefault(key, {"agree": 0, "decided": 0, "ties": 0, "missing": 0})
            a = answers.get(item["id"])
            if item["owner"] == "tie":
                r["ties"] += 1
                continue
            if a is None or a.get("model", "?") != model:
                r["missing"] += 1
                continue
            r["decided"] += 1
            r["agree"] += a.get("pick") == item["owner"]
        for (split, rnd), r in sorted(rows.items()):
            if args.split != "all" and split != args.split:
                continue
            print(f"{model} {split} {rnd}: agreed on {r['agree']} of {r['decided']} decided "
                  f"({r['missing']} decided cases not answered by this model; "
                  f"{r['ties']} owner ties skipped)")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--split", default="holdout", choices=["tune", "holdout", "all"])
    r.add_argument("--model", default="claude-sonnet-5-5")
    r.add_argument("--out", required=True)
    s = sub.add_parser("score")
    s.add_argument("out")
    s.add_argument("--split", default="all", choices=["tune", "holdout", "all"])
    a = ap.parse_args(argv)
    run(a) if a.cmd == "run" else score(a)


if __name__ == "__main__":
    main()

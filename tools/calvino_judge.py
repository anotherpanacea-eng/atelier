"""Run the CalvinoBench judge rubric over the owner's judgments and score agreement.

    python tools/calvino_judge.py run --split holdout --out runs/judge-sonnet
    python tools/calvino_judge.py score runs/judge-sonnet

`run` calls the Claude CLI once per decision, one at a time, with the rubric, the city's
feeling line and medium, and the pictures' paths (the judge opens them with its Read tool). It
never shows the judge the owner's vote, the painters or the split. Answers land in
OUT/<id>.json; an existing answer is skipped, so a cut-off run resumes. `score` reports
agreement with the owner on decisions he didn't call a tie, per split.

Set CLAUDE_CONFIG_DIR to choose the seat, and --model to choose the judge.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
JUDGE = ROOT / "docs/calvinobench/judge"
BRIEFS = ROOT / "docs/briefs/invisible-cities"


def brief(city: str) -> tuple[str, str]:
    text = next(BRIEFS.glob(f"[0-9][0-9]-{city}.md")).read_text(encoding="utf-8")
    feel = re.search(r"\*\*Feeling in one line:\*\* (.*)", text).group(1)
    medium = re.search(r"\*\*Medium:\*\* (.*)", text).group(1)
    return feel, medium


def stage(item: dict, out: Path) -> dict:
    """Copy the pictures to OUT/_blind/<n>/<letter>.<ext> so no path names a painter or city."""
    d = out / "_blind" / hashlib.sha1(item["id"].encode()).hexdigest()[:10]
    d.mkdir(parents=True, exist_ok=True)
    paths = {}
    for L, p in item["pictures"].items():
        src = ROOT / p["path"]
        dst = d / f"{L}{src.suffix}"
        shutil.copyfile(src, dst)
        paths[L] = dst.resolve().as_posix()
    return paths


def prompt(item: dict, paths: dict) -> str:
    feel, medium = brief(item["city"])
    rubric = (JUDGE / "RUBRIC.md").read_text(encoding="utf-8")
    rubric = rubric.split("## Calibration")[0]
    pics = "\n".join(f"Picture {L}: {p}" for L, p in sorted(paths.items()))
    return (f"{rubric}\n\n## This city\n\nFeeling: {feel}\nMedium: {medium}\n\n"
            f"Open each picture with your Read tool and look at it at full size:\n{pics}\n\n"
            "Answer with the JSON object only.")


def run(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    items = json.loads((JUDGE / "owner-judgments.json").read_text())["items"]
    for item in items:
        if args.split != "all" and item["split"] != args.split:
            continue
        dest = out / f"{item['id']}.json"
        if dest.exists():
            continue
        cmd = ["claude", "-p", prompt(item, stage(item, out)), "--model", args.model, "--allowedTools", "Read",
               "--output-format", "json"]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", timeout=900)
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
        dest.write_text(json.dumps({"id": item["id"], "model": args.model, **answer}, indent=1))
        print(item["id"], answer.get("pick"))


def score(args):
    items = {i["id"]: i for i in json.loads((JUDGE / "owner-judgments.json").read_text())["items"]}
    rows = {}
    for f in Path(args.out).glob("*.json"):
        a = json.loads(f.read_text())
        item = items[a["id"]]
        r = rows.setdefault(item["split"], [0, 0, 0])
        if item["owner"] == "tie":
            r[2] += 1
            continue
        r[1] += 1
        r[0] += a.get("pick") == item["owner"]
    for split, (agree, decided, ties) in sorted(rows.items()):
        print(f"{split}: agreed on {agree} of {decided} decided ({ties} owner ties skipped)")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--split", default="holdout", choices=["tune", "holdout", "all"])
    r.add_argument("--model", default="claude-sonnet-5-5")
    r.add_argument("--out", required=True)
    s = sub.add_parser("score")
    s.add_argument("out")
    a = ap.parse_args(argv)
    run(a) if a.cmd == "run" else score(a)


if __name__ == "__main__":
    main()

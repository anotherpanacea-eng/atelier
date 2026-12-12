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
import hashlib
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


def judging_text(path: Path) -> str:
    """The part of a rubric the judge sees: everything before its Calibration section."""
    return path.read_text(encoding="utf-8").split("## Calibration")[0]


def prompt(item: dict, names: list[str], rubric_path: Path = JUDGE / "RUBRIC.md") -> str:
    feel, medium = brief(item["city"], item.get("brief_rev", ROUND_ONE_BRIEFS))
    rubric = judging_text(rubric_path)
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


def ask(item: dict, rubric: Path, model: str) -> dict | None:
    """One sandboxed judge call. None when the answer is missing or malformed (asked again on the
    next run); exits when the CLI itself fails, since every later call would fail the same way."""
    letters = sorted(item["pictures"])
    with tempfile.TemporaryDirectory(prefix="calvino-judge-") as tmp:
        names = stage(item, Path(tmp))
        cmd = ["claude", "-p", prompt(item, names, rubric), "--model", model,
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
        return None
    if not valid(answer, letters):
        print(f"{item['id']}: invalid answer, not saved ({json.dumps(answer)[:200]})", file=sys.stderr)
        return None
    return answer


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
        answer = ask(item, Path(args.rubric), args.model)
        if answer is None:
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


RULES_START, RULES_END = "## What wins", "## Scores"
MAX_RULE_WORDS = 700


def split_rubric(text: str) -> tuple[str, str, str]:
    """(head, rules, tail): the rule-writer may rewrite only the rules (What wins ... Ties)."""
    head, rest = text.split(RULES_START, 1)
    rules, tail = rest.split(RULES_END, 1)
    return head, RULES_START + rules, RULES_END + tail


def banned_words() -> set[str]:
    """City and painter names: a rule that names one is fitting a case, not stating a taste."""
    names = {p.stem.split("-", 1)[1] for p in BRIEFS.glob("[0-9][0-9]-*.md")}
    return names | {"fable", "sol", "opus", "neon", "sonnet", "gemini", "gpt", "claude"}


def rules_ok(rules: str) -> str | None:
    words = re.findall(r"[a-z]+", rules.lower())
    hit = sorted(set(words) & banned_words())
    if hit:
        return f"names a city or painter: {', '.join(hit)}"
    if len(words) > MAX_RULE_WORDS:
        return f"{len(words)} words, over {MAX_RULE_WORDS}"
    if not rules.startswith(RULES_START):
        return "does not start with the What wins section"
    return None


def tune_result(version_dir: Path, items: list[dict]) -> tuple[int, int, list[dict]]:
    """(agree, decided, misses) for the rubric whose answers are in version_dir."""
    agree = decided = 0
    misses = []
    for item in items:
        f = version_dir / f"{item['id']}.json"
        if item["owner"] == "tie" or not f.exists():
            continue
        a = json.loads(f.read_text())
        decided += 1
        if a["pick"] == item["owner"]:
            agree += 1
        else:
            misses.append({**item, "judge": a})
    return agree, decided, misses


def public_notes() -> dict[str, str]:
    """Owner notes that are already public (the Neon round's vote file), keyed by item id."""
    path = ROOT / "docs/calvinobench/round-1/votes-owner-neon.json"
    pairs = json.loads(path.read_text())["pairs"]
    return {f"neon-{p['city']}": p["note"] for p in pairs if p.get("note")}


def write_rules(rubric_path: Path, misses: list[dict], agree: int, decided: int,
                model: str) -> str:
    """Ask the rule-writer for revised rules, shown only tune misses (pictures, his pick, notes)."""
    head, rules, tail = split_rubric(rubric_path.read_text(encoding="utf-8").split("## Calibration")[0])
    notes = public_notes()
    with tempfile.TemporaryDirectory(prefix="calvino-rules-") as tmp:
        lines = []
        for n, m in enumerate(misses, 1):
            feel, medium = brief(m["city"])
            pics = []
            for L, p in sorted(m["pictures"].items()):
                src = ROOT / p["path"]
                name = f"case{n:02d}-{L}{src.suffix}"
                shutil.copyfile(src, Path(tmp) / name)
                pics.append(name)
            lines.append(f"### Case {n}\nFeeling: {feel}\nMedium: {medium}\n"
                         f"Pictures: {', '.join(pics)}\nThe owner picked: {m['owner']}\n"
                         f"The judge picked: {m['judge']['pick']} ({m['judge'].get('why', '')})"
                         + (f"\nThe owner's note: {notes[m['id']]}" if m["id"] in notes else ""))
        text = (
            "You write the rules a picture judge follows. The goal: rules under which the judge's "
            "picks coincide with the owner's, so the judge is principled but open to his taste.\n\n"
            f"With the current rules the judge agreed with the owner on {agree} of {decided} "
            "decided cases. Below are the cases it got wrong. Open every picture with your Read "
            "tool and look at it, then work out what the owner saw that the rules missed.\n\n"
            "Rewrite the rules. They must state general taste, never a case: name no city, no "
            "painter, no model, and no single picture. Keep them short (under "
            f"{MAX_RULE_WORDS} words), ordered by weight, and keep a Ties section. Change only "
            "what the misses argue for; a rule that fixes one case and breaks three is worse.\n\n"
            f"## Current rules\n\n{rules}\n\n## Cases the judge got wrong\n\n"
            + "\n\n".join(lines)
            + "\n\nAnswer with the new rules only, as Markdown starting with \"## What wins\".")
        cmd = ["claude", "-p", text, "--model", model, "--allowedTools", "Read(./**)",
               "--output-format", "json"]
        res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                             timeout=1800, cwd=tmp)
    out_json = json.loads(res.stdout or "{}")
    if res.returncode != 0 or out_json.get("is_error"):
        sys.exit(f"rule-writer failed, stopping ({(out_json.get('result') or res.stderr).strip()[:200]})")
    reply = out_json["result"].strip()
    reply = reply[reply.find(RULES_START):] if RULES_START in reply else reply
    reply = re.sub(r"\n```\s*$", "", reply).strip() + "\n\n"
    return head + reply + tail


def fit(args):
    """Fit the rules to the owner's tune decisions, then freeze the best for one holdout run.

    v0 is RUBRIC.md. Each round: the judge answers every tune decision under vK; the rule-writer
    sees only vK's tune misses and writes vK+1. The version with the best tune agreement (the
    earlier one on a tie) is copied to OUT/frozen.md. Holdout answers never reach the writer.
    """
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    items = [i for i in json.loads((JUDGE / "owner-judgments.json").read_text())["items"]
             if i["split"] == "tune" and usable(i)]
    v0 = out / "rubric-v0.md"
    if not v0.exists():
        shutil.copyfile(JUDGE / "RUBRIC.md", v0)
    results = []
    for k in range(args.rounds + 1):
        rubric = out / f"rubric-v{k}.md"
        vdir = out / f"v{k}"
        run(argparse.Namespace(split="tune", model=args.model, out=str(vdir), rubric=str(rubric)))
        agree, decided, misses = tune_result(vdir, items)
        results.append((k, agree, decided))
        print(f"v{k}: tune agreed on {agree} of {decided}")
        if k == args.rounds or not misses:
            break
        nxt = out / f"rubric-v{k + 1}.md"
        if not nxt.exists():
            for attempt in range(2):
                text = write_rules(rubric, misses, agree, decided, args.writer_model or args.model)
                problem = rules_ok(split_rubric(text.split("## Calibration")[0])[1])
                if problem is None:
                    break
                print(f"v{k + 1} rejected: {problem}", file=sys.stderr)
            else:
                sys.exit(f"rule-writer gave unusable rules twice ({problem}); stopping")
            nxt.write_text(text, encoding="utf-8")
    best = max(results, key=lambda r: (r[1] / max(r[2], 1), -r[0]))
    shutil.copyfile(out / f"rubric-v{best[0]}.md", out / "frozen.md")
    (out / "fit.json").write_text(json.dumps(
        {"model": args.model, "writer": args.writer_model or args.model,
         "rounds": [{"version": k, "agree": a, "decided": d} for k, a, d in results],
         "frozen": f"v{best[0]}"}, indent=1))
    print(f"frozen: v{best[0]} ({best[1]} of {best[2]} on tune). Now run the holdout once:\n"
          f"  python tools/calvino_judge.py run --split holdout --rubric {out / 'frozen.md'} "
          f"--out {out / 'holdout'}")


DEFAULT_PAINTERS = ["fable=docs/calvinobench/round-1/entries/fable",
                    "sol=docs/calvinobench/round-1/entries/sol",
                    "neon=docs/calvinobench/round-1/entries/neon-high",
                    "opus=docs/calvinobench/round-1/entries/opus"]


def latest_picture(folder: Path, city: str) -> Path | None:
    """The painter's latest picture of the city: <city>-v2.jpg over <city>.jpg, and so on."""
    found = sorted(folder.glob(f"{city}-v[0-9]*.jpg"), key=lambda p: int(p.stem.rsplit("-v", 1)[1]))
    if found:
        return found[-1]
    plain = folder / f"{city}.jpg"
    return plain if plain.exists() else None


def league_items(painters: dict[str, Path], only: set[str] | None = None):
    """One blind pair per city per two painters who both painted it, letters fixed by a hash."""
    for f in sorted(BRIEFS.glob("[0-9][0-9]-*.md")):
        city = f.stem.split("-", 1)[1]
        if only and city not in only:
            continue
        have = {n: p for n, d in painters.items() if (p := latest_picture(d, city))}
        names = sorted(have)
        for i, a in enumerate(names):
            for b in names[i + 1:]:
                pair = [a, b]
                if int(hashlib.sha1(f"{city}:{a}:{b}".encode()).hexdigest(), 16) % 2:
                    pair.reverse()
                yield {"id": f"{city}--{a}--{b}", "city": city, "brief_rev": "HEAD",
                       "pictures": {L: {"painter": n, "path": str(have[n])}
                                    for L, n in zip("AB", pair)}}


def league(args):
    """Judge every same-city pair of painters with one frozen rubric; write the board.

    OUT/pairs/<city>--<a>--<b>.json holds each answer with the hidden letter-to-painter map.
    OUT/league.json holds Bradley-Terry Elo over decided pairs, wins, each picture's mean score
    (the shelves) and the cities whose brief changed after round one, so the board can be read
    with or without them.
    """
    from atelier.bench.calvino import elo
    painters = {}
    for spec in args.painter or DEFAULT_PAINTERS:
        name, folder = spec.split("=", 1)
        painters[name] = (ROOT / folder) if not Path(folder).is_absolute() else Path(folder)
    out = Path(args.out)
    (out / "pairs").mkdir(parents=True, exist_ok=True)
    only = set(args.cities.split(",")) if args.cities else None
    items = list(league_items(painters, only))
    for item in items:
        dest = out / "pairs" / f"{item['id']}.json"
        if dest.exists():
            continue
        answer = ask(item, Path(args.rubric), args.model)
        if answer is None:
            continue
        who = {L: p["painter"] for L, p in item["pictures"].items()}
        dest.write_text(json.dumps({"id": item["id"], "city": item["city"], "model": args.model,
                                    "painters": who, **answer}, indent=1))
        print(item["id"], who.get(answer["pick"], "tie"))
    changed = sorted(f.stem.split("-", 1)[1] for f in BRIEFS.glob("[0-9][0-9]-*.md")
                     if brief(f.stem.split("-", 1)[1]) != brief(f.stem.split("-", 1)[1], "HEAD"))
    pairs, scores, ties, missing = [], {}, 0, 0
    for item in items:
        f = out / "pairs" / f"{item['id']}.json"
        if not f.exists():
            missing += 1
            continue
        a = json.loads(f.read_text())
        for L, n in a["painters"].items():
            scores.setdefault((a["city"], n), []).append(a["scores"][L])
        if a["pick"] == "tie":
            ties += 1
            continue
        winner = a["painters"][a["pick"]]
        pairs += [(winner, n) for n in a["painters"].values() if n != winner]
    wins = {}
    played = {}
    for w, l in pairs:
        wins[w] = wins.get(w, 0) + 1
        for n in (w, l):
            played[n] = played.get(n, 0) + 1
    pictures = sorted(({"city": c, "painter": n, "score": round(sum(v) / len(v), 2)}
                       for (c, n), v in scores.items()), key=lambda r: -r["score"])
    board = {
        "model": args.model, "rubric": str(args.rubric), "painters": sorted(painters),
        "pairs_judged": len(items) - missing, "pairs_missing": missing, "ties": ties,
        "elo": elo(pairs),
        "won": {n: [wins.get(n, 0), played.get(n, 0)] for n in sorted(played)},
        "cities_painted": {n: sum(1 for c in {c for c, _ in scores} if (c, n) in scores)
                           for n in sorted(painters)},
        "changed_brief_cities": changed,
        "great": [p for p in pictures if p["score"] >= args.great],
        "terrible": [p for p in pictures if p["score"] <= args.terrible],
        "pictures": pictures,
    }
    keep = [json.loads((out / "pairs" / f"{i['id']}.json").read_text()) for i in items
            if (out / "pairs" / f"{i['id']}.json").exists() and i["city"] not in changed]
    board["elo_without_changed_briefs"] = elo(
        [(a["painters"][a["pick"]], n) for a in keep if a["pick"] != "tie"
         for n in a["painters"].values() if n != a["painters"][a["pick"]]])
    (out / "league.json").write_text(json.dumps(board, indent=1))
    print(json.dumps({k: board[k] for k in ("pairs_judged", "pairs_missing", "ties", "elo",
                                            "elo_without_changed_briefs", "won",
                                            "cities_painted")}, indent=1))
    print(f"great: {len(board['great'])}, terrible: {len(board['terrible'])}")


def main(argv=None):
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("--split", default="holdout", choices=["tune", "holdout", "all"])
    r.add_argument("--model", default="claude-sonnet-5-5")
    r.add_argument("--out", required=True)
    r.add_argument("--rubric", default=str(JUDGE / "RUBRIC.md"))
    f = sub.add_parser("fit")
    f.add_argument("--out", required=True)
    f.add_argument("--rounds", type=int, default=2)
    f.add_argument("--model", default="claude-sonnet-5-5")
    f.add_argument("--writer-model", default=None, help="defaults to the judge model")
    g = sub.add_parser("league")
    g.add_argument("--rubric", required=True, help="the frozen rubric")
    g.add_argument("--out", required=True)
    g.add_argument("--model", default="claude-sonnet-5-5")
    g.add_argument("--painter", action="append",
                   help="NAME=FOLDER of <city>.jpg pictures; repeat. Default: the round-one four")
    g.add_argument("--cities", default=None, help="comma-separated subset")
    g.add_argument("--great", type=float, default=8.5)
    g.add_argument("--terrible", type=float, default=3.5)
    s = sub.add_parser("score")
    s.add_argument("out")
    s.add_argument("--split", default="all", choices=["tune", "holdout", "all"])
    a = ap.parse_args(argv)
    {"run": run, "fit": fit, "league": league, "score": score}[a.cmd](a)


if __name__ == "__main__":
    main()

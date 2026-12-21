"""Run the CalvinoBench judge rubric over the owner's judgments and score agreement.

    python tools/calvino_judge.py run --split holdout --out runs/judge-sonnet
    python tools/calvino_judge.py score runs/judge-sonnet

`run` calls the Claude CLI twice per decision, one call at a time, with the rubric, the city's
whole brief (what to leave out included) and the pictures (the judge opens them with its Read
tool). The second call shows the same pictures with their letters reversed, because this judge
leans towards the picture it sees second. A picture wins a decision when it takes both orders, or
one order while the other is a tie; a judge that changes its mind with the order has called a tie.
Each call runs in a fresh temporary folder holding only A.jpg, B.jpg (and C.jpg), with only the
Read tool, in restricted and safe mode (no user or project settings, CLAUDE.md, memory, hooks,
plugins or MCP servers), and with permission prompts denied, so Read cannot leave that folder and
the judge cannot open the owner's votes or the painter mapping. Briefs are the round-one briefs
stored in round-one-briefs.json. A decision whose two pictures were painted from different
briefs is flagged same_brief: false in owner-judgments.json and left out;
membership is data, not a comparison with the checked-out commit.

Answers land in OUT/<id>.json and OUT/<id>--reversed.json, in the letters the judge saw, stamped
with the model, the rubric text the judge sees, brief and picture hashes; an answer is reused only
when its stamp matches, so a cut-off run resumes and a changed rubric, model or picture is asked
again. An answer that fails the checks is not written, and a decision counts only when both orders
are answered. `score` reports agreement with the owner on decisions he didn't call a tie, per
split, round, judge model and rubric, with how many are missing and how many the judge split on
order.

Set CLAUDE_CONFIG_DIR to choose the seat, and --model to choose the judge.
"""
from __future__ import annotations

import argparse
import functools
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:  # `league` imports atelier.bench without `pip install -e .`
    sys.path.insert(0, str(ROOT))
JUDGE = ROOT / "docs/calvinobench/judge"
BRIEFS = ROOT / "docs/briefs/invisible-cities"


# The judge's sandbox: Read only, no settings, CLAUDE.md, memory, hooks, plugins or MCP servers,
# and any permission prompt (such as Read outside the staging folder) denied.
SANDBOX = ["--restricted", "--safe-mode", "--strict-mcp-config", "--tools", "Read",
           "--allowedTools", "Read(./**)", "--permission-prompts", "none"]


class CliFailed(SystemExit):
    """The Claude CLI failed; every later call would fail the same way, so the run stops."""


@functools.lru_cache(maxsize=None)
def brief_file(city: str, rev: str) -> str:
    """A city's whole brief at a git revision (needs that commit in the clone); read once."""
    try:
        listing = subprocess.run(["git", "-C", str(ROOT), "ls-tree", "--name-only", rev,
                                  "docs/briefs/invisible-cities/"],
                                 capture_output=True, text=True, check=True).stdout.split()
        path = next(f for f in listing if re.search(rf"/\d\d-{city}\.md$", f))
        text = subprocess.run(["git", "-C", str(ROOT), "show", f"{rev}:{path}"],
                              capture_output=True, text=True, encoding="utf-8", check=True).stdout
    except (subprocess.CalledProcessError, StopIteration) as exc:
        sys.exit(f"brief for {city} at {rev[:12]} is not in this clone; fetch full history "
                 f"(git fetch --unshallow) ({exc})")
    return text


def item_brief(item: dict) -> str:
    """The whole brief the item's pictures are judged against."""
    if "brief_text" in item:
        return item["brief_text"]
    return brief_file(item["city"], item["brief_rev"])


def usable(item: dict) -> bool:
    """False when the two pictures were painted from different briefs (fixed in the data)."""
    return item.get("same_brief", True)


def load_items() -> list[dict]:
    """The owner's decisions, each with its city's whole round-one brief."""
    items = json.loads((JUDGE / "owner-judgments.json").read_text(encoding="utf-8"))["items"]
    briefs = json.loads((JUDGE / "round-one-briefs.json").read_text(encoding="utf-8"))["briefs"]
    return [{**i, "brief_text": briefs[i["city"]]} for i in items]


def orders(item: dict) -> list[dict]:
    """The item as shown in each order: its own letters, then the same pictures reversed.
    `letters` maps each letter the judge sees back to the item's own letter. With three pictures
    (two of the owner's decisions) the middle one stays in the middle."""
    own = sorted(item["pictures"])
    back = dict(zip(own, reversed(own)))
    return [{**item, "letters": {L: L for L in own}},
            {**item, "id": f"{item['id']}--reversed", "letters": back,
             "pictures": {L: item["pictures"][o] for L, o in back.items()}}]


def combine(shown: list[dict], answers: list[dict]) -> dict:
    """One verdict, in the item's own letters, from the answers to each order. The pick is the
    letter that won an order and lost none; anything else is a tie. `picks` keeps each order's
    pick, `split` says two orders picked different pictures, and scores are means."""
    picks = [v["letters"].get(a["pick"], "tie") for v, a in zip(shown, answers)]
    won = {p for p in picks if p != "tie"}
    scores = {}
    for v, a in zip(shown, answers):
        for L, n in a["scores"].items():
            scores.setdefault(v["letters"][L], []).append(n)
    return {"pick": won.pop() if len(won) == 1 else "tie", "split": len(won) > 1, "picks": picks,
            "scores": {L: sum(n) / len(n) for L, n in sorted(scores.items())},
            "whys": [a.get("why", "") for a in answers]}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def stamp(item: dict, rubric: Path, model: str) -> dict:
    """What produced an answer: reuse it only when all of this still matches."""
    return {"model": model,
            "rubric_sha256": hashlib.sha256(judging_text(rubric).encode()).hexdigest(),
            "brief_sha256": hashlib.sha256(item_brief(item).encode()).hexdigest(),
            "pictures_sha256": {L: sha256_file(ROOT / p["path"])
                                for L, p in sorted(item["pictures"].items())}}


ANSWER_FIELDS = ("pick", "scores", "why")


def read_answer(dest: Path, want: dict, letters: list[str]) -> dict | None:
    """The saved answer, only when it parses, carries exactly the expected stamp, names the
    stamped model and is valid.
    Every reader (reuse, fit, score of a league) goes through here, so a stale or broken file
    counts as missing rather than as a vote."""
    try:
        have = json.loads(dest.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(have, dict) or have.get("stamp") != want \
            or have.get("model") != want["model"] or not valid(have, letters):
        return None
    return have


def verdict(item: dict, folder: Path, rubric: Path, model: str) -> dict | None:
    """The combined verdict from the item's saved answers, or None unless every order has one."""
    shown = orders(item)
    answers = [read_answer(folder / f"{v['id']}.json", stamp(v, rubric, model),
                           sorted(v["pictures"])) for v in shown]
    return None if None in answers else combine(shown, answers)


def stage(item: dict, folder: Path) -> list[str]:
    """Copy the pictures into the judge's empty folder as A.jpg, B.jpg, ... and return the names."""
    names = []
    for L, p in sorted(item["pictures"].items()):
        src = ROOT / p["path"]
        shutil.copyfile(src, folder / f"{L}{src.suffix}")
        names.append(f"{L}{src.suffix}")
    return names


CALIBRATION = re.compile(r"(?m)^## Calibration")


def split_calibration(text: str) -> tuple[str, str | None]:
    """(what the judge sees, the Calibration section or None). Only a real heading at the start
    of a line splits, so an indented or quoted "## Calibration" cannot cut the judge's text."""
    m = CALIBRATION.search(text)
    return (text, None) if m is None else (text[:m.start()], text[m.start():])


def judging_text(path: Path) -> str:
    """The part of a rubric the judge sees: everything before its Calibration section."""
    return split_calibration(path.read_text(encoding="utf-8"))[0]


def prompt(item: dict, names: list[str], rubric_path: Path = JUDGE / "RUBRIC.md") -> str:
    rubric = judging_text(rubric_path)
    pics = "\n".join(f"Picture {n.split('.')[0]}: {n}" for n in names)
    return (f"{rubric}\n\n## This city\n\n<brief>\n{item_brief(item).strip()}\n</brief>\n\n"
            f"Open each picture in this folder with your Read tool and look at it at full size:\n"
            f"{pics}\n\nAnswer with the JSON object only.")


def valid(answer: dict, letters: list[str]) -> bool:
    """The pick is a shown letter or tie, every shown letter has a whole score from 1 to 10, and
    a picked letter has the top score (so the pick and the shelves cannot disagree)."""
    scores = answer.get("scores")
    pick = answer.get("pick")
    ok = (pick in letters + ["tie"] and isinstance(scores, dict)
          and set(scores) == set(letters)
          and all(isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= 10
                  for v in scores.values()))
    return ok and (pick == "tie" or scores[pick] == max(scores.values()))


def call_cli(text: str, model: str, cwd: str, timeout: int) -> str:
    """One sandboxed CLI call; returns the reply text. Stops the run on any CLI failure. The prompt
    goes in on stdin: whole briefs can outgrow the Windows command-line limit."""
    cmd = ["claude", "-p", "--model", model, *SANDBOX, "--output-format", "json"]
    try:
        res = subprocess.run(cmd, input=text, capture_output=True, text=True, encoding="utf-8",
                             timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired:
        raise CliFailed(f"the CLI timed out after {timeout} s, stopping")
    try:
        out_json = json.loads(res.stdout)
    except ValueError:
        out_json = None
    if res.returncode != 0 or not isinstance(out_json, dict) or out_json.get("is_error") \
            or not isinstance(out_json.get("result"), str):
        detail = (out_json or {}).get("result") if isinstance(out_json, dict) else None
        raise CliFailed(f"the CLI failed or gave no result envelope, stopping "
                        f"({str(detail or res.stderr or res.stdout).strip()[:200]})")
    return out_json["result"]


def ask(item: dict, rubric: Path, model: str) -> dict | None:
    """One sandboxed judge call. None when the answer is missing or malformed (asked again on the
    next run); exits when the CLI itself fails, since every later call would fail the same way."""
    letters = sorted(item["pictures"])
    with tempfile.TemporaryDirectory(prefix="calvino-judge-") as tmp:
        names = stage(item, Path(tmp))
        try:
            reply = call_cli(prompt(item, names, rubric), model, tmp, 900)
        except CliFailed as exc:
            raise CliFailed(f"{item['id']}: {exc}") from None
    try:
        answer = json.loads(re.search(r"\{.*\}", reply, re.S).group(0))
    except Exception as exc:  # keep going; a missing answer is rerun next time
        print(f"{item['id']}: no answer ({exc})", file=sys.stderr)
        return None
    if not isinstance(answer, dict) or not valid(answer, letters):
        print(f"{item['id']}: invalid answer, not saved ({json.dumps(answer)[:200]})", file=sys.stderr)
        return None
    # Keep only the answer fields: a reply can't overwrite the id, model, painters or stamp.
    return {k: answer[k] for k in ANSWER_FIELDS if k in answer}


def judge_item(item: dict, dest: Path, rubric: Path, model: str) -> tuple[dict | None, dict]:
    """(answer, stamp): a fresh answer to save under the stamp taken before the ask, or None when
    there is nothing to save (a valid answer under this stamp is already there, or the ask failed).
    Saving under that same stamp means a picture changed mid-run never inherits the vote. A stale
    file whose replacement fails is removed, so it can never stand in for the new judge."""
    want = stamp(item, rubric, model)
    letters = sorted(item["pictures"])
    have = read_answer(dest, want, letters)
    if have is not None:
        return None, want
    answer = ask(item, rubric, model)
    if answer is None:
        dest.unlink(missing_ok=True)
    return answer, want


def run(args):
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    rubric = Path(args.rubric)
    for item in load_items():
        if args.split != "all" and item["split"] != args.split:
            continue
        if not usable(item):
            continue
        for shown in orders(item):
            dest = out / f"{shown['id']}.json"
            answer, want = judge_item(shown, dest, rubric, args.model)
            if answer is None:
                continue
            dest.write_text(json.dumps({**answer, "id": shown["id"], "model": args.model,
                                        "stamp": want}, indent=1))
            print(shown["id"], answer.get("pick"))


def judge_key(a: dict) -> tuple[str, str]:
    """Which judge gave a saved answer: the stamped model and the whole rubric hash."""
    return a["stamp"]["model"], a["stamp"]["rubric_sha256"]


def old_brief_sha256(item: dict) -> str:
    """The brief hash of the judge used up to v1, which saw only the feeling line and medium."""
    return hashlib.sha256(
        f"{item['brief']['feeling']}\n{item['brief']['medium']}".encode()).hexdigest()


def saved_vote(path: Path, item: dict, brief_sha256: str | None = None) -> dict | None:
    """A saved answer from any judge model or rubric, only when it is valid and answers this
    brief (today's whole brief by default) and these pictures in this order."""
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        model, rubric_sha = saved["stamp"]["model"], saved["stamp"]["rubric_sha256"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    if not isinstance(model, str) or not isinstance(rubric_sha, str):
        return None
    want = {**stamp(item, JUDGE / "RUBRIC.md", model), "rubric_sha256": rubric_sha}
    if brief_sha256:
        want["brief_sha256"] = brief_sha256
    return read_answer(path, want, sorted(item["pictures"]))


def score(args):
    folder = Path(args.out)
    if not folder.is_dir():
        sys.exit(f"{folder} is not a folder of answers")
    items = [i for i in load_items() if usable(i)]
    answers = {}
    for item in items:
        shown = orders(item)
        have = [saved_vote(folder / f"{v['id']}.json", v) for v in shown]
        # Both orders must come from one judge; half a decision is a missing one.
        if None not in have and len({judge_key(a) for a in have}) == 1:
            answers[item["id"]] = ((*judge_key(have[0]), ""), combine(shown, have))
            continue
        # The judge used up to v1 asked one order. Its answers can still be scored, under their own
        # label, but its stamp never matches a new question, so `run` and `league` never reuse them.
        old = saved_vote(folder / f"{item['id']}.json", item, old_brief_sha256(item))
        if old is not None:
            answers[item["id"]] = (
                (*judge_key(old), " (old judge: one order, feeling and medium only)"),
                combine(shown[:1], [old]))

    keys = sorted({key for key, _ in answers.values()}) or [("?", "?", "")]
    for judge in keys:
        alike = {sha for _, sha, _ in keys if sha[:12] == judge[1][:12]}
        key_name = f"{judge[0]} rubric {judge[1][:12] if len(alike) == 1 else judge[1]}{judge[2]}"
        rows = {}
        for item in items:
            key = (item["split"], item["round"])
            r = rows.setdefault(key, dict.fromkeys(
                ("agree", "decided", "ties", "missing", "split"), 0))
            key_have, a = answers.get(item["id"], (None, None))
            if item["owner"] == "tie":
                r["ties"] += 1
                continue
            if key_have != judge:
                r["missing"] += 1
                continue
            r["decided"] += 1
            r["agree"] += a["pick"] == item["owner"]
            r["split"] += a["split"]
        for (split, rnd), r in sorted(rows.items()):
            if args.split != "all" and split != args.split:
                continue
            print(f"{key_name} {split} {rnd}: agreed on {r['agree']} of {r['decided']} decided "
                  f"({r['split']} changed with the order and count as ties; "
                  f"{r['missing']} decided cases not answered by this judge; "
                  f"{r['ties']} owner ties skipped)")


RULES_START, RULES_END, TIES = "## What wins", "## Scores", "## Ties"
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
    """Check the rule-writer's raw reply before anything is spliced into a rubric: exactly the
    What wins section then the Ties section, both with content, no other heading, no banned word."""
    headings = re.findall(r"(?m)^#{1,6}\s.*$", rules)
    if not rules.startswith(RULES_START):
        return "does not start with the What wins section"
    if len(headings) != 2 or not headings[0].startswith(RULES_START) or headings[1].strip() != TIES:
        return "needs exactly two headings, What wins then Ties"
    wins, ties = rules.split(headings[1], 1)
    if not wins[len(headings[0]):].strip() or not ties.strip():
        return "has an empty What wins or Ties section"
    words = re.findall(r"[a-z]+", rules.lower())
    hit = sorted(set(words) & banned_words())
    if hit:
        return f"uses a banned word (a city or painter name): {', '.join(hit)}"
    if len(words) > MAX_RULE_WORDS:
        return f"{len(words)} words, over {MAX_RULE_WORDS}"
    return None


def tune_result(version_dir: Path, items: list[dict], rubric: Path,
                model: str) -> tuple[int, int, list[dict]]:
    """(agree, decided, misses) for the rubric whose answers are in version_dir."""
    agree = decided = 0
    misses = []
    for item in items:
        if item["owner"] == "tie":
            continue
        a = verdict(item, version_dir, rubric, model)
        if a is None:
            raise CliFailed(f"{version_dir.name}: {item['id']} has no valid answer yet; rerun fit "
                            "to ask the missing decisions before comparing rubrics")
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
                model: str, problem: str | None = None) -> str:
    """Ask the rule-writer for revised rules, shown only tune misses (pictures, his pick, notes)."""
    head, rules, tail = split_rubric(judging_text(rubric_path))
    notes = public_notes()
    with tempfile.TemporaryDirectory(prefix="calvino-rules-") as tmp:
        lines = []
        for n, m in enumerate(misses, 1):
            pics = []
            for L, p in sorted(m["pictures"].items()):
                src = ROOT / p["path"]
                name = f"case{n:02d}-{L}{src.suffix}"
                shutil.copyfile(src, Path(tmp) / name)
                pics.append(name)
            lines.append(f"### Case {n}\n<brief>\n{item_brief(m).strip()}\n</brief>\n"
                         f"Pictures: {', '.join(pics)}\nThe owner picked: {m['owner']}\n"
                         f"The judge picked: {m['judge']['picks'][0]} ({m['judge']['whys'][0]})\n"
                         f"Shown the same pictures with the letters reversed, it picked the one "
                         f"called {m['judge']['picks'][1]} here ({m['judge']['whys'][1]} "
                         f"In that sentence the letters are the reversed ones.)"
                         + (f"\nThe owner's note: {notes[m['id']]}" if m["id"] in notes else ""))
        text = (
            "You write the rules a picture judge follows. The goal: rules under which the judge's "
            "picks coincide with the owner's, so the judge is principled but open to his taste.\n\n"
            f"With the current rules the judge agreed with the owner on {agree} of {decided} "
            "decided cases. Below are the cases it got wrong. Open every picture with your Read "
            "tool and look at it, then work out what the owner saw that the rules missed.\n\n"
            "Rewrite the rules. They must state general taste, never a case: name no city, no "
            "painter, no model, and no single picture. Keep them short (under "
            f"{MAX_RULE_WORDS} words), ordered by weight, and keep a Ties section. Use only the "
            "headings \"## What wins, in order of weight\" and \"## Ties\". Do not use these words "
            f"anywhere, even in another sense: {', '.join(sorted(banned_words()))}. Change only "
            "what the misses argue for; a rule that fixes one case and breaks three is worse.\n\n"
            + (f"Your last answer was refused: {problem}. Fix that.\n\n" if problem else "")
            + f"## Current rules\n\n{rules}\n\n## Cases the judge got wrong\n\n"
            + "\n\n".join(lines)
            + "\n\nAnswer with the new rules only, as Markdown starting with \"## What wins\".")
        reply = call_cli(text, model, tmp, 1800).strip()
    reply = re.sub(r"^```\w*\n", "", reply)
    reply = re.sub(r"\n```\s*$", "", reply).strip()
    return reply


def splice_rules(rubric_path: Path, rules: str) -> str:
    """The rubric with its rules replaced; call only after rules_ok(rules) is None."""
    text = rubric_path.read_text(encoding="utf-8")
    body, calib = split_calibration(text)
    head, _, tail = split_rubric(body)
    return head + rules + "\n\n" + tail + (calib or "")


def fit(args):
    """Fit the rules to the owner's tune decisions, then freeze the best for one holdout run.

    v0 is RUBRIC.md. Each round: the judge answers every tune decision under vK; the rule-writer
    sees only vK's tune misses and writes vK+1. The version with the best tune agreement (the
    earlier one on a tie) is copied to OUT/frozen.md. Holdout answers never reach the writer.
    """
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    items = [i for i in load_items() if i["split"] == "tune" and usable(i)]
    writer = args.writer_model or args.model
    state = out / "fit-writer.json"
    if state.exists():
        had = json.loads(state.read_text())["writer"]
        if had != writer:
            sys.exit(f"{out} holds rubrics written by {had}; a resume must use the same writer "
                     f"(--writer-model {had}) or a new --out")
    else:
        state.write_text(json.dumps({"writer": writer}))
    v0 = out / "rubric-v0.md"
    if not v0.exists():
        shutil.copyfile(JUDGE / "RUBRIC.md", v0)
    results = []
    for k in range(args.rounds + 1):
        rubric = out / f"rubric-v{k}.md"
        vdir = out / f"v{k}"
        run(argparse.Namespace(split="tune", model=args.model, out=str(vdir), rubric=str(rubric)))
        agree, decided, misses = tune_result(vdir, items, rubric, args.model)
        results.append((k, agree, decided))
        print(f"v{k}: tune agreed on {agree} of {decided}")
        if k == args.rounds or not misses:
            break
        nxt = out / f"rubric-v{k + 1}.md"
        if not nxt.exists():
            problem = None
            for attempt in range(2):
                rules = write_rules(rubric, misses, agree, decided, writer, problem)
                problem = rules_ok(rules)
                if problem is None:
                    break
                print(f"v{k + 1} rejected: {problem}", file=sys.stderr)
            else:
                sys.exit(f"rule-writer gave unusable rules twice ({problem}); stopping")
            nxt.write_text(splice_rules(rubric, rules), encoding="utf-8")
    best = max(results, key=lambda r: (r[1] / max(r[2], 1), -r[0]))
    shutil.copyfile(out / f"rubric-v{best[0]}.md", out / "frozen.md")
    (out / "fit.json").write_text(json.dumps(
        {"model": args.model, "writer": writer,
         "rounds": [{"version": k, "agree": a, "decided": d} for k, a, d in results],
         "frozen": f"v{best[0]}"}, indent=1))
    print(f"frozen: v{best[0]} ({best[1]} of {best[2]} on tune). Now run the holdout once:\n"
          f"  python tools/calvino_judge.py run --split holdout --model {args.model} "
          f"--rubric {out / 'frozen.md'} --out {out / 'holdout'}")


def latest_picture(folder: Path, city: str) -> Path | None:
    """The painter's latest picture of the city: <city>-v2.jpg over <city>.jpg, and so on."""
    found = sorted((p for p in folder.glob(f"{city}-v*.jpg")
                    if re.fullmatch(rf"{re.escape(city)}-v\d+", p.stem)),
                   key=lambda p: int(p.stem.rsplit("-v", 1)[1]))
    if found:
        return found[-1]
    plain = folder / f"{city}.jpg"
    return plain if plain.exists() else None


def league_items(painters: dict[str, Path], briefs: str = "HEAD", only: set[str] | None = None):
    """One blind pair per city per two painters who both painted it, letters fixed by a hash.

    Every pair is judged against the briefs at one revision: since v1 repainted every city whose
    brief changed, all pictures in a league share one brief."""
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
                yield {"id": f"{city}--{a}--{b}", "city": city, "brief_rev": briefs,
                       "pictures": {L: {"painter": n, "path": str(have[n])}
                                    for L, n in zip("AB", pair)}}


def same_file_key(name: str) -> str:
    """Equal for names a file system may treat as one: Windows and macOS ignore case, and macOS
    also ignores how an accent is encoded."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFD", name).casefold())


def league(args):
    """Judge every same-city pair of painters with one frozen rubric; write the board.

    Every pair is asked in both orders. OUT/pairs/<city>--<a>--<b>.json and ...--reversed.json
    hold each answer with the hidden letter-to-painter map. OUT/pairs.json holds one combined row
    per pair; read that, since the files under pairs/ count each pair twice. OUT/league.json holds
    Bradley-Terry Elo, wins per pair and each picture's mean score (the shelves). Elo is fitted to
    the votes, so a pair that splits on order is one win each and pulls the two painters together.
    `order` says how far the judge leans on order: a judge that ignores it gives the second-shown
    picture about half the votes and splits few pairs.
    """
    from atelier.bench.calvino import elo
    painters = {}
    for spec in args.painter:
        name, _, folder = spec.partition("=")
        path = (ROOT / folder) if not Path(folder).is_absolute() else Path(folder)
        if not name or not path.is_dir() or not any(path.glob("*.jpg")):
            sys.exit(f"--painter {spec}: no folder of <city>.jpg pictures there")
        if name == "tie" or "--" in name:
            sys.exit(f"--painter {name}: a name can't be 'tie' or contain '--' (both have a "
                     "meaning in the saved answers)")
        if name in painters:
            sys.exit(f"--painter {name} is given twice")
        painters[name] = path
    out = Path(args.out)
    (out / "pairs").mkdir(parents=True, exist_ok=True)
    all_cities = {f.stem.split("-", 1)[1] for f in BRIEFS.glob("[0-9][0-9]-*.md")}
    only = set(args.cities.split(",")) if args.cities else None
    if only and only - all_cities:
        sys.exit(f"unknown --cities: {', '.join(sorted(only - all_cities))}")
    items = list(league_items(painters, args.briefs, only))
    files = {}
    for shown in (v for item in items for v in orders(item)):
        who = " and ".join(sorted(p["painter"] for p in shown["pictures"].values()))
        name = same_file_key(shown["id"])
        if name in files:
            sys.exit(f"painter names clash: {files[name]}, {who} would share the answer file "
                     f"{shown['id']}.json")
        files[name] = who
    rubric = Path(args.rubric)
    for item in items:
        for shown in orders(item):
            dest = out / "pairs" / f"{shown['id']}.json"
            answer, want = judge_item(shown, dest, rubric, args.model)
            if answer is None:
                continue
            who = {L: p["painter"] for L, p in shown["pictures"].items()}
            dest.write_text(json.dumps({**answer, "id": shown["id"], "city": item["city"],
                                        "model": args.model, "painters": who,
                                        "stamp": want}, indent=1))
            print(shown["id"], who.get(answer["pick"], "tie"))
    votes, decided, rows, scores, missing = [], [], [], {}, 0
    second = splits = 0
    for item in items:
        v = verdict(item, out / "pairs", rubric, args.model)
        if v is None:
            missing += 1
            continue
        who = {L: p["painter"] for L, p in item["pictures"].items()}
        for L, n in who.items():
            scores.setdefault((item["city"], n), []).append(v["scores"][L])
        other = {who["A"]: who["B"], who["B"]: who["A"]}
        votes += [(who[p], other[who[p]]) for p in v["picks"] if p != "tie"]
        # B is shown second in the first order, A in the reversed one.
        second += sum(p == last for p, last in zip(v["picks"], "BA"))
        splits += v["split"]
        winner = who.get(v["pick"], "tie")
        if winner != "tie":
            decided.append((winner, other[winner]))
        a, b = sorted(who.values())
        by_name = {n: v["scores"][L] for L, n in who.items()}
        rows.append({"city": item["city"], "painter_a": a, "painter_b": b, "winner": winner,
                     "split": v["split"], "score_a": by_name[a], "score_b": by_name[b]})
    wins = {}
    played = {}
    for w, l in decided:
        wins[w] = wins.get(w, 0) + 1
        for n in (w, l):
            played[n] = played.get(n, 0) + 1
    pictures = sorted(({"city": c, "painter": n, "score": round(sum(v) / len(v), 2)}
                       for (c, n), v in scores.items()), key=lambda r: -r["score"])
    board = {
        "model": args.model, "rubric": {"file": rubric.name, "sha256": sha256_file(rubric)},
        "painters": sorted(painters), "briefs": args.briefs,
        "pairs_judged": len(items) - missing, "pairs_missing": missing,
        "ties": len(rows) - len(decided),
        "order": {"votes": len(votes), "second_shown_won": second, "pairs_split": splits},
        "elo": elo(votes),
        "won": {n: [wins.get(n, 0), played.get(n, 0)] for n in sorted(played)},
        "cities_painted": {n: sum(1 for c in {c for c, _ in scores} if (c, n) in scores)
                           for n in sorted(painters)},
        "great": [p for p in pictures if p["score"] >= args.great],
        "terrible": [p for p in pictures if p["score"] <= args.terrible],
        "pictures": pictures,
    }
    (out / "pairs.json").write_text(json.dumps(rows, indent=1))
    (out / "league.json").write_text(json.dumps(board, indent=1))
    print(json.dumps({k: board[k] for k in ("pairs_judged", "pairs_missing", "ties", "order", "elo",
                                            "won", "cities_painted")}, indent=1))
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
    g.add_argument("--painter", action="append", required=True,
                   help="NAME=FOLDER of <city>.jpg pictures; repeat")
    g.add_argument("--briefs", default="HEAD",
                   help="git revision of the briefs every pair is judged against (default HEAD)")
    g.add_argument("--cities", default=None, help="comma-separated subset")
    g.add_argument("--great", type=float, default=8.5)
    g.add_argument("--terrible", type=float, default=3.5)
    s = sub.add_parser("score")
    s.add_argument("out")
    s.add_argument("--split", default="all", choices=["tune", "holdout", "all"])
    a = ap.parse_args(argv)
    try:
        {"run": run, "fit": fit, "league": league, "score": score}[a.cmd](a)
    except CliFailed as exc:
        sys.exit(str(exc))


if __name__ == "__main__":
    main()

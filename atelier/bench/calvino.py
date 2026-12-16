"""CalvinoBench: code painters compete on the 55 city briefs in docs/briefs/invisible-cities/.

    python -m atelier.bench.calvino cities
    python -m atelier.bench.calvino packet zoe OUT_DIR [--lesson TITLE BODY]
    python -m atelier.bench.calvino check ENTRY_DIR [--city zoe ...] [--json OUT]
    python -m atelier.bench.calvino sheet OUT.jpg --entry fable=DIR --entry sol=DIR [--city ...]
    python -m atelier.bench.calvino tally VOTES.json KEY.json

An entry is a folder with one subfolder per city (named by slug), each holding the painter's
``draw.py``, its ``picture.png`` and its ``picture.passes.json``.
``check`` reruns every picture through the provenance check. ``sheet`` lays each city's pictures
side by side in a shuffled order and writes ``OUT.key.json`` so the judge votes blind. ``tally``
turns the judge's votes (``{"zoe": "B", ...}``, a letter per row) into a leaderboard.

Rules and the leaderboard live in docs/calvinobench/README.md.
"""
from __future__ import annotations

import argparse
import json
import random
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
BRIEFS = ROOT / "docs" / "briefs" / "invisible-cities"
LETTERS = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
TIE = "tie"  # a judged city with no winner: no pairwise result


def cities(briefs: Path = BRIEFS) -> list[tuple[int, str]]:
    """(number, slug) for every brief, in the book's order."""
    out = []
    for p in sorted(briefs.glob("[0-9][0-9]-*.md")):
        n, slug = p.stem.split("-", 1)
        out.append((int(n), slug))
    return out


def brief_path(city: str, briefs: Path = BRIEFS) -> Path:
    hits = list(briefs.glob(f"[0-9][0-9]-{city}.md"))
    if len(hits) != 1:
        raise SystemExit(f"no brief for {city!r}; see `cities`")
    return hits[0]


def _section(text: str, name: str) -> str:
    m = re.search(r"^## " + re.escape(name) + r".*?\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m or not m.group(1).strip():
        raise ValueError(f"brief has no '## {name}' section")
    return m.group(1).strip()


def _field(text: str, name: str) -> str:
    m = re.search(r"\*\*" + re.escape(name) + r":\*\* (.*)", text)
    if not m:
        raise ValueError(f"brief has no **{name}:** line")
    return m.group(1).strip()


def packet(brief: str) -> str:
    """The packet a fresh painter gets for one brief: feeling, menu, leave-out, medium, the
    brief's traps as lessons, the house rules and the exact pass-ledger shape."""
    w, h = re.match(r"(\d+)x(\d+)", _field(brief, "Size")).groups()
    medium = _field(brief, "Medium")
    invented = _field(brief, "Invented medium").lower().startswith("yes")
    media_line = ("Invented media are allowed. If you use one, write MEDIUM.md in your work folder "
                  "before any code, naming the material, how it goes down and its passes. A "
                  "declaration only inside draw.py doesn't count." if invented else
                  "Use the named medium; no invented media.")
    return f"""# Packet

This is for a fresh painter who never saw earlier rounds.

---

Look through the study folder, if you have one, for how the hand moves: how the medium catches the
paper, how few marks a passage can take. The `.md` and `.py` files there are notes on mark models
from other painters: read them as reading, never import or run them. Don't copy anything. Choose 3
to 5 tools, or invent your own. It must feel human-drawn, nothing digital, nothing like an SVG.
Make one picture at {w}x{h}, drawn in code only (Python with numpy and PIL, plus scipy if you like).
Write your own paper and stroke model from scratch, in an empty folder. Do not install or import a
painting kit.

Medium: {medium}.

## The feeling

{_section(brief, "The feeling")}

## What the picture might hold (a menu: choose, don't list)

{_section(brief, "What the picture might hold")}

## Leave out

{_section(brief, "Leave out")}

## Lessons

1. **Medium true.** {_section(brief, "Medium and passes")}
2. **Traps.** {_section(brief, "Traps")}
3. **Not a greeting card.** No glowing-window kitsch, no airbrush gradients, no sweetness. Every passage should show a hand and a material.
4. **A view, not a diagram.** Choose the viewpoint on purpose: eye level in the street, a bird's-
   eye view, a map, a section or a flat pattern can all work, but it must be a decided view of a
   real-seeming place, with the city's idea carried in one or two concrete things inside it,
   never in a symbol. In an eye-level or high view, name the near, middle and far, paint each
   differently, and let one line (road, stair, wall, river) lead the eye through. In a flat view,
   give it a clear centre and edges instead. Vary every kind of thing, and give the eye one or two
   landmarks. Choose five or six mixes for the whole picture and one hour's light before any
   paint, blend everything else from them, and place one or two accents on purpose. Small figures,
   animals or birds doing ordinary things help a place feel lived in. Spend the time on the
   picture, not on simulating the material.
5. **It must read small.** Look at your picture at 400 pixels wide. If the place isn't there at
   that size, if it's a near-blank sheet or an even field of texture, it fails, however much
   craft is in the full-size file. Sparse and quiet are fine; invisible isn't.

## Rules

No legible text, letters or numbers. No faces. Nothing copied or traced. No image generation. Never
load an image into the picture (you may open study images only to look at them, never read their
pixels into your program).
Draw each shape as its own shape: don't make one by mirroring or rotating another's coordinates.
Paint marks, not a computed picture: don't encode an image in masks, amounts or proportions.
Judge a new mixture or mark as a small trial laid on the paper it will go on, beside the marks
already there.
(The last three rules are adapted from stillwet's painting brief (Alice,
[claude-paint](https://github.com/aliceisjustplaying/claude-paint) and https://stillwet.art,
CC BY 4.0; changes made).)

Work in the medium's own passes, in its order, on one surface: decide where things go in a plan
first, then lay each pass as its own function with its own random generator, seeded from the
picture seed and the pass's name (numpy SeedSequence([picture_seed, zlib.crc32(name.encode())])). Write
`draw.py` that takes `--seed N` (default 1), `--seed NAME=N`, `--set NAME.key=value`,
`--through NAME` and `--out PATH` (default `picture.png`), and writes a ledger with the output
suffix replaced by `.passes.json` (default `picture.passes.json`)
beside the picture in exactly this shape: `{{"picture_seed": N, "passes": [{{"name": "plan",
"seed": S}}, {{"name": "glaze", "seed": S, "params": {{"strength": 0.7}}, "digest": "<sha256[:16]
of the surface after it>"}}, ...]}}`. Each pass seed S is a plain integer (derive it from the
SeedSequence, e.g. int(its generate_state(1)[0])), so that `--seed glaze=S` given back reproduces that
pass, and params holds exactly what `--set` can change. The same command must reproduce the
picture pixel for pixel. Never draw a pass on its own sheet and blend it in.
{media_line}
"""


def check_entry(entry: Path, only=None, timeout=900) -> dict:
    """Provenance verdict per city in ``entry`` (every city, or only those named): pass,
    mismatch, flagged, rerun failed, unverified, missing, no ledger, or enhanced (the folder holds a
    generator log or generated files, so it belongs to atelier.bench.enhanced). Only pass is judged."""
    from atelier.method import passes, provenance
    out = {}
    for _, slug in cities():
        if only and slug not in only:
            continue
        d = entry / slug
        if not (d / "draw.py").exists() or not (d / "picture.png").exists():
            out[slug] = "missing"
            continue
        if (d / "generations.json").exists() or (d / "gen").exists():
            out[slug] = "enhanced"  # a generator was called: the enhanced division's check
            continue
        ledger = passes.ledger_path(d / "picture.png")
        if not ledger.is_file():
            ledger = d / "picture.png.passes.json"  # earlier packets appended the suffix
        if not ledger.exists():
            out[slug] = "no ledger"
            continue
        try:
            report = provenance.check(d / "draw.py", ["picture.png"], timeout=timeout,
                                      ledger=ledger)
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            out[slug] = "unverified"
            continue
        verdict = report["verdict"]
        if verdict == "pass" and report["first_differing_pass"] is not None:
            verdict = "mismatch"
        out[slug] = verdict
    return out


def _picture(d: Path) -> Path | None:
    for name in ("picture.png", "picture.jpg"):
        if (d / name).exists():
            return d / name
    jpgs = sorted(d.parent.glob(f"{d.name}.jpg"))
    return jpgs[0] if jpgs else None


def blind_rows(entries: dict[str, Path], only=None, seed=0):
    """Per city every entrant has a picture for: (slug, [(letter, painter, path)]), shuffled by
    ``seed`` and the city so the same painter does not always sit in the same column."""
    if len(entries) > len(LETTERS):
        raise ValueError(f"at most {len(LETTERS)} entrants on one sheet")
    rows = []
    for _, slug in cities():
        if only and slug not in only:
            continue
        found = [(name, _picture(Path(d) / slug)) for name, d in entries.items()]
        found = [(name, p) for name, p in found if p]
        if len(found) < 2:
            continue
        rng = random.Random(f"{seed}:{slug}")
        rng.shuffle(found)
        rows.append((slug, [(LETTERS[i], n, p) for i, (n, p) in enumerate(found)]))
    return rows


def tally(votes: dict[str, str], key: dict[str, dict[str, str]]) -> dict:
    """Win rate per painter over the cities the judge voted on, and head-to-head counts (a win
    over two rivals on one row beats each of them once). Ties count as judged with no win.
    Unvoted cities count for no one."""
    unknown = sorted(set(votes) - set(key))
    if unknown:
        raise ValueError(f"votes for cities not on the sheet: {', '.join(unknown)}")
    wins, judged, beat = Counter(), Counter(), Counter()
    for slug, row in key.items():
        pick = votes.get(slug)
        if slug not in votes:
            continue
        if not isinstance(pick, str) or (pick != TIE and pick not in row):
            raise ValueError(f"{slug}: vote {pick!r} is not a letter on that row")
        judged.update(row.values())
        if pick == TIE:
            continue
        winner = row[pick]
        for painter in row.values():
            if painter != winner:
                beat[(winner, painter)] += 1
        wins[winner] += 1
    rate = {p: wins[p] / judged[p] for p in judged}
    board = sorted(judged, key=lambda p: (-rate[p], -judged[p], p))
    return {"board": [{"painter": p, "wins": wins[p], "judged": judged[p],
                       "win_rate": round(rate[p], 3)} for p in board],
            "head_to_head": {f"{a} over {b}": n for (a, b), n in sorted(beat.items())}}


def labelled_sheet(rows, width=2000):
    """One contact-sheet row per city with a margin naming the city and each column's letter,
    so the judge can vote from the sheet alone."""
    from PIL import Image, ImageDraw, ImageFont
    from atelier.method.sheet import BACKGROUND, contact_sheet
    margin, parts = max(34, width // 40), []
    try:
        font = ImageFont.load_default(size=margin * 2 // 3)
    except TypeError:  # Pillow before 10.1 has one fixed-size default font
        font = ImageFont.load_default()
    for slug, cells in rows:
        strip = contact_sheet([[p for _, _, p in cells]], width=width)
        part = Image.new("RGB", (width, strip.height + margin), BACKGROUND)
        part.paste(strip, (0, margin))
        draw = ImageDraw.Draw(part)
        letters = "   ".join(letter for letter, _, _ in cells)
        draw.text((12, margin // 6), f"{slug}:   {letters}", fill=(225, 225, 225), font=font)
        parts.append(part)
    sheet = Image.new("RGB", (width, sum(p.height for p in parts)), BACKGROUND)
    y = 0
    for p in parts:
        sheet.paste(p, (0, y))
        y += p.height
    return sheet


def judge_packets(rows, out: Path, width=1600):
    """For automated judges: per city, ``<slug>.jpg`` (one labelled row) and ``<slug>.txt``
    (the brief's feeling and the question). A judge answers with one letter per city in the same
    votes format a human uses."""
    out.mkdir(parents=True, exist_ok=True)
    for slug, cells in rows:
        labelled_sheet([(slug, cells)], width=width).save(out / f"{slug}.jpg", quality=90)
        feeling = _section(brief_path(slug).read_text(encoding="utf-8"), "The feeling")
        letters = ", ".join(letter for letter, _, _ in cells)
        (out / f"{slug}.txt").write_text(
            f"Each picture in {slug}.jpg was painted in code from this brief. Their letters run "
            f"left to right: {letters}.\n\nThe feeling the painter was asked for:\n\n{feeling}\n\n"
            "Which picture is the better picture of this feeling, as a painting in its medium? "
            "Penalise scattered marks that never become a place, greeting-card gloss (glow, "
            "airbrush, clip-art outlines) and a diagram of the idea in place of a place. "
            "Ignore which painter you think made it. Answer with one letter only.\n",
            encoding="utf-8")


def read_votes(path: Path) -> dict:
    """A votes file: either ``{"zoe": "B", ...}`` (a human judge named by the file) or
    ``{"judge": NAME, "kind": "human"|"auto", "votes": {...}}``. A vote may be ``"tie"``.
    Other keys, such as a judge's ``flags`` (all weak, brief at fault, notes), ride along."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{path}: expected a votes object")
    if "votes" in data:
        if not isinstance(data["votes"], dict):
            raise ValueError(f"{path}: votes must be an object keyed by city")
        kind = data.get("kind", "human")
        if kind not in ("human", "auto"):
            raise ValueError(f"{path}: kind must be human or auto")
        return {"judge": data.get("judge", Path(path).stem), "kind": kind, "votes": data["votes"]}
    return {"judge": Path(path).stem, "kind": "human", "votes": data}


def matches(votes: dict[str, str], key: dict[str, dict[str, str]]):
    """(winner, loser) pairs from one judge: a row's winner beats each other entry on it."""
    tally(votes, key)  # same checks: no unknown city, no letter off the row
    out = []
    for slug, pick in votes.items():
        if pick == TIE:
            continue
        row = key[slug]
        out += [(row[pick], other) for letter, other in row.items() if letter != pick]
    return out


def elo(pairs, iterations=500, prior=1.0) -> dict[str, float]:
    """Bradley-Terry strengths fitted to all pairs at once (so vote order doesn't matter),
    on the Elo scale with the mean at 1500. ``prior`` adds that many virtual half-wins
    against an average painter, so an unbeaten painter gets a finite rating."""
    import math
    names = sorted({n for pair in pairs for n in pair})
    if not names:
        return {}
    wins = Counter(w for w, _ in pairs)
    games = Counter()
    for w, l in pairs:
        games[frozenset((w, l))] += 1
    s = {n: 1.0 for n in names}
    for _ in range(iterations):
        new = {}
        for n in names:
            denom = sum(g / (s[n] + s[m]) for pair, g in games.items() if n in pair
                        for m in pair if m != n) + prior / (s[n] + 1.0)
            new[n] = (wins[n] + prior / 2) / denom
        mean = math.exp(sum(math.log(v) for v in new.values()) / len(new))
        s = {n: v / mean for n, v in new.items()}
    return {n: round(1500 + 400 * math.log10(s[n]), 1) for n in names}


def agreement(a: dict[str, str], b: dict[str, str], key) -> tuple[int, int]:
    """(same pick, cities both judged) for two judges."""
    both = [c for c in a if c in b]
    who = lambda c, v: None if v == TIE else key[c][v]
    return sum(who(c, a[c]) == who(c, b[c]) for c in both), len(both)


def read_key(path: Path) -> dict:
    """A sheet's key. Refuses one whose ``.division.json`` sidecar marks an exhibition sheet
    (enhanced and pure pictures together), whose votes count on no board."""
    side = Path(path).with_name(Path(path).name.replace(".key.json", ".division.json"))
    if side != Path(path) and side.is_file():
        division = json.loads(side.read_text(encoding="utf-8")).get("division")
        if division == "exhibition":
            raise SystemExit(f"{path}: an exhibition key; its votes count on no board")
    return json.loads(Path(path).read_text(encoding="utf-8"))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="calvino", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("cities")
    p = sub.add_parser("packet")
    p.add_argument("city")
    p.add_argument("out", type=Path, help="folder to write PACKET.md into")
    p.add_argument("--lesson", nargs=2, action="append", default=[], metavar=("TITLE", "BODY"))
    c = sub.add_parser("check")
    c.add_argument("entry", type=Path)
    c.add_argument("--city", action="append")
    c.add_argument("--json", type=Path)
    c.add_argument("--timeout", type=int, default=900)
    s = sub.add_parser("sheet")
    s.add_argument("out", type=Path)
    s.add_argument("--entry", action="append", required=True, metavar="NAME=DIR")
    s.add_argument("--city", action="append")
    s.add_argument("--seed", type=int, default=0)
    s.add_argument("--width", type=int, default=2000)
    s.add_argument("--judge-dir", type=Path,
                   help="also write one labelled row and one prompt per city for automated judges")
    e = sub.add_parser("elo")
    e.add_argument("key", type=Path)
    e.add_argument("votes", type=Path, nargs="+")
    t = sub.add_parser("tally")
    t.add_argument("votes", type=Path)
    t.add_argument("key", type=Path)
    a = ap.parse_args(argv)

    if a.cmd == "cities":
        for n, slug in cities():
            print(f"{n:02d} {slug}")
    elif a.cmd == "packet":
        text = packet(brief_path(a.city).read_text(encoding="utf-8"))
        a.out.mkdir(parents=True, exist_ok=True)
        dest = a.out / "PACKET.md"
        dest.write_text(text, encoding="utf-8")
        if a.lesson:
            from atelier.method.packet import add_lesson
            for title, body in a.lesson:
                dest.write_text(add_lesson(dest.read_text(encoding="utf-8"), title, body),
                                encoding="utf-8")
        print(dest)
    elif a.cmd == "check":
        verdicts = check_entry(a.entry, a.city, a.timeout)
        for slug, v in verdicts.items():
            print(f"{slug}: {v}")
        if a.json:
            a.json.write_text(json.dumps(verdicts, indent=1), encoding="utf-8")
        passed = sum(v == "pass" for v in verdicts.values())
        print(f"{passed}/{len(verdicts)} pass")
        return 0 if verdicts and passed == len(verdicts) else 1
    elif a.cmd == "sheet":
        pairs = [e.split("=", 1) for e in a.entry]
        entries = dict(pairs)
        if len(entries) != len(pairs):
            raise SystemExit("two --entry options share a name")
        for name, d in entries.items():
            for _, slug in cities():
                c = Path(d) / slug
                if (c / "generations.json").exists() or (c / "gen").exists():
                    raise SystemExit(f"{name}/{slug} is an enhanced picture: use atelier.bench.enhanced")
        rows = blind_rows(entries, a.city, a.seed)
        if not rows:
            raise SystemExit("no city has pictures from two or more entrants")
        labelled_sheet(rows, width=a.width).save(a.out, quality=90)
        if a.judge_dir:
            judge_packets(rows, a.judge_dir)
        key = {slug: {letter: name for letter, name, _ in r} for slug, r in rows}
        a.out.with_suffix(".key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
        order = ", ".join(slug for slug, _ in rows)
        print(f"{a.out} (rows: {order}); key in {a.out.with_suffix('.key.json')}")
    elif a.cmd == "elo":
        key = read_key(a.key)
        judges = [read_votes(p) for p in a.votes]
        for kind in ("human", "auto"):
            group = [j for j in judges if j["kind"] == kind]
            if not group:
                continue
            pairs = [m for j in group for m in matches(j["votes"], key)]
            names = ", ".join(j["judge"] for j in group)
            print(f"\n{kind} Elo ({names}; {len(pairs)} pairwise results)")
            print("| painter | Elo |\n|---|---|")
            for n, r in sorted(elo(pairs).items(), key=lambda x: -x[1]):
                print(f"| {n} | {r:.0f} |")
        if len(judges) > 1:
            print("\nagreement (same winner, cities both judged)")
            for i, x in enumerate(judges):
                for y in judges[i + 1:]:
                    same, n = agreement(x["votes"], y["votes"], key)
                    print(f"{x['judge']} vs {y['judge']}: {same}/{n}")
    elif a.cmd == "tally":
        votes = read_votes(a.votes)["votes"]
        key = read_key(a.key)
        result = tally(votes, key)
        print("| painter | win rate | wins | cities judged |\n|---|---|---|---|")
        for r in result["board"]:
            print(f"| {r['painter']} | {r['win_rate']:.0%} | {r['wins']} | {r['judged']} |")
        for k, n in result["head_to_head"].items():
            print(f"{k}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""CalvinoBench: code painters compete on the 55 city briefs in docs/briefs/invisible-cities/.

    python -m atelier.bench.calvino cities
    python -m atelier.bench.calvino packet zoe OUT_DIR [--lesson TITLE BODY]
    python -m atelier.bench.calvino check ENTRY_DIR [--city zoe ...] [--json OUT]
    python -m atelier.bench.calvino sheet OUT.jpg --entry fable=DIR --entry sol=DIR [--city ...]
    python -m atelier.bench.calvino tally VOTES.json KEY.json

An entry is a folder with one subfolder per city (named by slug), each holding the painter's
``draw.py``, its ``picture.png`` and, where the packet asked for one, ``picture.png.passes.json``.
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
LETTERS = "ABCDEFGHIJ"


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
    return m.group(1).strip() if m else ""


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
    media_line = ("Invented media are allowed: write MEDIUM.md first, naming the material, how it "
                  "goes down and its passes." if invented else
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
picture seed and the pass's name (numpy SeedSequence([picture_seed, zlib.crc32(name)])). Write
`draw.py` that takes `--seed N` (default 1), `--seed NAME=N`, `--set NAME.key=value`,
`--through NAME` and `--out PATH` (default `picture.png`), and writes a ledger `PATH.passes.json`
beside the picture in exactly this shape: `{{"picture_seed": N, "passes": [{{"name": "plan",
"seed": S}}, {{"name": "glaze", "seed": S, "params": {{"strength": 0.7}}, "digest": "<sha256[:16]
of the surface after it>"}}, ...]}}`. Each pass seed S is a plain integer (derive it from the
SeedSequence, e.g. its generate_state(1)[0]), so that `--seed glaze=S` given back reproduces that
pass, and params holds exactly what `--set` can change. The same command must reproduce the
picture pixel for pixel. Never draw a pass on its own sheet and blend it in.
{media_line}
"""


def check_entry(entry: Path, only=None, timeout=900) -> dict:
    """Provenance verdict per city folder in ``entry``: pass, mismatch, flagged, missing..."""
    from atelier.method import provenance
    out = {}
    for _, slug in cities():
        if only and slug not in only:
            continue
        d = entry / slug
        if not (d / "draw.py").exists() or not (d / "picture.png").exists():
            if only:
                out[slug] = "missing"
            continue
        ledger = d / "picture.png.passes.json"
        report = provenance.check(d / "draw.py", ["picture.png"], timeout=timeout,
                                  ledger=ledger if ledger.exists() else None)
        out[slug] = report["verdict"]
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
    """Wins per painter and head-to-head counts from one judge's blind votes."""
    wins, entered, beat = Counter(), Counter(), Counter()
    for slug, row in key.items():
        for painter in row.values():
            entered[painter] += 1
        pick = votes.get(slug)
        if pick is None:
            continue
        if pick not in row:
            raise ValueError(f"{slug}: vote {pick!r} is not a letter on that row")
        winner = row[pick]
        wins[winner] += 1
        for painter in row.values():
            if painter != winner:
                beat[(winner, painter)] += 1
    board = sorted(entered, key=lambda p: (-wins[p], p))
    return {"board": [{"painter": p, "wins": wins[p], "cities": entered[p]} for p in board],
            "head_to_head": {f"{a} over {b}": n for (a, b), n in sorted(beat.items())}}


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
        return 0 if verdicts and all(v == "pass" for v in verdicts.values()) else 1
    elif a.cmd == "sheet":
        from atelier.method.sheet import contact_sheet
        entries = dict(e.split("=", 1) for e in a.entry)
        rows = blind_rows(entries, a.city, a.seed)
        if not rows:
            raise SystemExit("no city has pictures from two or more entrants")
        contact_sheet([[p for _, _, p in r] for _, r in rows], width=a.width) \
            .save(a.out, quality=90)
        key = {slug: {letter: name for letter, name, _ in r} for slug, r in rows}
        a.out.with_suffix(".key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
        order = ", ".join(slug for slug, _ in rows)
        print(f"{a.out} (rows: {order}); key in {a.out.with_suffix('.key.json')}")
    elif a.cmd == "tally":
        votes = json.loads(a.votes.read_text(encoding="utf-8"))
        key = json.loads(a.key.read_text(encoding="utf-8"))
        result = tally(votes, key)
        print("| painter | wins | cities |\n|---|---|---|")
        for r in result["board"]:
            print(f"| {r['painter']} | {r['wins']} | {r['cities']} |")
        for k, n in result["head_to_head"].items():
            print(f"{k}: {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Freehand mode: a light brief for a painter who writes one picture from scratch, by default as
canvas JavaScript.

    python -m atelier.method.freehand packet BRIEF.md OUT_DIR [--lang js|python]
    python -m atelier.method.freehand revise BRIEF.md OUT_DIR

Freehand is two steps. ``packet`` is the light brief the painter starts from. ``revise`` writes the
brief's traps as revision notes, given to the same painter only after the first picture exists:
it keeps what it has and fixes a trap only where the picture fell into one.

``BRIEF.md`` is a brief in the Invisible Cities shape (``docs/briefs/``): a ``**Size:**`` and a
``**Medium:**`` line and the sections "The feeling", "What the picture might hold" and "Leave out".
The packet keeps only those, adds a short ambition ("one masterpiece... use every pixel") and the
house rules, and leaves out the full packet's lessons, traps and pass ledger.

Why a separate mode: in the 2026-12-10 A/B (docs/method/freehand-canvas.md) the language made
little difference with the brief held fixed, and the light brief changed the picture a great deal
in either language: denser, fuller, more invented specific things, and also more prone to the
traps the full packet warns about (cute pictograms, storybook clouds). Use freehand mode to find
a picture, then hand it the traps as revision notes rather than up front.

The owner's blind pairwise vote (74 same-city pairs, 2026-12-10) backed this: the light brief won 8
of 10 pairs that differed only in the brief, language split about evenly, and max effort on the
full packet did not beat default effort. Revised light pages ranked first in the one city that had
them.

The JavaScript page is rendered and checked with ``atelier.method.canvas``.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SECTIONS = (("The feeling", "The feeling"),
            ("What the picture might hold", "Things it might hold (a menu: choose, don't list)"),
            ("Leave out", "Leave out"))


def _field(text: str, name: str) -> str:
    m = re.search(rf"^[ \t]*(?:-[ \t]+)?\*\*{re.escape(name)}:\*\*[ \t]*(.*)$",
                  text, re.M)
    if not m or not m.group(1).strip():
        raise ValueError(f"brief has no **{name}:** line")
    return m.group(1).strip()


def _section(text: str, name: str) -> str:
    m = re.search(rf"^## {re.escape(name)}(?:[ \t]+\([^\n]*\))?[ \t]*\r?\n"
                  r"(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        raise ValueError(f"brief has no '## {name}' section")
    return m.group(1).strip()


def _tool_line(lang: str, w: str, h: str) -> str:
    if lang == "js":
        return (f'Write one self-contained index.html with a <canvas id="picture" width="{w}" '
                f'height="{h}"> and inline JavaScript, no libraries. When it has finished '
                "drawing, set window.atelierDone = true. Render it with "
                "`python -m atelier.method.canvas render index.html --out picture.png`.")
    if lang == "python":
        return (f"Write one draw.py using numpy and PIL (scipy if you like) that writes "
                f"picture.png at {w}x{h}. Run it with `python draw.py`.")
    raise ValueError(f"lang must be js or python, not {lang!r}")


def packet(brief: str, lang: str = "js") -> str:
    """The freehand packet for one brief."""
    size = re.fullmatch(r"([0-9]+)\s*[x×]\s*([0-9]+)(?:\s+\([^\n]*\))?", _field(brief, "Size"))
    if not size or not all(map(int, size.groups())):
        raise ValueError("brief size must be WIDTHxHEIGHT with positive dimensions")
    w, h = size.groups()
    medium = re.sub(r"^invented:\s*", "an invented medium: ", _field(brief, "Medium"))
    sections = [(title, _section(brief, name)) for name, title in SECTIONS]
    body = "\n\n".join(f"## {title}\n\n{content}" for title, content in sections)
    faces = "" if any(re.search(r"\bfaces?\b", content, re.I) for _, content in sections[:2]) else " No faces."
    return f"""# Brief

Make one masterpiece in {medium}. It must feel very human-made: every mark a mark of a hand
and a material, nothing digital, nothing like an SVG, no glow, no airbrush. Use every pixel.
Choose or invent your own tools, and write them from scratch.

{_tool_line(lang, w, h)}
Seed your own random generator so the same file always makes the same picture.

{body}

No text, letters or numbers.{faces} Never load an image or a font.
"""


def revision(brief: str) -> str:
    """Revision notes for a finished freehand picture: the brief's traps, given after the fact."""
    traps = _section(brief, "Traps")
    leave = _section(brief, "Leave out")
    return f"""# Revision notes

Your picture exists and it is good. Keep it. Look at it at full size and in small, then read the
notes below. Where the picture falls into one of them, fix that place and nothing else. Where it
doesn't, leave it alone; changing nothing is a fine answer.

Revise in place, in the same file. Keep your random stream in step: anything new draws its random
numbers from a second generator with its own seed, so every mark you didn't mean to change lands
exactly where it was. Don't restructure the file and don't convert it to passes.

## Traps to check

{traps}

## Still leave out

{leave}

Write a short note on what you changed and why, or that you changed nothing.
"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m atelier.method.freehand", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("packet")
    p.add_argument("brief", type=Path)
    p.add_argument("out", type=Path, help="folder to write PACKET.md into")
    p.add_argument("--lang", choices=("js", "python"), default="js")
    r = sub.add_parser("revise", help="write the brief's traps as REVISION.md, for after picture one")
    r.add_argument("brief", type=Path)
    r.add_argument("out", type=Path, help="folder to write REVISION.md into")
    a = ap.parse_args(argv)
    try:
        text = a.brief.read_text(encoding="utf-8")
        if a.cmd == "packet":
            dest, body = a.out / "PACKET.md", packet(text, a.lang)
        else:
            dest, body = a.out / "REVISION.md", revision(text)
        a.out.mkdir(parents=True, exist_ok=True)
        dest.write_text(body, encoding="utf-8")
    except (OSError, ValueError) as exc:
        ap.exit(1, f"freehand: {exc}\n")
    print(dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())

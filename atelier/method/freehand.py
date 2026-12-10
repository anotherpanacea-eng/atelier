"""Freehand mode: a light brief for a painter who writes one picture from scratch, by default as
canvas JavaScript.

    python -m atelier.method.freehand packet BRIEF.md OUT_DIR [--lang js|python]

``BRIEF.md`` is a brief in the Invisible Cities shape (``docs/briefs/``): a ``**Size:**`` and a
``**Medium:**`` line and the sections "The feeling", "What the picture might hold" and "Leave out".
The packet keeps only those, adds a short ambition ("one masterpiece... use every pixel") and the
house rules, and leaves out the full packet's lessons, traps and pass ledger.

Why a separate mode: in the 2026-12-10 A/B (docs/method/freehand-canvas.md) the language made
little difference with the brief held fixed, and the light brief changed the picture a great deal
in either language: denser, fuller, more invented specific things, and also more prone to the
traps the full packet warns about (cute pictograms, storybook clouds). Use freehand mode to find
a picture; use the full packet when the picture has to stay restrained and medium-true.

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
    m = re.search(rf"\*\*{re.escape(name)}:\*\*\s*(.+)", text)
    if not m:
        raise ValueError(f"brief has no **{name}:** line")
    return m.group(1).strip()


def _section(text: str, name: str) -> str:
    m = re.search(rf"^## {re.escape(name)}[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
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
    w, h = re.match(r"(\d+)x(\d+)", _field(brief, "Size")).groups()
    medium = _field(brief, "Medium")
    body = "\n\n".join(f"## {title}\n\n{_section(brief, name)}" for name, title in SECTIONS)
    return f"""# Brief

Make one masterpiece in {medium}. It must feel very human-made: every mark a mark of a hand
and a material, nothing digital, nothing like an SVG, no glow, no airbrush. Use every pixel.
Choose or invent your own tools, and write them from scratch.

{_tool_line(lang, w, h)}
Seed your own random generator so the same file always makes the same picture.

{body}

No text, letters or numbers. No faces. Never load an image or a font.
"""


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m atelier.method.freehand", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("packet")
    p.add_argument("brief", type=Path)
    p.add_argument("out", type=Path, help="folder to write PACKET.md into")
    p.add_argument("--lang", choices=("js", "python"), default="js")
    a = ap.parse_args(argv)
    a.out.mkdir(parents=True, exist_ok=True)
    dest = a.out / "PACKET.md"
    dest.write_text(packet(a.brief.read_text(encoding="utf-8"), a.lang), encoding="utf-8")
    print(dest)
    return 0


if __name__ == "__main__":
    sys.exit(main())

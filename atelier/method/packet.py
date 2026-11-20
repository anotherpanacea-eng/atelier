"""Append an owner note to a packet's ``## Lessons`` list as the next numbered lesson.

    python -m atelier.method.packet add PACKET.md "Storm, not dawn" "A warm horizon band reads as hope."

The lesson goes after the last numbered item in the Lessons section (placeholder text there is
kept), so the packet grows in the order the owner taught it.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

_HEADING = re.compile(r"^##\s+Lessons\s*$", re.I)
_NEXT_HEADING = re.compile(r"^##\s")
_ITEM = re.compile(r"^(\d+)\.\s")


def add_lesson(text: str, title: str, body: str) -> str:
    """Return ``text`` with one lesson appended to its Lessons section."""
    title, body = title.strip(), " ".join(body.split())
    if not title or not body:
        raise ValueError("a lesson needs a title and a body")
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if _HEADING.match(line)), None)
    if start is None:
        raise ValueError("packet has no '## Lessons' heading")
    end = next((i for i in range(start + 1, len(lines)) if _NEXT_HEADING.match(lines[i])),
               len(lines))
    numbers = [(i, int(m.group(1))) for i in range(start + 1, end)
               if (m := _ITEM.match(lines[i]))]
    number = numbers[-1][1] + 1 if numbers else 1
    entry = f"{number}. **{title.rstrip('.')}.** {body}"
    if numbers:
        # After the last item and any lines that continue it.
        at = numbers[-1][0] + 1
        # Indented lines, even after a blank line, still belong to the last item.
        for i in range(at, end):
            if lines[i].strip():
                if i > at and not lines[i].startswith((" ", "\t")):
                    break
                at = i + 1
    else:
        at = end
        while at - 1 > start and not lines[at - 1].strip():
            at -= 1
        lines.insert(at, "")
        at += 1
    lines.insert(at, entry)
    out = "\n".join(lines)
    return out + "\n" if text.endswith("\n") or not text else out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    add = sub.add_parser("add", help="append a lesson")
    add.add_argument("packet")
    add.add_argument("title")
    add.add_argument("body")
    args = ap.parse_args(argv)
    path = Path(args.packet)
    path.write_text(add_lesson(path.read_text(encoding="utf-8"), args.title, args.body),
                    encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()

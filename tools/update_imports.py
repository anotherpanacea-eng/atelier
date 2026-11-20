"""Rewrite old atelier import paths in scripts outside the repo after the role reorganization.

    python tools/update_imports.py DIR [DIR ...]            # report what would change
    python tools/update_imports.py DIR [DIR ...] --apply    # rewrite, keeping a .bak of each file

Maps the old layout (atelier.builders, atelier.mediums, atelier.objects, atelier.harness,
atelier.methods, atelier/profiles) to the new one (atelier.checks, atelier.hands, atelier.kit).
It touches only .py files and only text that names an old atelier path.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

HANDS = {"engine", "pastel"}
KIT_BUILDERS = {"scene_kit", "scene_regions"}
PACKAGES = {"atelier.objects": "atelier.checks.objects", "atelier.harness": "atelier.kit.harness",
            "atelier.methods": "atelier.kit.methods", "atelier.profiles": "atelier.kit.profiles",
            "atelier.brush": "atelier.hands.brush", "atelier.npr": "atelier.kit.npr"}


def new_module(dotted: str) -> str | None:
    """New dotted path for an old one, or None when it did not move."""
    parts = dotted.split(".")
    if len(parts) >= 3 and parts[:2] == ["atelier", "builders"]:
        home = "atelier.kit" if parts[2] in KIT_BUILDERS else "atelier.checks"
        return ".".join([home] + parts[2:])
    if len(parts) >= 3 and parts[:2] == ["atelier", "mediums"]:
        home = "atelier.hands" if parts[2] in HANDS else "atelier.kit.mediums"
        return ".".join([home] + parts[2:])
    for old, new in PACKAGES.items():
        if dotted == old or dotted.startswith(old + "."):
            return new + dotted[len(old):]
    return None


_FROM_PKG = re.compile(r"^([ \t]*)from (atelier\.builders|atelier\.mediums|atelier) import (.+)$", re.M)
_DOTTED = re.compile(r"\batelier\.(?:builders|mediums|objects|harness|methods|profiles|brush|npr)"
                     r"(?:\.[A-Za-z_][A-Za-z_0-9]*)*")
_SLASHED = re.compile(r"\batelier/(?:builders|mediums|objects|harness|profiles)(?:/[A-Za-z_][A-Za-z_0-9]*)*")


def _split_from(match) -> str:
    indent, package, names = match.groups()
    names, hash_, comment = names.partition("#")
    comment = f"  {hash_}{comment}" if hash_ else ""
    names = names.rstrip()
    if "(" in names or "\\" in names:
        return match.group(0)
    groups: dict[str, list[str]] = {}
    for item in (n.strip() for n in names.split(",")):
        base = item.split(" as ")[0].strip()
        target = new_module(f"{package}.{base}")
        home = target.rsplit(".", 1)[0] if target else package
        groups.setdefault(home, []).append(item)
    return "\n".join(f"{indent}from {home} import {', '.join(items)}{comment}"
                     for home, items in groups.items())


def rewrite(text: str) -> str:
    text = _FROM_PKG.sub(_split_from, text)
    text = _DOTTED.sub(lambda m: new_module(m.group(0)) or m.group(0), text)
    return _SLASHED.sub(_slashed, text)


def _slashed(match) -> str:
    """atelier/mediums/pastel.py and atelier/profiles/x.json style paths; unmapped ones stay."""
    path = match.group(0)
    parts = path.split("/")
    for end in range(len(parts), 1, -1):
        moved = new_module(".".join(parts[:end]))
        if moved:
            return "/".join(moved.split(".") + parts[end:])
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    changed = 0
    for root in args.dirs:
        for path in sorted(Path(root).rglob("*.py")):
            old = path.read_text(encoding="utf-8", errors="surrogateescape")
            new = rewrite(old)
            if new == old:
                continue
            changed += 1
            print(path)
            if args.apply:
                shutil.copy2(path, path.with_name(path.name + ".bak"))
                path.write_text(new, encoding="utf-8", errors="surrogateescape")
    print(f"{changed} file(s) {'rewritten' if args.apply else 'would change'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

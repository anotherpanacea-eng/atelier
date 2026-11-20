"""Rewrite old atelier import paths in scripts outside the repo after the role reorganization.

    python tools/update_imports.py DIR [DIR ...]            # report what would change
    python tools/update_imports.py DIR [DIR ...] --apply    # rewrite, keeping a .bak of each file

Maps the old layout (atelier.builders, atelier.mediums, atelier.objects, atelier.harness,
atelier.methods, atelier/profiles) to the new one (atelier.checks, atelier.hands, atelier.kit).
It touches only .py files and only text that names an old atelier path.
"""
from __future__ import annotations

import argparse
import ast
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


OLD_PACKAGES = ("atelier.builders", "atelier.mediums")
_OLD = r"(?:builders|mediums|objects|harness|methods|profiles|brush|npr)"
_DOTTED = re.compile(r"(?<![\w.])atelier\." + _OLD + r"(?:\.[A-Za-z_][A-Za-z_0-9]*)*(?![\w])")
_SLASHED = re.compile(r"(?<![\w.])atelier([/\\])" + _OLD + r"(?:[/\\][A-Za-z_][A-Za-z_0-9]*)*(?![\w])")


def _import_text(node, indent: str) -> str | None:
    """New source for one import statement, or None when it does not change."""
    if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
        items = [(a.name, a.asname) for a in node.names]
        if node.module in OLD_PACKAGES or node.module == "atelier":
            groups: dict[str, list[str]] = {}
            for name, asname in items:
                target = new_module(f"{node.module}.{name}")
                home = target.rsplit(".", 1)[0] if target else node.module
                groups.setdefault(home, []).append(name + (f" as {asname}" if asname else ""))
            if list(groups) == [node.module]:
                return None
        else:
            moved = new_module(node.module)
            if not moved:
                return None
            groups = {moved: [n + (f" as {a}" if a else "") for n, a in items]}
        return "\n".join(f"{indent}from {home} import {', '.join(names)}"
                         for home, names in groups.items())
    if isinstance(node, ast.Import):
        parts, changed = [], False
        for a in node.names:
            moved = new_module(a.name)
            changed |= bool(moved)
            parts.append((moved or a.name) + (f" as {a.asname}" if a.asname else ""))
        return f"{indent}import {', '.join(parts)}" if changed else None
    return None


def _needs_review(node) -> list[str]:
    """Imports the tool cannot map on its own: a bare old package whose members moved apart."""
    if isinstance(node, ast.Import):
        return [a.name for a in node.names if a.name in OLD_PACKAGES]
    return []


def rewrite(text: str, notes: list | None = None) -> str:
    """``text`` with old atelier imports and paths moved to the role layout.

    Import statements are rewritten from Python's own parse (parenthesised and multi-line
    imports included); other text (docstrings, strings, comments) maps dotted and slashed paths
    by whole components. Imports needing a person go into ``notes``."""
    lines = text.splitlines(keepends=True)
    try:
        tree = ast.parse(text)
    except SyntaxError:
        tree = None
    spans = []
    if tree is not None:
        for node in ast.walk(tree):
            if not isinstance(node, (ast.Import, ast.ImportFrom)):
                continue
            if notes is not None:
                notes.extend(f"{node.lineno}: import {n} (members moved to different folders)"
                             for n in _needs_review(node))
            first, last = node.lineno - 1, node.end_lineno - 1
            head, tail = lines[first], lines[last]
            if head[:node.col_offset].strip() or tail[node.end_col_offset:].split("#")[0].strip():
                continue    # shares its line with other statements; leave it to the text pass
            replacement = _import_text(node, head[:node.col_offset])
            if replacement is None:
                continue
            rest = tail[node.end_col_offset:]
            comment = rest.rstrip("\r\n").strip()
            newline = rest[len(rest.rstrip("\r\n")):] or ""
            replacement += (f"  {comment}" if comment else "") + newline
            spans.append((first, last, replacement))
    for first, last, replacement in sorted(spans, reverse=True):
        lines[first:last + 1] = [replacement]
    out = "".join(lines)
    out = _DOTTED.sub(lambda m: new_module(m.group(0)) or m.group(0), out)
    return _SLASHED.sub(_slashed, out)


def _slashed(match) -> str:
    """atelier/mediums/pastel.py and atelier\\profiles\\x.json style paths; unmapped ones stay."""
    path, sep = match.group(0), match.group(1)
    parts = re.split(r"[/\\]", path)
    for end in range(len(parts), 1, -1):
        moved = new_module(".".join(parts[:end]))
        if moved:
            return sep.join(moved.split(".") + parts[end:])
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
            notes: list[str] = []
            new = rewrite(old, notes)
            for note in notes:
                print(f"{path}:{note}: needs a manual edit")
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

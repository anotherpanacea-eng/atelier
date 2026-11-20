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
import io
import re
import shutil
import sys
import tokenize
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
# Folders whose members moved apart, and single modules: only their .py files moved.
SPLIT = {"atelier.builders", "atelier.mediums", "atelier.methods"}
FILE_SUFFIXES = ("py", "json", "md", "txt", "png", "jpg")
_OLD = r"(?:builders|mediums|objects|harness|methods|profiles|brush|npr)"
_NAME = r"[A-Za-z_][A-Za-z_0-9]*"
# A path component ends at a separator, a quote, whitespace, a bracket or the end of the text,
# or at a full stop that ends a sentence, after an optional known file suffix (so
# 'objects-legacy' and 'pastel.backup' are left alone).
_BOUNDARY = r"(?:[\s'\"`)\]>,;:]|$|\\|/|\.(?=[\s'\"`)\]]|$))"
_SUFFIX = r"\.(?:" + "|".join(FILE_SUFFIXES) + r")"
_DOTTED = re.compile(r"(?<![\w.\-])atelier\." + _OLD + r"(?:\." + _NAME + r")*(?![\w\-])")
_SEP = r"(/|\\\\|\\)"
_SLASHED = re.compile(r"(?<![\w.\-])atelier" + _SEP + _OLD + r"(?:(?:/|\\\\|\\)" + _NAME + r")*"
                      r"(?P<suffix>" + _SUFFIX + r")?(?=" + _BOUNDARY + r")")


def _from_text(module: str, items, indent: str):
    """(text, note): the statement(s) for ``from module import items``, in source order."""
    out: list[tuple[str, list[str]]] = []
    for name, asname in items:
        if name == "*":
            if module in OLD_PACKAGES:
                return None, "wildcard import from a package whose members moved apart"
            moved = new_module(module)
            home = moved or module
        elif module in OLD_PACKAGES or module == "atelier":
            target = new_module(f"{module}.{name}")
            home = target.rsplit(".", 1)[0] if target else module
            if module == "atelier" and f"atelier.{name}" in OLD_PACKAGES:
                return None, f"'from atelier import {name}': its members moved apart"
        else:
            home = new_module(module) or module
        text = name + (f" as {asname}" if asname else "")
        if out and out[-1][0] == home:
            out[-1][1].append(text)     # merge only neighbours, so later names still win
        else:
            out.append((home, [text]))
    if [h for h, _ in out] == [module]:
        return None, None
    return "\n".join(f"{indent}from {home} import {', '.join(names)}" for home, names in out), None


def _import_text(node, indent: str):
    """(new source or None, note or None) for one import statement."""
    if isinstance(node, ast.ImportFrom):
        if node.level or not node.module:
            return None, None
        return _from_text(node.module, [(a.name, a.asname) for a in node.names], indent)
    parts, changed = [], False
    for a in node.names:
        if a.name in OLD_PACKAGES:
            return None, f"'import {a.name}': its members moved apart"
        moved = new_module(a.name)
        changed |= bool(moved)
        parts.append((moved or a.name) + (f" as {a.asname}" if a.asname else ""))
    return (f"{indent}import {', '.join(parts)}" if changed else None), None


def _touches_old(node) -> bool:
    names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
    if isinstance(node, ast.ImportFrom) and node.module == "atelier":
        names = [f"atelier.{a.name}" for a in node.names]
    return any(new_module(n) or n in OLD_PACKAGES for n in names)


_LINES = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+\Z")


def _col(line: str, byte_offset: int) -> int:
    """AST columns count UTF-8 bytes; turn one into a str index for ``line``."""
    return len(line.encode("utf-8")[:byte_offset].decode("utf-8", errors="ignore"))


def rewrite(text: str, notes: list | None = None) -> str:
    """``text`` with old atelier imports and paths moved to the role layout.

    Import statements are rewritten from Python's own parse when the rewrite is exact: the
    statement has its lines to itself and no comments inside it. Anything else that names an old
    module (a shared line, comments inside a parenthesised import, a wildcard or bare import of a
    package whose members moved apart) is left as written and reported in ``notes``. Other text
    (docstrings, strings, comments) maps dotted and slashed paths by whole components. A file that
    does not parse comes back unchanged, with a note."""
    notes = notes if notes is not None else []
    bom = "\ufeff" if text.startswith("\ufeff") else ""
    body = text[len(bom):]
    try:
        tree = ast.parse(body)
    except (SyntaxError, ValueError) as err:
        notes.append(f"{getattr(err, 'lineno', None) or 1}: file does not parse, so nothing in it "
                     "was changed")
        return text
    # Python's own physical lines: str.splitlines() also breaks at form feeds and Unicode line
    # separators, which would put AST line numbers out of step with the list.
    lines = _LINES.findall(body)
    spans, keep = [], set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)) or not _touches_old(node):
            continue
        first, last = node.lineno - 1, node.end_lineno - 1
        head, tail = lines[first], lines[last]
        start, stop = _col(head, node.col_offset), _col(tail, node.end_col_offset)
        inner = "".join(lines[first:last + 1])
        inner_comment = "#" in inner[start:len(inner) - (len(tail) - stop)]
        if head[:start].strip() or tail[stop:].split("#")[0].strip() or inner_comment:
            notes.append(f"{node.lineno}: import shares its line or holds comments; edit by hand")
            keep.update(range(first, last + 1))
            continue
        replacement, note = _import_text(node, head[:start])
        if note:
            notes.append(f"{node.lineno}: {note}; edit by hand")
            keep.update(range(first, last + 1))
            continue
        if replacement is None:
            continue
        rest = tail[stop:]
        comment = rest.rstrip("\r\n").strip()
        if comment and "\n" in replacement:
            notes.append(f"{node.lineno}: import splits in two and carries a comment; "
                         "edit by hand")
            keep.update(range(first, last + 1))
            continue
        newline = rest[len(rest.rstrip("\r\n")):]
        replacement = replacement.replace("\n", newline or "\n")
        replacement += (f"  {comment}" if comment else "") + newline
        spans.append((first, last, replacement))
    for first, last, replacement in spans:
        # Same number of list slots, so line numbers in ``keep`` stay valid.
        lines[first:last + 1] = [replacement] + [""] * (last - first)
    # Map paths in the remaining text, but never inside an import left for a person.
    return bom + "".join(line if i in keep else _paths(line) for i, line in enumerate(lines))


def _dotted(match) -> str:
    """atelier.mediums.pastel style names. 'atelier.methods.json' names a file that never moved."""
    name = match.group(0)
    if name.rsplit(".", 1)[-1] in FILE_SUFFIXES:
        return name
    return new_module(name) or name


def _paths(text: str) -> str:
    text = _DOTTED.sub(_dotted, text)
    return _SLASHED.sub(_slashed, text)


def _slashed(match) -> str:
    """atelier/mediums/pastel.py and atelier\\profiles\\x.json style paths; unmapped ones stay.

    Folders that moved whole (objects, harness, profiles, brush, npr) map by prefix. From the
    folders that split (builders, mediums) and for methods.py, only the .py module files moved,
    so a path maps only when it names one of those files exactly."""
    path, sep, suffix = match.group(0), match.group(1), match.group("suffix") or ""
    parts = re.split(r"/|\\\\|\\", path[:len(path) - len(suffix)])
    split = ".".join(parts[:2]) in SPLIT or ".".join(parts[:3]) in SPLIT
    if split:
        exact = len(parts) == (2 if parts[1] == "methods" else 3)
        moved = new_module(".".join(parts)) if exact and suffix == ".py" else None
        return sep.join(moved.split(".")) + suffix if moved else path
    for end in range(len(parts), 1, -1):
        moved = new_module(".".join(parts[:end]))
        if moved:
            return sep.join(moved.split(".") + parts[end:]) + suffix
    return path


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    changed = 0
    for root in args.dirs:
        for path in sorted(p for p in Path(root).rglob("*.py") if p.is_file()):
            raw = path.read_bytes()
            try:
                encoding = tokenize.detect_encoding(io.BytesIO(raw).readline)[0]
                old = raw.decode(encoding)
            except (SyntaxError, LookupError, UnicodeDecodeError) as err:
                print(f"{path}: cannot decode ({err}); left unchanged: needs a manual edit")
                continue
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
                path.write_bytes(new.encode(encoding))
    print(f"{changed} file(s) {'rewritten' if args.apply else 'would change'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

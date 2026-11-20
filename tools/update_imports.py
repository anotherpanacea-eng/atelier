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
import unicodedata
from pathlib import Path

# Every module that lived in the split folders, by name, with its new home. Names not listed here
# (a painter's own file dropped into an old folder, or the old __init__.py) did not move.
MOVED_FILES = {
    "atelier.mediums": {
        **dict.fromkeys(("engine", "pastel"), "atelier.hands"),
        **dict.fromkeys(("drytools", "linework", "pen_svg", "photogram", "photopaint",
                         "scene_burin", "scene_monotype", "scene_oil", "scene_pastel",
                         "scene_pen", "scene_splat", "trois_crayons"), "atelier.kit.mediums"),
    },
    "atelier.builders": {
        **dict.fromkeys(("scene_kit", "scene_regions"), "atelier.kit"),
        **dict.fromkeys(("articulated_hand", "cheek_support", "contact_shapes", "figure",
                         "head2", "heads", "object_kit_room", "object_room", "posable_figure",
                         "plate_anatomy", "contact_figures", "object_bedroom",
                         "anatomical_hand"), "atelier.checks"),
    },
}
PACKAGES = {"atelier.objects": "atelier.checks.objects", "atelier.harness": "atelier.kit.harness",
            "atelier.methods": "atelier.kit.methods", "atelier.profiles": "atelier.kit.profiles",
            "atelier.brush": "atelier.hands.brush", "atelier.npr": "atelier.kit.npr"}


def new_module(dotted: str) -> str | None:
    """New dotted path for an old one, or None when it did not move."""
    parts = dotted.split(".")
    folder = ".".join(parts[:2])
    if folder in MOVED_FILES:
        home = MOVED_FILES[folder].get(parts[2]) if len(parts) >= 3 else None
        return ".".join([home] + parts[2:]) if home else None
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


def _stranded(dotted: str) -> bool:
    """A name inside a split folder that is not on the moved list, so it has no new home."""
    folder = ".".join(dotted.split(".")[:2])
    return folder in MOVED_FILES and dotted != folder and new_module(dotted) is None


def _from_text(module: str, items, indent: str):
    """(text, note): the statement(s) for ``from module import items``, in source order."""
    out: list[tuple[str, list[str]]] = []
    if _stranded(module):
        return None, f"'{module}' is not a module that moved"
    for name, asname in items:
        if name == "*":
            if module in OLD_PACKAGES:
                return None, "wildcard import from a package whose members moved apart"
            moved = new_module(module)
            home = moved or module
        elif module in OLD_PACKAGES or module == "atelier":
            target = new_module(f"{module}.{name}")
            if module in OLD_PACKAGES and target is None:
                return None, f"'{module}.{name}' is not a module that moved"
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
        if _stranded(a.name):
            return None, f"'{a.name}' is not a module that moved"
        moved = new_module(a.name)
        changed |= bool(moved)
        parts.append((moved or a.name) + (f" as {a.asname}" if a.asname else ""))
    return (f"{indent}import {', '.join(parts)}" if changed else None), None


def _touches_old(node) -> bool:
    names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
    if isinstance(node, ast.ImportFrom) and node.module == "atelier":
        names = [f"atelier.{a.name}" for a in node.names]
    return any(new_module(n) or n in OLD_PACKAGES or _stranded(n) for n in names)


_LINES = re.compile(r"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+\Z")
_BYTE_LINES = re.compile(rb"[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+\Z")


def _logical_starts(body: str) -> set:
    """(line, column) of every token that begins a logical line."""
    starts, fresh = set(), True
    skip = {tokenize.NL, tokenize.COMMENT, tokenize.INDENT, tokenize.DEDENT, tokenize.ENCODING}
    for tok in tokenize.generate_tokens(io.StringIO(body, newline=None).readline):
        if tok.type in skip:
            continue
        if fresh:
            starts.add(tok.start)
        fresh = tok.type == tokenize.NEWLINE
    return starts


def _nearest_ending(lines, index: int) -> str:
    """The line ending of the closest line above ``index`` that has one, else of any line."""
    for line in lines[index::-1] + lines[index:]:
        ending = line[len(line.rstrip("\r\n")):]
        if ending:
            return ending
    return "\n"


def read_source(raw: bytes) -> tuple[str, str]:
    """(text, encoding) of a Python file, honouring a BOM or coding cookie on CR, LF or CRLF lines."""
    physical = iter(_BYTE_LINES.findall(raw))
    encoding = tokenize.detect_encoding(lambda: next(physical, b""))[0]
    return raw.decode(encoding), encoding


def _col(line: str, byte_offset: int) -> int:
    """AST columns count UTF-8 bytes; turn one into a str index for ``line``."""
    return len(line.encode("utf-8")[:byte_offset].decode("utf-8", errors="ignore"))


def rewrite(text: str, notes: list | None = None) -> str:
    """``text`` with old atelier imports and paths moved to the role layout.

    Import statements are rewritten from Python's own parse when the rewrite is exact: the
    statement has its lines to itself and no comments inside it. Anything else that names an old
    module (a shared line, comments inside a parenthesised import, a wildcard or bare import of a
    package whose members moved apart, a name Python would normalize) is reported in ``notes``,
    and then the whole file comes back unchanged, so references never move without their import.
    Other text (docstrings, strings, comments) maps dotted and slashed paths by whole components.
    A file that does not parse, or whose rewrite would not parse, comes back unchanged."""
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
    try:
        starts = _logical_starts(body)
    except (tokenize.TokenError, SyntaxError):
        notes.append("1: file does not tokenize, so nothing in it was changed")
        return text
    spans, keep = [], set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Import, ast.ImportFrom)) or not _touches_old(node):
            continue
        first, last = node.lineno - 1, node.end_lineno - 1
        head, tail = lines[first], lines[last]
        start, stop = _col(head, node.col_offset), _col(tail, node.end_col_offset)
        inner = "".join(lines[first:last + 1])
        inner_comment = "#" in inner[start:len(inner) - (len(tail) - stop)]
        # An import that does not start its own logical line is joined to another statement, as
        # in "if ready: \\" followed by the import on the next physical line.
        joined = (node.lineno, start) not in starts
        if head[:start].strip() or tail[stop:].split("#")[0].strip() or inner_comment or joined:
            notes.append(f"{node.lineno}: import shares its line or holds comments; edit by hand")
            keep.update(range(first, last + 1))
            continue
        segment = inner[start:len(inner) - (len(tail) - stop)]
        if unicodedata.normalize("NFKC", segment) != segment:
            notes.append(f"{node.lineno}: a name in this import is spelled with characters "
                         "Python normalizes; edit by hand")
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
        separator = newline or _nearest_ending(lines, first)
        replacement = replacement.replace("\n", separator)
        replacement += (f"  {comment}" if comment else "") + newline
        spans.append((first, last, replacement))
    for first, last, replacement in spans:
        # Same number of list slots, so line numbers in ``keep`` stay valid.
        lines[first:last + 1] = [replacement] + [""] * (last - first)
    if keep:
        # Rewriting the rest would leave references and the import they need out of step, so the
        # whole file waits for a person.
        return text
    new = bom + "".join(_paths(line) for line in lines)
    try:
        new_tree = ast.parse(new[len(bom):])
    except (SyntaxError, ValueError):
        notes.append("0: the rewrite would not parse, so nothing in this file was changed")
        return text
    # A reference the text pass could not see (say, wrapped across lines inside brackets) would
    # still name the old layout after its import moved.
    roots = {"atelier"} | {a.asname for n in ast.walk(new_tree) if isinstance(n, ast.Import)
                           for a in n.names if a.name == "atelier" and a.asname}
    stale = sorted({n.lineno for n in ast.walk(new_tree)
                    if isinstance(n, ast.Attribute) and _old_reference(n, roots)})
    if stale:
        # Each list slot is one original line; a split import fills its slot with two.
        original = [i + 1 for i, slot in enumerate(lines) for _ in _LINES.findall(slot)]
        line = original[stale[0] - 1] if stale[0] <= len(original) else stale[0]
        notes.append(f"{line}: a reference still names an old module (wrapped across lines or "
                     "through an alias of atelier); edit by hand")
        return text
    if new != text:
        # Paths built from the package folder (say .with_name("profiles")) cannot be read safely.
        built = sorted(n.lineno for n in ast.walk(tree) if isinstance(n, ast.Attribute)
                       and n.attr == "__file__" and isinstance(n.value, ast.Name)
                       and n.value.id in roots)
        if built:
            notes.append(f"{built[0]}: builds a path from atelier.__file__, which may name a "
                         "folder that moved; edit by hand")
            return text
    return new


def _old_reference(node, roots=("atelier",)) -> bool:
    """True for an attribute chain such as atelier.mediums.pastel.Canvas in the old layout, read
    from ``atelier`` or any name it was imported as."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name) or node.id not in roots or not parts:
        return False
    return re.fullmatch(_OLD, parts[-1]) is not None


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
        after = match.string[match.end():match.end() + 1]
        exact = len(parts) == (2 if parts[1] == "methods" else 3) and after not in ("/", "\\")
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
                old, encoding = read_source(raw)
            except (SyntaxError, LookupError, UnicodeDecodeError) as err:
                print(f"{path}: cannot decode ({err}); left unchanged: needs a manual edit")
                continue
            notes: list[str] = []
            new = rewrite(old, notes)
            for note in notes:
                print(f"{path}:{note}: needs a manual edit")
            if notes:
                print(f"{path}: left unchanged until those imports are fixed by hand")
            if new == old:
                continue
            try:
                data = new.encode(encoding)
            except UnicodeEncodeError as err:
                print(f"{path}: rewrite cannot be saved as {encoding} ({err}); needs a manual edit")
                continue
            changed += 1
            print(path)
            if args.apply:
                shutil.copy2(path, path.with_name(path.name + ".bak"))
                path.write_bytes(data)
    print(f"{changed} file(s) {'rewritten' if args.apply else 'would change'}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

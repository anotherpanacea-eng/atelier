"""Copy mark models from ``atelier/hands/`` into a painter's study folder, as reading.

    python -m atelier.method.shelf STUDY_DIR [engine pastel ...]

With no names, every hand is copied. A module lands as ``<name>.py.txt`` under ``STUDY_DIR/hands/``,
a package as ``<name>/<path>.py.txt`` (subfolders kept) and a written note (``<name>.md``) as itself,
with a note on top, so the painter reads how a medium behaves (how paint drags, how a stick
catches the tooth) without a module it could import. Nothing from ``checks`` or ``kit`` is
shelved: render profiles in reach make a painter describe shapes instead of drawing them.
"""
from __future__ import annotations

import argparse
from pathlib import Path

HANDS = Path(__file__).resolve().parents[1] / "hands"
NOTE = ("# Reading only, from the atelier hands shelf. Study how the medium behaves, then write\n"
        "# your own paper and stroke code in your own folder. Do not import or paste this file.\n\n")


def available() -> list[str]:
    modules = [p.stem for p in HANDS.glob("*.py") if p.is_file() and not p.name.startswith("_")]
    packages = [p.name for p in HANDS.iterdir() if (p / "__init__.py").is_file()]
    notes = [p.stem for p in HANDS.glob("*.md") if p.is_file()]
    return sorted(set(modules + packages + notes))


def _sources(name):
    """(relative output name, source path) for one hand."""
    if (HANDS / name).is_dir():
        root = HANDS / name
        return [(f"{name}/{p.relative_to(root).as_posix()}.txt", p)
                for p in sorted(root.rglob("*.py")) if p.is_file() and "__pycache__" not in p.parts]
    found = []
    if (HANDS / f"{name}.py").is_file():
        found.append((f"{name}.py.txt", HANDS / f"{name}.py"))
    if (HANDS / f"{name}.md").is_file():
        found.append((f"{name}.md", HANDS / f"{name}.md"))
    return found


def shelve(study_dir, names=None) -> list[Path]:
    """Write the named hands (all when ``names`` is empty) into ``study_dir/hands``."""
    known = available()
    names = list(names or known)
    unknown = [n for n in names if n not in known]
    if unknown:
        raise ValueError(f"no such hand: {', '.join(unknown)} (have: {', '.join(known)})")
    out = Path(study_dir) / "hands"
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name in names:
        for relative, source in _sources(name):
            target = out / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            text = source.read_text(encoding="utf-8")
            target.write_text(text if source.suffix == ".md" else NOTE + text, encoding="utf-8")
            written.append(target)
    return written


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("study_dir")
    ap.add_argument("names", nargs="*", help="hands to copy (default: all)")
    args = ap.parse_args(argv)
    for path in shelve(args.study_dir, args.names):
        print(path)


if __name__ == "__main__":
    main()

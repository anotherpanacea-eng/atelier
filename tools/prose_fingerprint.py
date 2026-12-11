"""Prose fingerprint check: finds private prose pasted into a repo without any name attached.

The word list catches names, titles and paths. It cannot catch a paragraph of private fiction
with every name stripped out. This module can. It reads a fingerprint file kept OUTSIDE the repo:
one hash per line, each the first 16 hex digits of the SHA-256 of eight consecutive words of the
private text, after the text is folded (Unicode NFKC, case-folded) and cut into words (runs of
letters and digits; punctuation, Markdown and underscores drop out). Eight-word runs that also
occur in a public-domain baseline are left out of the file when it is built, so stock phrases do
not fire.

The hashes hold no prose, and the file never goes to GitHub, not even as an Actions secret: it sits
in the owner's Dropbox, and the owner's PC runs the check (local runs before a push, and an
on-demand sweep of every repo, fleet-coordination tools/prose_sweep.py, e.g. before a repo goes public). With no file the check
is skipped.

A finding names the file and line where a matching run starts and how many words it covers,
never the words.

    python tools/prose_fingerprint.py build --src DIR [--src DIR ...] [--baseline DIR ...] --out FILE
    python tools/prose_fingerprint.py scan --fingerprints FILE PATH [PATH ...]

Stdlib only. This file is kept identical in fleet-coordination, setec-voicewright and atelier.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import re
import sys
import unicodedata
from pathlib import Path

SHINGLE = 8
# A run must cover this many words to count. One 8-word shingle that survives the baseline filter
# can still be a modern stock phrase; 12 words means at least five overlapping shingles agree.
MIN_WORDS = 12
ENV_VAR = "LEAK_PROSE_FINGERPRINTS"
_WORD = re.compile(r"[^\W_]+")
_HASH = re.compile(r"[0-9a-f]{16}")


def fold(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def shingle_hash(words: list[str]) -> str:
    return hashlib.sha256(" ".join(words).encode("utf-8")).hexdigest()[:16]


def load(path: Path) -> set[str]:
    """Read a fingerprint file (plain or .gz). Lines starting with # are comments.

    A file that was asked for must hold hashes: an empty, malformed or undecodable file raises
    ValueError (with no file content in the message), so the check fails closed instead of
    passing as clean."""
    opener = gzip.open if path.suffix == ".gz" else open
    try:
        with opener(path, "rt", encoding="ascii") as f:
            hashes = {line.strip() for line in f if line.strip() and not line.startswith("#")}
    except (UnicodeDecodeError, EOFError, gzip.BadGzipFile) as exc:
        raise ValueError(f"{path.name} is not a fingerprint file") from exc
    if not hashes:
        raise ValueError(f"{path.name} holds no fingerprints")
    if not all(_HASH.fullmatch(h) for h in hashes):
        raise ValueError(f"{path.name} holds lines that are not fingerprints")
    return hashes


def find_runs(text: str, fingerprints: set[str], min_words: int = MIN_WORDS) -> list[tuple[int, int]]:
    """(line where the run starts, words covered) for each run of matching shingles."""
    if not fingerprints:
        return []
    folded = fold(text)
    words = [(m.group(), m.start()) for m in _WORD.finditer(folded)]
    tokens = [w for w, _ in words]
    hits = [shingle_hash(tokens[i:i + SHINGLE]) in fingerprints
            for i in range(len(tokens) - SHINGLE + 1)]
    runs, i = [], 0
    while i < len(hits):
        if not hits[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(hits) and hits[j + 1]:
            j += 1
        covered = j - i + SHINGLE
        if covered >= min_words:
            runs.append((folded.count("\n", 0, words[i][1]) + 1, covered))
        i = j + 1
    return runs


def findings(text: str, where: str, fingerprints: set[str]) -> list[str]:
    return [f"{where}:{line}: private prose ({n} words)" for line, n in find_runs(text, fingerprints)]


def _read_source(p: Path) -> str:
    if p.suffix.lower() == ".docx":
        import zipfile
        xml = zipfile.ZipFile(p).read("word/document.xml").decode("utf-8", "replace")
        xml = re.sub(r"</w:p>", "\n", xml)
        return re.sub(r"<[^>]+>", "", xml)
    raw = p.read_bytes()
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _hashes(text: str):
    tokens = _WORD.findall(fold(text))
    for i in range(len(tokens) - SHINGLE + 1):
        yield shingle_hash(tokens[i:i + SHINGLE])


def build(sources: list[Path], baselines: list[Path], out: Path, baseline_max_files: int,
          skip_dirs: set[str]) -> None:
    private, nfiles = set(), 0
    for root in sources:
        if not root.is_dir():
            raise ValueError(f"source folder not found: {root}")
        for p in root.rglob("*"):
            if (p.is_file() and p.suffix.lower() in {".md", ".txt", ".docx", ".rtf"}
                    and not skip_dirs.intersection(x.casefold() for x in p.parts)):
                private.update(_hashes(_read_source(p)))
                nfiles += 1
    common, bfiles = set(), 0
    for root in baselines:
        for p in sorted(root.rglob("*.txt")):
            if bfiles >= baseline_max_files:
                break
            common.update(h for h in _hashes(_read_source(p)) if h in private)
            bfiles += 1
    keep = sorted(private - common)
    if not keep:
        raise ValueError("no fingerprints to write; the existing file is left as it was")
    out.parent.mkdir(parents=True, exist_ok=True)
    opener = gzip.open if out.suffix == ".gz" else open
    with opener(out, "wt", encoding="ascii", newline="\n") as f:
        f.write(f"# prose fingerprints: sha256[:16] of folded {SHINGLE}-word shingles\n")
        f.writelines(h + "\n" for h in keep)
    print(f"{nfiles} private files, {len(private):,} shingles; {bfiles} baseline files dropped "
          f"{len(common):,}; wrote {len(keep):,}", file=sys.stderr)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build", help="hash a private corpus into a fingerprint file")
    b.add_argument("--src", type=Path, action="append", required=True)
    b.add_argument("--baseline", type=Path, action="append", default=[])
    b.add_argument("--baseline-max-files", type=int, default=2500)
    b.add_argument("--skip-dir", action="append", default=["audio", "runs", ".git"])
    b.add_argument("--out", type=Path, required=True)
    s = sub.add_parser("scan", help="scan files against a fingerprint file")
    s.add_argument("--fingerprints", type=Path, required=True)
    s.add_argument("paths", type=Path, nargs="+")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "build":
            build(a.src, a.baseline, a.out, a.baseline_max_files,
                  {d.casefold() for d in a.skip_dir})
            return 0
        fp = load(a.fingerprints)
    except (OSError, ValueError) as exc:
        print(f"prose_fingerprint: {getattr(exc, 'strerror', None) or exc}", file=sys.stderr)
        return 2
    found = []
    for p in a.paths:
        found += findings(_read_source(p), str(p), fp)
    if found:
        print("\n".join(found))
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())

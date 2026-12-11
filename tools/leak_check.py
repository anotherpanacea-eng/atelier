#!/usr/bin/env python3
"""Private-word leak check for this repo.

This repo stays generic: no pen names, imprint names, book or character names, prompts or source
text. The words that would give those away are private, so they never live in the repo. The check
reads them from the ATELIER_LEAK_WORDS environment variable (an Actions secret in CI) or from a
file outside the repo, and scans what a push would newly publish (a PR's title, body and branch
name are not scanned):

    python tools/leak_check.py --range origin/main..HEAD   # every blob, path, message, identity
    python tools/leak_check.py --all                       # every tracked file in the work tree

The word list holds one word or phrase per line; blank lines and lines starting with # are
skipped. Matching ignores case. Between the words of a phrase it accepts any run of spaces,
punctuation, underscores and line breaks, or none, so `quindle mere` also catches `quindle-mere`,
`quindle_mere`, `QuindleMere` and the phrase wrapped across two lines of a `#` comment or `>`
quote. A match needs a non-letter, non-digit (or the edge of the text) on both sides, so a word
inside a snake_case identifier still matches. Text and paths are read as UTF-8 and, where that
fails, as Latin-1 too. Findings name the file (or commit) and line plus the word's position in the
list, never the word itself, so the CI log does not republish it. A path that holds a word is withheld too and
replaced by a git command that finds it. Paths are read raw (`-z`, no C-quoting), so a non-ASCII
name is matched as written and never printed as a reversible octal escape. The range scan also
reads each commit's author and committer names and emails, which publish with the commit.

With no word list the check prints a warning and exits 0. Exit 1 means findings, 2 a usage or git error.

Adapted from fleet-coordination's tools/leak_check.py: the range scan walks every commit with -m
so merge commits are covered, and content added then removed inside the range is still scanned
because each blob a commit introduces is read, not only the final tree.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import unicodedata
from pathlib import Path

try:  # imported as tools.leak_check or run as tools/leak_check.py
    from tools import prose_fingerprint
except ImportError:
    import prose_fingerprint

ENV_VAR = "ATELIER_LEAK_WORDS"
# Path of a word-list file; CI sets it from the private Dropbox folder. It wins over ENV_VAR.
WORDS_FILE_VAR = "LEAK_WORDS_FILE"
# Hashed 8-word runs of private prose, read from a file outside the repo (see
# tools/prose_fingerprint.py). Empty means the prose check is off.
PROSE_FINGERPRINTS: set[str] = set()


def parse_words(text: str) -> list[str]:
    words = []
    for raw in text.splitlines():
        line = raw.strip()
        if line and not line.startswith("#"):
            words.append(line)
    return words


def _fold(text: str) -> str:
    return unicodedata.normalize("NFKC", text).casefold()


def compile_words(words: list[str]) -> list[tuple[int, re.Pattern]]:
    rules = []
    for index, word in enumerate(words, start=1):
        # Between the parts of a phrase: any run of non-letters, non-digits, or nothing.
        body = r"[\W_]*".join(re.escape(part) for part in _fold(word).split())
        rules.append((index, re.compile(rf"(?<![^\W_]){body}(?![^\W_])")))
    return rules


def scan_text(text: str, where: str, rules) -> list[str]:
    """One finding per (line, word). The whole text is searched at once so a phrase that
    wraps across a line break still matches; it is reported at the line where it starts."""
    folded = _fold(text)
    hits: dict[tuple[int, int], None] = {}
    for index, rx in rules:
        for m in rx.finditer(folded):
            hits[(folded.count("\n", 0, m.start()) + 1, index)] = None
    return ([f"{where}:{lineno}: private word #{index}" for lineno, index in sorted(hits)]
            + prose_fingerprint.findings(text, where, PROSE_FINGERPRINTS))


def _decodings(raw: bytes) -> list[str]:
    """A raw git path as UTF-8 and, for non-UTF-8 bytes, as Latin-1, so no encoding hides a word."""
    texts = [raw.decode("utf-8", "replace")]
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        texts.append(raw.decode("latin-1"))
    return texts


def scan_bytes(raw: bytes, where: str, rules) -> list[str]:
    """scan_text over every decoding of raw bytes, each finding once."""
    findings: list[str] = []
    for text in _decodings(raw):
        findings += scan_text(text, where, rules)
    return list(dict.fromkeys(findings))


def _scan_path(raw: bytes, fallback: str, rules) -> tuple[str, list[str]]:
    """(label to print, findings for the path itself). The label is the fallback whenever the
    path holds a private word in any decoding, so the path is never printed."""
    findings = scan_bytes(raw, f"path {fallback}", rules)
    return (fallback if findings else _decodings(raw)[0]), findings


class GitFailed(Exception):
    def __init__(self, subcommand: str, code: int):
        super().__init__(subcommand)
        self.subcommand, self.code = subcommand, code


def _git(*args: str) -> bytes:
    # quotePath off: paths come back as raw bytes, never C-quoted octal.
    result = subprocess.run(["git", "-c", "core.quotePath=false", *args], capture_output=True)
    if result.returncode != 0:
        # Only the subcommand and exit code: git's stderr can repeat a ref or path argument.
        raise GitFailed(args[0], result.returncode)
    return result.stdout


def range_blobs(rev_range: str) -> list[tuple[bytes, str]]:
    """Every (raw path, blob) a commit in the range introduces, merge commits included."""
    out = _git("log", "--format=", "-m", "--raw", "-z", "--no-abbrev", "--no-renames",
               "--diff-filter=ACMRT", rev_range)
    tokens = out.split(b"\0")
    seen: dict[tuple[bytes, str], None] = {}
    i = 0
    while i < len(tokens) - 1:
        meta = tokens[i].lstrip(b"\n").decode("ascii", "replace")
        if not meta.startswith(":"):
            i += 1
            continue
        path, i = tokens[i + 1], i + 2
        parts = meta.split()
        # Skip gitlinks (mode 160000): they name another repo's commit, not a blob here.
        if len(parts) < 5 or parts[1] == "160000" or set(parts[3]) == {"0"}:
            continue
        seen[(path, parts[3])] = None
    return list(seen)


def range_commits(rev_range: str) -> list[tuple[str, str, str]]:
    """(sha, author and committer names and emails, message) for each commit in the range."""
    out = _git("log", "--format=%H%x00%an%n%ae%n%cn%n%ce%x00%B%x00", rev_range)
    fields = out.decode("utf-8", "replace").split("\0")
    return [(fields[i].strip(), fields[i + 1], fields[i + 2])
            for i in range(0, len(fields) - 2, 3)]


def scan_range(rev_range: str, rules) -> list[str]:
    findings = []
    for path, blob in range_blobs(rev_range):
        label, path_findings = _scan_path(
            path, f"<path withheld; git log --find-object={blob}>", rules)
        findings += path_findings
        data = _git("cat-file", "blob", blob)
        findings += scan_bytes(data, f"{label}@{blob[:12]}", rules)
    for sha, identity, message in range_commits(rev_range):
        findings += scan_text(identity, f"commit {sha[:12]} author/committer identity", rules)
        findings += scan_text(message, f"commit {sha[:12]} message", rules)
    return findings


def scan_worktree(rules) -> list[str]:
    findings = []
    # From the top of the work tree, so a run from a subdirectory still scans every file.
    top = Path(os.fsdecode(_git("rev-parse", "--show-toplevel").rstrip(b"\n")))
    paths = _git("ls-files", "-z", "--full-name", "--", ":/").split(b"\0")
    for number, path in enumerate(filter(None, paths), start=1):
        label, path_findings = _scan_path(
            path, f"<path withheld; git ls-files entry {number}>", rules)
        findings += path_findings
        p = top / os.fsdecode(path)
        if p.is_symlink():
            # A symlink's target is the blob git publishes for it.
            findings += scan_bytes(os.fsencode(os.readlink(p)), label, rules)
        elif p.is_file():
            findings += scan_bytes(p.read_bytes(), label, rules)
    return findings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--range", metavar="BASE..HEAD",
                      help="scan every blob and commit message the range adds")
    mode.add_argument("--all", action="store_true", help="scan every tracked file")
    ap.add_argument("--words-file", type=Path, default=os.environ.get(WORDS_FILE_VAR) or None,
                    help=f"read the word list from this file instead of ${ENV_VAR} "
                         f"(default ${WORDS_FILE_VAR})")
    ap.add_argument("--prose-fingerprints", type=Path, metavar="FILE",
                    default=os.environ.get(prose_fingerprint.ENV_VAR) or None,
                    help="private prose fingerprint file kept outside the repo "
                         f"(default ${prose_fingerprint.ENV_VAR}); unset skips the prose check")
    args = ap.parse_args(argv)
    PROSE_FINGERPRINTS.clear()
    if args.prose_fingerprints:
        try:
            PROSE_FINGERPRINTS.update(prose_fingerprint.load(Path(args.prose_fingerprints)))
        except OSError as exc:
            print(f"leak_check: cannot read prose fingerprints: {exc.strerror}", file=sys.stderr)
            return 2
        except ValueError as exc:
            print(f"leak_check: {exc}", file=sys.stderr)
            return 2

    if args.range is not None and ".." not in args.range:
        print("leak_check: --range needs BASE..HEAD", file=sys.stderr)
        return 2
    if args.words_file is not None:
        try:
            text = args.words_file.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"leak_check: cannot read word list: {exc.strerror}", file=sys.stderr)
            return 2
    else:
        text = os.environ.get(ENV_VAR, "")
    rules = compile_words(parse_words(text))
    if not rules and not PROSE_FINGERPRINTS:
        print(f"::warning::leak_check skipped: no word list (set {ENV_VAR} or pass --words-file)"
              f" and no prose fingerprints (set {prose_fingerprint.ENV_VAR})", file=sys.stderr)
        return 0
    if not PROSE_FINGERPRINTS:
        print(f"::warning::prose check skipped: set {prose_fingerprint.ENV_VAR}", file=sys.stderr)

    try:
        findings = scan_range(args.range, rules) if args.range else scan_worktree(rules)
    except GitFailed as exc:
        print(f"leak_check: git {exc.subcommand} failed (exit {exc.code})", file=sys.stderr)
        return 2
    for finding in findings:
        print(finding)
    if findings:
        print(f"leak_check: {len(findings)} finding(s) against {len(rules)} private word(s)",
              file=sys.stderr)
        return 1
    print(f"leak_check: clean against {len(rules)} private word(s)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())

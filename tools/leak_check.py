#!/usr/bin/env python3
"""Private-word leak check for this repo.

This repo stays generic: no pen names, imprint names, book or character names, prompts or source
text. The words that would give those away are private, so they never live in the repo. The check
reads them from the ATELIER_LEAK_WORDS environment variable (an Actions secret in CI) or from a
file outside the repo, and scans what a push or PR would newly publish:

    python tools/leak_check.py --range origin/main..HEAD   # every blob and commit message added
    python tools/leak_check.py --all                       # every tracked file in the work tree

The word list holds one word or phrase per line; blank lines and lines starting with # are
skipped. Matching ignores case and runs of whitespace inside a phrase, and needs a non-letter,
non-digit (or the edge of the text) on both sides, so a name inside a snake_case identifier still
matches. Findings name the file (or commit) and line plus the word's position in the list, never
the word itself, so the CI log does not republish it. A path that holds a word is withheld too and
replaced by a git command that finds it.

With no word list the check prints a warning and exits 0. Exit 1 means findings, 2 a usage error.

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

ENV_VAR = "ATELIER_LEAK_WORDS"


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
        body = r"\s+".join(re.escape(part) for part in _fold(word).split())
        rules.append((index, re.compile(rf"(?<![^\W_]){body}(?![^\W_])")))
    return rules


def scan_text(text: str, where: str, rules) -> list[str]:
    findings = []
    for lineno, line in enumerate(_fold(text).splitlines(), start=1):
        for index, rx in rules:
            if rx.search(line):
                findings.append(f"{where}:{lineno}: private word #{index}")
    return findings


def _label(path: str, fallback: str, rules) -> str:
    """The path to print, or a stand-in when the path itself holds a private word."""
    folded = _fold(path)
    return fallback if any(rx.search(folded) for _, rx in rules) else path


def _git(*args: str) -> bytes:
    return subprocess.run(["git", *args], capture_output=True, check=True).stdout


def range_blobs(rev_range: str) -> list[tuple[str, str]]:
    """Every (path, blob) a commit in the range introduces, merge commits included."""
    out = _git("log", "--format=%H", "-m", "--raw", "--no-abbrev", "--no-renames",
               "--diff-filter=ACMRT", rev_range).decode("utf-8", "replace")
    seen: dict[tuple[str, str], None] = {}
    for line in out.splitlines():
        if not line.startswith(":"):
            continue
        meta, _, path = line.partition("\t")
        parts = meta.split()
        # Skip gitlinks (mode 160000): they name another repo's commit, not a blob here.
        if len(parts) < 5 or parts[1] == "160000" or set(parts[3]) == {"0"}:
            continue
        seen[(path, parts[3])] = None
    return list(seen)


def range_messages(rev_range: str) -> list[tuple[str, str]]:
    out = _git("log", "--format=%H%x00%B%x00", rev_range).decode("utf-8", "replace")
    fields = out.split("\0")
    return [(fields[i].strip(), fields[i + 1]) for i in range(0, len(fields) - 1, 2)]


def scan_range(rev_range: str, rules) -> list[str]:
    findings = []
    for path, blob in range_blobs(rev_range):
        label = _label(path, f"<path withheld; git log --find-object={blob}>", rules)
        findings += scan_text(path, f"path {label}", rules)
        data = _git("cat-file", "blob", blob)
        findings += scan_text(data.decode("utf-8", "replace"), f"{label}@{blob[:12]}", rules)
    for sha, message in range_messages(rev_range):
        findings += scan_text(message, f"commit {sha[:12]} message", rules)
    return findings


def scan_worktree(rules) -> list[str]:
    findings = []
    paths = _git("ls-files", "-z").decode("utf-8", "replace").split("\0")
    for number, path in enumerate(filter(None, paths), start=1):
        label = _label(path, f"<path withheld; git ls-files entry {number}>", rules)
        findings += scan_text(path, f"path {label}", rules)
        p = Path(path)
        if p.is_file() and not p.is_symlink():
            findings += scan_text(p.read_bytes().decode("utf-8", "replace"), label, rules)
    return findings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--range", metavar="BASE..HEAD",
                      help="scan every blob and commit message the range adds")
    mode.add_argument("--all", action="store_true", help="scan every tracked file")
    ap.add_argument("--words-file", type=Path,
                    help=f"read the word list from this file instead of ${ENV_VAR}")
    args = ap.parse_args(argv)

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
    if not rules:
        print(f"::warning::leak_check skipped: no word list (set {ENV_VAR} or pass --words-file)",
              file=sys.stderr)
        return 0

    try:
        findings = scan_range(args.range, rules) if args.range else scan_worktree(rules)
    except subprocess.CalledProcessError as exc:
        print(f"leak_check: git failed: {exc.stderr.decode('utf-8', 'replace').strip()}",
              file=sys.stderr)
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

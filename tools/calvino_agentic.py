"""CalvinoBench agentic runs for Codex, Antigravity and other agent harnesses.

The Claude painters in the v1 "more models" table worked as agents: they wrote draw.py, ran it,
looked at the picture and revised it. The Gemini and OpenAI painters wrote one program blind.
This tool sets up the same agentic run for any harness that can run shell commands and look at
an image, then checks and collects the results for judging.

    python tools/calvino_agentic.py setup  --label codex-astra63 --root RUNS [--cities zoe,trude]
    python tools/calvino_agentic.py status --run RUNS/codex-astra63
    python tools/calvino_agentic.py collect --run RUNS/codex-astra63 [--cities zoe,trude] [--timeout 900]

setup writes RUNS/<label>/ with AGENTS.md (the painter's rules), PROMPT.md (what to paste),
QUEUE.md (the cities in order) and one folder per city holding only PACKET.md. collect reruns
every finished city through the provenance check and writes entries/<label>/<city>.jpg (long
edge 1600, quality 90, as in the v1 more-models entries) for the cities that pass, plus
check.json. Run collect on the machine that painted: PNG bytes differ across Pillow builds.
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
KIT = ROOT / "docs/calvinobench/agentic"
LABEL_RE = re.compile(r"[A-Za-z0-9._-]+")
REQUIRED = ("draw.py", "picture.png", "NOTES.md")


def all_cities() -> list[str]:
    from atelier.bench.calvino import cities
    return [slug for _, slug in cities()]


def _validate_label(label: str) -> str:
    if label in ("", ".", "..") or not LABEL_RE.fullmatch(label):
        sys.exit(f"invalid label {label!r}: use letters, digits, '.', '_' or '-'")
    return label


def _parse_cities(spec: str | None) -> list[str]:
    valid = all_cities()
    if not spec:
        return valid
    chosen = list(dict.fromkeys(c.strip() for c in spec.split(",") if c.strip()))
    if not chosen:
        sys.exit("no cities selected")
    unknown = set(chosen) - set(valid)
    if unknown:
        sys.exit(f"unknown cities: {', '.join(sorted(unknown))}")
    return chosen


def setup(args) -> int:
    from atelier.bench.calvino import main as calvino
    label = _validate_label(args.label)
    chosen = _parse_cities(args.cities)
    run = Path(args.root).resolve() / label
    run.mkdir(parents=True, exist_ok=True)
    for city in chosen:
        d = run / city
        if (d / "picture.png").exists():
            print(f"{city}: already painted, packet left alone")
            continue
        d.mkdir(exist_ok=True)
        calvino(["packet", city, str(d)])
    (run / "look").mkdir(exist_ok=True)
    shutil.copyfile(KIT / "AGENTS.md", run / "AGENTS.md")
    prompt = (KIT / "PROMPT.md").read_text(encoding="utf-8").replace("{LABEL}", label)
    (run / "PROMPT.md").write_text(prompt, encoding="utf-8")
    (run / "QUEUE.md").write_text(
        "# Cities to paint, in this order\n\n"
        + "".join(f"- [{'x' if finished(run / c) else ' '}] {c}\n" for c in chosen),
        encoding="utf-8",
    )
    print(f"\nready: {run}\nopen your agent in that folder and paste the prompt in PROMPT.md")
    return 0


def finished(d: Path) -> bool:
    return all((d / f).exists() for f in REQUIRED)


def _has_work(d: Path) -> bool:
    return any((d / f).exists() for f in REQUIRED)


def _missing(d: Path) -> str:
    return ", ".join(f for f in REQUIRED if not (d / f).exists())


def status(args) -> int:
    run = Path(args.run)
    if not run.is_dir():
        sys.exit(f"run folder not found: {run}")
    cities = [c for c in all_cities() if (run / c).is_dir()]
    done = [c for c in cities if finished(run / c)]
    print(f"{len(done)}/{len(cities)} cities finished")
    for c in cities:
        d = run / c
        if not finished(d):
            note = f" (missing {_missing(d)})" if _has_work(d) else ""
            print(f"  todo: {c}{note}")
    return 0


def collect(args) -> int:
    from PIL import Image
    from atelier.bench.calvino import check_entry
    run = Path(args.run).resolve()
    if not run.is_dir():
        sys.exit(f"run folder not found: {run}")
    label = run.name
    pool = _parse_cities(args.cities) if args.cities else all_cities()
    present = [c for c in pool if (run / c).is_dir()]
    cities = [c for c in present if finished(run / c)]
    unfinished = [c for c in present if not finished(run / c) and _has_work(run / c)]
    verdicts = check_entry(run, only=set(cities), timeout=args.timeout) if cities else {}
    out = Path(args.out).resolve() if args.out else run / "entries" / label
    out.mkdir(parents=True, exist_ok=True)
    for city, verdict in sorted(verdicts.items()):
        dest = out / f"{city}.jpg"
        if verdict != "pass":
            dest.unlink(missing_ok=True)
            continue
        with Image.open(run / city / "picture.png") as src:
            im = src.convert("RGB")
        im.thumbnail((1600, 1600), Image.LANCZOS)
        im.save(dest, quality=90)
    check_path = run / "check.json"
    recorded = dict(verdicts)
    if args.cities and check_path.is_file():
        existing = json.loads(check_path.read_text(encoding="utf-8"))
        if isinstance(existing, dict):
            existing.update(verdicts)
            recorded = existing
    check_path.write_text(json.dumps(recorded, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    passed = sum(v == "pass" for v in verdicts.values())
    print(f"{passed}/{len(verdicts)} pass; pictures in {out}")
    for city, v in sorted(verdicts.items()):
        if v != "pass":
            print(f"  {city}: {v}")
    for city in unfinished:
        print(f"  skipped (unfinished): {city} (missing {_missing(run / city)})")
    return 0 if verdicts and passed == len(verdicts) else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("setup")
    s.add_argument("--label", required=True, help="e.g. codex-astra63 or agy-hydrogen")
    s.add_argument("--root", required=True, help="folder that will hold the run")
    s.add_argument("--cities", help="comma-separated subset; default all 55")
    t = sub.add_parser("status")
    t.add_argument("--run", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--run", required=True)
    c.add_argument("--out", help="where the judged JPGs go; default RUN/entries/<label>")
    c.add_argument("--cities", help="comma-separated subset to check; merges into check.json")
    c.add_argument("--timeout", type=int, default=900, help="per-city rerun timeout in seconds")
    args = ap.parse_args(argv)
    return {"setup": setup, "status": status, "collect": collect}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())

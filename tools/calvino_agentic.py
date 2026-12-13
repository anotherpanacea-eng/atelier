"""CalvinoBench agentic runs for Codex, Antigravity and other agent harnesses.

The Claude painters in the v1 "more models" table worked as agents: they wrote draw.py, ran it,
looked at the picture and revised it. The Gemini and OpenAI painters wrote one program blind.
This tool sets up the same agentic run for any harness that can run shell commands and look at
an image, then checks and collects the results for judging.

    python tools/calvino_agentic.py setup  --label codex-astra63 --root RUNS [--cities zoe,trude]
    python tools/calvino_agentic.py status --run RUNS/codex-astra63
    python tools/calvino_agentic.py collect --run RUNS/codex-astra63

setup writes RUNS/<label>/ with AGENTS.md (the painter's rules), PROMPT.md (what to paste),
QUEUE.md (the cities in order) and one folder per city holding only PACKET.md. collect reruns
every finished city through the provenance check and writes entries/<label>/<city>.jpg (long
edge 1600, quality 90, as in the v1 more-models entries) for the cities that pass, plus
check.json. Run collect on the machine that painted: PNG bytes differ across Pillow builds.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
KIT = ROOT / "docs/calvinobench/agentic"


def all_cities() -> list[str]:
    from atelier.bench.calvino import cities
    return [slug for _, slug in cities()]


def setup(args):
    from atelier.bench.calvino import main as calvino
    run = Path(args.root).resolve() / args.label
    run.mkdir(parents=True, exist_ok=True)
    chosen = args.cities.split(",") if args.cities else all_cities()
    unknown = set(chosen) - set(all_cities())
    if unknown:
        sys.exit(f"unknown cities: {', '.join(sorted(unknown))}")
    for city in chosen:
        d = run / city
        if (d / "picture.png").exists():
            print(f"{city}: already painted, packet left alone")
            continue
        d.mkdir(exist_ok=True)
        calvino(["packet", city, str(d)])
    (run / "look").mkdir(exist_ok=True)
    shutil.copyfile(KIT / "AGENTS.md", run / "AGENTS.md")
    prompt = (KIT / "PROMPT.md").read_text(encoding="utf-8").replace("{LABEL}", args.label)
    (run / "PROMPT.md").write_text(prompt, encoding="utf-8")
    (run / "QUEUE.md").write_text("# Cities to paint, in this order\n\n"
                                  + "".join(f"- [ ] {c}\n" for c in chosen), encoding="utf-8")
    print(f"\nready: {run}\nopen your agent in that folder and paste the prompt in PROMPT.md")


def finished(d: Path) -> bool:
    return all((d / f).exists() for f in ("draw.py", "picture.png", "NOTES.md"))


def status(args):
    run = Path(args.run)
    cities = [c for c in all_cities() if (run / c).is_dir()]
    done = [c for c in cities if finished(run / c)]
    print(f"{len(done)}/{len(cities)} cities finished")
    for c in cities:
        if not finished(run / c):
            print(f"  todo: {c}")


def collect(args):
    from PIL import Image
    from atelier.bench.calvino import check_entry
    run = Path(args.run).resolve()
    label = run.name
    cities = [c for c in all_cities() if (run / c).is_dir() and finished(run / c)]
    verdicts = check_entry(run, only=set(cities))
    out = Path(args.out).resolve() if args.out else run / "entries" / label
    out.mkdir(parents=True, exist_ok=True)
    for city, verdict in sorted(verdicts.items()):
        if verdict != "pass":
            continue
        im = Image.open(run / city / "picture.png").convert("RGB")
        im.thumbnail((1600, 1600), Image.LANCZOS)
        im.save(out / f"{city}.jpg", quality=90)
    (run / "check.json").write_text(json.dumps(verdicts, indent=1), encoding="utf-8")
    passed = sum(v == "pass" for v in verdicts.values())
    print(f"{passed}/{len(verdicts)} pass; pictures in {out}")
    for city, v in sorted(verdicts.items()):
        if v != "pass":
            print(f"  {city}: {v}")


def main(argv=None):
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
    args = ap.parse_args(argv)
    {"setup": setup, "status": status, "collect": collect}[args.cmd](args)


if __name__ == "__main__":
    main()

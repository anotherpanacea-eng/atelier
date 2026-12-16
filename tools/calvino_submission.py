"""CalvinoBench submissions: pack an entry for a pull request, validate it, rerun it.

Outside painters (any model, any harness) enter CalvinoBench by pull request; see
docs/calvinobench/SUBMITTING.md. This tool has three commands:

    python tools/calvino_submission.py pack --run RUN --out docs/calvinobench/submissions/LABEL
    python tools/calvino_submission.py validate docs/calvinobench/submissions/LABEL [--json OUT]
    python tools/calvino_submission.py sheet docs/calvinobench/submissions/LABEL --out sheet.jpg
    python tools/calvino_submission.py rerun docs/calvinobench/submissions/LABEL [--json OUT]

pack (entrant, on the machine that painted): copies each city that passed `collect`'s
provenance check (its .py files and pass ledger), a preview JPEG and the hash of the PNG's
decoded pixels, then writes ENV.txt and an ENTRY.json to fill in. No PNGs go in the repo: the
rerun proves the code makes the picture by matching that hash.

validate (CI, every submission PR): reads files only and runs no submitted code. It checks the
entry sheet, the file list (types, sizes, names), the versions, and scans every .py with the
provenance scan.

rerun (CI, only after a maintainer adds the rerun label, inside a container with no network,
no secrets, a read-only tree and memory, process and time limits): reruns each city with its
ledger replayed and compares the pixel hash. It never changes the entry.

Nothing here accepts an entry. A maintainer accepts one by merging it, by hand.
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

LABEL_RE = re.compile(r"[a-z0-9][a-z0-9._-]{1,47}")
VERSION_RE = re.compile(r"\d+\.\d+(\.\d+)?")
SHA_RE = re.compile(r"[0-9a-f]{64}")
DIVISIONS = ("text-only", "studio", "enhanced")
SESSIONS = ("fresh-per-city", "one-session", "other")
ENV_KEYS = ("python", "numpy", "pillow", "scipy")
PYTHONS = ("3.10", "3.11", "3.12", "3.13")
TOP_FILES = {"ENTRY.json": 64_000, "ENV.txt": 4_000, "check.json": 64_000,
             "README.md": 64_000, "STUDY.md": 64_000}
CITY_FILES = {"picture.passes.json": 256_000, "picture.jpg": 2_500_000,
              "pixels.sha256": 200, "NOTES.md": 64_000, "generations.json": 256_000}
GEN_EXT = (".png", ".jpg", ".jpeg", ".webp")
GEN_MAX = 12_000_000      # one generated file, enhanced division only
PY_MAX = 300_000          # one .py file
CITY_PY_MAX = 20          # .py files per city
TOTAL_MAX = 160_000_000   # the whole entry
ENTRY_FIELDS = {
    "label": str, "model": str, "lab": str, "harness": str, "harness_version": str,
    "effort": str, "division": str, "image_generator": dict, "session": str, "painted": str,
    "cost": dict, "contact": str, "licence": dict, "notes": str,
}
ENTRY_TEMPLATE = {
    "label": "",
    "model": "model name and version, e.g. Example 2.1",
    "lab": "who made the model",
    "harness": "what drove it, e.g. Codex CLI, Antigravity, Claude Code, your own agent",
    "harness_version": "",
    "effort": "reasoning effort or settings, e.g. high",
    "division": "text-only | studio | enhanced",
    "image_generator": {"used": False, "tools": [], "how": ""},
    "session": "fresh-per-city | one-session | other",
    "painted": "YYYY-MM-DD",
    "cost": {"amount": None, "currency": "USD", "basis": "e.g. API list price, or share of a plan"},
    "contact": "your GitHub handle",
    "licence": {"pictures_cc_by_4_0": False, "code_mit": False},
    "notes": "anything a judge should know: repairs, cities left out, deviations from the rules",
}


def all_cities() -> list[str]:
    from atelier.bench.calvino import cities
    return [slug for _, slug in cities()]


# ---------------------------------------------------------------- pack (entrant side)

def env_text() -> str:
    import platform

    import numpy
    import PIL
    import scipy
    return (f"python {platform.python_version()}\nnumpy {numpy.__version__}\n"
            f"pillow {PIL.__version__}\nscipy {scipy.__version__}\n"
            f"platform {platform.system()} {platform.machine()}\n")


def pack(args) -> int:
    from PIL import Image

    from atelier.method import provenance
    run = Path(args.run).resolve()
    out = Path(args.out).resolve()
    label = out.name
    if not LABEL_RE.fullmatch(label):
        sys.exit(f"the folder name is the label; use 2-48 lowercase letters, digits, '.', '_' or '-': {label!r}")
    check_path = run / "check.json"
    if not check_path.is_file():
        sys.exit(f"{check_path} not found: run tools/calvino_agentic.py collect (or calvino check) first")
    verdicts = json.loads(check_path.read_text(encoding="utf-8"))
    passed = [c for c in all_cities() if verdicts.get(c) == "pass"]
    if not passed:
        sys.exit("no city passed the provenance check")
    out.mkdir(parents=True, exist_ok=True)
    for city in passed:
        src, dest = run / city, out / city
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir()
        inv = provenance.inventory(src / "draw.py")
        if inv["skipped"] or inv["unreadable"]:
            sys.exit(f"{city}: {inv['skipped'] + inv['unreadable']}")
        for rel, data in inv["files"].items():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            (dest / rel).write_bytes(data)
        ledger = src / "picture.passes.json"
        if not ledger.is_file():
            ledger = src / "picture.png.passes.json"  # earlier packets appended the suffix
        shutil.copyfile(ledger, dest / "picture.passes.json")
        for extra in ("NOTES.md", "generations.json"):
            if (src / extra).is_file():
                shutil.copyfile(src / extra, dest / extra)
        if (src / "gen").is_dir():
            shutil.copytree(src / "gen", dest / "gen")
        (dest / "pixels.sha256").write_text(provenance.pixel_hash(src / "picture.png") + "\n")
        with Image.open(src / "picture.png") as im:
            im = im.convert("RGB")
            im.thumbnail((1600, 1600), Image.LANCZOS)
            im.save(dest / "picture.jpg", quality=90)
    (out / "check.json").write_text(json.dumps({c: verdicts[c] for c in passed}, indent=1, sort_keys=True) + "\n")
    (out / "ENV.txt").write_text(env_text())
    entry = out / "ENTRY.json"
    if not entry.exists():
        entry.write_text(json.dumps({**ENTRY_TEMPLATE, "label": label}, indent=1) + "\n")
    print(f"packed {len(passed)} cities into {out}; now fill in {entry}")
    return 0


# ---------------------------------------------------------------- validate (CI, no code runs)

def read_env(text: str) -> tuple[dict, list[str]]:
    env, problems = {}, []
    for line in text.splitlines():
        if not line.strip():
            continue
        key, _, value = line.strip().partition(" ")
        if key in ENV_KEYS:
            if not VERSION_RE.fullmatch(value):
                problems.append(f"ENV.txt: {key} version {value!r} is not like 1.2.3")
            env[key] = value
        elif key != "platform":
            problems.append(f"ENV.txt: unknown line {key!r}")
    for key in ENV_KEYS:
        if key not in env:
            problems.append(f"ENV.txt: no {key} line")
    py = env.get("python", "")
    if py and ".".join(py.split(".")[:2]) not in PYTHONS:
        problems.append(f"ENV.txt: python {py} is not one of {', '.join(PYTHONS)}")
    return env, problems


def check_entry_sheet(entry: dict, label: str) -> list[str]:
    problems = []
    for key, kind in ENTRY_FIELDS.items():
        if key not in entry:
            problems.append(f"ENTRY.json: missing {key}")
        elif not isinstance(entry[key], kind):
            problems.append(f"ENTRY.json: {key} should be a {kind.__name__}")
    extra = set(entry) - set(ENTRY_FIELDS)
    if extra:
        problems.append(f"ENTRY.json: unknown fields {sorted(extra)}")
    if problems:
        return problems
    if entry["label"] != label:
        problems.append(f"ENTRY.json: label {entry['label']!r} is not the folder name {label!r}")
    for key in ("model", "lab", "harness", "effort", "contact"):
        if not entry[key].strip() or len(entry[key]) > 200:
            problems.append(f"ENTRY.json: {key} must be filled in (200 characters at most)")
    if entry["division"] not in DIVISIONS:
        problems.append(f"ENTRY.json: division must be one of {', '.join(DIVISIONS)}")
    if entry["session"] not in SESSIONS:
        problems.append(f"ENTRY.json: session must be one of {', '.join(SESSIONS)}")
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", entry["painted"]):
        problems.append("ENTRY.json: painted must be a date, YYYY-MM-DD")
    gen = entry["image_generator"]
    if not isinstance(gen.get("used"), bool):
        problems.append("ENTRY.json: image_generator.used must be true or false")
    elif gen["used"] and entry["division"] != "enhanced":
        problems.append("ENTRY.json: an entry that used an image generator goes in the enhanced division")
    elif not gen["used"] and entry["division"] == "enhanced":
        problems.append("ENTRY.json: the enhanced division is for entries that used an image generator")
    lic = entry["licence"]
    if lic.get("pictures_cc_by_4_0") is not True or lic.get("code_mit") is not True:
        problems.append("ENTRY.json: licence must agree to CC BY 4.0 for pictures and MIT for code")
    if len(json.dumps(entry)) > 20_000:
        problems.append("ENTRY.json: too long")
    return problems


# Names a painting script has no use for and that can hide what it imports or runs. The provenance
# scan reads imports and calls; these let code build either at run time, so a submission that
# uses them is refused outright. The sandbox is the real boundary; this keeps the review honest.
DYNAMIC = {"__import__", "exec", "eval", "compile", "importlib", "__builtins__", "builtins",
           "__loader__", "__spec__", "breakpoint", "ctypes", "marshal", "pickle", "subprocess", "multiprocessing",
           "system", "popen", "fork", "execv", "execve", "execvp", "spawnv", "spawnl",
           "posix_spawn", "startfile", "open_code", "load_module",
           # attribute chains that climb from any object to the interpreter's internals
           "__base__", "__bases__", "__mro__", "__subclasses__", "__globals__", "__code__",
           "__closure__", "__getattribute__", "__reduce__", "__reduce_ex__", "__dict__",
           "__import__", "f_globals", "f_builtins", "gi_frame", "tb_frame"}


# Flagged as the builtins, not as methods: re.compile and similar are ordinary.
BUILTIN_ONLY = {"exec", "eval", "compile"}


def dynamic_names(source: bytes) -> list[str]:
    import ast
    hits = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Name) and node.id in DYNAMIC:
            hits.add(node.id)
        elif isinstance(node, ast.Attribute):
            if node.attr in DYNAMIC and node.attr not in BUILTIN_ONLY:
                hits.add(node.attr)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] + ([node.module] if getattr(node, "module", None) else [])
            hits.update(n for n in names if n.split(".")[0] in DYNAMIC)
    return sorted(hits)


def validate_dir(sub: Path) -> dict:
    """Every problem with a submission folder, reading files only."""
    from atelier.method import provenance
    sub = Path(sub)
    label = sub.name
    problems: list[str] = []
    flagged: dict[str, dict] = {}
    if not LABEL_RE.fullmatch(label):
        problems.append(f"folder name {label!r}: use 2-48 lowercase letters, digits, '.', '_' or '-'")
    taken = {p.name for p in (ROOT / "docs/calvinobench/v1/entries").glob("*")} | \
        {p.name for p in (ROOT / "docs/calvinobench/v1/more-models/entries").glob("*")}
    if label in taken:
        problems.append(f"label {label!r} is already a CalvinoBench painter; pick another")
    cities = set(all_cities())
    total, painted, enhanced_cities = 0, [], []
    for p in sorted(sub.rglob("*")):
        rel = p.relative_to(sub).as_posix()
        if p.is_symlink():
            problems.append(f"{rel}: links are not allowed")
            continue
        if p.is_dir():
            continue
        size = p.stat().st_size
        total += size
        parts = rel.split("/")
        if len(parts) == 1:
            limit = TOP_FILES.get(rel)
            if limit is None:
                problems.append(f"{rel}: not an allowed top-level file ({', '.join(TOP_FILES)})")
            elif size > limit:
                problems.append(f"{rel}: {size} bytes, over {limit}")
            continue
        if parts[0] not in cities:
            problems.append(f"{rel}: {parts[0]!r} is not a city slug")
            continue
        name = parts[-1]
        if name.endswith(".py") and _collectable(name):
            # the repo's own test run would import these from anywhere in the tree
            problems.append(f"{rel}: test_*.py, *_test.py and conftest.py names are not allowed")
        elif name.endswith(".py") and all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(\.py)?", x) for x in parts[1:]):
            if size > PY_MAX:
                problems.append(f"{rel}: {size} bytes, over {PY_MAX}")
        elif len(parts) == 3 and parts[1] == "gen" and name.lower().endswith(GEN_EXT) \
                and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", name):
            if size > GEN_MAX:
                problems.append(f"{rel}: {size} bytes, over {GEN_MAX}")
        elif len(parts) == 2 and name in CITY_FILES:
            if size > CITY_FILES[name]:
                problems.append(f"{rel}: {size} bytes, over {CITY_FILES[name]}")
        else:
            problems.append(f"{rel}: not an allowed file (.py, {', '.join(CITY_FILES)})")
    if total > TOTAL_MAX:
        problems.append(f"entry is {total} bytes, over {TOTAL_MAX}")
    for city in sorted(cities):
        d = sub / city
        if not d.is_dir():
            continue
        painted.append(city)
        for need in ("draw.py", "picture.passes.json", "picture.jpg", "pixels.sha256"):
            if not (d / need).is_file():
                problems.append(f"{city}: no {need}")
        if len(list(d.rglob("*.py"))) > CITY_PY_MAX:
            problems.append(f"{city}: more than {CITY_PY_MAX} .py files")
        sha = d / "pixels.sha256"
        if sha.is_file() and not SHA_RE.fullmatch(sha.read_text(encoding="utf-8", errors="replace").strip()):
            problems.append(f"{city}/pixels.sha256: not a sha256 hex digest")
        ledger = d / "picture.passes.json"
        if ledger.is_file():
            try:
                data = json.loads(ledger.read_text(encoding="utf-8"))
                assert isinstance(data, dict) and isinstance(data.get("passes"), list)
            except (ValueError, AssertionError):
                problems.append(f"{city}/picture.passes.json: not a pass ledger")
        gen_used = (d / "generations.json").is_file() or (d / "gen").exists()
        if gen_used:
            enhanced_cities.append(city)
            problems += _check_generations(d, city)
        jpg = d / "picture.jpg"
        if jpg.is_file():
            problems += _check_jpeg(jpg, f"{city}/picture.jpg")
        for py in sorted(d.rglob("*.py")):
            rel = py.relative_to(sub).as_posix()
            try:
                src = py.read_bytes()
                compile(src, rel, "exec", dont_inherit=True)
                hits = provenance.scan(src)
            except (SyntaxError, ValueError, UnicodeDecodeError) as err:
                problems.append(f"{rel}: does not parse ({type(err).__name__})")
                continue
            hits = {k: v for k, v in hits.items() if v}
            dynamic = dynamic_names(src)
            if dynamic:
                hits["dynamic"] = dynamic
            if city in enhanced_cities:
                # E2 and E3 read their logged generator files; the enhanced check confines that
                hits.pop("image_reads", None)
            if hits:
                flagged[rel] = hits
                problems.append(f"{rel}: provenance scan flagged {', '.join(sorted(hits))}")
    if not painted:
        problems.append("no city folders")
    entry, env = None, {}
    try:
        entry = json.loads((sub / "ENTRY.json").read_text(encoding="utf-8"))
        problems += check_entry_sheet(entry, label) if isinstance(entry, dict) else ["ENTRY.json: not an object"]
    except (OSError, ValueError):
        problems.append("ENTRY.json: missing or not JSON")
    if isinstance(entry, dict) and entry.get("division") != "enhanced" and enhanced_cities:
        problems.append(f"generator logs or gen/ folders in {', '.join(enhanced_cities)}: "
                        "an entry that used an image generator goes in the enhanced division")
    if isinstance(entry, dict) and entry.get("division") == "enhanced":
        plain = [c for c in painted if c not in enhanced_cities]
        if plain:
            problems.append(f"enhanced entry: no generations.json in {', '.join(plain[:10])}; "
                            "log every city's calls, or enter the pure cities separately")
    try:
        env, env_problems = read_env((sub / "ENV.txt").read_text(encoding="utf-8"))
        problems += env_problems
    except (OSError, UnicodeDecodeError):
        problems.append("ENV.txt: missing")
    return {"label": label, "ok": not problems, "cities": painted, "problems": problems,
            "enhanced_cities": enhanced_cities,
            "flagged": flagged, "env": env,
            "division": entry.get("division") if isinstance(entry, dict) else None}


def _check_generations(d: Path, city: str) -> list[str]:
    """The generator log is readable and accounts for every file in gen/ (enhanced division)."""
    import hashlib
    try:
        log = json.loads((d / "generations.json").read_text(encoding="utf-8"))
        calls = log["generations"]
        assert log.get("class") in ("E1", "E2", "E3") and isinstance(calls, list) and calls
    except (OSError, ValueError, KeyError, TypeError, AssertionError):
        return [f"{city}/generations.json: missing or not a generator log with class E1, E2 or E3 "
                "(see docs/calvinobench/enhanced/README.md)"]
    problems, logged = [], set()
    for i, call in enumerate(calls):
        if not isinstance(call, dict) or not str(call.get("model", "")).strip() \
                or not str(call.get("prompt", "")).strip():
            problems.append(f"{city}/generations.json: call {i} needs model and prompt")
            continue
        for item in [call.get("output") or {}] + [x for x in call.get("inputs") or [] if isinstance(x, dict)]:
            rel = item.get("file") if item is call.get("output") else item.get("kept_as")
            if not rel or item.get("missing"):
                continue
            if not re.fullmatch(r"gen/[A-Za-z0-9][A-Za-z0-9._-]*", str(rel)):
                problems.append(f"{city}/generations.json: {rel!r} is not a plain path under gen/")
                continue
            logged.add(rel)
            f = d / rel
            if not f.is_file():
                problems.append(f"{city}/{rel}: logged but not in the folder")
            elif hashlib.sha256(f.read_bytes()).hexdigest() != item.get("sha256"):
                problems.append(f"{city}/{rel}: hash differs from the log")
    for f in sorted((d / "gen").glob("*")) if (d / "gen").is_dir() else []:
        if f"gen/{f.name}" not in logged:
            problems.append(f"{city}/gen/{f.name}: not in generations.json")
    return problems


def _collectable(name: str) -> bool:
    low = name.lower()
    return low.startswith("test") or low.endswith("_test.py") or low == "conftest.py"


def _check_jpeg(path: Path, rel: str) -> list[str]:
    from PIL import Image
    try:
        with Image.open(path) as im:
            if im.format != "JPEG":
                return [f"{rel}: not a JPEG"]
            if max(im.size) > 1600 or min(im.size) < 200:
                return [f"{rel}: {im.size[0]}x{im.size[1]}; the long edge must be at most 1600"]
    except OSError:
        return [f"{rel}: does not open as an image"]
    return []


def validate(args) -> int:
    report = validate_dir(Path(args.submission))
    _emit(report, args.json)
    for line in report["problems"]:
        print(f"  {line}")
    print(f"{report['label']}: {'valid' if report['ok'] else 'NOT valid'}, {len(report['cities'])} cities")
    return 0 if report["ok"] else 1


def sheet(args) -> int:
    """One contact sheet of every preview, labelled by city, for the maintainer to look at before
    anything runs. It decodes only the JPEGs that validate accepted."""
    from PIL import Image, ImageDraw
    sub = Path(args.submission)
    report = validate_dir(sub)
    jpg_ok = [c for c in report["cities"] if (sub / c / "picture.jpg").is_file()
              and not _check_jpeg(sub / c / "picture.jpg", c)]
    cell, cols, pad = 320, 7, 24
    rows = max(1, -(-len(jpg_ok) // cols))
    out = Image.new("RGB", (cols * cell, rows * (cell + pad)), "white")
    draw = ImageDraw.Draw(out)
    for i, city in enumerate(jpg_ok):
        x, y = (i % cols) * cell, (i // cols) * (cell + pad)
        with Image.open(sub / city / "picture.jpg") as im:
            im = im.convert("RGB")
            im.thumbnail((cell - 8, cell - 8))
            out.paste(im, (x + (cell - im.width) // 2, y + (cell - im.height) // 2))
        draw.text((x + 6, y + cell + 4), city, fill="black")
    out.save(args.out, quality=85)
    print(f"{len(jpg_ok)} pictures on {args.out}")
    return 0


# ---------------------------------------------------------------- rerun (CI sandbox)

def rerun_city(d: Path, timeout: int) -> dict:
    """Replay one city's ledger in a fresh folder and compare the picture's pixel hash with the
    one the entrant recorded. The scan runs first and nothing flagged is executed."""
    from atelier.method import passes, provenance
    script = d / "draw.py"
    inv = provenance.inventory(script)
    if inv["skipped"] or inv["unreadable"]:
        return {"verdict": "unverified", "detail": inv["skipped"] + inv["unreadable"]}
    for rel, data in inv["files"].items():
        if any(provenance.scan(data).values()):
            return {"verdict": "flagged", "detail": rel}
    recorded = json.loads((d / "picture.passes.json").read_text(encoding="utf-8"))
    args = [*passes.args_from_ledger(recorded), "--out", "picture.png"]
    result = provenance.rerun(script, ["picture.png"], inv["files"], timeout=timeout, args=args)
    want = (d / "pixels.sha256").read_text(encoding="utf-8").strip()
    got = result["outputs"]["picture.png"]["rerun"]
    out = {"verdict": None, "expected": want, "rerun": got, "returncode": result["returncode"]}
    fresh = (result.get("ledgers") or {}).get("picture.png")
    out["first_differing_pass"] = (passes.first_difference(recorded, fresh) if fresh
                                   else "(no ledger written on rerun)")
    if result["returncode"] != 0:
        out["verdict"] = "rerun failed"
        out["stderr"] = (result.get("stderr") or "")[-1000:]
    else:
        out["verdict"] = ("pass" if got == want and out["first_differing_pass"] is None
                          else "mismatch")
    return out


def rerun(args) -> int:
    sub = Path(args.submission)
    report = validate_dir(sub)
    if not report["ok"]:
        _emit({"label": report["label"], "ok": False, "problems": report["problems"]}, args.json)
        print("not valid; nothing was run")
        return 1
    if report["enhanced_cities"]:
        _emit({"label": report["label"], "ok": False, "enhanced": True,
               "problems": ["enhanced entry: rerun it with python -m atelier.bench.enhanced check"]},
              args.json)
        print("enhanced entry: this rerun covers pure code only; use the enhanced check")
        return 2
    only = set(args.cities.split(",")) if args.cities else None
    results = {}
    for city in report["cities"]:
        if only and city not in only:
            continue
        results[city] = rerun_city(sub / city, args.timeout)
        print(f"  {city}: {results[city]['verdict']}")
    passed = sum(r["verdict"] == "pass" for r in results.values())
    _emit({"label": report["label"], "ok": passed == len(results), "passed": passed,
           "cities": results}, args.json)
    print(f"{report['label']}: {passed}/{len(results)} cities reproduced")
    return 0 if passed == len(results) else 1


def _emit(report: dict, path: str | None) -> None:
    if path:
        Path(path).write_text(json.dumps(report, indent=1, sort_keys=True) + "\n", encoding="utf-8")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack")
    p.add_argument("--run", required=True, help="a run folder that has check.json from collect")
    p.add_argument("--out", required=True, help="docs/calvinobench/submissions/<label>")
    v = sub.add_parser("validate")
    v.add_argument("submission")
    v.add_argument("--json")
    s = sub.add_parser("sheet")
    s.add_argument("submission")
    s.add_argument("--out", required=True)
    r = sub.add_parser("rerun")
    r.add_argument("submission")
    r.add_argument("--json")
    r.add_argument("--cities")
    r.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args(argv)
    return {"pack": pack, "validate": validate, "sheet": sheet, "rerun": rerun}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())

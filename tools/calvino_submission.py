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
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

LABEL_RE = re.compile(r"[a-z0-9][a-z0-9._-]{1,47}")
VERSION_RE = re.compile(r"\d+\.\d+(\.\d+)?")
SHA_RE = re.compile(r"[0-9a-f]{64}")
DIVISIONS = ("text-only", "studio")
# The enhanced division (image generators) opens here once its own checker has landed; until then
# such entries are refused rather than half-checked.
ENHANCED_CLOSED = ("the enhanced division (image generators) does not take submissions yet; "
                   "see docs/calvinobench/SUBMITTING.md")
SESSIONS = ("fresh-per-city", "one-session", "other")
ENV_KEYS = ("python", "numpy", "pillow", "scipy")
PYTHONS = ("3.10", "3.11", "3.12", "3.13")
TOP_FILES = {"ENTRY.json": 64_000, "ENV.txt": 4_000, "check.json": 64_000,
             "README.md": 64_000, "STUDY.md": 64_000}
CITY_FILES = {"picture.passes.json": 256_000, "picture.jpg": 2_500_000,
              "pixels.sha256": 200, "NOTES.md": 64_000}
PREVIEW_EDGE = 1600
PREVIEW_TOLERANCE = 3.0   # mean absolute difference (0-255) between the preview and the rerun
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
    "division": "text-only | studio",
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
    if out == run or out.is_relative_to(run) or run.is_relative_to(out):
        sys.exit("--out must be a separate folder from --run (neither inside the other)")
    if not LABEL_RE.fullmatch(label):
        sys.exit(f"the folder name is the label; use 2-48 lowercase letters, digits, '.', '_' or '-': {label!r}")
    check_path = run / "check.json"
    if not check_path.is_file():
        sys.exit(f"{check_path} not found: run tools/calvino_agentic.py collect (or calvino check) first")
    verdicts = json.loads(check_path.read_text(encoding="utf-8"))
    passed = [c for c in all_cities() if verdicts.get(c) == "pass"]
    if not passed:
        sys.exit("no city passed the provenance check")
    for city in passed:
        if (run / city / "generations.json").exists() or (run / city / "gen").exists():
            sys.exit(f"{city}: {ENHANCED_CLOSED}")
    # Build the whole entry beside the output, then swap it in: a repack never mixes old cities
    # with new ones, and nothing in the output is removed until the new entry is complete.
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix=f".{label}.", dir=out.parent))
    stage.chmod(0o755)  # mkdtemp makes it private; the entry is meant to be read
    try:
        _pack_into(run, stage, passed, verdicts, label, out)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    old = None
    if out.exists():
        old = out.with_name(f".{label}.old")
        shutil.rmtree(old, ignore_errors=True)
        out.rename(old)
    stage.rename(out)
    if old:
        shutil.rmtree(old)
    print(f"packed {len(passed)} cities into {out}; now fill in {out / 'ENTRY.json'}")
    return 0


def _pack_into(run: Path, out: Path, passed, verdicts, label, previous: Path) -> None:
    from PIL import Image

    from atelier.method import provenance
    for city in passed:
        src, dest = run / city, out / city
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
        if (src / "NOTES.md").is_file():
            shutil.copyfile(src / "NOTES.md", dest / "NOTES.md")
        (dest / "pixels.sha256").write_text(provenance.pixel_hash(src / "picture.png") + "\n")
        with Image.open(src / "picture.png") as im:
            im = im.convert("RGB")
            (dest / "picture.jpg").write_bytes(preview_bytes(im))
    (out / "check.json").write_text(json.dumps({c: verdicts[c] for c in passed}, indent=1, sort_keys=True) + "\n")
    (out / "ENV.txt").write_text(env_text())
    for keep in ("ENTRY.json", "README.md", "STUDY.md"):  # what the entrant wrote by hand
        if (previous / keep).is_file():
            shutil.copyfile(previous / keep, out / keep)
    if not (out / "ENTRY.json").exists():
        (out / "ENTRY.json").write_text(json.dumps({**ENTRY_TEMPLATE, "label": label}, indent=1) + "\n")


def preview_bytes(im) -> bytes:
    """The preview JPEG of a full picture: long edge 1600, quality 90."""
    import io

    from PIL import Image
    im = im.convert("RGB")
    im.thumbnail((PREVIEW_EDGE, PREVIEW_EDGE), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return buf.getvalue()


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
    if entry["division"] == "enhanced":
        problems.append(f"ENTRY.json: {ENHANCED_CLOSED}")
    gen = entry["image_generator"]
    if not isinstance(gen.get("used"), bool):
        problems.append("ENTRY.json: image_generator.used must be true or false")
    elif gen["used"]:
        problems.append(f"ENTRY.json: image_generator.used is true; {ENHANCED_CLOSED}")
    cost = entry["cost"]
    if not (cost.get("amount") is None or isinstance(cost.get("amount"), (int, float))):
        problems.append("ENTRY.json: cost.amount must be a number or null")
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
    """Every problem with a submission folder, reading files only. The file list is checked first;
    if it breaks a rule (a link, a file type or size, a name), nothing inside is opened."""
    sub = Path(sub)
    label = sub.name
    report = {"label": label, "ok": False, "cities": [], "problems": [], "flagged": {}, "env": {},
              "division": None}
    problems = report["problems"]
    if sub.is_symlink() or not sub.is_dir():
        problems.append(f"{sub}: not a folder")
        return report
    if not LABEL_RE.fullmatch(label):
        problems.append(f"folder name {label!r}: use 2-48 lowercase letters, digits, '.', '_' or '-'")
    taken = {p.name for p in (ROOT / "docs/calvinobench/v1/entries").glob("*")} | \
        {p.name for p in (ROOT / "docs/calvinobench/v1/more-models/entries").glob("*")}
    if label in taken:
        problems.append(f"label {label!r} is already a CalvinoBench painter; pick another")
    problems += _check_files(sub)
    if problems:
        return report  # never open a file the structural check refused

    from atelier.method import provenance
    painted = report["cities"]
    for city in all_cities():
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
        if (d / "picture.passes.json").is_file():
            problems += [f"{city}/picture.passes.json: {p}" for p in ledger_problems(d / "picture.passes.json")]
        if (d / "picture.jpg").is_file():
            problems += _check_jpeg(d / "picture.jpg", f"{city}/picture.jpg")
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
            if hits:
                report["flagged"][rel] = hits
                problems.append(f"{rel}: provenance scan flagged {', '.join(sorted(hits))}")
    if not painted:
        problems.append("no city folders")
    entry = _read_json(sub / "ENTRY.json")
    if not isinstance(entry, dict):
        problems.append("ENTRY.json: missing or not a JSON object")
    else:
        problems += check_entry_sheet(entry, label)
        report["division"] = entry.get("division")
        if entry.get("division") == "studio" and not (sub / "STUDY.md").is_file():
            problems.append("studio entry: STUDY.md must list the study folder's sources")
    check = _read_json(sub / "check.json")
    if not isinstance(check, dict):
        problems.append("check.json: missing or not a JSON object (copy it from collect)")
    elif sorted(check) != sorted(painted) or any(v != "pass" for v in check.values()):
        problems.append("check.json: must list exactly the cities in the entry, each as \"pass\"")
    try:
        report["env"], env_problems = read_env((sub / "ENV.txt").read_text(encoding="utf-8"))
        problems += env_problems
    except (OSError, UnicodeDecodeError):
        problems.append("ENV.txt: missing or unreadable")
    report["ok"] = not problems
    return report


def _check_files(sub: Path) -> list[str]:
    """The structural rules, from the directory listing alone."""
    problems, total = [], 0
    cities = set(all_cities())
    for p in sorted(sub.rglob("*")):
        rel = p.relative_to(sub).as_posix()
        if p.is_symlink():
            problems.append(f"{rel}: links are not allowed")
            continue
        if p.is_dir():
            if p.name == "gen" or rel.split("/")[0] not in cities:
                problems.append(f"{rel}/: not an allowed folder")
            continue
        if not p.is_file():
            problems.append(f"{rel}: not a regular file")
            continue
        size = p.stat().st_size
        total += size
        parts = rel.split("/")
        name = parts[-1]
        if len(parts) == 1:
            limit = TOP_FILES.get(rel)
            if limit is None:
                problems.append(f"{rel}: not an allowed top-level file ({', '.join(TOP_FILES)})")
            elif size > limit:
                problems.append(f"{rel}: {size} bytes, over {limit}")
        elif parts[0] not in cities:
            problems.append(f"{rel}: {parts[0]!r} is not a city slug")
        elif name.endswith(".py") and _collectable(name):
            # the repo's own test run would import these from anywhere in the tree
            problems.append(f"{rel}: test_*.py, *_test.py and conftest.py names are not allowed")
        elif name.endswith(".py") and all(re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*(\.py)?", x) for x in parts[1:]):
            if size > PY_MAX:
                problems.append(f"{rel}: {size} bytes, over {PY_MAX}")
        elif len(parts) == 2 and name in CITY_FILES:
            if size > CITY_FILES[name]:
                problems.append(f"{rel}: {size} bytes, over {CITY_FILES[name]}")
        elif name in ("generations.json",):
            problems.append(f"{rel}: {ENHANCED_CLOSED}")
        else:
            problems.append(f"{rel}: not an allowed file (.py, {', '.join(CITY_FILES)})")
    if total > TOTAL_MAX:
        problems.append(f"entry is {total} bytes, over {TOTAL_MAX}")
    return problems


def _read_json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, UnicodeDecodeError):
        return None


SCALAR = (str, int, float, bool)


def ledger_problems(path: Path) -> list[str]:
    """What is wrong with a pass ledger's shape: the rerun replays its seeds and settings as
    command-line flags, so every field it reads must be the plain type it expects."""
    data = _read_json(path)
    if not isinstance(data, dict) or not isinstance(data.get("passes"), list) or not data["passes"]:
        return ["not a pass ledger (an object with a non-empty passes list)"]
    out = []
    if "picture_seed" in data and (not isinstance(data["picture_seed"], int) or isinstance(data["picture_seed"], bool)):
        out.append("picture_seed must be an integer")
    names = set()
    for i, p in enumerate(data["passes"]):
        if not isinstance(p, dict) or not isinstance(p.get("name"), str) \
                or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}", p["name"]):
            out.append(f"pass {i}: needs a name of letters, digits, '_', '.' or '-'")
            continue
        if p["name"] in names:
            out.append(f"pass {p['name']}: named twice")
        names.add(p["name"])
        if "seed" in p and (not isinstance(p["seed"], int) or isinstance(p["seed"], bool)):
            out.append(f"pass {p['name']}: seed must be an integer")
        if "digest" in p and not isinstance(p["digest"], str):
            out.append(f"pass {p['name']}: digest must be a string")
        params = p.get("params", {})
        if not isinstance(params, dict) or not all(
                isinstance(k, str) and re.fullmatch(r"[A-Za-z0-9_]{1,64}", k) and isinstance(v, SCALAR)
                for k, v in params.items()):
            out.append(f"pass {p['name']}: params must map plain names to numbers, strings or booleans")
    if not any(isinstance(p, dict) and "digest" in p for p in data["passes"]):
        out.append("no pass records a digest")
    return out


def _collectable(name: str) -> bool:
    low = name.lower()
    return low.startswith("test") or low.endswith("_test.py") or low == "conftest.py"


def _check_jpeg(path: Path, rel: str) -> list[str]:
    from PIL import Image
    try:
        with Image.open(path) as im:
            if im.format != "JPEG":
                return [f"{rel}: not a JPEG"]
            if max(im.size) > PREVIEW_EDGE or min(im.size) < 200:
                return [f"{rel}: {im.size[0]}x{im.size[1]}; the long edge must be at most {PREVIEW_EDGE}"]
    except (OSError, Image.DecompressionBombError):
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
    anything runs. Only a valid entry gets a sheet."""
    from PIL import Image, ImageDraw
    sub = Path(args.submission)
    report = validate_dir(sub)
    if not report["ok"]:
        print("not valid; no sheet")
        return 1
    cell, cols, pad = 320, 7, 24
    rows = max(1, -(-len(report["cities"]) // cols))
    out = Image.new("RGB", (cols * cell, rows * (cell + pad)), "white")
    draw = ImageDraw.Draw(out)
    for i, city in enumerate(report["cities"]):
        x, y = (i % cols) * cell, (i // cols) * (cell + pad)
        with Image.open(sub / city / "picture.jpg") as im:
            im = im.convert("RGB")
            im.thumbnail((cell - 8, cell - 8))
            out.paste(im, (x + (cell - im.width) // 2, y + (cell - im.height) // 2))
        draw.text((x + 6, y + cell + 4), city, fill="black")
    out.save(args.out, quality=85)
    print(f"{len(report['cities'])} pictures on {args.out}")
    return 0


def export(args) -> int:
    """Copy an accepted entry's previews into the flat layout judge_more.py reads:
    OUT/<label>/<city>.jpg. Run it after the rerun has passed and the entry is merged."""
    sub = Path(args.submission)
    report = validate_dir(sub)
    if not report["ok"]:
        print("not valid; nothing exported")
        return 1
    dest = Path(args.out) / report["label"]
    dest.mkdir(parents=True, exist_ok=True)
    for city in report["cities"]:
        shutil.copyfile(sub / city / "picture.jpg", dest / f"{city}.jpg")
    print(f"{len(report['cities'])} pictures in {dest}")
    return 0


# ---------------------------------------------------------------- rerun (CI sandbox)

def preview_difference(picture: Path, preview: Path) -> float | None:
    """Mean absolute difference (0-255) between the entrant's preview and a fresh preview of the
    rerun picture, or None if either will not open. JPEG bytes differ between Pillow builds; the
    pixels of the same picture at the same size differ by a level or two."""
    import io

    import numpy as np
    from PIL import Image
    try:
        with Image.open(picture) as im:
            fresh = Image.open(io.BytesIO(preview_bytes(im))).convert("RGB")
        with Image.open(preview) as pv:
            given = pv.convert("RGB")
    except (OSError, Image.DecompressionBombError):
        return None
    if fresh.size != given.size:
        return 255.0
    return float(np.abs(np.asarray(fresh, np.int16) - np.asarray(given, np.int16)).mean())


def rerun_city(d: Path, timeout: int) -> dict:
    """Replay one city's ledger in a fresh folder; the picture must match the recorded pixel
    hash, the ledger must match pass for pass, and the preview must show the rerun picture. The
    scan runs first and nothing flagged is executed."""
    import subprocess

    from atelier.method import passes, provenance
    script = d / "draw.py"
    inv = provenance.inventory(script)
    if inv["skipped"] or inv["unreadable"]:
        return {"verdict": "unverified", "detail": inv["skipped"] + inv["unreadable"]}
    for rel, data in inv["files"].items():
        if any(provenance.scan(data).values()) or dynamic_names(data):
            return {"verdict": "flagged", "detail": rel}
    recorded = json.loads((d / "picture.passes.json").read_text(encoding="utf-8"))
    want = (d / "pixels.sha256").read_text(encoding="utf-8").strip()
    out = {"verdict": None, "expected": want, "rerun": None, "returncode": None,
           "first_differing_pass": None, "preview_difference": None}
    with tempfile.TemporaryDirectory(prefix="calvino-rerun-") as tmp:
        for rel, data in inv["files"].items():
            target = Path(tmp) / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        cmd = [sys.executable, "-E", "-s", "draw.py", *passes.args_from_ledger(recorded), "--out", "picture.png"]
        try:
            proc = subprocess.run(cmd, cwd=tmp, timeout=timeout, capture_output=True, text=True)
            out["returncode"] = proc.returncode
            if proc.returncode:
                out["stderr"] = proc.stderr[-1000:]
        except subprocess.TimeoutExpired:
            out["returncode"] = "timeout"
        fresh_png = Path(tmp) / "picture.png"
        fresh_ledger = _read_json(Path(tmp) / "picture.passes.json")
        if fresh_png.is_file():
            out["rerun"] = provenance.pixel_hash(fresh_png)
            out["preview_difference"] = preview_difference(fresh_png, d / "picture.jpg")
        if isinstance(fresh_ledger, dict) and isinstance(fresh_ledger.get("passes"), list):
            out["first_differing_pass"] = passes.first_difference(recorded, fresh_ledger)
        else:
            out["first_differing_pass"] = "(no ledger written on rerun)"
    if out["returncode"] != 0:
        out["verdict"] = "rerun failed"
    elif out["rerun"] != want or out["first_differing_pass"] is not None:
        out["verdict"] = "mismatch"
    elif out["preview_difference"] is None or out["preview_difference"] > PREVIEW_TOLERANCE:
        out["verdict"] = "preview differs"
    else:
        out["verdict"] = "pass"
    return out


def rerun(args) -> int:
    sub = Path(args.submission)
    log = sys.stderr if args.json == "-" else sys.stdout
    report = validate_dir(sub)
    if not report["ok"]:
        _emit({"label": report["label"], "ok": False, "problems": report["problems"]}, args.json)
        print("not valid; nothing was run", file=log)
        return 1
    cities = report["cities"]
    if args.cities is not None:
        only = [c.strip() for c in args.cities.split(",") if c.strip()]
        unknown = sorted(set(only) - set(cities))
        if not only or unknown:
            print(f"--cities must name cities in this entry; unknown: {unknown}", file=log)
            return 1
        cities = [c for c in cities if c in only]
    results = {}
    for city in cities:
        results[city] = rerun_city(sub / city, args.timeout)
        print(f"  {city}: {results[city]['verdict']}", file=log)
    passed = sum(r["verdict"] == "pass" for r in results.values())
    _emit({"label": report["label"], "ok": passed == len(results), "passed": passed,
           "cities": results}, args.json)
    print(f"{report['label']}: {passed}/{len(results)} cities reproduced", file=log)
    return 0 if passed == len(results) else 1


RERUN_KEYS = {"verdict": str, "expected": str, "rerun": (str, type(None)),
              "returncode": (int, str, type(None)), "first_differing_pass": (str, type(None)),
              "preview_difference": (float, int, type(None)), "stderr": str, "detail": (str, list)}
VERDICTS = ("pass", "mismatch", "rerun failed", "preview differs", "flagged", "unverified")


def _require(condition) -> None:
    if not condition:  # an explicit check: assert statements vanish under python -O
        raise ValueError("not a rerun report")


def clean_report(args) -> int:
    """Host side of the sandbox: read the container's stdout (size-capped by the workflow), check
    it is the report shape and nothing else, and write a fresh copy. The sandbox gets no writable
    host folder, so this is the only thing that leaves it."""
    raw = Path(args.raw).read_bytes()[:2_000_000]
    try:
        data = json.loads(raw.decode("utf-8"))
        _require(isinstance(data, dict) and isinstance(data.get("label"), str))
        _require(LABEL_RE.fullmatch(data["label"]) and isinstance(data.get("ok"), bool))
        cities = data.get("cities", {})
        _require(isinstance(cities, dict) and set(cities) <= set(all_cities()))
        clean = {"label": data["label"], "ok": data["ok"], "cities": {}}
        if isinstance(data.get("passed"), int):
            clean["passed"] = data["passed"]
        if isinstance(data.get("problems"), list):
            clean["problems"] = [str(p)[:500] for p in data["problems"][:200]]
        for city, r in cities.items():
            _require(isinstance(r, dict) and r.get("verdict") in VERDICTS)
            clean["cities"][city] = {k: (v[:1000] if isinstance(v, str) else v)
                                     for k, v in r.items()
                                     if k in RERUN_KEYS and isinstance(v, RERUN_KEYS[k])
                                     and (not isinstance(v, list) or all(isinstance(x, str) for x in v))}
        if data["ok"]:
            _require(clean["cities"] and all(r["verdict"] == "pass" for r in clean["cities"].values()))
    except (ValueError, UnicodeDecodeError, TypeError, KeyError):
        Path(args.out).write_text(json.dumps({"ok": False, "problems": ["the sandbox's report was not "
                                  "a rerun report"]}) + "\n", encoding="utf-8")
        print("the sandbox's report was not a rerun report")
        return 1
    Path(args.out).write_text(json.dumps(clean, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"{clean['label']}: {'all cities reproduced' if clean['ok'] else 'NOT reproduced'}")
    return 0 if clean["ok"] else 1


def _emit(report: dict, path: str | None) -> None:
    text = json.dumps(report, indent=1, sort_keys=True) + "\n"
    if path == "-":
        sys.stdout.write(text)
    elif path:
        Path(path).write_text(text, encoding="utf-8")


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
    e = sub.add_parser("export")
    e.add_argument("submission")
    e.add_argument("--out", required=True, help="a judging folder's entries/; writes <label>/<city>.jpg")
    c = sub.add_parser("clean-report")
    c.add_argument("raw")
    c.add_argument("--out", required=True)
    r = sub.add_parser("rerun")
    r.add_argument("submission")
    r.add_argument("--json", help="a path, or - for standard output")
    r.add_argument("--cities")
    r.add_argument("--timeout", type=int, default=900)
    args = ap.parse_args(argv)
    return {"pack": pack, "validate": validate, "sheet": sheet, "export": export,
            "clean-report": clean_report, "rerun": rerun}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())

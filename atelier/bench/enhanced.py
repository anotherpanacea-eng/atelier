"""CalvinoBench, enhanced division: code painters who may also call an image generator.

    python -m atelier.bench.enhanced check ENTRY_DIR [--city zoe ...] [--json OUT]
    python -m atelier.bench.enhanced sheet OUT.jpg --entry opus-e2=DIR --entry opus-e3=DIR [--city ...]
    python -m atelier.bench.enhanced exhibition OUT.jpg --enhanced opus-e3=DIR --pure fable=DIR [...]
    python -m atelier.bench.enhanced tally VOTES.json KEY.json

Every enhanced city folder holds the usual ``draw.py``, ``picture.png`` and ``picture.passes.json``
plus ``generations.json`` (the class and one record per generator call) and the generated files it
names under ``gen/``. The classes:

- **E1 look**: generated guides sit in the painter's folder; no script reads them.
- **E2 underpaint**: the script reads generated images and paints over them.
- **E3 finish**: the script paints a layer, a generator finishes it, and the script's last pass
  places the logged output. The layer sent is kept as ``gen/layer.png``.

``check`` proves what it can. Every file a call logged is present with its logged hash; names stay
under ``gen/`` and appear once. Every ``.py`` file in the folder is scanned: E1 may flag nothing,
E2 and E3 only image reads. The script reruns in a clean temporary folder holding its ``.py`` files
and the files of calls marked used (E1: none), and must match pixel for pixel and pass for pass.
For E3 the layer reruns without the layer or the generator's output in the folder, must equal the
file that was sent, and must differ from the finished picture. It cannot prove a generator made a
logged file, or that the log is complete; calls it skipped are listed in the report.

The pure ``calvino check`` refuses a city folder holding ``generations.json`` or ``gen/``, so no
enhanced picture reaches the pure board. ``sheet`` takes enhanced entries only; ``exhibition``
writes, beside its key, a ``.division.json`` naming it an exhibition, and ``calvino elo`` and
``tally`` refuse a key whose sidecar says so. Rules in docs/calvinobench/enhanced/README.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath

from atelier.bench import calvino
from atelier.method import passes, provenance

CLASSES = ("E1", "E2", "E3")
LOG = "generations.json"
LAYER = "gen/layer.png"
ALLOWED = {"E1": set(), "E2": {"image_reads", "reader_imports"},
           "E3": {"image_reads", "reader_imports"}}
_HEX = re.compile(r"[0-9a-f]{64}")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _gen_name(name) -> str:
    """A logged file name: a plain relative path under gen/, or ValueError."""
    p = PurePosixPath(str(name))
    if p.is_absolute() or ".." in p.parts or len(p.parts) < 2 or p.parts[0] != "gen" or "\\" in str(name):
        raise ValueError(f"logged file {name!r} is not a plain path under gen/")
    return p.as_posix()


def read_log(city: Path) -> dict:
    """The city's log, checked for shape: a class, and at least one call; every call that is used
    names its output under gen/ with a real sha256."""
    log = json.loads((city / LOG).read_text(encoding="utf-8"))
    if not isinstance(log, dict):
        raise ValueError(f"{city.name}: {LOG} must be an object")
    if log.get("class") not in CLASSES:
        raise ValueError(f"{city.name}: class must be one of {', '.join(CLASSES)}")
    gens = log.get("generations")
    if not isinstance(gens, list) or not gens or not all(isinstance(g, dict) for g in gens):
        raise ValueError(f"{city.name}: no generator calls logged")
    if not any(g.get("used", True) is not False for g in gens):
        raise ValueError(f"{city.name}: no logged call is marked used")
    return log


def logged_files(log: dict) -> tuple[dict[str, str], dict[str, str], list[str]]:
    """(used, unused, skipped): files of calls marked used, files of unused calls that are still
    kept, and a line for each call or file the check cannot look at. Raises ValueError on a used
    call without an output, a bad hash or name, or a name logged twice."""
    used, unused, skipped, seen = {}, {}, [], set()

    def add(target, name, sha, where):
        name = _gen_name(name)
        if not isinstance(sha, str) or not _HEX.fullmatch(sha):
            raise ValueError(f"{where}: {name} has no sha256")
        if name in seen:
            raise ValueError(f"{name} is logged twice")
        seen.add(name)
        target[name] = sha

    for n, g in enumerate(log["generations"], 1):
        where = f"call {n} ({g.get('tag') or 'untagged'})"
        is_used = g.get("used", True) is not False
        out = g.get("output")
        target = used if is_used else unused
        if not isinstance(out, dict) or not out.get("file"):
            if is_used:
                raise ValueError(f"{where}: a used call needs an output file")
            skipped.append(f"{where}: unused, no output")
        elif out.get("missing"):
            if is_used:
                raise ValueError(f"{where}: a used call's output is marked missing")
            skipped.append(f"{where}: unused, {out['file']} not kept")
        else:
            add(target, out["file"], out.get("sha256"), where)
        for i in g.get("inputs") or []:
            if isinstance(i, dict) and i.get("kept_as"):
                add(target, i["kept_as"], i.get("sha256"), where)
    return used, unused, skipped


def _scan(city: Path, allowed: set) -> list[str]:
    """Flags from every .py file in the folder that the class does not allow."""
    inv = provenance.inventory(city / "draw.py")
    problems = list(inv["unreadable"]) + list(inv["skipped"])
    for rel in inv["order"]:
        if rel not in inv["files"]:
            continue
        try:
            hits = provenance.scan(inv["files"][rel])
        except (SyntaxError, UnicodeDecodeError, ValueError) as err:
            problems.append(f"{rel}: {type(err).__name__}")
            continue
        for kind, items in hits.items():
            if kind not in allowed:
                problems += [f"{rel}:{h} ({kind})" for h in items]
    return problems


def _rerun(city: Path, files, args, out_name: str, timeout: int):
    """Run draw.py in a clean folder with the .py files and ``files``; return (pixel hash,
    ledger, error). The folder is removed afterwards."""
    inv = provenance.inventory(city / "draw.py")
    with tempfile.TemporaryDirectory(prefix="enhanced-") as tmp:
        tmp = Path(tmp)
        for rel, data in inv["files"].items():
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_bytes(data)
        for name in files:
            (tmp / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(city / name, tmp / name)
        try:
            proc = subprocess.run([sys.executable, "-E", "-s", "draw.py", "--out", out_name, *args],
                                  cwd=tmp, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return None, None, f"no result after {timeout} s"
        out = tmp / out_name
        if proc.returncode or not out.is_file():
            return None, None, (proc.stderr.strip().splitlines() or ["no picture written"])[-1]
        led = passes.ledger_path(out)
        ledger = json.loads(led.read_text(encoding="utf-8")) if led.is_file() else None
        return provenance.pixel_hash(out), ledger, None


def _ledger(city: Path) -> Path | None:
    for p in (passes.ledger_path(city / "picture.png"), city / "picture.png.passes.json"):
        if p.is_file():
            return p
    return None


def check_city(city: Path, timeout: int = 900) -> dict:
    report = {"verdict": "pass", "problems": [], "skipped": []}

    def fail(verdict, *problems):
        report["verdict"] = verdict
        report["problems"] += [str(p) for p in problems]
        return report

    if not (city / "draw.py").is_file() or not (city / "picture.png").is_file():
        return fail("missing")
    try:
        log = read_log(city)
        used, unused, report["skipped"] = logged_files(log)
    except (OSError, ValueError, KeyError, TypeError) as e:
        return fail("no log", e)
    cls = log["class"]
    report["class"] = cls
    report["generations"] = len(log["generations"])
    for name, sha in {**used, **unused}.items():
        p = city / name
        if not p.is_file():
            report["problems"].append(f"missing {name}")
        elif _sha(p) != sha:
            report["problems"].append(f"{name} does not match its logged sha256")
    if report["problems"]:
        return fail("log mismatch")
    flags = _scan(city, ALLOWED[cls])
    if flags:
        return fail("E1 script reads an image" if cls == "E1" else "flagged", *flags)
    led_path = _ledger(city)
    if led_path is None:
        return fail("no ledger")
    try:
        recorded = json.loads(led_path.read_text(encoding="utf-8"))
        args = passes.args_from_ledger(recorded)
    except (OSError, ValueError, KeyError, TypeError) as e:
        return fail("no ledger", e)
    original = provenance.pixel_hash(city / "picture.png")
    if original is None:
        return fail("mismatch", "picture.png does not decode")
    given = {} if cls == "E1" else used        # E1: the guides stay out of the rerun
    pixels, fresh, err = _rerun(city, given, args, "picture.png", timeout)
    if err:
        return fail("rerun failed", err)
    if pixels != original:
        return fail("mismatch")
    diff = passes.first_difference(recorded, fresh) if fresh else "(no ledger written on rerun)"
    if diff is not None:
        return fail("mismatch", f"ledger differs from {diff}")
    if cls == "E3":
        through = log.get("layer_through")
        layer = city / LAYER
        if not through or not layer.is_file():
            return fail("E3 layer not kept")
        sent = {i.get("sha256") for g in log["generations"] if g.get("used", True) is not False
                for i in g.get("inputs") or [] if isinstance(i, dict)}
        layer_sha = _sha(layer)
        if layer_sha not in sent:
            return fail("E3 layer was not sent to the generator")
        # the layer must come from code alone: no layer, and nothing the layer was sent to
        fed = {g["output"]["file"] for g in log["generations"]
               if any(isinstance(i, dict) and i.get("sha256") == layer_sha for i in g.get("inputs") or [])
               and isinstance(g.get("output"), dict) and g["output"].get("file")}
        clean = {n: s for n, s in used.items() if n != LAYER and n not in fed}
        lay, _, err = _rerun(city, clean, args + ["--through", through], "layer.png", timeout)
        if err:
            return fail("E3 layer mismatch", err)
        want = provenance.pixel_hash(layer)
        if lay is None or want is None or lay != want:
            return fail("E3 layer mismatch")
        if want == original:
            return fail("E3 finish not placed", "the picture equals the layer")
    return report


def check_entry(entry: Path, only=None, timeout=900) -> dict:
    out = {}
    for _, slug in calvino.cities():
        if only and slug not in only:
            continue
        d = entry / slug
        if d.is_dir():
            out[slug] = check_city(d, timeout)
        elif only:
            out[slug] = {"verdict": "missing", "problems": [], "skipped": []}
    return out


def is_enhanced(city: Path) -> bool:
    """A city folder that belongs to the enhanced division: it holds a log or generated files."""
    return (city / LOG).exists() or (city / "gen").exists()


def _named(pairs, flag) -> dict[str, str]:
    out = {}
    for e in pairs:
        if "=" not in e:
            raise SystemExit(f"{flag} takes NAME=DIR, not {e!r}")
        name, d = e.split("=", 1)
        if name in out:
            raise SystemExit(f"{flag}: the name {name!r} is given twice")
        out[name] = d
    return out


def _gate(dirs: dict[str, str], only, enhanced: bool):
    """Every picture the sheet will use must be on the right side of the line: enhanced cities
    carry a readable log, pure ones carry none."""
    for name, d in dirs.items():
        cities = [slug for _, slug in calvino.cities() if not only or slug in only]
        used = [Path(d) / slug for slug in cities if calvino._picture(Path(d) / slug)]
        if not used:
            raise SystemExit(f"{name}: no pictures")
        for c in used:
            if enhanced:
                try:
                    read_log(c)
                except (OSError, ValueError, KeyError, TypeError) as e:
                    raise SystemExit(f"{name}/{c.name}: an enhanced picture needs a readable {LOG} ({e})")
            elif is_enhanced(c):
                raise SystemExit(f"{name}/{c.name}: a pure entry holds {LOG} or gen/")


def _write_sheet(rows, out: Path, width: int, extra: dict):
    calvino.labelled_sheet(rows, width=width).save(out, quality=90)
    key = {slug: {letter: name for letter, name, _ in r} for slug, r in rows}
    out.with_suffix(".key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    # which board these votes belong to: calvino elo and tally refuse an exhibition
    out.with_suffix(".division.json").write_text(json.dumps(extra, indent=1), encoding="utf-8")


def tally(votes: dict, key: dict, by_city: bool = False) -> dict:
    """Wins, losses and ties per arm, from a judging page's votes and key (walls of two picture
    ids, pictures naming their arm) or from a sheet's votes and key. Exhibition walls are counted
    apart from enhanced ones; ``by_city`` splits each arm by city."""
    votes = votes.get("votes", votes)
    out = {}
    if "walls" in key:
        for wall, pick in votes.items():
            w = key["walls"][wall]
            board = w.get("board", "enhanced")
            pics = [key["pics"][w[s]] for s in ("A", "B")]
            a, b = (f"{p['city']}/{p['arm']}" if by_city else p["arm"] for p in pics)
            rows = out.setdefault(board, {})
            for arm in (a, b):
                rows.setdefault(arm, {"won": 0, "lost": 0, "tied": 0})
            if pick == "tie":
                rows[a]["tied"] += 1
                rows[b]["tied"] += 1
            elif pick in ("A", "B"):
                win, lose = (a, b) if pick == "A" else (b, a)
                rows[win]["won"] += 1
                rows[lose]["lost"] += 1
            else:
                raise ValueError(f"{wall}: vote must be A, B or tie, not {pick!r}")
        return out
    return {"sheet": calvino.tally(votes, key)}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="enhanced", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("entry", type=Path)
    c.add_argument("--city", action="append")
    c.add_argument("--json", type=Path)
    c.add_argument("--timeout", type=int, default=900)
    t = sub.add_parser("tally")
    t.add_argument("votes", type=Path)
    t.add_argument("key", type=Path)
    t.add_argument("--by-city", action="store_true")
    for name in ("sheet", "exhibition"):
        s = sub.add_parser(name)
        s.add_argument("out", type=Path)
        s.add_argument("--city", action="append")
        s.add_argument("--seed", type=int, default=0)
        s.add_argument("--width", type=int, default=2000)
        if name == "sheet":
            s.add_argument("--entry", action="append", required=True, metavar="NAME=DIR")
        else:
            s.add_argument("--enhanced", action="append", required=True, metavar="NAME=DIR")
            s.add_argument("--pure", action="append", required=True, metavar="NAME=DIR")
    a = ap.parse_args(argv)
    if a.cmd == "check":
        known = {slug for _, slug in calvino.cities()}
        res = check_entry(a.entry, a.city, a.timeout)
        for slug in a.city or []:
            if slug not in known:
                res[slug] = {"verdict": "missing", "problems": ["not a CalvinoBench city"], "skipped": []}
        for slug, r in res.items():
            extra = f" ({r['class']}, {r['generations']} calls)" if "class" in r else ""
            lines = r["problems"] + [f"skipped {x}" for x in r.get("skipped", [])]
            print(f"{slug}: {r['verdict']}{extra}" + "".join(f"\n  {p}" for p in lines))
        if a.json:
            a.json.write_text(json.dumps(res, indent=1), encoding="utf-8")
        passed = sum(r["verdict"] == "pass" for r in res.values())
        print(f"{passed}/{len(res)} pass")
        return 0 if res and passed == len(res) else 1
    if a.cmd == "tally":
        votes = json.loads(a.votes.read_text(encoding="utf-8"))
        key = json.loads(a.key.read_text(encoding="utf-8"))
        print(json.dumps(tally(votes, key, a.by_city), indent=1))
        return 0
    if a.cmd == "sheet":
        entries = _named(a.entry, "--entry")
        _gate(entries, a.city, enhanced=True)
        extra = {"division": "enhanced"}
    else:
        enh = _named(a.enhanced, "--enhanced")
        pure = _named(a.pure, "--pure")
        if set(enh) & set(pure):
            raise SystemExit("an enhanced and a pure entry share a name")
        _gate(enh, a.city, enhanced=True)
        _gate(pure, a.city, enhanced=False)
        entries = {**enh, **pure}
        extra = {"division": "exhibition", "enhanced": sorted(enh), "pure": sorted(pure)}
    rows = calvino.blind_rows(entries, a.city, a.seed)
    if not rows:
        raise SystemExit("no city has pictures from two or more entrants")
    _write_sheet(rows, a.out, a.width, extra)
    print(f"{a.out}; key in {a.out.with_suffix('.key.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

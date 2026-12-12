"""CalvinoBench, enhanced division: code painters who may also call an image generator.

    python -m atelier.bench.enhanced check ENTRY_DIR [--city zoe ...] [--json OUT]
    python -m atelier.bench.enhanced sheet OUT.jpg --entry opus-e2=DIR --entry opus-e3=DIR [--city ...]
    python -m atelier.bench.enhanced exhibition OUT.jpg --enhanced opus-e3=DIR --pure fable=DIR [...]

Every enhanced city folder holds the usual ``draw.py``, ``picture.png`` and ``picture.passes.json``
plus ``generations.json`` (the class and one record per generator call) and the generated files it
names under ``gen/``. The classes:

- **E1 look**: generated guides sit in the painter's folder; the script never reads them.
- **E2 underpaint**: the script reads generated images and paints over them.
- **E3 finish**: the script paints a layer, a generator finishes it, and the script's last pass
  places the logged output. The layer sent is kept as ``gen/layer.png``.

``check`` proves what it can: every logged file is present with its logged hash, the script
reruns pixel for pixel in a clean folder holding only its ``.py`` files and the logged files, an
E1 script reads no image, and an E3 layer sent to the generator is what the script paints up to
its finish pass. It cannot prove a generator made a logged file, or that the log is complete.

Enhanced pictures never pass the pure division's check (their scripts read images), and the
sheets here keep the division apart: ``sheet`` takes enhanced entries only, and ``exhibition``
writes, beside its key, a ``.division.json`` naming it an exhibition so its votes stay off the
pure board. Rules in
docs/calvinobench/enhanced/README.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from atelier.bench import calvino
from atelier.method import provenance

CLASSES = ("E1", "E2", "E3")
LOG = "generations.json"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_log(city: Path) -> dict:
    log = json.loads((city / LOG).read_text(encoding="utf-8"))
    if log.get("class") not in CLASSES:
        raise ValueError(f"{city.name}: class must be one of {', '.join(CLASSES)}")
    if not log.get("generations"):
        raise ValueError(f"{city.name}: no generator calls logged")
    return log


def logged_files(log: dict) -> dict[str, str]:
    """Every file the log names under gen/, with its sha256: outputs, and inputs kept in gen/."""
    files = {}
    for g in log["generations"]:
        out = g["output"]
        if g.get("used") is False and out.get("missing"):
            continue   # an unused call whose file is gone: its hash stays in the log
        files[out["file"]] = out["sha256"]
        for i in g.get("inputs", []):
            if i.get("kept_as"):
                files[i["kept_as"]] = i["sha256"]
    return files


def _rerun(city: Path, files: dict[str, str], args, out_name: str, timeout: int) -> Path | None:
    tmp = Path(tempfile.mkdtemp(prefix="enhanced-"))
    for py in city.glob("*.py"):
        shutil.copy2(py, tmp / py.name)
    for name in files:
        (tmp / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(city / name, tmp / name)
    proc = subprocess.run([sys.executable, "-E", "-s", "draw.py", "--out", out_name, *args],
                          cwd=tmp, capture_output=True, text=True, timeout=timeout)
    return tmp / out_name if proc.returncode == 0 and (tmp / out_name).is_file() else None


def check_city(city: Path, timeout: int = 900) -> dict:
    report = {"verdict": "pass", "problems": []}
    try:
        log = read_log(city)
    except (OSError, ValueError, KeyError) as e:
        return {"verdict": "no log", "problems": [str(e)]}
    report["class"] = log["class"]
    report["generations"] = len(log["generations"])
    files = logged_files(log)
    for name, sha in files.items():
        p = city / name
        if not p.is_file():
            report["problems"].append(f"missing {name}")
        elif _sha(p) != sha:
            report["problems"].append(f"{name} does not match its logged sha256")
    if report["problems"]:
        report["verdict"] = "log mismatch"
        return report
    if log["class"] == "E1":
        reads = provenance.scan((city / "draw.py").read_bytes())["image_reads"]
        if reads:
            report["verdict"] = "E1 script reads an image"
            report["problems"] += reads
            return report
    ledger = json.loads((city / "picture.passes.json").read_text(encoding="utf-8"))
    args = ["--seed", str(ledger["picture_seed"])]
    for p in ledger["passes"]:
        if "seed" in p:
            args += ["--seed", f"{p['name']}={p['seed']}"]
        for k, v in (p.get("params") or {}).items():
            args += ["--set", f"{p['name']}.{k}={v}"]
    out = _rerun(city, files, args, "picture.png", timeout)
    if out is None:
        report["verdict"] = "rerun failed"
        return report
    if provenance.pixel_hash(out) != provenance.pixel_hash(city / "picture.png"):
        report["verdict"] = "mismatch"
        return report
    if log["class"] == "E3":
        through = log.get("layer_through")
        layer = city / "gen" / "layer.png"
        if not through or not layer.is_file():
            report["verdict"] = "E3 layer not kept"
            return report
        sent = {i["sha256"] for g in log["generations"] for i in g.get("inputs", [])}
        if _sha(layer) not in sent:
            report["verdict"] = "E3 layer was not sent to the generator"
            return report
        lay = _rerun(city, files, args + ["--through", through], "layer.png", timeout)
        if lay is None or provenance.pixel_hash(lay) != provenance.pixel_hash(layer):
            report["verdict"] = "E3 layer mismatch"
    return report


def check_entry(entry: Path, only=None, timeout=900) -> dict:
    out = {}
    for _, slug in calvino.cities():
        if only and slug not in only:
            continue
        d = entry / slug
        if d.is_dir():
            out[slug] = check_city(d, timeout)
    return out


def _enhanced(dirs: dict[str, str]):
    for name, d in dirs.items():
        cities = [c for c in Path(d).iterdir() if c.is_dir() and (c / "picture.png").is_file()]
        if not cities or any(not (c / LOG).is_file() for c in cities):
            raise SystemExit(f"{name}: every city in an enhanced entry needs {LOG}")


def _write_sheet(rows, out: Path, width: int, extra: dict):
    calvino.labelled_sheet(rows, width=width).save(out, quality=90)
    key = {slug: {letter: name for letter, name, _ in r} for slug, r in rows}
    out.with_suffix(".key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    # which board these votes belong to: never the pure one
    out.with_suffix(".division.json").write_text(json.dumps(extra, indent=1), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="enhanced", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("entry", type=Path)
    c.add_argument("--city", action="append")
    c.add_argument("--json", type=Path)
    c.add_argument("--timeout", type=int, default=900)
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
        res = check_entry(a.entry, a.city, a.timeout)
        for slug, r in res.items():
            extra = f" ({r['class']}, {r['generations']} calls)" if "class" in r else ""
            print(f"{slug}: {r['verdict']}{extra}" + "".join(f"\n  {p}" for p in r["problems"]))
        if a.json:
            a.json.write_text(json.dumps(res, indent=1), encoding="utf-8")
        passed = sum(r["verdict"] == "pass" for r in res.values())
        print(f"{passed}/{len(res)} pass")
        return 0 if res and passed == len(res) else 1
    if a.cmd == "sheet":
        entries = dict(e.split("=", 1) for e in a.entry)
        _enhanced(entries)
        extra = {"division": "enhanced"}
    else:
        enh = dict(e.split("=", 1) for e in a.enhanced)
        pure = dict(e.split("=", 1) for e in a.pure)
        _enhanced(enh)
        if set(enh) & set(pure):
            raise SystemExit("an enhanced and a pure entry share a name")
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

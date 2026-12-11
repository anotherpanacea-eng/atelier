"""Read a painter's pass ledger: show the states, branch one pass, check that passes stay apart.

    python -m atelier.method.passes states draw.py --out DIR
    python -m atelier.method.passes branch draw.py --vary glaze --seeds 3 4 5 --out DIR
    python -m atelier.method.passes branch draw.py --vary glaze --set strength=0.4,0.7 --out DIR
    python -m atelier.method.passes branch draw.py --vary glaze --painter ../b/ --out DIR
    python -m atelier.method.passes check draw.py [--medium MEDIUM.md] [--json report.json]

See ``docs/specs/medium-passes.md``. These tools run the painter's script with flags and read the
ledger it writes; they never draw into a picture, and the script imports nothing from atelier.

The script convention, in short: ``--out PATH`` writes the picture and, beside it, the ledger
``PATH`` with its suffix replaced by ``.passes.json``; ``--seed N`` sets the picture seed,
``--seed NAME=N`` one pass's seed; ``--set NAME.key=value`` one pass's setting; ``--through NAME``
stops after that pass. The ledger is JSON::

    {"picture_seed": 7,
     "passes": [{"name": "plan", "seed": 11},
                {"name": "paper", "digest": "..."},
                {"name": "glaze", "seed": 12, "params": {"strength": 0.7}, "digest": "..."}]}

An entry with both a seed and a digest is a pass. The plan has a seed and no digest (it is never
drawn); a ground or paper may have a digest and no seed. A digest is the painter's short hash of
the surface after that entry.
"""
from __future__ import annotations

import argparse
import ast
import json
import random
import re
import secrets
import subprocess
import sys
from pathlib import Path

from atelier.method import sheet as sheet_mod

TIMEOUT = 3600


# ---------------------------------------------------------------- running the script
def ledger_path(out) -> Path:
    return Path(out).with_suffix(".passes.json")


def run(script, out, args=(), timeout=TIMEOUT) -> dict:
    """Run ``script --out OUT args`` in the script's folder and return its ledger."""
    script, out = Path(script).absolute(), Path(out).absolute()
    out.parent.mkdir(parents=True, exist_ok=True)
    led = ledger_path(out)
    out.unlink(missing_ok=True)
    led.unlink(missing_ok=True)
    proc = subprocess.run([sys.executable, "-E", "-s", script.name, "--out", str(out), *args],
                          cwd=script.parent, capture_output=True, text=True, timeout=timeout)
    if proc.returncode:
        raise RuntimeError(f"{script.name} {' '.join(args)} failed:\n{proc.stderr[-2000:]}")
    if not out.is_file():
        raise RuntimeError(f"{script.name} wrote no picture at {out.name}")
    if not led.is_file():
        raise RuntimeError(f"{script.name} wrote no ledger at {led.name}")
    return json.loads(led.read_text(encoding="utf-8"))


def passes_of(ledger) -> list[dict]:
    """The entries that are passes: they have both a seed and a digest."""
    return [p for p in ledger["passes"] if "seed" in p and "digest" in p]


def digests(ledger) -> list[tuple[str, str | None]]:
    return [(p["name"], p.get("digest")) for p in ledger["passes"]]


def first_difference(a, b):
    """Name of the first ledger entry whose digest differs between two ledgers, or None."""
    for (na, da), (nb, db) in zip(digests(a), digests(b)):
        if na != nb or da != db:
            return na
    if len(a["passes"]) != len(b["passes"]):
        return "(different number of passes)"
    return None


def args_from_ledger(ledger) -> list[str]:
    """Flags that replay a ledger: the picture seed, every recorded seed and every setting."""
    args = []
    if "picture_seed" in ledger:
        args += ["--seed", str(ledger["picture_seed"])]
    for p in ledger["passes"]:
        if "seed" in p:
            args += ["--seed", f"{p['name']}={p['seed']}"]
        for key, value in (p.get("params") or {}).items():
            args += ["--set", f"{p['name']}.{key}={value}"]
    return args


def _upstream(base, other, name) -> bool:
    """True if every entry before ``name`` has the same digest in both ledgers."""
    for (na, da), (nb, db) in zip(digests(base), digests(other)):
        if na != nb:
            return False
        if na == name:
            return True
        if da != db:
            return False
    return False


# ---------------------------------------------------------------- states
def states(script, out_dir, args=(), timeout=TIMEOUT) -> dict:
    """One picture after each pass, and a text-free strip of them in order."""
    out_dir = Path(out_dir)
    full = run(script, out_dir / "full.png", args, timeout)
    names = [p["name"] for p in passes_of(full)]
    images = []
    for i, name in enumerate(names, 1):
        path = out_dir / f"state-{i:02d}-{name}.png"
        if i == len(names):
            run(script, path, args, timeout)
        else:
            run(script, path, [*args, "--through", name], timeout)
        images.append(path)
    strip = out_dir / "states.jpg"
    if images:
        sheet_mod.contact_sheet([images]).save(strip, quality=90)
    return {"passes": names, "states": [p.name for p in images], "strip": strip.name}


# ---------------------------------------------------------------- branch
def _variants(name, seeds, settings):
    variants = [["--seed", f"{name}={s}"] for s in seeds or ()]
    for setting in settings or ():
        key, _, values = setting.partition("=")
        key = key.removeprefix(f"{name}.")
        if not key or not values:
            raise ValueError(f"--set wants key=v1,v2: {setting}")
        variants += [["--set", f"{name}.{key}={v}"] for v in values.split(",")]
    if not variants:
        raise ValueError("give --seeds or --set")
    return variants


def _painter_script(path, script):
    """A painter's copy: a script file, or a folder holding a script of the base script's name."""
    path = Path(path)
    return path / Path(script).name if path.is_dir() else path


def branch(script, name, out_dir, seeds=(), settings=(), args=(), crops=3, crop_seed=None,
           timeout=TIMEOUT, painters=()) -> dict:
    """Run the script once per seed or setting of the pass ``name``, keeping everything else, and
    report whether every entry before ``name`` matched the base run.

    ``painters`` are other painters' copies of the script, each with its own version of the pass
    (and of any pass after it). Each runs with the same flags; its ledger must match the base up to
    ``name``, so the top passes sit over one identical underpainting. With painters the sheet is
    shuffled by the crop seed and the key goes to ``KEY.json``, not to the report, so the owner
    judges before learning which painter made which."""
    out_dir = Path(out_dir)
    base = run(script, out_dir / "base.png", args, timeout)
    if name not in [p["name"] for p in passes_of(base)]:
        raise ValueError(f"{name} is not a pass in the ledger")
    jobs = [(script, [*args, *extra], extra) for extra in
            (_variants(name, seeds, settings) if (seeds or settings or not painters) else [])]
    jobs += [(_painter_script(p, script), list(args), None) for p in painters]
    report = {"pass": name, "base": "base.png", "branches": []}
    images, key = [out_dir / "base.png"], {"base.png": {"script": str(Path(script))}}
    for i, (who, flags, extra) in enumerate(jobs, 1):
        path = out_dir / f"branch-{i:02d}.png"
        led = run(who, path, flags, timeout)
        entry = {"image": path.name, "upstream_unchanged": _upstream(base, led, name),
                 "has_pass": name in [p["name"] for p in passes_of(led)]}
        if extra is None:
            key[path.name] = {"script": str(who)}
        else:
            entry["flags"] = extra
            key[path.name] = {"script": str(Path(script)), "flags": extra}
        report["branches"].append(entry)
        images.append(path)
    if painters or crops:
        crop_seed = secrets.randbelow(10**9) if crop_seed is None else crop_seed
    if painters:
        order = list(images)
        random.Random(crop_seed).shuffle(order)
        images = order
        key = {"crop_seed": crop_seed, "sheet_order": [p.name for p in order], "images": key}
        (out_dir / "KEY.json").write_text(json.dumps(key, indent=2) + "\n", encoding="utf-8")
        report["key"] = "KEY.json"
    elif crops:
        report["crop_seed"] = crop_seed
    rows = [images]
    if crops:
        rows += sheet_mod.crop_rows(images, sheet_mod.crop_windows(crops, crop_seed))
    sheet_mod.contact_sheet(rows).save(out_dir / "branches.jpg", quality=90)
    report["sheet"] = "branches.jpg"
    report["all_upstream_unchanged"] = all(
        b["upstream_unchanged"] and b["has_pass"] for b in report["branches"])
    return report


# ---------------------------------------------------------------- settings against the medium
def pass_settings(source) -> dict[str, list[str]]:
    """Settings each pass exposes, read from the script: the parameters with a default value of
    each function named in ``PASSES``. The surface, the plan and the generator come first and
    take no default, so a script that keeps the plan or the generator elsewhere still reads right."""
    tree = ast.parse(source)
    functions = {n.name: n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    found = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "PASSES" for t in node.targets)):
            continue
        if not isinstance(node.value, (ast.List, ast.Tuple)):
            continue
        for item in node.value.elts:
            if (isinstance(item, ast.Tuple) and len(item.elts) == 2
                    and isinstance(item.elts[0], ast.Constant) and isinstance(item.elts[1], ast.Name)):
                fn = functions.get(item.elts[1].id)
                if fn is None:
                    continue
                a = fn.args
                positional = a.posonlyargs + a.args
                first_default = len(positional) - len(a.defaults)
                first_setting = max(len(a.posonlyargs), min(3, first_default))
                names = [x.arg for x in positional[first_setting:]]
                names += [x.arg for x in a.kwonlyargs]
                found[item.elts[0].value] = names
    return found


def vocabulary(text) -> set[str]:
    """Every identifier-like word in a medium's note, lower case."""
    return {w.lower() for w in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", text)}


def setting_warnings(source, medium_text) -> list[str]:
    """A note with a Passes table is read from its Settings column; any other note, whole."""
    section = re.search(r"(?ms)^## Passes[ \t]*\n(.*?)(?=^#{1,2} |\Z)", medium_text)
    if section and "| Pass | What it does | Settings |" in section[1]:
        cells = re.findall(r"(?m)^\| `\w+` \| [^|\n]* \| ([^|\n]*) \|$", section[1])
        words = vocabulary("\n".join(cells))
    else:
        words = vocabulary(medium_text)
    return [f"{name}: setting '{s}' is not named in the medium's note"
            for name, settings in pass_settings(source).items() for s in settings
            if s.lower() not in words]


# ---------------------------------------------------------------- check
def check(script, out_dir, args=(), medium=None, timeout=TIMEOUT) -> dict:
    """Facts about how the passes behave: same flags give the same ledger; a new seed for one pass
    changes that pass and nothing before it; settings are named by the medium."""
    script, out_dir = Path(script), Path(out_dir)
    a = run(script, out_dir / "a.png", args, timeout)
    b = run(script, out_dir / "b.png", args, timeout)
    report = {"repeatable": a == b, "first_difference_on_repeat": first_difference(a, b),
              "passes": []}
    for p in passes_of(a):
        led = run(script, out_dir / f"vary-{p['name']}.png",
                  [*args, "--seed", f"{p['name']}={int(p['seed']) + 1}"], timeout)
        mine = dict(digests(led)).get(p["name"])
        report["passes"].append({
            "pass": p["name"],
            "seed_honoured": mine is not None and mine != p["digest"],
            "upstream_unchanged": _upstream(a, led, p["name"]),
            "first_difference": first_difference(a, led)})
    medium_path = Path(medium) if medium else script.absolute().parent / "MEDIUM.md"
    source = script.read_text(encoding="utf-8")
    report["settings"] = pass_settings(source)
    if medium_path.exists():
        report["medium"] = medium_path.name
        report["warnings"] = setting_warnings(source, medium_path.read_text(encoding="utf-8"))
    else:
        report["medium"] = None
        report["warnings"] = ["no medium note found (MEDIUM.md or --medium); settings not checked"]
    report["ok"] = (report["repeatable"] and all(
        p["seed_honoured"] and p["upstream_unchanged"] for p in report["passes"]))
    return report


# ---------------------------------------------------------------- command line
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("states", "branch", "check"):
        p = sub.add_parser(name)
        p.add_argument("script")
        p.add_argument("--out", required=name != "check", help="folder for pictures and sheets")
        p.add_argument("--arg", action="append", default=[],
                       help="extra flag passed to the script every run (repeatable)")
        p.add_argument("--json", help="also write the report here")
        p.add_argument("--timeout", type=int, default=TIMEOUT)
        if name == "branch":
            p.add_argument("--vary", required=True, help="the pass to branch")
            p.add_argument("--seeds", nargs="+", type=int, default=[])
            p.add_argument("--set", action="append", default=[], help="key=v1,v2 for that pass")
            p.add_argument("--crops", type=int, default=3)
            p.add_argument("--crop-seed", type=int)
            p.add_argument("--painter", action="append", default=[],
                           help="another painter's copy of the script, or its folder (repeatable)")
        if name == "check":
            p.add_argument("--medium", help="the medium's note (default: MEDIUM.md beside the script)")
    a = ap.parse_args(argv)
    if a.cmd == "states":
        report = states(a.script, a.out, a.arg, a.timeout)
    elif a.cmd == "branch":
        report = branch(a.script, a.vary, a.out, a.seeds, a.set, a.arg, a.crops, a.crop_seed,
                        a.timeout, a.painter)
    else:
        import tempfile
        with tempfile.TemporaryDirectory(prefix="atelier-passes-") as tmp:
            report = check(a.script, a.out or tmp, a.arg, a.medium, a.timeout)
    text = json.dumps(report, indent=2)
    if a.json:
        Path(a.json).write_text(text + "\n", encoding="utf-8")
    print(text)
    if a.cmd == "check" and not report["ok"]:
        return 1
    if a.cmd == "branch" and not report["all_upstream_unchanged"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

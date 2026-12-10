"""Check a painter's script: a static scan, then a clean rerun that must match pixel for pixel.

    python -m atelier.method.provenance draw.py --output cover.png [--output wide.png] [--json report.json]
    python -m atelier.method.provenance draw.py --output branch.png --ledger branch.passes.json

With ``--ledger`` the rerun replays a pass ledger (see ``atelier.method.passes``): the script gets
the ledger's seeds and settings and ``--out``, and on a mismatch the report names the first pass
whose digest differs.

The scan flags code that reads images, reaches the network, or imports a painting kit (including
this one), in the script and in every other ``.py`` file in its folder (a painter's own engine
modules). It is a reading aid, not a sandbox. The rerun copies those ``.py`` files, and nothing
else, into a fresh temporary folder and runs the script there with the same Python (ignoring
PYTHON* variables and user site-packages, but able to import its own modules). It then compares the
decoded pixels of each named output with the original. The report opens with a ``verdict``:
"pass", "flagged" (the scan found something, so nothing ran), "unverified" (a file could not be
read, or the folder holds links or compiled modules the rerun would not copy), "rerun failed" or
"mismatch". Exit status 0 means pass, 1 otherwise. A painter's script needs no ``sys.path`` edits
(its own folder is importable), so any edit is flagged for a person to read.

What it cannot see: the scan follows names within one file, so a reader passed between modules
through a data structure, a computed module name, or ``exec`` of a string goes unflagged. Painters
here are cooperating models, and the check exists to catch habits (a texture loaded from disk, a
borrowed kit), not a determined adversary. Read the script; the verdict supports that reading.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

NETWORK_MODULES = {"urllib", "http", "socket", "requests", "httpx", "aiohttp", "ftplib",
                   "smtplib"}
KIT_MODULES = {"atelier"}
# Reads from a file or URL only. Image.frombuffer and friends build a picture from in-memory
# pixels, which is how a procedural script saves its own work, so they are not flagged.
IMAGE_READS = {"open", "imread", "imread_unchanged", "load", "read_image"}
IMAGE_MODULES = {"Image", "cv2", "imageio", "iio", "skimage", "plt", "matplotlib", "torchvision"}


FLAGS = ("network", "kit", "image_reads", "reader_imports", "import_path")


def _check_module(name, lineno, found, how="import"):
    root = name.split(".")[0]
    if root in NETWORK_MODULES:
        found["network"].append(f"{lineno}: {how} {name}")
    if root in KIT_MODULES:
        found["kit"].append(f"{lineno}: {how} {name}")


READER_OWNERS = IMAGE_MODULES | {"PIL"}
PATH_MUTATORS = {"insert", "append", "extend", "remove", "pop", "clear", "__setitem__", "__iadd__"}
PATH_APIS = {"site.addsitedir", "site.main", "pkgutil.extend_path"}


def _reader_name(dotted: str) -> bool:
    """True for a dotted name that ends in an image-reading call of a known reader module."""
    *owners, last = dotted.split(".")
    return last in IMAGE_READS and bool(READER_OWNERS & set(owners))


def scan(source) -> dict:
    """Return lists of flagged imports and calls, each as 'line: text'. ``source`` is the file's
    bytes (decoded as Python decodes them) or text.

    Besides calls that read images, it flags taking hold of an image reader without calling it
    (importing one by name, binding one to another name, or a ``*`` import from a reader module),
    literal dynamic imports of the modules it checks, and changes to Python's import path
    (``sys.path`` edits under any import spelling, ``site.addsitedir`` and similar). It follows
    names within one file only; see the module notes on what it cannot see."""
    tree = ast.parse(source)
    found = {kind: [] for kind in FLAGS}
    path_names = {"sys.path"}          # spellings that mean sys.path in this file
    importers = {"importlib.import_module", "import_module", "__import__"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                _check_module(a.name, node.lineno, found)
                if a.name == "sys" and a.asname:
                    path_names.add(f"{a.asname}.path")
                if a.name == "importlib" and a.asname:
                    importers.add(f"{a.asname}.import_module")
        elif isinstance(node, ast.ImportFrom):
            if node.level:            # the painter's own modules, never a reader API
                continue
            module = node.module or ""
            _check_module(module, node.lineno, found)
            for a in node.names:
                bound = a.asname or a.name
                if module == "sys" and a.name == "path":
                    path_names.add(bound)
                if module == "importlib" and a.name == "import_module":
                    importers.add(bound)
                if module in ("site", "pkgutil"):
                    found["import_path"].append(f"{node.lineno}: from {module} import {a.name}")
                if READER_OWNERS & set(module.split(".")) and (a.name in IMAGE_READS or a.name == "*"):
                    found["reader_imports"].append(f"{node.lineno}: from {module} import {a.name}")
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = _dotted(node.func)
            arg = node.args[0] if node.args else next(
                (k.value for k in node.keywords if k.arg == "name"), None)
            if func in importers and isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                _check_module(arg.value, node.lineno, found, how="dynamic import")
                if READER_OWNERS & set(arg.value.split(".")):
                    found["reader_imports"].append(f"{node.lineno}: dynamic import {arg.value}")
            if func in PATH_APIS:
                found["import_path"].append(f"{node.lineno}: {func}(...)")
            head, _, method = func.rpartition(".")
            if head in path_names and method in PATH_MUTATORS:
                found["import_path"].append(f"{node.lineno}: {func}(...)")
        elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                base = target.value if isinstance(target, ast.Subscript) else target
                if _dotted(base) in path_names:
                    found["import_path"].append(f"{node.lineno}: assigns {_dotted(base)}")
            if node.value is not None and _reader_name(_dotted(node.value)):
                found["reader_imports"].append(f"{node.lineno}: binds {_dotted(node.value)}")
    _ScopedReads(found["image_reads"]).visit(tree)
    return found


_SCOPES = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
_LOCAL = "<local>"     # a binding that is not an import (a parameter): shadows, reads nothing


def _header(node):
    """Expressions a function, lambda or class evaluates in its enclosing scope: decorators,
    defaults, annotations, bases and class keywords."""
    if isinstance(node, ast.ClassDef):
        return node.decorator_list + node.bases + [k.value for k in node.keywords]
    args = node.args
    items = list(getattr(node, "decorator_list", [])) + args.defaults
    items += [d for d in args.kw_defaults if d is not None]
    for a in args.posonlyargs + args.args + args.kwonlyargs + [args.vararg, args.kwarg]:
        if a is not None and a.annotation is not None:
            items.append(a.annotation)
    if getattr(node, "returns", None) is not None:
        items.append(node.returns)
    return items


def _own_nodes(scope):
    """Nodes in ``scope``'s body, including the headers of nested functions and classes but not
    their bodies."""
    body = scope.body if isinstance(scope.body, list) else [scope.body]
    stack = list(body)
    while stack:
        node = stack.pop()
        yield node
        stack.extend(_header(node) if isinstance(node, _SCOPES) else ast.iter_child_nodes(node))


def _import_bindings(node):
    """(name, dotted origin) pairs an import statement binds, so that
    `import imageio.v3 as iio2` or `from PIL.Image import open as load_ref` still resolve."""
    if isinstance(node, ast.Import):
        for a in node.names:
            yield (a.asname, a.name) if a.asname else (a.name.split(".")[0], a.name.split(".")[0])
    elif isinstance(node, ast.ImportFrom) and node.module:
        for a in node.names:
            yield a.asname or a.name, f"{node.module}.{a.name}"


class _Scope:
    """One lexical scope: what it binds itself and what it declares global or nonlocal."""

    def __init__(self, node, parent):
        self.node, self.parent = node, parent
        self.kind = ("module" if isinstance(node, ast.Module)
                     else "class" if isinstance(node, ast.ClassDef) else "function")
        self.bound: dict[str, set] = {}
        self.stores: set[str] = set()
        self.globals: set[str] = set()
        self.nonlocals: set[str] = set()
        if self.kind == "function":
            args = node.args
            for a in args.posonlyargs + args.args + args.kwonlyargs + [args.vararg, args.kwarg]:
                if a is not None:
                    self.bound.setdefault(a.arg, set()).add(_LOCAL)
        # Comprehension targets live in the comprehension's own scope, not this one.
        loop_targets = {id(n) for own in _own_nodes(node) if isinstance(own, ast.comprehension)
                        for n in ast.walk(own.target)}
        for own in _own_nodes(node):
            if id(own) in loop_targets:
                continue
            if isinstance(own, ast.Global):
                self.globals.update(own.names)
            elif isinstance(own, ast.Nonlocal):
                self.nonlocals.update(own.names)
            elif isinstance(own, ast.Name) and isinstance(own.ctx, ast.Store):
                self.stores.add(own.id)
            elif isinstance(own, ast.ExceptHandler) and own.name:
                self.stores.add(own.name)
            elif isinstance(own, (ast.MatchAs, ast.MatchStar)) and own.name:
                self.stores.add(own.name)
            elif isinstance(own, ast.MatchMapping) and own.rest:
                self.stores.add(own.rest)
            elif isinstance(own, _SCOPES) and not isinstance(own, ast.Lambda):
                self.stores.add(own.name)

    def module(self):
        scope = self
        while scope.parent is not None:
            scope = scope.parent
        return scope

    def nonlocal_owner(self, name):
        """The enclosing function scope that owns ``name`` for a ``nonlocal`` declaration."""
        scope, fallback = self.parent, None
        while scope is not None and scope.kind != "module":
            if scope.kind == "function":
                fallback = fallback or scope
                if name not in scope.nonlocals and (name in scope.bound or name in scope.stores):
                    return scope
            scope = scope.parent
        return fallback or self.module()


def _scopes(tree):
    """{id(node): _Scope} for the module and every function, lambda and class in it, with each
    import attached to the scope that owns the name it binds (``global`` goes to the module,
    ``nonlocal`` to the enclosing function that owns the name)."""
    scopes = {id(tree): _Scope(tree, None)}
    stack = [(tree, scopes[id(tree)])]
    while stack:
        node, scope = stack.pop()
        for own in _own_nodes(node):
            if isinstance(own, _SCOPES):
                child = _Scope(own, scope)
                scopes[id(own)] = child
                stack.append((own, child))
    for scope in scopes.values():
        for own in _own_nodes(scope.node):
            for name, origin in _import_bindings(own):
                if name in scope.globals:
                    owner = scope.module()
                elif name in scope.nonlocals:
                    owner = scope.nonlocal_owner(name)
                else:
                    owner = scope
                owner.bound.setdefault(name, set()).add(origin)
    return scopes


class _ScopedReads(ast.NodeVisitor):
    """Resolve each call's head name in its own lexical scope: a local import or parameter
    shadows an outer import only inside its function (class bodies do not enclose their
    methods); decorators, defaults, annotations and class bases belong to the enclosing scope;
    a name declared ``global`` resolves at module level and one declared ``nonlocal`` in the
    enclosing function."""

    def __init__(self, out):
        self.out = out
        self.stack = []
        self.scopes = {}

    def visit_Module(self, node):
        self.scopes = _scopes(node)
        self._enter(node, node.body)

    def _enter(self, node, body):
        self.stack.append(self.scopes[id(node)])
        for child in body:
            self.visit(child)
        self.stack.pop()

    def visit_FunctionDef(self, node):
        for item in _header(node):
            self.visit(item)
        self._enter(node, node.body)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Lambda(self, node):
        for item in _header(node):
            self.visit(item)
        self._enter(node, [node.body])

    def visit_ClassDef(self, node):
        for item in _header(node):
            self.visit(item)
        self._enter(node, node.body)

    def _origins(self, head):
        innermost = len(self.stack) - 1
        for i in range(innermost, -1, -1):
            scope = self.stack[i]
            if scope.kind == "class" and i != innermost:
                continue
            if head in scope.globals:
                return scope.module().bound.get(head, {head})
            if head in scope.nonlocals:
                owner = scope.nonlocal_owner(head)
                origins = set(owner.bound.get(head, ()))
                return origins | ({_LOCAL} if head in owner.stores or not origins else set())
            if head in scope.bound:
                return scope.bound[head]
        return {head}

    def _comprehension(self, node):
        """The first iterable runs in the enclosing scope; the loop names shadow outer imports
        for the rest of the comprehension."""
        first, *later = node.generators
        self.visit(first.iter)
        scope = _Scope.__new__(_Scope)
        scope.node, scope.parent, scope.kind = node, self.stack[-1], "function"
        scope.stores, scope.globals, scope.nonlocals = set(), set(), set()
        scope.bound = {n.id: {_LOCAL} for g in node.generators for n in ast.walk(g.target)
                       if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
        self.stack.append(scope)
        self.visit(first.target)
        for item in first.ifs:
            self.visit(item)
        for gen in later:
            self.visit(gen)
        for part in ("elt", "key", "value"):
            if getattr(node, part, None) is not None:
                self.visit(getattr(node, part))
        self.stack.pop()

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = _comprehension

    def visit_Call(self, node):
        name = _dotted(node.func)
        if name:
            head, _, rest = name.partition(".")
            for origin in sorted(self._origins(head) - {_LOCAL}):
                full = origin + ("." + rest if rest else "")
                *owners, method = full.split(".")
                if method in IMAGE_READS and IMAGE_MODULES.union({"PIL"}).intersection(owners):
                    self.out.append(f"{node.lineno}: {full}(...)")
                    break
        self.generic_visit(node)


def _dotted(node) -> str:
    """'a.b.c' for a Name/Attribute chain, '' for anything else."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if not isinstance(node, ast.Name):
        return ""
    parts.append(node.id)
    return ".".join(reversed(parts))


def pixel_hash(path: Path) -> str | None:
    """Hash of the decoded pixels at full depth, or None if the file will not decode."""
    try:
        with Image.open(path) as im:
            if im.mode not in {"I", "F"} and not im.mode.startswith("I;16"):
                im = im.convert("RGBA")
            return hashlib.sha256(f"{im.mode}:{im.size}".encode() + im.tobytes()).hexdigest()
    except OSError:
        return None


# Module files Python could import ahead of, or instead of, a .py file; the rerun does not copy them.
UNCOPIED = {".pyc", ".pyd", ".so", ".dll", ".dylib", ".pth"}


def _is_link(p: Path) -> bool:
    return p.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(p))


def _is_environment(p: Path) -> bool:
    """A virtual environment or installed-package tree, recognised by its structure."""
    return (p / "pyvenv.cfg").is_file() or p.name in ("site-packages", "node_modules", ".git")


def inventory(script: Path) -> dict:
    """Read the painter's folder once: the script and every other ``.py`` file under it (skipping
    virtual environments), plus anything the rerun cannot faithfully copy."""
    script = Path(script)
    name = script.name
    out = {"root": None, "files": {}, "skipped": [], "unreadable": [], "order": [name]}
    if _is_link(script):
        out["skipped"].append(f"{name}: the script is a link")
        return out
    root = script.absolute().parent
    out["root"] = root
    try:
        out["files"][name] = script.read_bytes()
    except OSError as err:
        out["unreadable"].append(f"{name}: {type(err).__name__}")
        return out
    walk = [root]
    while walk:
        folder = walk.pop()
        try:
            entries = sorted(folder.iterdir())
        except OSError as err:
            out["unreadable"].append(f"{folder.relative_to(root).as_posix()}: {type(err).__name__}")
            continue
        for p in entries:
            rel = p.relative_to(root).as_posix()
            try:
                if _is_link(p):
                    out["skipped"].append(f"{rel}: link")
                elif p.is_dir():
                    # __pycache__: the rerun writes fresh sources, so old caches do not apply there
                    if p.name != "__pycache__" and not _is_environment(p):
                        walk.append(p)
                elif p.suffix in (".py", ".pyw"):
                    if p.parent == root and p.name.lower() == name.lower():
                        continue  # the script itself, already read
                    out["files"][rel] = p.read_bytes()
                elif p.suffix in UNCOPIED:
                    out["skipped"].append(f"{rel}: compiled or path file")
            except OSError as err:
                out["unreadable"].append(f"{rel}: {type(err).__name__}")
    out["order"] = [name] + sorted(k for k in out["files"] if k != name)
    return out


def rerun(script: Path, outputs, files, timeout=3600, args=()) -> dict:
    """Write ``files`` (the bytes that were scanned) into a fresh folder, run the script there and
    compare each output's pixels with the original."""
    root = Path(script).absolute().parent
    originals = [(root / out).resolve() for out in outputs]
    relatives = [original.relative_to(root.resolve()) for original in originals]
    result = {"outputs": {}, "returncode": None}
    with tempfile.TemporaryDirectory(prefix="atelier-provenance-") as tmp:
        for rel, data in files.items():
            target = Path(tmp) / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        try:
            proc = subprocess.run([sys.executable, "-E", "-s", Path(script).name, *args], cwd=tmp,
                                  timeout=timeout, capture_output=True, text=True)
            result["returncode"] = proc.returncode
            if proc.returncode:
                result["stderr"] = proc.stderr[-2000:]
        except subprocess.TimeoutExpired:
            result["returncode"] = "timeout"
            result["stderr"] = f"no result after {timeout} s"
        for original, relative in zip(originals, relatives):
            fresh = Path(tmp) / relative
            entry = {"original": pixel_hash(original) if original.exists() else None,
                     "rerun": pixel_hash(fresh) if fresh.exists() else None}
            entry["match"] = entry["original"] is not None and entry["original"] == entry["rerun"]
            result["outputs"][relative.as_posix()] = entry
            fresh_ledger = fresh.with_suffix(".passes.json")
            if args and not fresh_ledger.exists():
                fresh_ledger = fresh.with_name(f"{fresh.name}.passes.json")
            if args and fresh_ledger.exists():
                result.setdefault("ledgers", {})[relative.as_posix()] = json.loads(
                    fresh_ledger.read_text(encoding="utf-8"))
    return result


def check(script, outputs, timeout=3600, ledger=None) -> dict:
    """Scan, then rerun. With ``ledger`` (a pass ledger the script wrote beside its one output),
    the rerun replays the ledger's seeds and settings and, on a mismatch, names the first pass
    whose digest differs."""
    script = Path(script)
    inv = inventory(script)
    files = inv["files"]
    found = {kind: [] for kind in FLAGS}
    unreadable = list(inv["unreadable"])
    for rel in inv["order"]:
        if rel not in files:
            continue
        try:
            compile(files[rel], rel, "exec", dont_inherit=True)  # what Python itself accepts
            hits = scan(files[rel])
        except (SyntaxError, UnicodeDecodeError, ValueError) as err:
            unreadable.append(f"{rel}: {type(err).__name__}: {err}")
            continue
        prefix = "" if rel == script.name else f"{rel}:"
        for kind, items in hits.items():
            found[kind] += [prefix + hit for hit in items]
    report = {"verdict": None, "script": script.name, "files": inv["order"],
              "lines": sum(data.count(b"\n") for data in files.values()),
              "scan": found, "unreadable": unreadable, "skipped": inv["skipped"]}
    # clean: the scan found nothing and read every file it inventoried; it cannot see code
    # loaded from outside the script's folder (see the module notes)
    report["clean"] = not any(found.values()) and not unreadable and not inv["skipped"]
    report["rerun"], report["reproduced"] = None, False
    if unreadable or inv["skipped"]:
        report["verdict"] = "unverified"  # the rerun would not run what the original ran
        return report
    if not report["clean"]:  # never execute code the scan has flagged
        report["verdict"] = "flagged"
        return report
    args, recorded = (), None
    if ledger is not None:
        from atelier.method import passes
        if len(outputs) != 1:
            report["verdict"] = "unverified"
            report["ledger_error"] = "a ledger replays one output: give exactly one --output"
            return report
        recorded = json.loads(Path(ledger).read_text(encoding="utf-8"))
        root = script.absolute().parent
        out_rel = (root / outputs[0]).resolve().relative_to(root.resolve()).as_posix()
        args = [*passes.args_from_ledger(recorded), "--out", out_rel]
    result = rerun(script, outputs, files, timeout=timeout, args=args)
    report["rerun"] = result
    if recorded is not None:
        from atelier.method import passes
        fresh = (result.get("ledgers") or {}).get(out_rel)
        report["first_differing_pass"] = (passes.first_difference(recorded, fresh)
                                          if fresh else "(no ledger written on rerun)")
    report["reproduced"] = (result["returncode"] == 0 and bool(outputs)
                            and all(e["match"] for e in result["outputs"].values()))
    report["verdict"] = ("pass" if report["reproduced"]
                         else "rerun failed" if result["returncode"] else "mismatch")
    return report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("script")
    ap.add_argument("--output", action="append", default=[], required=True,
                    help="an image the script writes, as a path under the script's folder (repeatable)")
    ap.add_argument("--json", help="also write the report here")
    ap.add_argument("--timeout", type=int, default=3600)
    ap.add_argument("--ledger", help="a pass ledger to replay (seeds and settings) for the one output")
    args = ap.parse_args(argv)
    report = check(args.script, args.output, timeout=args.timeout, ledger=args.ledger)
    text = json.dumps(report, indent=2)
    if args.json:
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    print(text)
    if report["verdict"] != "pass":
        print(f"provenance: {report['verdict'].upper()}", file=sys.stderr)
    return 0 if report["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

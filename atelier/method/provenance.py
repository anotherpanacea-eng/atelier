"""Check a painter's script: a static scan, then a clean rerun that must match pixel for pixel.

    python -m atelier.method.provenance draw.py --output cover.png [--output wide.png] [--json report.json]

The scan flags code that reads images, reaches the network, or imports a painting kit (including
this one), in the script and in every other ``.py`` file in its folder (a painter's own engine
modules). It is a reading aid, not a sandbox. The rerun copies those ``.py`` files, and nothing
else, into a fresh temporary folder and runs the script there with the same Python (ignoring
PYTHON* variables and user site-packages, but able to import its own modules). It then compares the
decoded pixels of each named output with the original. The report opens with a ``verdict``:
"pass", "flagged" (the scan found something, so nothing ran), "rerun failed" or "mismatch". Exit
status 0 means pass, 1 otherwise.
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import shutil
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


def scan(source: str) -> dict:
    """Return lists of flagged imports and calls, each as 'line: text'."""
    tree = ast.parse(source)
    found = {"network": [], "kit": [], "image_reads": []}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else [node.module or ""]
            for name in names:
                root = name.split(".")[0]
                if root in NETWORK_MODULES:
                    found["network"].append(f"{node.lineno}: import {name}")
                if root in KIT_MODULES:
                    found["kit"].append(f"{node.lineno}: import {name}")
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


def sources(script: Path) -> list[Path]:
    """The script first, then every other ``.py`` file under its folder (no caches)."""
    script = script.resolve()
    others = sorted(p for p in script.parent.rglob("*.py")
                    if p != script and "__pycache__" not in p.parts and p.is_file())
    return [script] + others


def rerun(script: Path, outputs, timeout=3600) -> dict:
    """Run ``script`` in a fresh folder holding only its folder's ``.py`` files; compare each
    output's pixels with the original."""
    root = script.resolve().parent
    originals = [(root / out).resolve() for out in outputs]
    relatives = [original.relative_to(root) for original in originals]
    result = {"outputs": {}, "returncode": None}
    with tempfile.TemporaryDirectory(prefix="atelier-provenance-") as tmp:
        for source in sources(script):
            target = Path(tmp) / source.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, target)
        copy = Path(tmp) / script.name
        proc = subprocess.run([sys.executable, "-E", "-s", copy.name], cwd=tmp, timeout=timeout,
                              capture_output=True, text=True)
        result["returncode"] = proc.returncode
        if proc.returncode:
            result["stderr"] = proc.stderr[-2000:]
        for original, relative in zip(originals, relatives):
            fresh = Path(tmp) / relative
            entry = {"original": pixel_hash(original) if original.exists() else None,
                     "rerun": pixel_hash(fresh) if fresh.exists() else None}
            entry["match"] = entry["original"] is not None and entry["original"] == entry["rerun"]
            result["outputs"][relative.as_posix()] = entry
    return result


def check(script, outputs, timeout=3600) -> dict:
    script = Path(script)
    root = script.resolve().parent
    files = sources(script)
    found = {"network": [], "kit": [], "image_reads": []}
    for source in files:
        prefix = "" if source == files[0] else f"{source.relative_to(root).as_posix()}:"
        for kind, hits in scan(source.read_text(encoding="utf-8")).items():
            found[kind] += [prefix + hit for hit in hits]
    report = {"verdict": None, "script": script.name,
              "files": [f.relative_to(root).as_posix() for f in files],
              "lines": sum(len(f.read_text(encoding="utf-8").splitlines()) for f in files),
              "scan": found}
    report["clean"] = not any(found.values())
    report["rerun"], report["reproduced"] = None, False
    if not report["clean"]:  # never execute code the scan has flagged
        report["verdict"] = "flagged"
        return report
    result = rerun(script, outputs, timeout=timeout)
    report["rerun"] = result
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
    args = ap.parse_args(argv)
    report = check(args.script, args.output, timeout=args.timeout)
    text = json.dumps(report, indent=2)
    if args.json:
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    print(text)
    if report["verdict"] != "pass":
        print(f"provenance: {report['verdict'].upper()}", file=sys.stderr)
    return 0 if report["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

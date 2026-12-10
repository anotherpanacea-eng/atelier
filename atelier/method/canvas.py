"""Render and check a freehand canvas painting: one ``index.html`` that draws on a ``<canvas>`` with
its own JavaScript.

    python -m atelier.method.canvas render index.html --out picture.png [--seed N] [--seed NAME=N]
                                    [--set NAME.key=value] [--through NAME]
    python -m atelier.method.canvas check index.html --output picture.png [--json report.json]

This is the JavaScript twin of a painter's ``draw.py``. Many of the code paintings the owner
admired were written this way: a model writing canvas strokes by hand, with no kit in reach (see
docs/method/freehand-canvas.md).

The page contract:

- One self-contained ``index.html`` with one ``<canvas id="picture">`` at the picture's size.
  No libraries, no network, no fonts, no image loaded from anywhere. Offscreen canvases made by
  the page itself are fine (a paper tooth, a scumble layer).
- The page reads its flags from the URL query: ``seed`` (picture seed, default 1), ``seed.NAME``
  (one pass's seed), ``set.NAME.key`` (one pass setting) and ``through`` (stop after that pass).
- When the picture is finished it sets ``window.atelierDone = true``; if it lays the picture in
  passes it may also set ``window.atelierLedger`` (the same shape ``draw.py`` writes, digests
  optional), which is saved beside the picture.

``render`` opens the page in a headless Chromium with the network cut off, waits for
``atelierDone``, and saves the canvas at full size (whatever the screen scale) plus
``OUT.passes.json`` when the page gave a ledger. It needs Node with Playwright installed.

``check`` is the provenance check for a page: a static scan for network, image, font and library
loads, then (only if the scan is clean) a render of a fresh copy of the page that must match the
kept picture pixel for pixel. Like ``provenance`` for ``draw.py`` it is a reading aid, not a
sandbox: read the page first. Canvas antialiasing can differ between Chromium builds, so a picture
reproduces exactly on the machine and browser that made it; compare across machines by eye.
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
from pathlib import Path
from urllib.parse import urlencode

from PIL import Image

# Anything that reaches outside the page. Offscreen canvases and drawImage of the page's own
# canvases are not flagged; drawImage alone cannot load anything.
SCAN_PATTERNS = {
    "network": [r"\bfetch\s*\(", r"XMLHttpRequest", r"WebSocket", r"EventSource", r"sendBeacon",
                r"\bimport\s*\(", r"^\s*import\s", r"importScripts", r"navigator\.serviceWorker"],
    "image_loads": [r"(?i)<\s*(?:img|svg|object|embed|iframe|video|picture|source)\b",
                    r"new\s+Image\s*\(", r"\bImage\s*\(\s*\)",
                    r"createImageBitmap\s*\((?!\s*\w*[Cc]anvas\b)",
                    r"(?i)\burl\s*\(", r"\.src\s*=", r"(?i)<[^<>]*\bsrc\s*=", r"(?i)data:image"],
    "fonts": [r"@font-face", r"FontFace", r"fillText", r"strokeText"],
    "libraries": [r"(?i)<\s*script\b[^<>]*\bsrc\s*=", r"(?i)<\s*link\b"],
}

_NODE_RENDER = r"""
const {chromium} = require('playwright');
const [, url, out, timeout] = process.argv;
(async () => {
  const browser = await chromium.launch({args: ['--disable-gpu', '--force-color-profile=srgb',
    '--disable-lcd-text', '--disable-features=CanvasOopRasterization']});
  try {
    const ctx = await browser.newContext({viewport: {width: 800, height: 600},
      deviceScaleFactor: 1, offline: true, serviceWorkers: 'block'});
    await ctx.route('**/*', r => r.request().url() === url && r.request().isNavigationRequest()
      ? r.continue() : r.abort());
    const page = await ctx.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(String(e)));
    // A page that paints synchronously holds the load event until it finishes, so give the
    // navigation the same budget as the paint.
    const deadline = Date.now() + Number(timeout);
    await page.goto(url, {timeout: Number(timeout)});
    try {
      await page.waitForFunction(() => window.atelierDone === true, null,
        {timeout: Math.max(1, deadline - Date.now())});
    } catch (e) {
      console.log(JSON.stringify({ok: false, error: 'page never set window.atelierDone', errors}));
      return;
    }
    const res = await page.evaluate(() => {
      const c = document.getElementById('picture');
      if (!(c instanceof HTMLCanvasElement)) return {error: 'no <canvas id="picture">'};
      if (!c.width || !c.height) return {error: 'picture canvas has zero width or height'};
      return {png: c.toDataURL('image/png'), w: c.width, h: c.height,
              ledger: window.atelierLedger === undefined ? null : window.atelierLedger};
    });
    if (res.error) { console.log(JSON.stringify({ok: false, error: res.error, errors})); return; }
    if (errors.length) {
      console.log(JSON.stringify({ok: false, error: 'page raised an uncaught exception', errors}));
      return;
    }
    require('fs').writeFileSync(out, Buffer.from(res.png.split(',')[1], 'base64'));
    console.log(JSON.stringify({ok: true, w: res.w, h: res.h, ledger: res.ledger, errors}));
  } finally {
    await browser.close();
  }
})().catch(e => console.log(JSON.stringify({ok: false, error: String(e)})));
"""


def query(seeds: list[str], sets: list[str], through: str | None) -> str:
    """URL query for the render flags, in the order given."""
    parts = []
    for s in seeds:
        if "=" in s:
            name, val = s.split("=", 1)
            parts.append((f"seed.{name}", val))
        else:
            parts.append(("seed", s))
    for s in sets:
        key, separator, val = s.partition("=")
        name, dot, setting = key.partition(".")
        if not separator or not dot or not name or not setting:
            raise ValueError("--set requires NAME.key=value")
        parts.append((f"set.{key}", val))
    if through:
        parts.append(("through", through))
    return ("?" + urlencode(parts)) if parts else ""


def render(page: Path, out: Path, seeds=(), sets=(), through=None, timeout_s=600) -> dict:
    """Render ``page`` to ``out``; return the runner's report (``ok``, size, ledger, page errors)."""
    node = shutil.which("node")
    if not node:
        return {"ok": False, "error": "node not found; install Node and Playwright to render pages"}
    if timeout_s <= 0:
        return {"ok": False, "error": "--timeout must be positive"}
    try:
        url = page.resolve().as_uri() + query(list(seeds), list(sets), through)
    except ValueError as exc:
        return {"ok": False, "error": str(exc)}
    out = out.resolve()
    try:
        proc = subprocess.run([node, "-e", _NODE_RENDER, "--", url, str(out), str(timeout_s * 1000)],
                              capture_output=True, text=True, timeout=timeout_s + 120)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"ok": False, "error": f"could not complete Node render: {exc}"}
    lines = [ln for ln in proc.stdout.splitlines() if ln.startswith("{")]
    if not lines:
        return {"ok": False, "error": (proc.stderr or proc.stdout).strip()[-2000:]}
    report = json.loads(lines[-1])
    if report.get("ok"):
        ledger_path = out.with_name(out.name + ".passes.json")
        try:
            if report["ledger"] is None:
                ledger_path.unlink(missing_ok=True)
            else:
                ledger_path.write_text(json.dumps(report["ledger"], indent=1), encoding="utf-8")
                report["ledger_path"] = str(ledger_path)
        except OSError as exc:
            return {"ok": False, "error": f"could not update pass ledger: {exc}"}
    return report


def scan(text: str) -> dict:
    """Flagged lines by kind, each as 'line: text'."""
    lines = text.split("\n")
    found = {}
    for kind, patterns in SCAN_PATTERNS.items():
        numbers = {text.count("\n", 0, match.start()) + 1
                   for pattern in patterns for match in re.finditer(pattern, text, re.M)}
        found[kind] = [f"{number}: {lines[number - 1].strip()[:120]}" for number in sorted(numbers)]
    return found


def _pixels(path: Path) -> bytes:
    with Image.open(path) as im:
        return im.convert("RGBA").tobytes() + repr(im.size).encode()


def check(page: Path, outputs: list[Path], seeds=(), sets=(), through=None) -> dict:
    """Scan ``page``; if clean, render a fresh copy and compare each output pixel for pixel.

    Each output is rendered with the same flags; pass one output per call for different flags."""
    if not outputs:
        raise ValueError("check requires at least one output")
    source = page.read_bytes()
    found = scan(source.decode("utf-8", errors="replace"))
    report = {"page": str(page), "sha256": hashlib.sha256(source).hexdigest()[:16],
              "scan": found}
    if any(found.values()):
        report["verdict"] = "flagged"
        return report
    others = [p.name for p in page.parent.iterdir()
              if p.is_file() and p.suffix in {".js", ".mjs", ".css", ".html"} and p.name != page.name]
    if others:
        report["note"] = f"only {page.name} is copied for the rerun; also in the folder: {others}"
    with tempfile.TemporaryDirectory() as tmp:
        fresh = Path(tmp) / page.name
        fresh.write_bytes(source)
        results = []
        for out in outputs:
            again = Path(tmp) / f"again-{len(results)}.png"
            r = render(fresh, again, seeds, sets, through)
            if not r.get("ok"):
                results.append({"output": str(out), "match": False, "error": r.get("error")})
                continue
            try:
                match = _pixels(again) == _pixels(out)
            except OSError as exc:
                results.append({"output": str(out), "match": False, "error": str(exc)})
                continue
            results.append({"output": str(out), "match": match, "page_errors": r.get("errors", [])})
    report["outputs"] = results
    if any("error" in r for r in results):
        report["verdict"] = "rerun failed"
    else:
        report["verdict"] = "pass" if all(r["match"] for r in results) else "mismatch"
    return report


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m atelier.method.canvas", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("render", "check"):
        p = sub.add_parser(name)
        p.add_argument("page", type=Path)
        p.add_argument("--seed", action="append", default=[], help="N, or NAME=N for one pass")
        p.add_argument("--set", action="append", default=[], help="NAME.key=value")
        p.add_argument("--through", default=None)
        if name == "render":
            p.add_argument("--out", type=Path, default=Path("picture.png"))
            p.add_argument("--timeout", type=int, default=600, help="seconds to wait for the page")
        else:
            p.add_argument("--output", type=Path, action="append", required=True)
            p.add_argument("--json", type=Path, default=None)
    a = ap.parse_args(argv)
    if a.cmd == "render":
        r = render(a.page, a.out, a.seed, a.set, a.through, a.timeout)
        if r.get("ok"):
            print(f"wrote {a.out} ({r['w']}x{r['h']})" +
                  (f" and {r['ledger_path']}" if r.get("ledger_path") else ""))
            for e in r.get("errors", []):
                print("page error:", e)
            return 0
        print("render failed:", r.get("error"), *r.get("errors", []), sep="\n", file=sys.stderr)
        return 1
    try:
        r = check(a.page, a.output, a.seed, a.set, a.through)
        text = json.dumps(r, indent=1)
        if a.json:
            a.json.write_text(text)
    except OSError as exc:
        print(f"check failed: {exc}", file=sys.stderr)
        return 1
    print(text)
    return 0 if r["verdict"] == "pass" else 1


if __name__ == "__main__":
    sys.exit(main())

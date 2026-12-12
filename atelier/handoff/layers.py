"""Split a layered design page into the files an image model needs, and measure what came back.

    python -m atelier.handoff.layers render design/index.html --out DIR
    python -m atelier.handoff.layers check DIR result.jpg --out PREFIX [--json report.json]

This is the tool for the design-handoff route (docs/routes/design-handoff.md): a coding model
owns layout and type, an image model owns depth, material and light.

The page contract:

- One ``index.html`` with one ``<div id="page">`` at the design's size. Fonts and pictures load
  only from files in the page's folder or in the shared ``docs/handoff/fonts`` folder (more with
  ``--allow DIR``); the render refuses the network and any other local file.
- Inside it, one ``<section class="layer" data-layer="NAME" data-depth="N">`` per layer, each
  covering the whole page (``position:absolute; inset:0``). Depth 0 is the back; the highest
  depth is the front. Two layers may share a depth.

``render`` opens the page in headless Chromium and writes:

- ``design.png``: the page as the reader sees it;
- ``layer-K.png``: each layer alone on a transparent ground (its name is in ``layers.json``);
- ``depth.png``: a grey depth map, back layers dark and front layers light, nearer layers
  painted over farther ones (the image model reads it as "what sits in front of what");
- ``layers.jpg``: a sheet of the layers and the depth map, for a person;
- ``layers.json``: size, layer names and depths.

``check`` measures edge agreement after registration. It finds one perspective transform from
the result back onto the design (SIFT features, RANSAC), matching features only outside the front
layer, so a front layer that moved as a whole is not registered back into place (when there is
too little behind it, it registers on the whole design and says so in ``registration`` and a
``warning``). It warps the
result into the design's frame and asks how many of the front layer's edges (the type, usually)
have an edge in the warped result within 2 px. The same edges shifted 6 px diagonally give a
shifted comparison on the same picture, because a textured result (cloth, paper) has edges
everywhere; it is one deterministic offset, not a statistical chance level. When the front layer
has no edges to measure (an opaque front layer), ``check`` reports it as unmeasurable instead
of a score. Writes
``PREFIX-aligned.png`` and ``PREFIX-overlay.png`` (the design's front-layer outline in red over
the warped result). It needs ``opencv-python-headless``; ``render`` needs Node with Playwright.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

_NODE_RENDER = r"""
const {chromium} = require('playwright');
const path = require('path');
const [, page_, out, allowJson] = process.argv;
const roots = JSON.parse(allowJson).map(r => path.resolve(r) + path.sep);
const allowed = u => {
  if (!u.startsWith('file://')) return false;
  const f = path.resolve(decodeURIComponent(new URL(u).pathname));
  return roots.some(r => f.startsWith(r));
};
(async () => {
  const browser = await chromium.launch({args: ['--force-color-profile=srgb', '--disable-lcd-text']});
  try {
    const ctx = await browser.newContext({deviceScaleFactor: 1, offline: true, serviceWorkers: 'block'});
    await ctx.route('**/*', r => allowed(r.request().url()) ? r.continue() : r.abort());
    const p = await ctx.newPage();
    await p.goto('file://' + path.resolve(page_));
    await p.evaluate(() => document.fonts.ready);
    const box = await p.$('#page');
    if (!box) { console.log(JSON.stringify({ok: false, error: 'no <div id="page">'})); return; }
    const bb = await box.boundingBox();
    await p.setViewportSize({width: Math.ceil(bb.width), height: Math.ceil(bb.height)});
    const layers = await p.$$eval('#page > .layer', ls => ls.map(l => ({
      name: l.dataset.layer, depth: Number(l.dataset.depth)})));
    if (!layers.length) { console.log(JSON.stringify({ok: false, error: 'no .layer sections'})); return; }
    await box.screenshot({path: path.join(out, 'design.png')});
    const files = [];
    for (let i = 0; i < layers.length; i++) {
      await p.$$eval('#page > .layer', (ls, i) => ls.forEach((l, j) => {
        l.style.visibility = j === i ? 'visible' : 'hidden'; }), i);
      const f = `layer-${i}.png`;
      await box.screenshot({path: path.join(out, f), omitBackground: true});
      files.push(f);
    }
    console.log(JSON.stringify({ok: true, width: Math.round(bb.width), height: Math.round(bb.height),
      layers: layers.map((l, i) => ({...l, file: files[i]}))}));
  } finally { await browser.close(); }
})().catch(e => console.log(JSON.stringify({ok: false, error: String(e)})));
"""


def depth_map(layers: list[dict], out: Path, width: int, height: int) -> np.ndarray:
    """Grey depth map: each layer's coverage painted at its depth, front over back.

    The back is 40 and the front is 255, so a reader can tell the back layer from no layer."""
    top = max(l["depth"] for l in layers) or 1
    depth = np.zeros((height, width), np.float32)
    for l in sorted(layers, key=lambda l: l["depth"]):
        a = np.asarray(Image.open(out / l["file"]).convert("RGBA"))[..., 3] / 255.0
        depth = depth * (1 - a) + (40 + 215 * l["depth"] / top) * a
    return depth.round().astype(np.uint8)


def _sheet(layers: list[dict], out: Path, width: int, height: int) -> None:
    tiles = []
    check = (np.indices((height, width)).sum(0) // 32 % 2)[..., None]
    ground = np.where(check == 1, [205, 205, 205, 255], [170, 170, 170, 255]).astype(np.uint8)
    for l in layers:
        im = Image.fromarray(ground, "RGBA")
        im.alpha_composite(Image.open(out / l["file"]).convert("RGBA"))
        tiles.append(im.convert("RGB"))
    tiles.append(Image.open(out / "depth.png").convert("RGB"))
    w, h = width // 4, height // 4
    sheet = Image.new("RGB", (len(tiles) * (w + 10) + 10, h + 20), (250, 250, 250))
    for i, t in enumerate(tiles):
        sheet.paste(t.resize((w, h), Image.LANCZOS), (10 + i * (w + 10), 10))
    sheet.save(out / "layers.jpg", quality=88)


SHARED_FONTS = Path(__file__).resolve().parents[2] / "docs" / "handoff" / "fonts"


def render(page: Path, out: Path, allow: list[Path] | None = None, timeout_s: int = 120) -> dict:
    node = shutil.which("node")
    if not node:
        return {"ok": False, "error": "node not found; install Node and Playwright to render pages"}
    out.mkdir(parents=True, exist_ok=True)
    roots = [page.resolve().parent, SHARED_FONTS, *(allow or [])]
    proc = subprocess.run([node, "-e", _NODE_RENDER, "--", str(page), str(out),
                           json.dumps([str(Path(r).resolve()) for r in roots])],
                          capture_output=True, text=True, timeout=timeout_s)
    lines = [l for l in proc.stdout.splitlines() if l.startswith("{")]
    if not lines:
        return {"ok": False, "error": (proc.stderr or proc.stdout).strip()[-600:]}
    res = json.loads(lines[-1])
    if not res.get("ok"):
        return res
    w, h, layers = res["width"], res["height"], res["layers"]
    Image.fromarray(depth_map(layers, out, w, h)).save(out / "depth.png")
    _sheet(layers, out, w, h)
    meta = {"width": w, "height": h, "layers": layers}
    (out / "layers.json").write_text(json.dumps(meta, indent=1) + "\n")
    return {"ok": True, **meta}


def _front_mask(meta: dict, layer_dir: Path) -> np.ndarray:
    top = max(l["depth"] for l in meta["layers"])
    mask = np.zeros((meta["height"], meta["width"]), np.uint8)
    for l in meta["layers"]:
        if l["depth"] == top:
            a = np.asarray(Image.open(layer_dir / l["file"]).convert("RGBA"))[..., 3]
            mask |= (a > 128).astype(np.uint8) * 255
    return mask


def edge_hits(warped_bgr: np.ndarray, edges: np.ndarray, tol: float = 2.0) -> float:
    """Share of the given edge pixels that have an edge in the picture within ``tol`` px."""
    import cv2
    grey = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2GRAY)
    found = cv2.Canny(cv2.GaussianBlur(grey, (5, 5), 0), 60, 160)
    dist = cv2.distanceTransform(255 - found, cv2.DIST_L2, 3)
    return float((dist[edges] <= tol).mean()) if edges.any() else 0.0


MIN_INLIERS = 40


def check(layer_dir: Path, result: Path, prefix: Path) -> dict:
    try:
        import cv2
    except ImportError:
        return {"ok": False, "error": "check needs opencv: pip install opencv-python-headless"}
    meta = json.loads((layer_dir / "layers.json").read_text())
    design = cv2.imread(str(layer_dir / "design.png"))
    got = cv2.imread(str(result))
    if design is None or got is None:
        return {"ok": False, "error": "could not read design.png or the result"}
    h, w = design.shape[:2]
    front = _front_mask(meta, layer_dir)
    edges = cv2.Canny(front, 50, 150) > 0
    if not edges.any():
        return {"ok": False, "unmeasurable": True,
                "error": "the front layer has no edges to measure (is it opaque?)"}
    # Register on everything except the front layer, so a front layer that moved as a whole
    # shows up as moved instead of being registered back into place.
    # (eroded well clear of it, so no feature descriptor reaches into the front layer)
    behind = cv2.erode(255 - front, np.ones((41, 41), np.uint8))
    sift = cv2.SIFT_create(8000)
    grey_design = cv2.cvtColor(design, cv2.COLOR_BGR2GRAY)
    k2, d2 = sift.detectAndCompute(cv2.cvtColor(got, cv2.COLOR_BGR2GRAY), None)
    if d2 is None:
        return {"ok": False, "error": "no features in the result"}
    fit = None
    for registration, mask in (("behind_front", behind), ("whole_design", None)):
        k1, d1 = sift.detectAndCompute(grey_design, mask)
        if d1 is None or len(k1) < 8:
            continue
        pairs = cv2.BFMatcher().knnMatch(d2, d1, k=2)
        good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.75 * p[1].distance]
        if len(good) < 8:
            continue
        src = np.float32([k2[m.queryIdx].pt for m in good])
        dst = np.float32([k1[m.trainIdx].pt for m in good])
        hom, inliers = cv2.findHomography(src, dst, cv2.RANSAC, 4.0)
        # Generated material behind the type rarely matches the flat design well; a fit on a
        # handful of inliers is worse than registering on the whole design and saying so.
        if hom is not None and (registration == "whole_design" or int(inliers.sum()) >= MIN_INLIERS):
            fit = registration, good, hom, inliers
            break
    if fit is None:
        return {"ok": False, "error": "no transform found; the result lost the design"}
    registration, good, hom, inliers = fit
    warped = cv2.warpPerspective(got, hom, (w, h))
    shifted = np.roll(np.roll(edges, 6, 0), 6, 1)
    report = {"ok": True, "registration": registration,
              "matches": len(good), "inliers": int(inliers.sum()),
              "front_edges_within_2px": round(edge_hits(warped, edges), 3),
              "shifted_6px": round(edge_hits(warped, shifted), 3)}
    if registration == "whole_design":
        report["warning"] = ("too little behind the front layer registered; registered on the "
                             "whole design, so a front layer moved as a whole can read as kept")
    prefix.parent.mkdir(parents=True, exist_ok=True)
    over = warped.copy()
    over[cv2.dilate(edges.astype(np.uint8), np.ones((2, 2), np.uint8)) > 0] = (40, 40, 230)
    for name, im in (("aligned", warped), ("overlay", over)):
        if not cv2.imwrite(f"{prefix}-{name}.png", im):
            return {"ok": False, "error": f"could not write {prefix}-{name}.png"}
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m atelier.handoff.layers", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render", help="render a layered design page into design, layers and depth map")
    r.add_argument("page", type=Path)
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--allow", type=Path, action="append", default=[],
                   help="another folder the page may load fonts or pictures from")
    c = sub.add_parser("check", help="measure how well a result kept the design's front layer")
    c.add_argument("layers", type=Path, help="the folder render wrote")
    c.add_argument("result", type=Path)
    c.add_argument("--out", type=Path, required=True, help="prefix for the aligned and overlay images")
    c.add_argument("--json", type=Path)
    a = ap.parse_args(argv)
    res = render(a.page, a.out, a.allow) if a.cmd == "render" else check(a.layers, a.result, a.out)
    if a.cmd == "check" and a.json:
        a.json.write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps(res, indent=1))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())

"""Split a layered design page into the files an image model needs, and measure what came back.

    python -m atelier.handoff.layers render design/index.html --out DIR
    python -m atelier.handoff.layers check DIR result.jpg --out PREFIX [--json report.json]

This is the tool for the design-handoff route (docs/routes/design-handoff.md): a coding model
owns layout and type, an image model owns depth, material and light.

The page contract:

- One ``index.html`` with one ``<div id="page">`` at the design's size. Fonts and pictures load
  only from files in the page's folder or in the shared ``docs/handoff/fonts`` folder (more with
  ``--allow DIR``); the render refuses the network and any other local file, and fails, listing
  them, if the page asked for anything refused or a font failed to load (Chromium would
  otherwise substitute a system face without a word).
- Inside it, one ``<section class="layer" data-layer="NAME" data-depth="N">`` per layer, each
  covering the whole page (``position:absolute; inset:0``), listed back to front. Depth 0 is the
  back; the highest depth is the front. Two layers may share a depth. ``html``, ``body`` and
  ``#page`` stay transparent: the ground belongs in the back layer.

``render`` opens the page in headless Chromium and writes:

- ``design.png``: the page as the reader sees it;
- ``layer-K.png``: each layer alone on a transparent ground (its name is in ``layers.json``);
- ``depth.png``: a grey depth map, back layers dark and front layers light, nearer layers
  painted over farther ones (the image model reads it as "what sits in front of what");
- ``layers.jpg``: a sheet of the layers and the depth map, for a person;
- ``layers.json``: size, layer names and depths.

``check`` measures edge agreement after registration. It finds one perspective transform from
the result back onto the design (SIFT features, RANSAC), matching features only outside the front
layer, so a front layer that moved as a whole is not registered back into place. When too little
behind it matches, it registers on the whole design and says so in ``registration`` and a
``warning``; a transform on fewer than 40 inliers, or on fewer than a quarter of the matches, is
refused on either attempt (``ok: false``), since another design or an unrelated picture fits that
well by chance. It warps the result into the design's frame and asks how many of the front
layer's edges (the type, usually) have an edge in the warped result within 2 px. The same edges
shifted 6 px diagonally give a comparison on the same picture, because a textured result (cloth,
paper) has edges everywhere; it is one deterministic offset, not a statistical chance level. Each
back layer's visible outline, taken from its own coverage (so a blind deboss counts as fully as a
bold shape) together with the marks painted inside it (a border on an opaque ground), is scored
the same way (``back_layers``; ``design_edges_within_6px`` scores the visible design's edges
away from the front layer as a whole), so a front layer that moved as a whole fails on one side
or the other whichever way the transform was fitted. Layer names must be unique, since the
scores are kept by name. A back layer the result
barely shows is listed in ``unverified_layers``: the check cannot vouch for the front layer's
position relative to it. When the
front layer has no edges to measure (an opaque front layer), ``check`` reports it as unmeasurable
instead of a score. The report records the result's file name, size and sha256, because the
score depends on the resolution of the file measured. Writes ``PREFIX-aligned.png`` and
``PREFIX-overlay.png`` (the design's front-layer outline in red and back edges in cyan over the
warped result). ``check`` needs ``design.png``, ``layers.json`` and every ``layer-K.png``.
It needs ``opencv-python-headless`` (``pip install .[handoff]``); ``render`` needs Node with
Playwright.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image

_NODE_RENDER = r"""
const {chromium} = require('playwright');
const fs = require('fs');
const path = require('path');
const url = require('url');
const [, page_, out, allowJson] = process.argv;
const real = f => { try { return fs.realpathSync(f); } catch (e) { return null; } };
const roots = JSON.parse(allowJson).map(real).filter(Boolean).map(r => r.endsWith(path.sep) ? r : r + path.sep);
const allowed = u => {
  if (!u.startsWith('file:')) return false;
  let f;
  try { f = real(url.fileURLToPath(u)); } catch (e) { return false; }
  return f !== null && roots.some(r => f.startsWith(r));
};
const say = o => console.log(JSON.stringify(o));
(async () => {
  const browser = await chromium.launch({args: ['--force-color-profile=srgb', '--disable-lcd-text']});
  try {
    const ctx = await browser.newContext({deviceScaleFactor: 1, offline: true, serviceWorkers: 'block'});
    const refused = [], failed = [];
    await ctx.route('**/*', r => {
      const u = r.request().url();
      if (allowed(u)) return r.continue();
      refused.push(u); return r.abort();
    });
    const p = await ctx.newPage();
    p.on('requestfailed', r => { if (!refused.includes(r.url())) failed.push(r.url()); });
    const pagePath = real(page_);
    if (!pagePath) { say({ok: false, error: `no such page: ${page_}`}); return; }
    await p.goto(url.pathToFileURL(pagePath).href, {waitUntil: 'load'});
    const box = await p.$('#page');
    if (!box) { say({ok: false, error: 'no <div id="page">'}); return; }
    // Set the final viewport first: a media query at the design's size can ask for other fonts
    // and pictures, and those are the ones the screenshots will use.
    const bb = await box.boundingBox();
    await p.setViewportSize({width: Math.ceil(bb.width), height: Math.ceil(bb.height)});
    const loadProblems = async () => {
      await p.evaluate(() => document.fonts.ready);
      await p.waitForTimeout(50);   // let a request started by the last change report back
      const fonts_failed = await p.evaluate(() => [...document.fonts].filter(f => f.status === 'error')
        .map(f => `${f.family} ${f.style} ${f.weight}`));
      return (refused.length || failed.length || fonts_failed.length) ? {ok: false,
        error: 'the page asked for files it may not load or could not load; a font or picture would be substituted',
        refused, failed, fonts_failed} : null;
    };
    let bad = await loadProblems();
    if (bad) { say(bad); return; }
    const layers = await p.$$eval('#page > .layer', ls => ls.map(l => ({
      name: l.dataset.layer, depth: l.dataset.depth})));
    if (!layers.length) { say({ok: false, error: 'no .layer sections'}); return; }
    const problems = [];
    let last = -1;
    layers.forEach((l, i) => {
      if (!l.name) problems.push(`layer ${i} has no data-layer name`);
      else if (layers.findIndex(m => m.name === l.name) !== i) problems.push(`layer ${i} repeats the name "${l.name}"; names must be unique`);
      if (!/^\d+$/.test(l.depth || '')) { problems.push(`layer ${i} (${l.name}) needs data-depth, a whole number 0 or more`); return; }
      l.depth = Number(l.depth);
      if (l.depth < last) problems.push(`layer ${i} (${l.name}) has depth ${l.depth} after depth ${last}; list layers back to front`);
      last = Math.max(last, l.depth);
    });
    if (!problems.length && Math.min(...layers.map(l => l.depth)) !== 0) problems.push('the back layer must have data-depth="0"');
    const grounds = await p.evaluate(() => ['html', 'body', '#page'].filter(s => {
      const st = getComputedStyle(document.querySelector(s));
      const c = st.backgroundColor;
      return (!/rgba\(.*,\s*0\)$/.test(c) && c !== 'transparent') || st.backgroundImage !== 'none'; }));
    if (grounds.length) problems.push(`${grounds.join(', ')} has a background; put the ground in the back layer so the others stay transparent`);
    if (problems.length) { say({ok: false, error: 'the page breaks the layer contract', problems}); return; }
    await box.screenshot({path: path.join(out, 'design.png')});
    const files = [];
    for (let i = 0; i < layers.length; i++) {
      await p.$$eval('#page > .layer', (ls, i) => ls.forEach((l, j) => {
        l.style.visibility = j === i ? 'visible' : 'hidden'; }), i);
      const f = `layer-${i}.png`;
      await box.screenshot({path: path.join(out, f), omitBackground: true});
      files.push(f);
    }
    // Anything asked for while the layers were shown one at a time counts too.
    bad = await loadProblems();
    if (bad) { say(bad); return; }
    say({ok: true, layers: layers.map((l, i) => ({...l, file: files[i]}))});
  } finally { await browser.close(); }
})().catch(e => say({ok: false, error: String(e)}));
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
    try:
        proc = subprocess.run([node, "-e", _NODE_RENDER, "--", str(page), str(out),
                               json.dumps([str(Path(r).resolve()) for r in roots])],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=timeout_s)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": f"render took longer than {timeout_s} s"}
    lines = [l for l in proc.stdout.splitlines() if l.startswith("{")]
    if not lines:
        return {"ok": False, "error": (proc.stderr or proc.stdout).strip()[-600:]}
    res = json.loads(lines[-1])
    if not res.get("ok"):
        return res
    layers = res["layers"]
    w, h = Image.open(out / "design.png").size   # the size the screenshots really have
    depth = depth_map(layers, out, w, h)
    Image.fromarray(depth).save(out / "depth.png")
    _sheet(layers, out, w, h)
    meta = {"width": w, "height": h, "layers": layers}
    (out / "layers.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return {"ok": True, **meta}


def _front_mask(meta: dict, layer_dir: Path) -> np.ndarray:
    top = max(l["depth"] for l in meta["layers"])
    mask = np.zeros((meta["height"], meta["width"]), np.uint8)
    for l in meta["layers"]:
        if l["depth"] == top:
            a = np.asarray(Image.open(layer_dir / l["file"]).convert("RGBA"))[..., 3]
            mask |= (a > 128).astype(np.uint8) * 255
    return mask


def edge_distance(picture_bgr: np.ndarray) -> np.ndarray:
    """Distance from every pixel to the nearest edge the picture shows."""
    import cv2
    grey = cv2.cvtColor(picture_bgr, cv2.COLOR_BGR2GRAY)
    found = cv2.Canny(cv2.GaussianBlur(grey, (5, 5), 0), 60, 160)
    return cv2.distanceTransform(255 - found, cv2.DIST_L2, 3)


def hits(dist: np.ndarray, edges: np.ndarray, tol: float = 2.0) -> float:
    """Share of the given edge pixels that have an edge in the picture within ``tol`` px."""
    return float((dist[edges] <= tol).mean()) if edges.any() else 0.0


def _layer_outlines(meta: dict, layer_dir: Path, top: int, near_front: np.ndarray) -> dict:
    """Each back layer's own visible edges, away from the front layer and the page's edge: the
    outline of what it covers, taken from its coverage (so a blind deboss or cloth on cloth is
    measured as fully as a bold shape), and the marks painted inside it (a border on an opaque
    ground), taken from its colours."""
    import cv2
    out = {}
    rgba = {l["file"]: np.asarray(Image.open(layer_dir / l["file"]).convert("RGBA")) for l in meta["layers"]}
    alpha = {f: im[..., 3] > 128 for f, im in rgba.items()}
    for l in meta["layers"]:
        if l["depth"] == top:
            continue
        a = alpha[l["file"]]
        # Only the visible part of the outline: a nearer layer hides the rest (its own edge is
        # measured under its own name).
        nearer = np.zeros_like(a)
        for m in meta["layers"]:
            if m["depth"] > l["depth"]:
                nearer |= alpha[m["file"]]
        hidden = cv2.dilate(nearer.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0
        grey = cv2.cvtColor(np.ascontiguousarray(rgba[l["file"]][..., :3]), cv2.COLOR_RGB2GRAY)
        painted = (cv2.Canny(cv2.GaussianBlur(grey, (5, 5), 0), 60, 160) > 0) & \
            (cv2.erode(a.astype(np.uint8), np.ones((5, 5), np.uint8)) > 0)
        e = ((cv2.Canny((a * 255).astype(np.uint8), 50, 150) > 0) | painted) & ~near_front & ~hidden
        e[:3], e[-3:], e[:, :3], e[:, -3:] = False, False, False, False
        if e.any():
            out[l["name"]] = e
    return out


MIN_INLIERS = 40       # a transform resting on fewer matched features is not trusted
MIN_INLIER_SHARE = 0.25  # nor one where most matches disagree with it


def _describe(path: Path) -> dict:
    data = path.read_bytes()
    with Image.open(path) as im:
        w, h = im.size
    return {"file": path.name, "width": w, "height": h, "sha256": hashlib.sha256(data).hexdigest()}


def _plausible(hom: np.ndarray, design_wh: tuple[int, int], result_wh: tuple[int, int]) -> bool:
    """Whether a result-to-design transform places the design in the result as a real picture
    of it: a convex quadrilateral neither tiny nor far larger than the result. RANSAC can return
    a degenerate fit that squeezes the result to a line or a point; warping by it gives an empty
    picture that scores 0."""
    import cv2
    try:
        inv = np.linalg.inv(hom)
    except np.linalg.LinAlgError:
        return False
    w, h = design_wh
    quad = cv2.perspectiveTransform(np.float32([[[0, 0]], [[w, 0]], [[w, h]], [[0, h]]]), inv)
    if not np.isfinite(quad).all() or not cv2.isContourConvex(quad.astype(np.float32)):
        return False
    # Squeezing the result to a line means stretching the design far past the result's frame.
    area, frame = cv2.contourArea(quad), result_wh[0] * result_wh[1]
    return 0.02 * frame <= area <= 4 * frame


def check(layer_dir: Path, result: Path, prefix: Path) -> dict:
    try:
        import cv2
    except ImportError:
        return {"ok": False, "error": "check needs opencv: pip install opencv-python-headless"}
    try:
        meta = json.loads((layer_dir / "layers.json").read_text(encoding="utf-8"))
        names = [l["name"] for l in meta["layers"]]
        if len(set(names)) != len(names):
            return {"ok": False, "error": "layer names must be unique; measurements are kept by name"}
        front = _front_mask(meta, layer_dir)
    except (OSError, ValueError, KeyError) as e:
        return {"ok": False, "error": f"could not read the layer folder: {e}"}
    design = cv2.imread(str(layer_dir / "design.png"))
    got = cv2.imread(str(result))
    if design is None or got is None:
        return {"ok": False, "error": "could not read design.png or the result"}
    h, w = design.shape[:2]
    if front.shape != (h, w):
        return {"ok": False, "error": "the front layer and design.png differ in size"}
    measured = {"result": _describe(result)}
    edges = cv2.Canny(front, 50, 150) > 0
    if not edges.any():
        return {"ok": False, "unmeasurable": True, **measured,
                "error": "the front layer has no edges to measure (is it opaque?)"}
    # The back: each back layer's outline, away from the front layer. Scored under the same
    # transform, they show a front layer that moved as a whole even when the transform had to
    # be fitted on the front layer itself (one side or the other then fails), and a back layer
    # the result dropped.
    near_front = cv2.dilate(front, np.ones((9, 9), np.uint8)) > 0
    try:
        outlines = _layer_outlines(meta, layer_dir, max(l["depth"] for l in meta["layers"]), near_front)
    except OSError as e:
        return {"ok": False, **measured, "error": f"could not read the layer folder: {e}"}
    back_edges = np.zeros_like(near_front)
    for e in outlines.values():
        back_edges |= e
    grey_design = cv2.cvtColor(design, cv2.COLOR_BGR2GRAY)
    # The visible design's own edges away from the front layer, whatever layer they belong to.
    design_edges = (cv2.Canny(cv2.GaussianBlur(grey_design, (5, 5), 0), 60, 160) > 0) & ~near_front
    design_edges[:3], design_edges[-3:], design_edges[:, :3], design_edges[:, -3:] = False, False, False, False
    # Register on everything except the front layer, so a front layer that moved as a whole
    # shows up as moved instead of being registered back into place.
    # (eroded well clear of it, so no feature descriptor reaches into the front layer)
    behind = cv2.erode(255 - front, np.ones((41, 41), np.uint8))
    sift = cv2.SIFT_create(8000)
    k2, d2 = sift.detectAndCompute(cv2.cvtColor(got, cv2.COLOR_BGR2GRAY), None)
    if d2 is None:
        return {"ok": False, **measured, "error": "no features in the result"}
    fit, best = None, (0, 0)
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
        if hom is None or not _plausible(hom, (w, h), (got.shape[1], got.shape[0])):
            continue
        n = int(inliers.sum())
        best = max(best, (n, len(good)))
        # A fit on a handful of inliers, or on a minority of the matches, is a coincidence
        # (another design, an unrelated picture), on either attempt.
        if n >= MIN_INLIERS and n >= MIN_INLIER_SHARE * len(good):
            fit = registration, good, hom, inliers
            break
    if fit is None:
        return {"ok": False, **measured, "best_inliers": best[0], "best_matches": best[1],
                "error": f"no trustworthy transform (needs {MIN_INLIERS}+ inliers and "
                         f"{MIN_INLIER_SHARE:.0%} of matches); the result lost the design or is "
                         "not this design"}
    registration, good, hom, inliers = fit
    warped = cv2.warpPerspective(got, hom, (w, h))
    shifted = np.roll(np.roll(edges, 6, 0), 6, 1)
    dist = edge_distance(warped)
    report = {"ok": True, **measured, "registration": registration,
              "matches": len(good), "inliers": int(inliers.sum()),
              "front_edges_within_2px": round(hits(dist, edges), 3),
              "shifted_6px": round(hits(dist, shifted), 3),
              "back_edges_within_2px": round(hits(dist, back_edges), 3) if back_edges.any() else None,
              # Stacked material (paper on spacers, deboss) moves back edges a few px into
              # their shadows; a layer moved as a whole misses by far more than 6 px.
              "back_edges_within_6px": round(hits(dist, back_edges, 6.0), 3) if back_edges.any() else None,
              "design_edges_within_6px": round(hits(dist, design_edges, 6.0), 3) if design_edges.any() else None,
              "back_layers": {n: {"edge_px": int(e.sum()), "within_2px": round(hits(dist, e), 3),
                                  "within_6px": round(hits(dist, e, 6.0), 3)}
                              for n, e in outlines.items()}}
    # A back layer whose outline the result barely shows (a blind deboss in flat light, a layer
    # the model dropped) cannot vouch for where the front layer sits relative to it.
    report["unverified_layers"] = [n for n, v in report["back_layers"].items() if v["within_6px"] < 0.5]
    if report["unverified_layers"]:
        report["warning_layers"] = ("these back layers show too few of their edges in the result "
                                    "to confirm the front layer did not move relative to them")
    if registration == "whole_design":
        report["warning"] = ("too little behind the front layer registered; registered on the "
                             "whole design. Compare back_edges_within_2px: a front layer moved "
                             "as a whole scores high on one side and low on the other")
    prefix.parent.mkdir(parents=True, exist_ok=True)
    over = warped.copy()
    thick = np.ones((2, 2), np.uint8)
    over[cv2.dilate(back_edges.astype(np.uint8), thick) > 0] = (220, 200, 0)   # back: cyan
    over[cv2.dilate(edges.astype(np.uint8), thick) > 0] = (40, 40, 230)        # front: red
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
        a.json.write_text(json.dumps(res, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=1))
    return 0 if res.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())

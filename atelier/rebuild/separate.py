"""Rebuild a generated flat design as spot-colour separations, one vector layer per ink.

    python -m atelier.rebuild.separate design.jpg 5 OUT [--knock x0,y0,x1,y1 ...] [--knock-ink I] [--keep I,J]

This is the tool for the design-rebuild route (docs/routes/design-rebuild.md): an image model
made the design; a coding model turns it into something a printer can use.

What it does:

1. Finds K inks with k-means on a median-filtered copy (seeded, so a rerun gives the same inks).
   Inks are numbered by area, largest first; ink 0 is the ground.
2. Labels every pixel with its nearest ink and smooths the label map with a 5 px mode filter,
   which removes JPEG speckle and single-pixel misregistration.
3. Optionally knocks out boxes (``--knock``), usually the generated lettering, so the type can
   be reset in code on top. Inside a box, every ink not listed in ``--keep`` becomes
   ``--knock-ink`` (default: the ground), so a die-cut border or a shadow that runs through the
   box survives.
4. Traces each ink but the ground with ``potrace`` at ``--scale`` times the size and stacks the
   layers largest first over a ground rectangle.

Writes ``OUT/ink-N.svg`` (one per ink), ``OUT/art.svg`` (all inks stacked, ground included) and
``OUT/inks.json`` (hex per ink, pixel area per ink, size). Needs the ``potrace`` command.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter


def kmeans_inks(pixels: np.ndarray, k: int, seed: int = 0, iters: int = 30, sample: int = 60000) -> np.ndarray:
    """Return k ink colours (k x 3, float) for an (N, 3) array of RGB pixels."""
    rng = np.random.default_rng(seed)
    pts = pixels[rng.choice(len(pixels), min(sample, len(pixels)), replace=False)].astype(float)
    # k-means++ seeding
    cent = [pts[rng.integers(len(pts))]]
    for _ in range(1, k):
        d = np.min(((pts[:, None, :] - np.array(cent)[None]) ** 2).sum(2), axis=1)
        cent.append(pts[rng.choice(len(pts), p=d / d.sum())] if d.sum() > 0 else pts[rng.integers(len(pts))])
    cent = np.array(cent)
    for _ in range(iters):
        lab = np.argmin(((pts[:, None, :] - cent[None]) ** 2).sum(2), axis=1)
        new = np.array([pts[lab == i].mean(0) if np.any(lab == i) else cent[i] for i in range(k)])
        if np.allclose(new, cent, atol=0.5):
            break
        cent = new
    return cent


def label_inks(img: Image.Image, k: int, seed: int = 0) -> tuple[np.ndarray, list[str]]:
    """Label each pixel with an ink index (0 = largest area) and return the label map and hex inks."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    arr = np.asarray(rgb.filter(ImageFilter.MedianFilter(3))).reshape(-1, 3).astype(float)
    cent = kmeans_inks(arr, k, seed=seed)
    lab = np.empty(len(arr), dtype=np.int64)
    for s in range(0, len(arr), 200000):  # chunked nearest-ink assignment
        lab[s:s + 200000] = np.argmin(((arr[s:s + 200000, None, :] - cent[None]) ** 2).sum(2), axis=1)
    order = np.argsort(-np.bincount(lab, minlength=k))
    remap = np.empty(k, dtype=np.int64)
    remap[order] = np.arange(k)
    lab = remap[lab].reshape(h, w)
    cent = cent[order]
    lab = np.asarray(Image.fromarray(lab.astype(np.uint8)).filter(ImageFilter.ModeFilter(5))).astype(np.int64)
    hexes = ["#%02x%02x%02x" % tuple(int(round(c)) for c in cc) for cc in cent]
    return lab, hexes


def knock_out(lab: np.ndarray, boxes: list[tuple[int, int, int, int]], ink: int, keep: list[int]) -> np.ndarray:
    """Inside each box, turn every ink not in ``keep`` into ``ink``."""
    lab = lab.copy()
    for x0, y0, x1, y1 in boxes:
        sub = lab[y0:y1, x0:x1]
        sub[~np.isin(sub, keep + [ink])] = ink
    return lab


def trace(lab: np.ndarray, hexes: list[str], out: Path, scale: int = 2, ground: int = 0) -> Path:
    if shutil.which("potrace") is None:
        raise SystemExit("separate: the potrace command is not installed")
    out.mkdir(parents=True, exist_ok=True)
    h, w = lab.shape
    layers = []
    for i, colour in enumerate(hexes):
        if i == ground or not np.any(lab == i):
            continue
        mask = Image.fromarray(((lab != i) * 255).astype(np.uint8))  # potrace traces black
        big = mask.resize((w * scale, h * scale), Image.BILINEAR).point(lambda v: 255 if v > 127 else 0).convert("1")
        pbm = out / f"ink-{i}.pbm"
        svg = out / f"ink-{i}.svg"
        big.save(pbm)
        subprocess.run(["potrace", "-s", "-t", "6", "-a", "1.0", "-O", "0.4", "--flat", "-C", colour,
                        "-o", str(svg), str(pbm)], check=True)
        pbm.unlink()
        text = svg.read_text()
        layers.append(f'<g id="ink-{i}">' + text[text.index("<g"):text.rindex("</g>") + 4] + "</g>")
    vw, vh = w * scale, h * scale
    art = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {vw} {vh}">'
           f'<rect width="{vw}" height="{vh}" fill="{hexes[ground]}"/>' + "".join(layers) + "</svg>")
    (out / "art.svg").write_text(art)
    return out / "art.svg"


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("k", type=int, help="number of inks, ground included")
    ap.add_argument("out")
    ap.add_argument("--knock", nargs="*", default=[], help="boxes x0,y0,x1,y1 to clear for type reset in code")
    ap.add_argument("--knock-ink", type=int, default=0, help="ink that fills a knocked-out box (default: ground)")
    ap.add_argument("--keep", default="", help="inks left untouched inside knock boxes, e.g. 0,4")
    ap.add_argument("--scale", type=int, default=2, help="trace at this multiple of the input size")
    ap.add_argument("--seed", type=int, default=0)
    a = ap.parse_args(argv)
    img = Image.open(a.image)
    lab, hexes = label_inks(img, a.k, seed=a.seed)
    boxes = [tuple(int(v) for v in b.split(",")) for b in a.knock]
    keep = [int(v) for v in a.keep.split(",")] if a.keep else []
    lab = knock_out(lab, boxes, a.knock_ink, keep)
    out = Path(a.out)
    trace(lab, hexes, out, scale=a.scale)
    info = {"size": list(img.size), "inks": hexes, "area": [int((lab == i).sum()) for i in range(a.k)]}
    (out / "inks.json").write_text(json.dumps(info, indent=1))
    print(json.dumps(info))


if __name__ == "__main__":
    main()

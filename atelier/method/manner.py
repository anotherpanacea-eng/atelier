"""A manner ruler: measure study works and a canvas the same way, and print them side by side.

    python -m atelier.method.manner STUDY.jpg                 # measure one picture
    python -m atelier.method.manner plate.png --against STUDY1.jpg STUDY2.jpg

Measure the study works first, before painting, to learn the manner in numbers; measure the plate
afterwards with the same ruler. The numbers describe; they are not targets. They confirm what the
eye saw, a plate can match every number and still be dead, and a number pushed toward a study's
value by any means that works (scattered hard marks raise every count here) makes the picture
worse. So the tool prints each picture's numbers side by side, with no difference between them,
and beside each number the range it takes across the picture's four quarters (for the dominant
direction, the shortest arc that holds all four): the studies differ
from one another and from quarter to quarter, and so may the plate. Pictures are scaled to WORK px
on the long side first, so sizes compare.

- palette: OKLab colour, lightly blurred, in steps; ``mixes90`` is how many steps cover 90% of the
  picture, ``effective`` is exp(entropy) of the step shares.
- tone_in_patch: spread (std) of lightness inside a small window, at the 10th, 50th and 90th
  percentile of places: low means flat fills, high means broken colour.
- edges: share of cells that are edges, and the share of those that are hard (see ``look``).
- colour: OKLab chroma at the 50th and 90th percentile of places; ``warm`` and ``cool``, the
  shares of the coloured places (chroma above COLOURED) whose hue lies in the reds to yellows or
  the greens-blue to violets; ``broken``, the median spread of hue and chroma (a and b) inside a
  small window, x100, which stays high where colour breaks at one lightness.
- direction: the way marks run (across the lightness gradient), from the structure tensor:
  ``dominant`` angle in degrees (0 along x, 90 down y), ``spread`` (how many 15 degree bins carry
  the marks, out of 12) and ``coherence`` (0 no direction, 1 all one way).

The idea of measuring a sample's manner and a canvas with one ruler comes from aibrush
(github.com/neokrasav4ik/aibrush); this code is written fresh.
"""
from __future__ import annotations

import argparse
import json

import numpy as np
from PIL import Image
from scipy import ndimage

from atelier.method import look

WORK = 1000
L_STEP, AB_STEP = 0.04, 0.02
PATCH = 0.02          # tone window as a share of the long side
DIRECTION_BINS = 12
COLOURED = 0.03       # OKLab chroma above which a place counts as coloured
WARM_HUES = ((0.0, 115.0), (345.0, 360.0))   # OKLab hue degrees: reds, oranges, yellows
COOL_HUES = ((160.0, 300.0),)                 # cyans, blues, violets
NOTE = ("These numbers describe; they are not targets. Read them beside the pictures, never "
        "instead of them, and never change a plate only to move a number.")


def _work(image):
    a = look.load(image)
    scale = WORK / max(a.shape[:2])
    if abs(scale - 1) > 1e-6:
        im = look.to_image(a)
        im = im.resize((max(1, round(im.width * scale)), max(1, round(im.height * scale))),
                       Image.LANCZOS)
        a = look.load(im)
    return a


def _effective(shares):
    p = shares[shares > 0]
    return float(np.exp(-(p * np.log(p)).sum()))


def palette(srgb):
    lab = look.oklab(look.squint(srgb, 0.0025))
    keys = np.stack([np.floor(lab[..., 0] / L_STEP), np.floor(lab[..., 1] / AB_STEP),
                     np.floor(lab[..., 2] / AB_STEP)], -1).reshape(-1, 3).astype(np.int64)
    _, counts = np.unique(keys, axis=0, return_counts=True)
    shares = np.sort(counts)[::-1] / counts.sum()
    mixes90 = int(np.searchsorted(np.cumsum(shares), 0.9) + 1)
    return {"mixes90": mixes90, "effective": round(_effective(shares), 2)}


def tone_in_patch(srgb):
    L = look.lightness(srgb)
    size = max(3, round(PATCH * max(L.shape)))
    m = ndimage.uniform_filter(L, size)
    v = np.maximum(ndimage.uniform_filter(L * L, size) - m * m, 0)
    sd = np.sqrt(v) * 255
    p10, p50, p90 = np.percentile(sd, [10, 50, 90])
    return {"p10": round(float(p10), 2), "p50": round(float(p50), 2), "p90": round(float(p90), 2)}


def _in(h, spans):
    return np.any([(h >= lo) & (h < hi) for lo, hi in spans], axis=0)


def colour(srgb):
    lab = look.oklab(srgb)
    a, b = lab[..., 1], lab[..., 2]
    chroma = np.hypot(a, b)
    hue = np.degrees(np.arctan2(b, a)) % 360
    coloured = chroma > COLOURED
    n = int(coloured.sum())
    size = max(3, round(PATCH * max(a.shape)))
    spread = 0
    for ch in (a, b):
        m = ndimage.uniform_filter(ch, size)
        spread = spread + np.maximum(ndimage.uniform_filter(ch * ch, size) - m * m, 0)
    p50, p90 = np.percentile(chroma, [50, 90])
    return {"chroma_p50": round(float(p50), 3), "chroma_p90": round(float(p90), 3),
            "warm": round(float(_in(hue[coloured], WARM_HUES).sum() / n), 3) if n else None,
            "cool": round(float(_in(hue[coloured], COOL_HUES).sum() / n), 3) if n else None,
            "broken": round(float(np.median(np.sqrt(spread))) * 100, 2)}


def edge_stats(srgb, cells=None):
    """Edge share and hard share; ``cells`` is a (hard, soft) pair already found on a larger
    picture, so a quarter is read with the whole picture's ruler."""
    hard, soft = cells if cells is not None else look.edge_cells(srgb)[:2]
    n = hard.size
    e = hard.sum() + soft.sum()
    return {"share": round(float(e / n), 4), "hard": round(float(hard.sum() / e), 3) if e else 0.0}


def direction(srgb):
    L = look.lightness(srgb)
    gy, gx = ndimage.sobel(L, 0), ndimage.sobel(L, 1)
    sigma = 0.01 * max(L.shape)
    jxx = ndimage.gaussian_filter(gx * gx, sigma)
    jyy = ndimage.gaussian_filter(gy * gy, sigma)
    jxy = ndimage.gaussian_filter(gx * gy, sigma)
    gap = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2)
    energy = jxx + jyy
    coherence = np.where(energy > 1e-12, gap / np.maximum(energy, 1e-12), 0)
    # Gradient angle, then turned 90 degrees: marks run across the gradient.
    angle = (np.degrees(0.5 * np.arctan2(2 * jxy, jxx - jyy)) + 90) % 180
    weight = gap
    if weight.sum() <= 0:
        return {"dominant": None, "spread": 0.0, "coherence": 0.0}
    hist, _ = np.histogram(angle, bins=DIRECTION_BINS, range=(0, 180), weights=weight)
    shares = hist / hist.sum()
    dominant = (np.argmax(hist) + 0.5) * 180 / DIRECTION_BINS
    return {"dominant": round(float(dominant), 1), "spread": round(_effective(shares), 2),
            "coherence": round(float((coherence * energy).sum() / energy.sum()), 3)}


def _numbers(a, cells=None):
    return {"palette": palette(a), "tone_in_patch": tone_in_patch(a), "colour": colour(a),
            "edges": edge_stats(a, cells), "direction": direction(a)}


def measure(image):
    return _numbers(_work(image))


def _arc(angles):
    """The shortest arc, [start, end] in degrees on the 180 degree circle of directions, that holds
    every angle; start above end means the arc runs through 0."""
    a = sorted(x % 180 for x in angles)
    gaps = [(a[(i + 1) % len(a)] - a[i]) % 180 for i in range(len(a))]
    widest = max(range(len(a)), key=lambda i: gaps[i]) if len(a) > 1 else 0
    return [a[(widest + 1) % len(a)], a[widest]]


def quarters(image):
    """The range, [low, high], each number takes across the picture's four quarters. Edges are
    found once on the whole picture and counted per quarter."""
    a = _work(image)
    H, W = a.shape[:2]
    h, w = H // 2, W // 2
    hard, soft, cell = look.edge_cells(a)
    parts = []
    for y0, y1 in ((0, h), (h, H)):
        for x0, x1 in ((0, w), (w, W)):
            cy = slice(y0 // cell, -(-y1 // cell))
            cx = slice(x0 // cell, -(-x1 // cell))
            parts.append(_numbers(a[y0:y1, x0:x1], (hard[cy, cx], soft[cy, cx])))
    out = {}
    for group, values in parts[0].items():
        out[group] = {}
        for key in values:
            vs = [p[group][key] for p in parts if p[group][key] is not None]
            if not vs:
                out[group][key] = None
            elif group == "direction" and key == "dominant":
                out[group][key] = _arc(vs)
            else:
                out[group][key] = [min(vs), max(vs)]
    return out


def describe(image):
    return {"whole": measure(image), "quarters": quarters(image)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image")
    ap.add_argument("--against", nargs="+", default=[], help="more pictures, measured the same way")
    args = ap.parse_args(argv)
    if not args.against:  # one picture: its numbers at the top level, as before
        print(json.dumps({**measure(args.image), "quarters": quarters(args.image), "note": NOTE},
                         indent=1))
        return
    pictures = {}
    for path in [args.image] + args.against:
        pictures[path] = describe(path)
    print(json.dumps({"note": NOTE, "pictures": pictures}, indent=1))


if __name__ == "__main__":
    main()

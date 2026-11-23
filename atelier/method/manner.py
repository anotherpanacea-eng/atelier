"""A manner ruler: measure a study work and a canvas the same way, and print the difference.

    python -m atelier.method.manner STUDY.jpg                 # measure one picture
    python -m atelier.method.manner STUDY.jpg --against plate.png

Measure the study works first, before painting, to learn the manner in numbers; measure the plate
afterwards with the same ruler. The numbers confirm the eye; they don't replace it, and a plate
can match every number and still be dead. Pictures are scaled to WORK px on the long side first,
so sizes compare.

- palette: OKLab colour, lightly blurred, in steps; ``mixes90`` is how many steps cover 90% of the
  picture, ``effective`` is exp(entropy) of the step shares.
- tone_in_patch: spread (std) of lightness inside a small window, at the 10th, 50th and 90th
  percentile of places: low means flat fills, high means broken colour.
- edges: share of cells that are edges, and the share of those that are hard (see ``look``).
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


def edge_stats(srgb):
    hard, soft, _ = look.edge_cells(srgb)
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


def measure(image):
    a = _work(image)
    return {"palette": palette(a), "tone_in_patch": tone_in_patch(a), "edges": edge_stats(a),
            "direction": direction(a)}


def difference(a, b):
    """``b`` minus ``a`` for every number the two measures share (direction angle as the
    smaller turn between them)."""
    out = {}
    for group, values in a.items():
        out[group] = {}
        for key, va in values.items():
            vb = b[group][key]
            if va is None or vb is None:
                out[group][key] = None
            elif group == "direction" and key == "dominant":
                d = (vb - va + 90) % 180 - 90
                out[group][key] = round(d, 1)
            else:
                out[group][key] = round(vb - va, 4)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("image")
    ap.add_argument("--against", help="a second picture, measured the same way")
    args = ap.parse_args(argv)
    first = measure(args.image)
    if not args.against:
        print(json.dumps(first, indent=1))
        return
    second = measure(args.against)
    print(json.dumps({"first": first, "second": second,
                      "second_minus_first": difference(first, second)}, indent=1))


if __name__ == "__main__":
    main()

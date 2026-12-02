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
- edges: share of cells that are edges, and the share of those that are hard (see ``look``;
  0 for a whole picture with no edges; a quarter with none is left out of the range).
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


def _fields(srgb):
    """Per-place maps of everything the ruler reads, made once on the whole picture so that a
    quarter is summarized with the same windows, blur and edge cells as the whole."""
    long_side = max(srgb.shape[:2])
    size = max(3, round(PATCH * long_side))
    lab = look.oklab(srgb)
    L, a, b = lab[..., 0], lab[..., 1], lab[..., 2]
    sq = look.oklab(look.squint(srgb, 0.0025))
    keys = np.stack([np.floor(sq[..., 0] / L_STEP), np.floor(sq[..., 1] / AB_STEP),
                     np.floor(sq[..., 2] / AB_STEP)], -1).astype(np.int64)

    def spread(ch):
        m = ndimage.uniform_filter(ch, size)
        return np.maximum(ndimage.uniform_filter(ch * ch, size) - m * m, 0)

    gy, gx = ndimage.sobel(L, 0), ndimage.sobel(L, 1)
    sigma = 0.01 * long_side
    jxx = ndimage.gaussian_filter(gx * gx, sigma)
    jyy = ndimage.gaussian_filter(gy * gy, sigma)
    jxy = ndimage.gaussian_filter(gx * gy, sigma)
    hard, soft, cell = look.edge_cells(srgb)
    return {"keys": keys, "tone": np.sqrt(spread(L)) * 255, "chroma": np.hypot(a, b),
            "hue": np.degrees(np.arctan2(b, a)) % 360, "broken": np.sqrt(spread(a) + spread(b)),
            "gap": np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2), "energy": jxx + jyy,
            # gradient angle turned 90 degrees: marks run across the gradient
            "angle": (np.degrees(0.5 * np.arctan2(2 * jxy, jxx - jyy)) + 90) % 180,
            "hard": hard, "soft": soft, "cell": cell}


def _in(h, spans):
    return np.any([(h >= lo) & (h < hi) for lo, hi in spans], axis=0)


def _summary(f, ys=slice(None), xs=slice(None), cy=slice(None), cx=slice(None)):
    """The numbers for one region: pixels ``ys, xs``, edge cells ``cy, cx``."""
    keys = f["keys"][ys, xs].reshape(-1, 3)
    _, counts = np.unique(keys, axis=0, return_counts=True)
    shares = np.sort(counts)[::-1] / counts.sum()
    p10, p50, p90 = np.percentile(f["tone"][ys, xs], [10, 50, 90])
    chroma, hue = f["chroma"][ys, xs], f["hue"][ys, xs]
    coloured = chroma > COLOURED
    n = int(coloured.sum())
    c50, c90 = np.percentile(chroma, [50, 90])
    hard, soft = f["hard"][cy, cx], f["soft"][cy, cx]
    e = int(hard.sum() + soft.sum())
    gap, energy, angle = f["gap"][ys, xs], f["energy"][ys, xs], f["angle"][ys, xs]
    if gap.sum() > 0:
        hist, _ = np.histogram(angle, bins=DIRECTION_BINS, range=(0, 180), weights=gap)
        direction = {"dominant": round(float((np.argmax(hist) + 0.5) * 180 / DIRECTION_BINS), 1),
                     "spread": round(_effective(hist / hist.sum()), 2),
                     "coherence": round(float(gap.sum() / energy.sum()), 3)}
    else:
        direction = {"dominant": None, "spread": 0.0, "coherence": 0.0}
    return {
        "palette": {"mixes90": int(np.searchsorted(np.cumsum(shares), 0.9) + 1),
                    "effective": round(_effective(shares), 2)},
        "tone_in_patch": {"p10": round(float(p10), 2), "p50": round(float(p50), 2),
                          "p90": round(float(p90), 2)},
        "colour": {"chroma_p50": round(float(c50), 3), "chroma_p90": round(float(c90), 3),
                   "warm": round(float(_in(hue[coloured], WARM_HUES).sum() / n), 3) if n else None,
                   "cool": round(float(_in(hue[coloured], COOL_HUES).sum() / n), 3) if n else None,
                   "broken": round(float(np.median(f["broken"][ys, xs])) * 100, 2)},
        "edges": {"share": round(float(e / hard.size), 4) if hard.size else 0.0,
                  "hard": round(float(hard.sum() / e), 3) if e else None},
        "direction": direction,
    }


def measure(image):
    out = _summary(_fields(_work(image)))
    if out["edges"]["hard"] is None:  # the whole picture keeps a number; quarters skip it
        out["edges"]["hard"] = 0.0
    return out


def _arc(angles):
    """The shortest arc, [start, end] in degrees on the 180 degree circle of directions, that holds
    every angle; start above end means the arc runs through 0."""
    a = sorted(x % 180 for x in angles)
    gaps = [(a[(i + 1) % len(a)] - a[i]) % 180 for i in range(len(a))]
    widest = max(range(len(a)), key=lambda i: gaps[i]) if len(a) > 1 else 0
    return [a[(widest + 1) % len(a)], a[widest]]


def quarters(image):
    """The range, [low, high], each number takes across the picture's four quarters. Every map is
    made once on the whole picture; each pixel and each edge cell (by its centre) belongs to
    exactly one quarter."""
    f = _fields(_work(image))
    H, W = f["tone"].shape
    h, w, cell = H // 2, W // 2, f["cell"]
    ch = sum((i + 0.5) * cell < h for i in range(f["hard"].shape[0]))
    cw = sum((j + 0.5) * cell < w for j in range(f["hard"].shape[1]))
    parts = [_summary(f, slice(y0, y1), slice(x0, x1), slice(c0, c1), slice(d0, d1))
             for (y0, y1, c0, c1) in ((0, h, 0, ch), (h, H, ch, None))
             for (x0, x1, d0, d1) in ((0, w, 0, cw), (w, W, cw, None))]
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
    pictures = [{"path": path, **describe(path)} for path in [args.image] + args.against]
    out = {"note": NOTE, "pictures": pictures}
    if len(pictures) == 2:  # the two-picture shape callers read before, without the difference
        out["first"], out["second"] = pictures[0]["whole"], pictures[1]["whole"]
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()

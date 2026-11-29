"""Where do two plates differ? A check for controlled A/B studies.

    python -m atelier.method.abdiff A.png B.png [--box X0,Y0,X1,Y1] [--map DIFF.png] [--json OUT.json]

An A/B study keeps everything fixed but one thing, so its plates should differ only where that one
thing is. This reports how many pixels differ, the bounding box of the differences, and the largest
and mean channel difference. With ``--box`` (left, top, right, bottom, right and bottom exclusive)
it also counts the differing pixels outside the box; the verdict is "contained" when that count is
zero and "leaked" otherwise, and the exit status is 0 only for "contained" (or, without a box,
for "identical" and "different" alike). ``--map`` writes a grey map of where the plates differ
(white = no difference), to look at, never to paint from.

It compares decoded pixels, so a PNG and its re-encoded copy compare equal. Compare the lossless
renders, not JPEG copies: JPEG blocks spill a change into its neighbours.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image


def _pixels(image) -> np.ndarray:
    im = image if isinstance(image, Image.Image) else Image.open(image)
    return np.asarray(im.convert("RGB"), dtype=np.int16)


def parse_box(text: str):
    parts = [int(p) for p in text.replace(" ", "").split(",")]
    if len(parts) != 4:
        raise ValueError("a box is four integers: left,top,right,bottom")
    x0, y0, x1, y1 = parts
    if x1 <= x0 or y1 <= y0:
        raise ValueError("a box needs right > left and bottom > top")
    return x0, y0, x1, y1


def compare(a, b, box=None) -> dict:
    """Compare two images of the same size. ``box`` is (left, top, right, bottom), exclusive."""
    pa, pb = _pixels(a), _pixels(b)
    if pa.shape != pb.shape:
        raise ValueError(f"sizes differ: {pa.shape[1]}x{pa.shape[0]} vs {pb.shape[1]}x{pb.shape[0]}")
    delta = np.abs(pa - pb).max(axis=2)
    changed = delta > 0
    h, w = changed.shape
    report = {"size": [w, h], "pixels": int(h * w), "differing": int(changed.sum()),
              "max_diff": int(delta.max()), "mean_diff_where_differing": 0.0, "bbox": None}
    if report["differing"]:
        ys, xs = np.nonzero(changed)
        report["bbox"] = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
        report["mean_diff_where_differing"] = round(float(delta[changed].mean()), 3)
    if box is None:
        report["verdict"] = "different" if report["differing"] else "identical"
        return report
    x0, y0, x1, y1 = box
    inside = np.zeros_like(changed)
    inside[max(0, y0):max(0, y1), max(0, x0):max(0, x1)] = True
    report["box"] = list(box)
    report["differing_inside_box"] = int((changed & inside).sum())
    report["differing_outside_box"] = int((changed & ~inside).sum())
    report["verdict"] = "leaked" if report["differing_outside_box"] else "contained"
    return report


def diff_map(a, b) -> Image.Image:
    """A grey picture of where two plates differ: white where equal, darker where they differ more."""
    delta = np.abs(_pixels(a) - _pixels(b)).max(axis=2).astype(np.float64)
    if delta.max() > 0:
        delta = delta / delta.max()
    return Image.fromarray((255 * (1.0 - delta)).round().astype(np.uint8), "L")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("a")
    ap.add_argument("b")
    ap.add_argument("--box", type=parse_box, help="left,top,right,bottom of the region allowed to differ")
    ap.add_argument("--map", help="write a grey difference map here")
    ap.add_argument("--json", help="also write the report here")
    args = ap.parse_args(argv)
    report = compare(args.a, args.b, box=args.box)
    if args.map:
        diff_map(args.a, args.b).save(args.map)
    text = json.dumps(report, indent=2)
    if args.json:
        Path(args.json).write_text(text + "\n", encoding="utf-8")
    print(text)
    if report["verdict"] == "leaked":
        print(f"abdiff: LEAKED ({report['differing_outside_box']} pixels differ outside the box)",
              file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

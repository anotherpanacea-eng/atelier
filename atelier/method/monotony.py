"""A monotony mirror: what a set of strokes has in common, and whether their places look like a grid.

    python -m atelier.method.monotony strokes.jsonl
    python -m atelier.method.monotony strokes.jsonl --group passage

It reads an optional stroke log a painter writes from its own code, one JSON object per stroke:

    {"points": [[x, y], ...], "width": 6, "color": [r, g, b], "pressure": 0.7, "load": 0.4,
     "passage": "sky"}

Only "points" is required; "bent" is measured only on strokes with at least four logged points.
"pressure" may be a number or a list along the stroke; "color" is sRGB 0..255 (a log written
entirely in 0..1 is rescaled). Any other key can group strokes (``--group``). The painter's script
writes the log itself; it imports nothing from atelier.

Strokes laid by a person differ from one another in load, pressure, length and angle. For each
attribute the mirror prints its narrowness, 1 - ln(n_eff) / ln(min(6, n)), where n_eff is
exp(entropy) of the attribute's binned values: 0 means as varied as the count allows, 1 means the
same everywhere. "bent" is different: it is the share of strokes whose path runs at least 5% longer
than their chord, since most strokes a person lays are near straight and a narrow bend says nothing.
Placement is the Clark-Evans ratio of stroke centres (about 1 for chance, above 1
for even spacing, below 1 for clumps) and the spread of nearest-neighbour distances (near 0 for a
grid). It states facts and says nothing about what to do: a passage laid in one width and one
direction can be exactly right, so look at the picture before changing any stroke.

The idea comes from aibrush's monotony mirror (github.com/neokrasav4ik/aibrush); this code is
written fresh.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import defaultdict

import numpy as np
from scipy.spatial import cKDTree

SAME = 0.8  # narrowness at or above which an attribute is reported as the same everywhere
BENT = 1.05  # path length over chord at or above which a stroke counts as bent
BEND_POINTS = 4  # fewer logged points than this say nothing about how a stroke curves


def _features(stroke, colour_scale=1.0):
    p = np.asarray(stroke["points"], float).reshape(-1, 2)
    seg = np.diff(p, axis=0)
    length = float(np.hypot(seg[:, 0], seg[:, 1]).sum()) if len(p) > 1 else 0.0
    chord_v = p[-1] - p[0]
    chord = float(np.hypot(*chord_v))
    f = {"length": length,
         "angle": float(np.degrees(np.arctan2(chord_v[1], chord_v[0])) % 180) if chord > 0 else None,
         # a closed path (a loop back to its start) is as bent as a stroke can be
         "bend": (length / chord if chord > 0 else math.inf if length > 0 else None)
                 if len(p) >= BEND_POINTS else None,
         "centre": p.mean(axis=0)}
    if "width" in stroke:
        f["width"] = float(stroke["width"])
    if "pressure" in stroke:
        f["pressure"] = float(np.mean(stroke["pressure"]))
    if "load" in stroke:
        f["load"] = float(stroke["load"])
    if "color" in stroke:
        f["color"] = tuple(int(c * colour_scale) // 24 for c in stroke["color"][:3])
    return f


def _bin(name, v):
    if name in ("length", "width"):
        return math.floor(math.log(max(v, 1e-6), math.sqrt(2)))
    if name == "angle":
        return int(v // 15)
    if name in ("pressure", "load"):
        return round(v * 10)
    return v  # colour: already stepped


def narrowness(values, name):
    vals = [v for v in values if v is not None]
    n = len(vals)
    if n < 2:
        return None
    _, counts = np.unique([str(_bin(name, v)) for v in vals], return_counts=True)
    p = counts / counts.sum()
    n_eff = math.exp(-(p * np.log(p)).sum())
    return round(max(0.0, min(1.0, 1 - math.log(n_eff) / math.log(min(6, n)))), 3)


def placement(centres):
    c = np.asarray(centres, float)
    n = len(c)
    if n < 3:
        return None
    span = c.max(axis=0) - c.min(axis=0)
    area = float(np.prod(span))
    d, _ = cKDTree(c).query(c, k=2)
    nn = d[:, 1]
    # the ratio needs an area: centres on one line (or one point) leave it undefined
    clark_evans = round(float(nn.mean() / (0.5 * math.sqrt(area / n))), 3) if area > 0 else None
    return {"clark_evans": clark_evans,
            "nn_spread": round(float(nn.std() / nn.mean()), 3) if nn.mean() > 0 else 0.0}


ATTRIBUTES = ("length", "angle", "width", "pressure", "load", "color")
NOTE = ("Facts about the strokes, not faults: a narrow attribute can be right for its passage. "
        "Look at the picture before changing anything.")


def mirror(strokes):
    colours = [c for s in strokes if "color" in s for c in s["color"][:3]]
    # a log written in 0..1 floats is rescaled to 0..255
    scale = 255.0 if colours and max(colours) <= 1.0 else 1.0
    feats = [_features(s, scale) for s in strokes]
    out = {"note": NOTE, "strokes": len(feats)}
    if scale != 1.0:
        out["scale"] = "colours read as 0..1 and rescaled to 0..255"
    for name in ATTRIBUTES:
        vals = [f.get(name) for f in feats if name in f]
        if vals:
            out[name] = narrowness(vals, name)
    bends = [f["bend"] for f in feats if f["bend"] is not None]
    if bends:
        out["bent"] = round(sum(b >= BENT for b in bends) / len(bends), 3)
    out["placement"] = placement([f["centre"] for f in feats])
    out["same_everywhere"] = [a for a in ATTRIBUTES if out.get(a) is not None and out[a] >= SAME]
    return out


def read(path):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("log")
    ap.add_argument("--group", help="a key in the log that names a passage or layer")
    args = ap.parse_args(argv)
    strokes = read(args.log)
    if not args.group:
        print(json.dumps(mirror(strokes), indent=1))
        return
    groups = defaultdict(list)
    for s in strokes:
        groups[str(s.get(args.group, "-"))].append(s)
    print(json.dumps({g: mirror(ss) for g, ss in sorted(groups.items())}, indent=1))


if __name__ == "__main__":
    main()

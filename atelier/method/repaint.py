"""Repaint where the plan changed: scrape one area of a kept plate and paint it again.

    python -m atelier.method.repaint KEPT.png REPAINT.png --plan-old A.npy --plan-new B.npy --out OUT.png

Use this when the owner likes a plate and asks for one thing to change (a sofa's cushions, a
window's transom). Change the plan, render the whole plate again from the new plan, and keep the
new paint only where the plan changed, grown by a margin and feathered.

Why not just render again: in a wet medium each blade picks up paint from the blades under it, so a
different sofa changes the next blade over, and that one the next, across the canvas. Passes with
their own seeds, and marks seeded by place, keep a repaint from reshuffling at random; they cannot
stop the paint itself from carrying a change. A painter in that spot scrapes the area and repaints
it. This does the same, and touches nothing outside the area.

The plan is whatever the painter decides before painting and can save as arrays: a motif render,
a depth or material map, a value study. Pass it as ``.npy``, ``.npz`` (all arrays compared) or an
image. The margin should be at least the length of the marks that carry colour across an edge,
so the repaint meets the kept paint inside the area, not on its boundary.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage


def load_plan(path) -> list[np.ndarray] | dict[str, np.ndarray]:
    """The plan's arrays: one for an image or ``.npy``; every array of an ``.npz``, by name."""
    p = Path(path)
    if p.suffix == ".npy":
        return [np.load(p)]
    if p.suffix == ".npz":
        with np.load(p, allow_pickle=False) as z:
            return {k: z[k] for k in z.files}
    with Image.open(p) as im:
        if im.mode in ("P", "PA"):  # compare colours, not palette indices
            im = im.convert("RGBA")
        return [np.asarray(im)]


def plan_change(old, new, tol=0.0) -> np.ndarray:
    """Pixels where any plan array differs by more than ``tol`` (arrays shaped H x W or H x W x C)."""
    if isinstance(old, dict) or isinstance(new, dict):
        if not (isinstance(old, dict) and isinstance(new, dict)) or old.keys() != new.keys():
            raise ValueError("the two plans hold different layers")
        old, new = [old[k] for k in sorted(old)], [new[k] for k in sorted(new)]
    old, new = list(old), list(new)
    if len(old) != len(new):
        raise ValueError("the two plans hold different numbers of arrays")
    out = None
    for a, b in zip(old, new):
        a, b = np.asarray(a, float), np.asarray(b, float)
        if a.shape != b.shape:
            raise ValueError("plan arrays differ in shape: the camera must stay fixed")
        if out is not None and a.shape[:2] != out.shape:
            raise ValueError("plan layers differ in size")
        with np.errstate(invalid="ignore"):
            differs = np.abs(a - b) > tol
        differs |= np.isnan(a) ^ np.isnan(b)
        m = differs.reshape(*differs.shape[:2], -1).any(axis=-1)
        out = m if out is None else out | m
    return out


def area(changed, grow=14, feather=6.0) -> np.ndarray:
    """The scraped area as weights 0..1: ``changed`` grown by ``grow`` px, then softened."""
    if not changed.any():
        return np.zeros(changed.shape)
    near = ndimage.distance_transform_edt(~changed) <= grow
    if feather <= 0:
        return near.astype(float)
    soft = ndimage.gaussian_filter(near.astype(float), feather)
    return np.where(changed, 1.0, soft)


def repaint(kept, repainted, weights) -> np.ndarray:
    """``kept`` with ``repainted`` laid in by ``weights``; pixels with weight 0 stay exactly as kept."""
    a = np.asarray(kept, float)
    b = np.asarray(repainted, float)
    if a.shape != b.shape:
        raise ValueError("kept and repainted plates differ in size")
    if weights.shape != a.shape[:2]:
        raise ValueError("the plan and the plates differ in size")
    w = weights[..., None] if a.ndim == 3 else weights
    out = np.where(w > 0, a * (1 - w) + b * w, a)
    return out.round().clip(0, 255).astype(np.uint8)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("kept")
    ap.add_argument("repainted")
    ap.add_argument("--plan-old", required=True)
    ap.add_argument("--plan-new", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--tol", type=float, default=0.0, help="ignore plan differences up to this size")
    ap.add_argument("--grow", type=int, default=14, help="margin round the change, in px")
    ap.add_argument("--feather", type=float, default=6.0)
    ap.add_argument("--mask", help="also write the scraped area as a grey image")
    a = ap.parse_args(argv)
    changed = plan_change(load_plan(a.plan_old), load_plan(a.plan_new), a.tol)
    w = area(changed, a.grow, a.feather)
    if Path(a.out).suffix.lower() != ".png":
        ap.error("--out must be a .png: a lossy format would change pixels outside the area")
    with Image.open(a.kept) as k, Image.open(a.repainted) as r:
        if k.mode != r.mode or k.mode not in ("RGB", "RGBA"):
            ap.error(f"plates must both be RGB or both RGBA (got {k.mode} and {r.mode})")
        kept, new = np.asarray(k), np.asarray(r)
    Image.fromarray(repaint(kept, new, w)).save(a.out)
    if a.mask:
        Image.fromarray((w * 255).round().astype(np.uint8)).save(a.mask)
    print(f"plan changed at {changed.mean():.2%} of pixels; scraped {(w > 0).mean():.2%}")


if __name__ == "__main__":
    main()

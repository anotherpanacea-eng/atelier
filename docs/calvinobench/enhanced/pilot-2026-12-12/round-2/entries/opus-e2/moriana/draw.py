"""Moriana round 2, E2 (code over a generated base): a theatre flat seen from the wings, in oil.

The generated base (gen/base.jpg) is read as the cartoon: its colour is sampled under each
brush mark. The ground, every mark, the shadow scumble and the impasto lights are painted here.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from plate import W, H, run
from brush import stroke

UMBER = np.array([0.36, 0.25, 0.16])


def plan(rng, ctx):
    im = Image.open("gen/base.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    base = np.asarray(im, np.float64) / 255.0
    ctx["base"] = base
    lum = base.mean(2)
    ctx["lum"] = lum
    s = ndi.gaussian_filter(lum, 3)
    gy, gx = ndi.sobel(s, 0), ndi.sobel(s, 1)
    ctx["ang"] = np.arctan2(gy, gx) + np.pi / 2
    ctx["detail"] = ndi.gaussian_filter(np.hypot(gx, gy), 8)


def jewel(c, k):
    m = c.mean()
    return np.clip(m + (c - m) * k, 0, 1)


def p_imprimatura(surf, rng, p, ctx):
    tooth = ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 1.2) * 0.02
    return np.clip(UMBER[None, None] + tooth[..., None], 0, 1)


def p_block_in(surf, rng, p, ctx):
    base, ang = ctx["base"], ctx["ang"]
    gy, gx = np.mgrid[0:H:13, 0:W:13]
    ys = np.clip(gy.ravel() + rng.integers(-6, 7, gy.size), 0, H - 1)
    xs = np.clip(gx.ravel() + rng.integers(-6, 7, gx.size), 0, W - 1)
    o = rng.permutation(ys.size)
    for y, x in zip(ys[o], xs[o]):
        col = jewel(base[y, x], p["jewel"])
        stroke(surf, y, x, ang[y, x] + rng.normal(0, 0.3), p["size"] * rng.uniform(1.4, 2.3),
               p["size"] * rng.uniform(0.5, 0.8), col, rng.uniform(0.8, 0.95), rng)
    return surf


def p_model(surf, rng, p, ctx):
    base, ang, det = ctx["base"], ctx["ang"], ctx["detail"]
    dmax = np.percentile(det, 98)
    for size, n in ((15, 24000), (7, 40000), (4, 60000)):
        ys = rng.integers(0, H, n); xs = rng.integers(0, W, n)
        for y, x in zip(ys, xs):
            d = det[y, x] / dmax
            if size == 7 and d < 0.3 and rng.random() < 0.75:
                continue
            if size == 4 and d < 0.5:
                continue
            col = jewel(base[y, x], p["jewel"])
            stroke(surf, y, x, ang[y, x] + rng.normal(0, 0.22), size * rng.uniform(1.4, 2.4),
                   size * rng.uniform(0.5, 0.8), col, rng.uniform(0.75, 0.95), rng)
    return surf


def p_scumble(surf, rng, p, ctx):
    # the dark of the wings: a thin, broken film of umber-black over the low values
    lum = ndi.gaussian_filter(ctx["lum"], 6)
    k = np.clip((0.28 - lum) / 0.28, 0, 1) * p["strength"]
    k = k * (0.6 + 0.8 * ndi.gaussian_filter(rng.random((H, W)), 6))
    dark = np.array([0.07, 0.05, 0.04])
    return surf * (1 - k[..., None]) + dark * k[..., None]


def p_impasto(surf, rng, p, ctx):
    lum = ctx["lum"]
    hi = lum > np.percentile(lum, 98.2)
    ys, xs = np.nonzero(hi)
    pick = rng.choice(len(ys), size=min(len(ys), p["count"]), replace=False)
    warm = np.array([1.0, 0.93, 0.78])
    for i in pick:
        y, x = ys[i], xs[i]
        col = np.clip(ctx["base"][y, x] * 0.4 + warm * 0.6, 0, 1)
        stroke(surf, y, x, ctx["ang"][y, x] + rng.normal(0, 0.3), rng.uniform(6, 14),
               rng.uniform(2.5, 4.5), col, 0.9, rng, bristle=0.15)
    return surf


run([("imprimatura", p_imprimatura, {}),
     ("block_in", p_block_in, {"size": 30, "jewel": 1.15}),
     ("model", p_model, {"jewel": 1.15}),
     ("scumble", p_scumble, {"strength": 0.45}),
     ("impasto", p_impasto, {"count": 1400})], plan=plan)

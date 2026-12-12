"""Hypatia, E2 (code over a generated base): oil into a wet white ground.

The generated base (gen/base.jpg) is read as the cartoon: its colour is sampled under each
brush mark. The marks, the ground, the glazes into the depths and the accents are painted here.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from plate import W, H, run
from brush import stroke

WHITE = np.array([0.965, 0.955, 0.93])


def plan(rng, ctx):
    im = Image.open("gen/base.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    base = np.asarray(im, np.float64) / 255.0
    ctx["base"] = base
    lum = base.mean(2)
    gy, gx = ndi.sobel(ndi.gaussian_filter(lum, 3), 0), ndi.sobel(ndi.gaussian_filter(lum, 3), 1)
    ctx["ang"] = np.arctan2(gy, gx) + np.pi / 2     # along the edges
    ctx["mag"] = np.hypot(gx, gy)
    ctx["detail"] = ndi.gaussian_filter(ctx["mag"], 8)
    # the lagoon: below the far shore, cool and blue-green
    r, g, b = base[..., 0], base[..., 1], base[..., 2]
    water = ndi.gaussian_filter(((b > r) & (np.arange(H)[:, None] > H * 0.42)).astype(float), 12)
    ctx["water"] = water


def jewel(c, k):
    m = c.mean()
    return np.clip(m + (c - m) * k, 0, 1)


def p_ground(surf, rng, p, ctx):
    tooth = ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 1.0) * 0.008
    return np.clip(WHITE[None, None] + tooth[..., None], 0, 1)


def p_wet_white(surf, rng, p, ctx):
    base, ang, det = ctx["base"], ctx["ang"], ctx["detail"]
    dmax = np.percentile(det, 98)
    # three sessions, coarse to fine, each a day's patch of wet white worked into
    for size, n in ((34, 9000), (16, 26000), (7, 42000)):
        if size == 34:   # the first session covers the whole panel: a jittered grid
            gy, gx = np.mgrid[0:H:12, 0:W:12]
            ys = np.clip(gy.ravel() + rng.integers(-6, 7, gy.size), 0, H - 1)
            xs = np.clip(gx.ravel() + rng.integers(-6, 7, gx.size), 0, W - 1)
            o = rng.permutation(ys.size); ys, xs = ys[o], xs[o]
        else:
            ys = rng.integers(0, H, n); xs = rng.integers(0, W, n)
        for y, x in zip(ys, xs):
            d = det[y, x] / dmax
            if size == 7 and d < 0.25 and rng.random() < 0.7:
                continue
            col = jewel(base[y, x], p["jewel"])
            col = col * 0.92 + WHITE * 0.08 * (1 - d)     # wet white lifts the colour
            L = size * rng.uniform(1.4, 2.4)
            stroke(surf, y, x, ang[y, x] + rng.normal(0, 0.25), L, size * rng.uniform(0.5, 0.8),
                   col, rng.uniform(0.75, 0.95), rng)
    return surf


def p_dry(surf, rng, p, ctx):
    return surf


def p_glaze(surf, rng, p, ctx):
    w = ctx["water"]
    depth = np.clip((np.arange(H)[:, None] - H * 0.55) / (H * 0.45), 0, 1) ** 1.3
    k = w * depth * p["strength"]
    k = k * (0.8 + 0.4 * ndi.gaussian_filter(rng.random((H, W)), 25))
    glaze = np.array([0.04, 0.12, 0.08])
    # a transparent film: multiply toward green-black, the reflection's brights keep some light
    lum = surf.mean(2, keepdims=True)
    keep_light = 0.35 * np.clip((lum - 0.7) / 0.3, 0, 1)
    k = (k[..., None] * (1 - keep_light))
    return surf * (1 - k) + surf * glaze / 0.25 * k * 0.5


def p_accents(surf, rng, p, ctx):
    base = ctx["base"]
    lum = base.mean(2)
    det = ctx["detail"] / np.percentile(ctx["detail"], 98)
    hi = (lum > 0.84) & (det > 0.45) & (np.arange(H)[:, None] < H * 0.5) & (np.arange(W)[None, :] < W * 0.72)
    ys, xs = np.nonzero(hi)
    pick = rng.choice(len(ys), size=min(len(ys), p["count"]), replace=False)
    for i in pick:
        y, x = ys[i], xs[i]
        stroke(surf, y, x, rng.uniform(0, np.pi), rng.uniform(5, 10), rng.uniform(2, 3.5),
               np.array([0.99, 0.985, 0.97]), 0.9, rng, bristle=0.1)
    return surf


run([("ground", p_ground, {}),
     ("wet_white", p_wet_white, {"jewel": 1.35}),
     ("dry", p_dry, {}),
     ("glaze", p_glaze, {"strength": 0.75}),
     ("accents", p_accents, {"count": 900})], plan=plan)

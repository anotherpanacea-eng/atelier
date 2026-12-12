"""Moriana control, E2 (code over a generated base): pale thin gouache on handmade paper.

The generated base (gen/base.jpg) is read as the cartoon: colour is sampled under each mark from
a softened copy. The paper, every flat stroke, the thin places where paper shows and the
highlights are painted here.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from plate import W, H, run
from brush import stroke

PAPER = np.array([0.95, 0.93, 0.88])


def plan(rng, ctx):
    im = Image.open("gen/base.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    base = np.asarray(im, np.float64) / 255.0
    ctx["soft"] = ndi.median_filter(base, size=(5, 5, 1))
    lum = base.mean(2)
    s = ndi.gaussian_filter(lum, 3)
    gy, gx = ndi.sobel(s, 0), ndi.sobel(s, 1)
    ctx["ang"] = np.arctan2(gy, gx) + np.pi / 2
    ctx["detail"] = ndi.gaussian_filter(np.hypot(gx, gy), 8)


def p_paper(surf, rng, p, ctx):
    fib = ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 1.2) * 0.012
    cloud = ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 12) * 0.02
    return np.clip(PAPER[None, None] + (fib + cloud)[..., None], 0, 1)


def p_washes(surf, rng, p, ctx):
    soft, ang, det = ctx["soft"], ctx["ang"], ctx["detail"]
    dmax = np.percentile(det, 98)
    gy, gx = np.mgrid[0:H:11, 0:W:11]
    ys = np.clip(gy.ravel() + rng.integers(-5, 6, gy.size), 0, H - 1)
    xs = np.clip(gx.ravel() + rng.integers(-5, 6, gx.size), 0, W - 1)
    o = rng.permutation(ys.size)
    plan = [(ys[o], xs[o], 20)]
    plan.append((rng.integers(0, H, 30000), rng.integers(0, W, 30000), 10))
    plan.append((rng.integers(0, H, 60000), rng.integers(0, W, 60000), 5))
    for ys_, xs_, size in plan:
        for y, x in zip(ys_, xs_):
            d = det[y, x] / dmax
            if size == 10 and d < 0.3 and rng.random() < 0.7:
                continue
            if size == 5 and d < 0.45:
                continue
            col = soft[y, x] * (1 - p["lift"]) + PAPER * p["lift"]
            stroke(surf, y, x, ang[y, x] + rng.normal(0, 0.2), size * rng.uniform(1.6, 2.6),
                   size * rng.uniform(0.6, 0.9), col, rng.uniform(0.7, 0.88), rng, square=True, bristle=0.08)
    return surf


def p_thin(surf, rng, p, ctx):
    # where the paint was laid thin, the paper comes back through
    t = ndi.gaussian_filter(rng.random((H, W)), 9)
    t = (t - t.min()) / np.ptp(t)
    k = np.clip((t - 0.55) / 0.45, 0, 1) * p["amount"] * np.clip(surf.mean(2) * 1.4, 0, 1)
    return surf * (1 - k[..., None]) + PAPER * k[..., None]


def p_lights(surf, rng, p, ctx):
    lum = ctx["soft"].mean(2)
    ys, xs = np.nonzero(lum > np.percentile(lum, 98.5))
    pick = rng.choice(len(ys), size=min(len(ys), p["count"]), replace=False)
    for i in pick:
        stroke(surf, ys[i], xs[i], ctx["ang"][ys[i], xs[i]], rng.uniform(6, 12), rng.uniform(2, 4),
               np.array([0.99, 0.97, 0.92]), 0.85, rng, square=True, bristle=0.05)
    return surf


run([("paper", p_paper, {}),
     ("washes", p_washes, {"lift": 0.14}),
     ("thin", p_thin, {"amount": 0.35}),
     ("lights", p_lights, {"count": 900})], plan=plan)

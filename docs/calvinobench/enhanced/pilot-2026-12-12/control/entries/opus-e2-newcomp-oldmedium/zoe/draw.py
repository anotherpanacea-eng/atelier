"""Zoe control, E2 (code over a generated base): a two-block print, indigo over madder.

The generated base (gen/base.jpg) is read only to cut the two blocks: dark goes to the indigo
block, warm lit shapes to the madder block. Both blocks are cut and pulled here: carved edges,
wood grain, uneven pressure, a little misregistration.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from plate import W, H, run

PAPER = np.array([0.95, 0.93, 0.88])
INDIGO = np.array([0.13, 0.16, 0.30])
MADDER = np.array([0.72, 0.22, 0.18])


def plan(rng, ctx):
    im = Image.open("gen/base.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    base = ndi.gaussian_filter(np.asarray(im, np.float64) / 255.0, (1.5, 1.5, 0))
    r, g, b = base[..., 0], base[..., 1], base[..., 2]
    lum = base.mean(2)
    warm = (r - g) + 0.5 * (r - b)
    ctx["indigo"] = ndi.median_filter(lum < 0.42, size=5)
    ctx["madder"] = ndi.median_filter((warm > 0.22) & (lum > 0.15) & (lum < 0.8), size=5)


def cut(mask, rng, tooth):
    m = ndi.gaussian_filter(mask.astype(float), 1.4)
    gouge = ndi.gaussian_filter(rng.normal(0, 1, mask.shape), 1.0) * tooth
    return (m + gouge) > 0.5


def grain(rng, ang):
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    u = xx * np.cos(ang) + yy * np.sin(ang)
    wob = ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 30) * 40
    g = 0.5 + 0.5 * np.sin((u + wob) * 2 * np.pi / rng.uniform(9, 14))
    return 0.82 + 0.18 * g


def pull(surf, rng, p, mask, ink):
    m = cut(mask, rng, p["tooth"])
    dy, dx = (int(round(v)) for v in rng.normal(0, p["misreg"], 2))
    m = np.roll(np.roll(m, dy, 0), dx, 1)
    pressure = ndi.gaussian_filter(rng.random((H, W)), 40)
    pressure = 0.78 + 0.22 * (pressure - pressure.min()) / np.ptp(pressure)
    speck = ndi.gaussian_filter(rng.random((H, W)), 0.7) > 0.62
    cov = m * grain(rng, p["grain"]) * pressure * np.where(speck, 0.75, 1.0) * p["opacity"]
    return surf * (1 - cov[..., None]) + (surf * ink / 0.95) * cov[..., None]


def p_paper(surf, rng, p, ctx):
    fib = ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 1.5) * 0.01
    return np.clip(PAPER[None, None] + fib[..., None], 0, 1)


def p_madder(surf, rng, p, ctx):
    return pull(surf, rng, p, ctx["madder"], MADDER)


def p_indigo(surf, rng, p, ctx):
    return pull(surf, rng, p, ctx["indigo"], INDIGO)


run([("paper", p_paper, {}),
     ("madder", p_madder, {"tooth": 0.3, "misreg": 5.0, "opacity": 0.9, "grain": 0.0}),
     ("indigo", p_indigo, {"tooth": 0.3, "misreg": 5.0, "opacity": 0.93, "grain": 1.57})], plan=plan)

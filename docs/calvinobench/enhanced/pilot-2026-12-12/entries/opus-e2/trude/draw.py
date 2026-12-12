"""Trude, E2 (code over a generated base): a five-screen screenprint.

The generated base (gen/base.jpg) is read only to cut the stencils: each pixel is given to the
nearest of five inks chosen here. Every screen is then pulled here: toothed stencil edge, mesh,
its own registration error, flat ink.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from plate import W, H, run

PAPER = np.array([0.94, 0.92, 0.86])
# the inks, in printing order (light to dark): sky grey, house green, house yellow, roof brown, key
INKS = [np.array(c) / 255 for c in ((168, 178, 168), (150, 170, 140), (206, 192, 128), (92, 78, 64), (44, 48, 46))]


def plan(rng, ctx):
    im = Image.open("gen/base.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    base = ndi.gaussian_filter(np.asarray(im, np.float64) / 255.0, (2, 2, 0))
    ctx["base"] = base
    # mix the inks from the base: six clusters, the lightest is the paper left bare
    sub = base[::9, ::9].reshape(-1, 3)
    cent = sub[rng.choice(len(sub), 6, replace=False)]
    for _ in range(25):
        a = ((sub[:, None] - cent[None]) ** 2).sum(-1).argmin(1)
        cent = np.stack([sub[a == k].mean(0) if (a == k).any() else cent[k] for k in range(6)])
    cent = cent[np.argsort(-cent.mean(1))]
    INKS[:] = [np.clip((c - c.mean()) * 1.15 + c.mean(), 0, 1) for c in cent[1:]]
    pal = np.stack([PAPER] + INKS)
    d = ((base[:, :, None, :] - pal[None, None]) ** 2).sum(-1)
    lab = d.argmin(-1)
    # stack the stencils: a pixel printed in a darker ink also carries the lighter screens beneath
    # only where the printer would (sky under everything above the horizon, green under the houses)
    ctx["label"] = ndi.median_filter(lab, size=5)


def stencil(mask, rng, tooth):
    m = ndi.gaussian_filter(mask.astype(float), 1.6)
    noise = ndi.gaussian_filter(rng.normal(0, 1, mask.shape), 0.8) * tooth
    return (m + noise) > 0.5


def mesh(rng):
    yy, xx = np.mgrid[0:H, 0:W]
    m = 0.92 + 0.08 * (np.sin(xx * 2 * np.pi / 3.1) * np.sin(yy * 2 * np.pi / 3.1))
    starve = ndi.gaussian_filter(rng.random((H, W)), 14)
    starve = (starve - starve.min()) / np.ptp(starve)
    return m * (0.86 + 0.14 * starve)


def p_paper(surf, rng, p, ctx):
    fib = ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 1.5) * 0.008
    return np.clip(PAPER[None, None] + fib[..., None], 0, 1)


def make_screen(i):
    def p_screen(surf, rng, p, ctx):
        lab = ctx["label"]
        mask = lab == (i + 1)
        mask = stencil(mask, rng, p["tooth"])
        dy, dx = int(round(rng.normal(0, p["misreg"]))), int(round(rng.normal(0, p["misreg"])))
        mask = np.roll(np.roll(mask, dy, 0), dx, 1)
        cov = mask * mesh(rng) * p["opacity"]
        ink = INKS[i]
        return surf * (1 - cov[..., None]) + ink * cov[..., None]
    return p_screen


passes = [("paper", p_paper, {})]
for i, name in enumerate(["light", "pale", "middle", "shadow", "key"]):
    passes.append((name, make_screen(i), {"tooth": 0.25, "misreg": 4.0, "opacity": 0.93}))
run(passes, plan=plan)

"""Procopia, E2 (code over a generated base): opaque gouache, flat brush.

The generated base (gen/base.jpg) is read as the cartoon: each square-ended pull takes the
colour under it, a little flattened. The brush is never smaller than a head's features, so
nobody in the crowd keeps a face.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from plate import W, H, run
from brush import stroke

PAPER = np.array([0.93, 0.91, 0.86])


def plan(rng, ctx):
    im = Image.open("gen/base.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    base = np.asarray(im, np.float64) / 255.0
    ctx["base"] = base
    lum = ndi.gaussian_filter(base.mean(2), 4)
    gy, gx = ndi.sobel(lum, 0), ndi.sobel(lum, 1)
    ctx["ang"] = np.arctan2(gy, gx) + np.pi / 2
    ctx["detail"] = ndi.gaussian_filter(np.hypot(gx, gy), 10)


def flat(c, k=6):
    """Gouache from a few mixed pots: snap each channel toward its own steps."""
    return np.round(c * k) / k * 0.6 + c * 0.4


def p_wash(surf, rng, p, ctx):
    tone = ndi.gaussian_filter(ctx["base"], (40, 40, 0))
    paper = PAPER[None, None] + ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 1.2)[..., None] * 0.01
    return paper * 0.45 + tone * 0.55


def pulls(surf, rng, ctx, size, step, skip_low, alpha):
    base, ang, det = ctx["base"], ctx["ang"], ctx["detail"]
    dmax = np.percentile(det, 98)
    gy, gx = np.mgrid[0:H:step, 0:W:step]
    ys = np.clip(gy.ravel() + rng.integers(-step // 2, step // 2 + 1, gy.size), 0, H - 1)
    xs = np.clip(gx.ravel() + rng.integers(-step // 2, step // 2 + 1, gx.size), 0, W - 1)
    for i in rng.permutation(ys.size):
        y, x = ys[i], xs[i]
        if det[y, x] / dmax < skip_low:
            continue
        col = flat(base[max(0, y - 2):y + 3, max(0, x - 2):x + 3].reshape(-1, 3).mean(0))
        stroke(surf, y, x, ang[y, x] + rng.normal(0, 0.2), size * rng.uniform(1.3, 2.0),
               size * rng.uniform(0.7, 0.9), col, alpha, rng, square=True, bristle=0.25)
    return surf


def p_block_in(surf, rng, p, ctx):
    return pulls(surf, rng, ctx, p["brush"], 22, 0.0, 0.95)


def p_overpaint(surf, rng, p, ctx):
    return pulls(surf, rng, ctx, p["brush"], 11, 0.18, 0.92)


def p_details(surf, rng, p, ctx):
    return pulls(surf, rng, ctx, p["brush"], 8, 0.5, 0.9)


def p_frame(surf, rng, p, ctx):
    return surf


run([("wash", p_wash, {}),
     ("block_in", p_block_in, {"brush": 34}),
     ("overpaint", p_overpaint, {"brush": 17}),
     ("details", p_details, {"brush": 12}),
     ("frame", p_frame, {})], plan=plan)

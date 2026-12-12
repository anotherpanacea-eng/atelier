"""Moriana, E2 (code over a generated base): a two-sided sheet seen with light behind.

The generated image (gen/recto.jpg) is the recto only: the splendid city in pale gouache. The
verso, the rust city, is painted here as its own picture first; the paper's fibre and the light
through all three films are computed here.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from plate import W, H, run
from brush import stroke

RUST = [np.array(c) / 255 for c in ((92, 52, 32), (60, 42, 34), (120, 74, 40), (40, 34, 32), (98, 88, 70), (70, 60, 48))]


def plan(rng, ctx):
    im = Image.open("gen/recto.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    ctx["recto_img"] = np.asarray(im, np.float64) / 255.0
    # the rust city's plan: shacks along a low skyline, pipes, a heap of tins at one side
    shacks = []
    x = -40
    while x < W:
        w = rng.uniform(140, 320); h = rng.uniform(240, 560)
        shacks.append((x, H - 120 - h * rng.uniform(0.9, 1.1), w, h))
        x += w * rng.uniform(1.0, 1.5)
    ctx["shacks"] = shacks


def p_paper(surf, rng, p, ctx):
    f = sum(ndi.gaussian_filter(rng.normal(0, 1, (H, W)), s) * a for s, a in ((70, 1.0), (18, 0.45), (5, 0.12)))
    f = (f - f.mean()) / f.std()
    ctx["fibre"] = np.clip(1 + 0.11 * f, 0.6, 1.4)
    ctx["verso"] = np.zeros((H, W, 3)) + 1.0      # the back of the sheet, painted as its own picture
    ctx["verso_cov"] = np.zeros((H, W))
    paper = np.array([0.93, 0.90, 0.83])
    return np.clip(paper[None, None] - 0.03 * (ctx["fibre"][..., None] - 1), 0, 1)


def p_verso(surf, rng, p, ctx):
    v = ctx["verso"]
    cov = np.zeros((H, W, 3))
    for (x, y, w, h) in ctx["shacks"]:
        col = RUST[int(rng.integers(0, len(RUST)))]
        # corrugated sheet: vertical pulls of heavy paint
        for xi in np.arange(x, x + w, 9):
            stroke(cov, y + h / 2 + rng.normal(0, 6), xi, np.pi / 2 + rng.normal(0, 0.03), h, 10,
                   col * rng.uniform(0.8, 1.15), 0.9, rng, square=True, bristle=0.4)
        # a lean-to roof of planks
        for k in range(int(rng.integers(3, 7))):
            stroke(cov, y + rng.uniform(-10, 30), x + w / 2 + rng.normal(0, w * 0.2), rng.normal(0, 0.12),
                   w * rng.uniform(0.6, 1.2), rng.uniform(10, 18), RUST[3] * rng.uniform(0.8, 1.3), 0.95, rng, square=True)
    for k in range(14):   # sooty pipes
        x0 = rng.uniform(0, W); y0 = rng.uniform(H * 0.15, H * 0.6)
        stroke(cov, y0 + 150, x0, np.pi / 2 + rng.normal(0, 0.05), 300, rng.uniform(14, 26), RUST[3], 0.95, rng)
    for k in range(260):  # a heap of tins at the right
        cx = W * 0.82 + rng.normal(0, 160); cy = H - 90 - abs(rng.normal(0, 90))
        stroke(cov, cy, cx, rng.uniform(0, np.pi), rng.uniform(18, 34), rng.uniform(14, 24), RUST[int(rng.integers(0, 6))], 0.9, rng)
    ink = 1 - (cov.max(2) > 0) * 0  # coverage taken from where paint landed
    painted = cov.sum(2) > 0
    v[painted] = cov[painted]
    ctx["verso_cov"] = ndi.gaussian_filter(painted.astype(float), 1.0)
    return surf   # from the front the verso does not show until light is behind


def p_dry(surf, rng, p, ctx):
    return surf


def p_recto(surf, rng, p, ctx):
    r = ctx["recto_img"]
    paperish = np.array([0.93, 0.90, 0.83])
    # opacity from how far a passage sits from bare paper: thin washes near paper, body colour away
    dist = np.sqrt(((r - paperish) ** 2).sum(2))
    op = np.clip(dist / p["full"], 0.05, 1.0) ** 0.8
    op = op * (0.8 + 0.4 * ndi.gaussian_filter(rng.random((H, W)), 6))
    ctx["recto_op"] = np.clip(op, 0, 1)
    return surf * (1 - ctx["recto_op"][..., None]) + r * ctx["recto_op"][..., None]


def p_backlight(surf, rng, p, ctx):
    fib = ctx["fibre"]
    t_paper = np.exp(-p["paper_density"] * fib)[..., None]
    # the verso is seen from the front: mirrored left to right, softened by the fibres
    v = ctx["verso"][:, ::-1]
    vc = ctx["verso_cov"][:, ::-1]
    blur = ndi.gaussian_filter(v, (p["scatter"], p["scatter"], 0))
    t_verso = 1 - vc[..., None] * (1 - blur ** 0.6) * p["verso_dark"]
    t_verso = ndi.gaussian_filter(t_verso, (p["scatter"] * 0.6, p["scatter"] * 0.6, 0))
    op = ctx["recto_op"][..., None]
    t_recto = (1 - op) + op * (surf ** 1.6) * 0.95
    light = np.array([1.0, 0.97, 0.9])[None, None]
    trans = light * t_paper * t_verso * t_recto
    trans = trans / np.exp(-p["paper_density"] * 0.7)
    out = 0.2 * surf + 0.85 * trans
    return np.clip(out / np.percentile(out, 99.5) * 0.97, 0, 1)


run([("paper", p_paper, {}),
     ("verso", p_verso, {}),
     ("dry", p_dry, {}),
     ("recto", p_recto, {"full": 0.45}),
     ("backlight", p_backlight, {"paper_density": 0.4, "scatter": 4.0, "verso_dark": 0.85})], plan=plan)

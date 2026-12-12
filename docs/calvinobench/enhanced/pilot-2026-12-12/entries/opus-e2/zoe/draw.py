"""Zoe, E2 (code over a generated base): a hand block print in indigo and madder.

The generated base (gen/base.jpg, Nano Banana 3) is read only for where its roofs and red marks
landed. Every impression on the sheet is stamped here from four blocks carved in code.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from plate import W, H, run

PAPER = np.array([0.945, 0.925, 0.875])
INDIGO = np.array([0.13, 0.16, 0.30])
MADDER = np.array([0.62, 0.17, 0.13])


def load_base():
    im = Image.open("gen/base.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    return np.asarray(im, np.float64) / 255.0


def find_marks(base):
    r, g, b = base[..., 0], base[..., 1], base[..., 2]
    lum = base.mean(2)
    indigo = (lum < 0.42) & (b >= r - 0.02)
    red = (r > g + 0.18) & (r > b + 0.12)
    out = {}
    for name, m, size, thr in (("roof", indigo, 52, 0.28), ("red", red, 40, 0.10)):
        dens = ndi.gaussian_filter(m.astype(float), size / 5)
        peak = (dens == ndi.maximum_filter(dens, size=size)) & (dens > thr)
        ys, xs = np.nonzero(peak)
        out[name] = [(y, x, dens[y, x]) for y, x in zip(ys, xs)]
    return out


def plan(rng, ctx):
    ctx["base"] = load_base()
    ctx["marks"] = find_marks(ctx["base"])
    # a wandering pale track: a slow random walk from the left edge to the lower right
    pts, x, y = [], -50.0, H * (0.35 + 0.2 * rng.random())
    ang = 0.1
    while x < W + 60:
        pts.append((x, y))
        ang += rng.normal(0, 0.18); ang = np.clip(ang * 0.9, -0.9, 0.9)
        x += 40 * np.cos(ang); y += 40 * np.sin(ang) + (H * 0.55 - y) * 0.01
    ctx["track"] = np.array(pts)


def track_dist(ctx):
    if "tdist" not in ctx:
        m = np.ones((H, W), bool)
        for x, y in ctx["track"]:
            xi, yi = int(x), int(y)
            if 0 <= xi < W and 0 <= yi < H:
                m[yi, xi] = False
        ctx["tdist"] = ndi.distance_transform_edt(m)
    return ctx["tdist"]


def carve_roof(rng, s):
    """The pyramid-roof block: a squat triangle, a ridge left uncut down one face."""
    h = int(s * 0.62); w = s
    yy, xx = np.mgrid[0:h, 0:w]
    tri = (yy >= (h - 1) * np.abs(xx - w / 2) / (w / 2) * 1.0 - 2)
    ridge = np.abs(xx - w * 0.5 - (yy - h) * 0.05) < 1.6
    gouge = rng.random((h, w)) < 0.015
    return tri & ~(ridge & (yy > h * 0.25)) & ~gouge


def carve_door(rng, s):
    h, w = int(s * 0.55), int(s * 0.35)
    m = np.zeros((h, w), bool); m[:, :] = True
    m[int(h * 0.25):, int(w * 0.3):int(w * 0.7)] = False
    return m


def carve_window(rng, s):
    h = w = int(s * 0.3)
    m = np.ones((h, w), bool)
    m[2:-2, 2:-2] = False; m[h // 2 - 1:h // 2 + 1, :] = True
    return m


def carve_awning(rng, s):
    h, w = int(s * 0.28), int(s * 0.6)
    yy, xx = np.mgrid[0:h, 0:w]
    m = (yy < h * 0.45) | ((xx % max(3, w // 6)) < 2)
    return m


def impress(surf, block, y0, x0, ink, rng, pressure):
    h, w = block.shape
    ang = rng.normal(0, 4)
    blk = ndi.rotate(block.astype(float), ang, reshape=True, order=1)
    h, w = blk.shape
    y0, x0 = int(y0 - h / 2), int(x0 - w / 2)
    ys, xs = slice(max(0, y0), min(H, y0 + h)), slice(max(0, x0), min(W, x0 + w))
    if ys.start >= ys.stop or xs.start >= xs.stop:
        return
    b = blk[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0]
    hh, ww = b.shape
    grain = 0.85 + 0.15 * ndi.gaussian_filter(rng.normal(0, 1, (hh, ww)), (0.8, 6))
    blot = ndi.gaussian_filter(rng.random((hh, ww)), 5)
    blot = (blot - blot.min()) / (np.ptp(blot) + 1e-9)
    cov = b * np.clip(pressure * grain * (0.45 + 0.9 * blot), 0, 1)
    cov = ndi.gaussian_filter(cov, 0.7)
    region = surf[ys, xs]
    surf[ys, xs] = region * (1 - cov[..., None] * (1 - ink))


def p_ground(surf, rng, p, ctx):
    fib = ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 2.5) * 0.010 + ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 30) * 0.02
    return np.clip(PAPER[None, None] + fib[..., None], 0, 1)


def keep(ctx, y, x, rng, edge_fade):
    d = track_dist(ctx)
    if d[min(H - 1, int(y)), min(W - 1, int(x))] < 70:
        return False
    ex = min(x, W - x) / (W * 0.5); ey = min(y, H - y) / (H * 0.5)
    e = min(ex * 1.4, ey * 1.6, 1.0)
    return rng.random() < e ** edge_fade


def p_roofs(surf, rng, p, ctx):
    ctx["kept_roofs"] = []
    for y, x, s in ctx["marks"]["roof"]:
        if not keep(ctx, y, x, rng, p["edge_fade"]):
            continue
        ctx["kept_roofs"].append((y, x, s))
        size = int(p["block"] * rng.uniform(0.92, 1.06))
        impress(surf, carve_roof(np.random.default_rng(7), size), y + rng.normal(0, 3), x + rng.normal(0, 3),
                INDIGO, rng, rng.uniform(0.6, 1.15))
    return surf


def p_marks(surf, rng, p, ctx):
    blocks = [carve_door, carve_window, carve_awning]
    for y, x, s in ctx["kept_roofs"]:
        carve = blocks[int(rng.integers(0, 3))]
        impress(surf, carve(np.random.default_rng(11), p["block"]), y + p["block"] * 0.5 + rng.normal(0, 4),
                x + rng.normal(0, 6), MADDER, rng, rng.uniform(0.5, 1.0))
    for y, x, s in ctx["marks"]["red"]:
        if rng.random() > p["stray"]:
            continue
        if not keep(ctx, y, x, rng, p["edge_fade"]):
            continue
        carve = blocks[int(rng.integers(0, 3))]
        impress(surf, carve(np.random.default_rng(11), p["block"]), y + rng.normal(0, 4), x + rng.normal(0, 4),
                MADDER, rng, rng.uniform(0.5, 1.0))
    return surf


def p_fade(surf, rng, p, ctx):
    # the press runs dry toward the margins: lift ink unevenly, more at the edges
    yy, xx = np.mgrid[0:H, 0:W]
    edge = np.minimum(np.minimum(xx, W - xx) / (W * 0.18), np.minimum(yy, H - yy) / (H * 0.18))
    lift = np.clip(1 - edge, 0, 1) * p["strength"]
    lift = lift * (0.6 + 0.8 * ndi.gaussian_filter(rng.random((H, W)), 18))
    paper = PAPER[None, None]
    return surf + (paper - surf) * np.clip(lift, 0, 1)[..., None]


run([("ground", p_ground, {}),
     ("roofs", p_roofs, {"block": 84, "edge_fade": 1.2}),
     ("marks", p_marks, {"block": 84, "edge_fade": 1.5, "stray": 0.25}),
     ("fade", p_fade, {"strength": 0.7})], plan=plan)

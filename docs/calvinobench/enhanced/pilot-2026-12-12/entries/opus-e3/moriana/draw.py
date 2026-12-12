"""Moriana, E3 (code layer, generator finish). Code lays out both faces of the sheet and the light."""
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from plate import W, H, run
from finish import p_finish


def plan(rng, ctx):
    ctx["arches"] = [(x, rng.uniform(380, 520)) for x in range(160, 2300, 300)]


def p_paper(surf, rng, p, ctx):
    f = ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 40); f = (f - f.mean()) / f.std()
    ctx["fibre"] = 1 + 0.08 * f
    return np.ones((H, W, 3)) * np.array([0.96, 0.93, 0.86]) * ctx["fibre"][..., None]


def p_verso(surf, rng, p, ctx):
    v = Image.new("L", (W, H), 0); d = ImageDraw.Draw(v)
    x = 0
    while x < W:      # shacks, pipes, a heap of tins: drawn as they face the back
        w = rng.uniform(160, 300); h = rng.uniform(250, 520)
        d.rectangle([x, H - 140 - h, x + w, H - 140], fill=int(rng.uniform(150, 230)))
        d.polygon([(x - 20, H - 140 - h), (x + w + 20, H - 140 - h - rng.uniform(-40, 60)), (x + w, H - 120 - h)], fill=200)
        x += w * rng.uniform(1.1, 1.6)
    for k in range(10):
        px = rng.uniform(0, W); d.rectangle([px, rng.uniform(150, 600), px + 22, H - 200], fill=220)
    m = np.asarray(v, np.float64)[:, ::-1] / 255   # mirrored as seen from the front
    ctx["verso"] = ndi.gaussian_filter(m, 6)
    return surf


def p_recto(surf, rng, p, ctx):
    im = Image.fromarray((np.clip(surf, 0, 1) * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    for x, top in ctx["arches"]:
        d.rectangle([x - 110, top, x + 110, H - 160], fill=(240, 234, 222))
        d.ellipse([x - 70, top + 60, x + 70, top + 200], fill=(205, 225, 222))
        d.rectangle([x - 70, top + 130, x + 70, H - 160], fill=(205, 225, 222))
        for cx in (x - 95, x + 95):
            d.rectangle([cx - 12, top + 40, cx + 12, H - 160], fill=(226, 160, 150))
        d.polygon([(x - 130, top), (x, top - 90), (x + 130, top)], fill=(196, 222, 200))
    for gx in (700, 1650):     # glass villas like aquariums
        d.rectangle([gx - 200, 560, gx + 200, H - 160], fill=(190, 225, 225))
        d.ellipse([gx - 200, 420, gx + 200, 700], fill=(200, 232, 232))
        for k in range(5):
            fx, fy = gx + rng.uniform(-150, 150), rng.uniform(650, 1050)
            d.ellipse([fx - 30, fy - 8, fx + 30, fy + 8], fill=(170, 190, 200))
    d.rectangle([0, H - 160, W, H], fill=(200, 226, 222))
    return np.asarray(im, np.float64) / 255


def p_backlight(surf, rng, p, ctx):
    shade = 1 - 0.45 * ctx["verso"][..., None]
    return surf * shade * np.array([1.0, 0.97, 0.92])


run([("paper", p_paper, {}), ("verso", p_verso, {}), ("recto", p_recto, {}),
     ("backlight", p_backlight, {}), ("finish", p_finish, {})], plan=plan)

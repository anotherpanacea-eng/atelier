"""Hypatia, E3 (code layer, generator finish). Code lays out garden, lagoon and depths."""
import numpy as np
from PIL import Image, ImageDraw
from plate import W, H, run
from finish import p_finish

HORIZON = int(H * 0.40); SHORE = int(H * 0.56)


def plan(rng, ctx):
    trees = []
    for x in (260, 640, 1010, 1480):
        trees.append((x + rng.normal(0, 30), SHORE - rng.uniform(180, 330), rng.uniform(170, 260)))
    ctx["trees"] = trees


def p_ground(surf, rng, p, ctx):
    yy = np.arange(H)[:, None, None] / H
    sky = np.array([0.80, 0.88, 0.95]) * (1 - yy) + np.array([0.96, 0.93, 0.88]) * yy
    return np.broadcast_to(sky, (H, W, 3)).copy()


def p_garden(surf, rng, p, ctx):
    im = Image.fromarray((surf * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    d.rectangle([0, HORIZON, W, SHORE], fill=(70, 110, 60))                       # far bank and lawns
    d.polygon([(1700, HORIZON), (2400, HORIZON - 40), (2400, HORIZON + 30), (1700, HORIZON + 10)], fill=(120, 140, 120))
    d.polygon([(2060, HORIZON - 5), (2072, HORIZON - 200), (2084, HORIZON - 5)], fill=(150, 150, 165))  # citadel pinnacle
    d.rectangle([600, SHORE - 130, 1300, SHORE], fill=(40, 80, 40))               # clipped hedges
    for x, y, r in ctx["trees"]:
        d.line([(x, SHORE), (x - 20, y)], fill=(70, 50, 40), width=18)
        d.ellipse([x - r, y - r * 0.8, x + r, y + r * 0.8], fill=(50, 90, 50))
        for k in range(160):
            a = rng.uniform(0, 2 * np.pi); rr = r * np.sqrt(rng.random())
            px, py = x + rr * np.cos(a), y + rr * 0.8 * np.sin(a)
            d.ellipse([px - 9, py - 6, px + 9, py + 6], fill=(250, 238, 240) if rng.random() < 0.7 else (236, 190, 205))
    top = np.asarray(im, np.float64) / 255
    surf = top
    # the lagoon: the bank mirrored exactly, then the depths going green and dark
    refl = top[HORIZON:SHORE][::-1]
    lag = np.empty((H - SHORE, W, 3)); n = min(len(refl), H - SHORE)
    lag[:] = np.array([0.45, 0.62, 0.78])
    lag[:n] = refl[:n] * 0.85 + np.array([0.05, 0.1, 0.15])
    depth = np.clip((np.arange(H - SHORE) - 80) / (H - SHORE), 0, 1)[:, None, None]
    lag = lag * (1 - depth * 0.8) + np.array([0.03, 0.10, 0.07]) * depth * 0.8
    surf[SHORE:] = lag
    return surf


run([("ground", p_ground, {}), ("garden", p_garden, {}), ("finish", p_finish, {})], plan=plan)

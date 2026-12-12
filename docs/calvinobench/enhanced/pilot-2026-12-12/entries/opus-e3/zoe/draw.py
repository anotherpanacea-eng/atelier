"""Zoe, E3 (code layer, generator finish). Code lays out the city; Nano Banana 3 finishes it."""
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi
from plate import W, H, run
from finish import p_finish

PAPER = (241, 236, 223); INDIGO = (36, 44, 78); MADDER = (160, 46, 34)


def plan(rng, ctx):
    # roofs on a loose, sheared lattice; density falls off unevenly toward every edge
    pts = []
    for row in range(-1, 26):
        for col in range(-1, 44):
            x = col * 58 + (row % 2) * 29 + rng.normal(0, 7)
            y = row * 54 + rng.normal(0, 6)
            cx, cy = (x - W / 2) / (W / 2), (y - H / 2) / (H / 2)
            r = np.hypot(cx * 0.9, cy * 1.1) + 0.25 * np.sin(x / 210 + rng.random()) * np.cos(y / 170)
            if rng.random() < np.clip(1.25 - r, 0, 1) ** 1.3:
                pts.append((x, y))
    # a wandering pale track nobody stamped on
    t, x, y, a = [], -30.0, H * 0.62, -0.2
    while x < W + 30:
        t.append((x, y)); a = np.clip(a + rng.normal(0, 0.22), -0.8, 0.8); x += 30 * np.cos(a); y += 30 * np.sin(a) + (H * 0.5 - y) * 0.01
    t = np.array(t)
    keep = [p for p in pts if np.min(np.hypot(t[:, 0] - p[0], t[:, 1] - p[1])) > 46]
    ctx["pts"], ctx["track"] = keep, t


def p_ground(surf, rng, p, ctx):
    return np.ones((H, W, 3)) * np.array(PAPER) / 255


def p_roofs(surf, rng, p, ctx):
    im = Image.fromarray((surf * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    for x, y in ctx["pts"]:
        s = 46 * rng.uniform(0.95, 1.05)
        kind = rng.integers(0, 3)
        body = [(x - s * 0.42, y), (x + s * 0.42, y + s * 0.55)]
        d.rectangle(body, outline=MADDER, width=3)
        if kind == 0: d.rectangle([(x - 6, y + 14), (x + 6, y + s * 0.55)], fill=MADDER)
        elif kind == 1: d.rectangle([(x - 8, y + 8), (x + 8, y + 20)], outline=MADDER, width=3)
        else: d.polygon([(x - s * 0.45, y + 6), (x + s * 0.45, y + 6), (x + s * 0.5, y + 16), (x - s * 0.5, y + 16)], fill=MADDER)
        d.polygon([(x - s * 0.55, y + 2), (x, y - s * 0.55), (x + s * 0.55, y + 2)], fill=INDIGO)
    return np.asarray(im, np.float64) / 255


run([("ground", p_ground, {}), ("roofs", p_roofs, {}), ("finish", p_finish, {})], plan=plan)

"""Trude, E3 (code layer, generator finish). Code lays out the street, roundabout and tower."""
import numpy as np
from PIL import Image, ImageDraw
from plate import W, H, run
from finish import p_finish

VP = (1200, 560)


def plan(rng, ctx):
    houses = []
    for side in (-1, 1):
        for k in range(9):
            t = 0.12 + k * 0.1
            houses.append((side, t, ["green", "yellow"][int(rng.integers(0, 2))]))
    ctx["houses"] = sorted(houses, key=lambda h: h[1])


def p_paper(surf, rng, p, ctx):
    return np.ones((H, W, 3)) * np.array([0.94, 0.92, 0.86])


def p_screens(surf, rng, p, ctx):
    im = Image.fromarray((surf * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    d.rectangle([0, 0, W, VP[1]], fill=(176, 186, 180))
    d.rectangle([0, VP[1], W, H], fill=(156, 172, 128))
    d.polygon([(VP[0] - 30, VP[1]), (VP[0] + 30, VP[1]), (W * 0.85, H), (W * 0.15, H)], fill=(130, 140, 145))
    d.rectangle([VP[0] - 260, VP[1] - 50, VP[0] + 260, VP[1]], fill=(200, 200, 190))   # low terminal
    d.rectangle([VP[0] + 300, VP[1] - 260, VP[0] + 324, VP[1]], fill=(210, 210, 200))   # tower
    d.rectangle([VP[0] + 285, VP[1] - 290, VP[0] + 339, VP[1] - 250], fill=(80, 90, 90))
    cols = {"green": (150, 178, 140), "yellow": (214, 196, 120)}
    for side, t, c in reversed(ctx["houses"]):
        s = 1 / t
        y = VP[1] + 34 * s
        x = VP[0] + side * (40 + 26 * s)
        w, h = 30 * s, 20 * s
        x0 = x if side > 0 else x - w
        d.rectangle([x0, y - h, x0 + w, y], fill=cols[c])
        d.polygon([(x0 - 3 * s, y - h), (x0 + w / 2, y - h - 14 * s), (x0 + w + 3 * s, y - h)], fill=(96, 82, 66))
        d.rectangle([x0 + w * 0.2, y - h * 0.6, x0 + w * 0.35, y - h * 0.35], fill=(60, 64, 60))
        d.rectangle([x0 + w * 0.6, y - h * 0.7, x0 + w * 0.72, y], fill=(60, 64, 60))
    d.ellipse([W / 2 - 500, H - 270, W / 2 + 500, H - 60], fill=(200, 196, 180))
    d.ellipse([W / 2 - 400, H - 240, W / 2 + 400, H - 90], fill=(120, 140, 90))
    for k in range(60):
        a = rng.uniform(0, 2 * np.pi); r = np.sqrt(rng.random())
        x, y = W / 2 + 360 * r * np.cos(a), H - 165 + 65 * r * np.sin(a)
        d.ellipse([x - 14, y - 10, x + 14, y + 10], fill=[(200, 90, 80), (230, 200, 90), (90, 110, 70)][k % 3])
    return np.asarray(im, np.float64) / 255


run([("paper", p_paper, {}), ("screens", p_screens, {}), ("finish", p_finish, {})], plan=plan)

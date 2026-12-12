"""Procopia, E3 (code layer, generator finish). Code lays out the window, the view and the backs."""
import numpy as np
from PIL import Image, ImageDraw
from plate import W, H, run
from finish import p_finish

FR = (300, 110, 2150, 1180)   # the window opening


def plan(rng, ctx):
    ppl = []
    for row in range(7):
        y = FR[1] + 470 + row * 105
        s = 0.45 + row * 0.16
        x = FR[0] - 40 + rng.uniform(0, 60)
        while x < FR[2] + 60:
            ppl.append((x, y + rng.normal(0, 8), s * rng.uniform(0.92, 1.08)))
            x += 120 * s * rng.uniform(0.8, 1.05)
    ctx["ppl"] = ppl


def p_wash(surf, rng, p, ctx):
    return np.ones((H, W, 3)) * np.array([0.62, 0.52, 0.42])


def p_block_in(surf, rng, p, ctx):
    im = Image.fromarray((surf * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = FR
    d.rectangle(FR, fill=(110, 160, 215))
    d.polygon([(x0, y0 + 330), (x0 + 700, y0 + 170), (x1, y0 + 280), (x1, y1), (x0, y1)], fill=(214, 176, 70))
    d.ellipse([x0 + 1300, y0 + 60, x0 + 1600, y0 + 150], fill=(245, 245, 240))
    d.rectangle([x0, y0 + 420, x1, y0 + 470], fill=(150, 150, 140))     # the low wall
    d.ellipse([x0 + 380, y0 + 220, x0 + 640, y0 + 420], fill=(80, 110, 60))  # medlar
    d.rectangle([x0 + 500, y0 + 380, x0 + 520, y0 + 440], fill=(80, 60, 40))
    return np.asarray(im, np.float64) / 255


def p_overpaint(surf, rng, p, ctx):
    im = Image.fromarray((surf * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    coats = [(60, 70, 100), (120, 70, 50), (90, 90, 80), (150, 120, 80), (70, 90, 70), (170, 90, 70)]
    hats = [(50, 45, 40), (120, 90, 60), (200, 190, 160)]
    for x, y, s in ctx["ppl"]:
        c = coats[int(rng.integers(0, 6))]
        d.rounded_rectangle([x - 55 * s, y, x + 55 * s, y + 160 * s], radius=int(30 * s), fill=c)
        d.ellipse([x - 22 * s, y - 40 * s, x + 22 * s, y + 6 * s], fill=(110, 80, 60))   # back of the head
        if rng.random() < 0.6:
            h = hats[int(rng.integers(0, 3))]
            d.ellipse([x - 38 * s, y - 30 * s, x + 38 * s, y - 16 * s], fill=h)
            d.rectangle([x - 22 * s, y - 52 * s, x + 22 * s, y - 24 * s], fill=h)
    return np.asarray(im, np.float64) / 255


def p_frame(surf, rng, p, ctx):
    im = Image.fromarray((surf * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = FR
    d.rectangle([0, 0, W, y0], fill=(120, 100, 80)); d.rectangle([0, y1, W, H], fill=(110, 90, 70))
    d.rectangle([0, 0, x0, H], fill=(130, 110, 90)); d.rectangle([x1, 0, W, H], fill=(125, 105, 85))
    d.rectangle([0, 0, 220, H], fill=(225, 215, 195))   # curtain edge
    return np.asarray(im, np.float64) / 255


run([("wash", p_wash, {}), ("block_in", p_block_in, {}), ("overpaint", p_overpaint, {}),
     ("frame", p_frame, {}), ("finish", p_finish, {})], plan=plan)

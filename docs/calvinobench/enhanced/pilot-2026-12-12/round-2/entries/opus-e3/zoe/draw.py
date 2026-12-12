"""Zoe round two, E3 (code layer, generator finish): one street at dusk, identical houses, every
door open on a different interior. Code lays it out; Nano Banana 3 finishes it as an etching."""
import numpy as np
from PIL import Image, ImageDraw
from plate import W, H, run
from finish import p_finish

VP = (W * 0.5, H * 0.45)
INSIDE = [(232, 120, 40), (214, 214, 200), (226, 186, 70), (236, 222, 200), (150, 140, 130), (170, 60, 50)]


def plan(rng, ctx):
    order = []
    for k in range(9):
        order.append(list(rng.permutation(len(INSIDE))))
    ctx["inside"] = order


def p_ground(surf, rng, p, ctx):
    yy = np.arange(H)[:, None, None] / H
    sky = np.array([0.46, 0.40, 0.42]) * (1 - yy) + np.array([0.86, 0.72, 0.56]) * yy
    out = np.broadcast_to(sky, (H, W, 3)).copy()
    out[int(VP[1]):] = np.array([0.42, 0.36, 0.30])
    return out


def p_street(surf, rng, p, ctx):
    im = Image.fromarray((surf * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    d.polygon([(VP[0] - 8, VP[1]), (VP[0] + 8, VP[1]), (W * 0.5 + 380 * 1.03, H), (W * 0.5 - 380 * 1.03, H)], fill=(120, 104, 86))
    def pt(side, z, u, v):
        """Screen point on a façade: z depth along the street, v height from the ground (0..1 of wall),
        u pushes back from the street edge."""
        t = 1.0 / (1 + z * 0.42)
        return (VP[0] + side * (380 + u) * t, VP[1] + (700 - v * 520) * t)
    for side in (-1, 1):
        for k in reversed(range(16)):
            z1, z2 = k * 1.0, k * 1.0 + 0.82
            wall = [pt(side, z1, 0, 0), pt(side, z2, 0, 0), pt(side, z2, 0, 1), pt(side, z1, 0, 1)]
            d.polygon(wall, fill=(176, 150, 118), outline=(70, 56, 44))
            zm = (z1 + z2) / 2
            roof = [pt(side, z1, 0, 1), pt(side, z2, 0, 1), pt(side, zm, 260, 1.65)]
            d.polygon(roof, fill=(92, 74, 58), outline=(50, 40, 32))
            a, b = z1 + 0.3, z2 - 0.3
            door = [pt(side, a, 0, 0), pt(side, b, 0, 0), pt(side, b, 0, 0.66), pt(side, a, 0, 0.66)]
            col = INSIDE[ctx["inside"][k % 9][0 if side < 0 else 1]]
            d.polygon(door, fill=col)
            d.line([pt(side, a + 0.05, 0, 0.25), pt(side, b - 0.05, 0, 0.25)], fill=(60, 44, 32), width=max(1, int(6 / (1 + k * 0.42))))
    return np.asarray(im, np.float64) / 255


run([("ground", p_ground, {}), ("street", p_street, {}), ("finish", p_finish, {})], plan=plan)

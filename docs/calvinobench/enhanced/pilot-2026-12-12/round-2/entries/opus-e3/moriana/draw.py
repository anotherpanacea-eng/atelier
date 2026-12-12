"""Moriana round two, E3 (code layer, generator finish): a theatre flat seen from the wings, its
painted front on the left and its raw back on the right. Code lays it out; Nano Banana 3 finishes
it in oil."""
import numpy as np
from PIL import Image, ImageDraw
from plate import W, H, run
from finish import p_finish

EDGE = 1180
TOPL, BOTL = 80, 1180        # the front face's top and bottom at the left edge of the frame
TOPE, BOTE = 160, 1120       # both faces meet at the edge, higher and lower here


def plan(rng, ctx):
    ctx["battens"] = [EDGE + 60 + k * rng.uniform(150, 230) for k in range(6)]


def lerp(a, b, t):
    return a + (b - a) * t


def p_stage(surf, rng, p, ctx):
    yy = np.arange(H)[:, None, None] / H
    out = np.broadcast_to(np.array([0.07, 0.06, 0.06]) * (1 - yy) + np.array([0.18, 0.13, 0.10]) * yy, (H, W, 3)).copy()
    return out


def p_front(surf, rng, p, ctx):
    im = Image.fromarray((surf * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    d.polygon([(0, TOPL), (EDGE, TOPE), (EDGE, BOTE), (0, BOTL)], fill=(238, 226, 206))
    for k in range(5):                                     # arches and coral columns in perspective
        t0, t1 = k / 5 + 0.03, (k + 1) / 5 - 0.03
        x0, x1 = lerp(0, EDGE, t0), lerp(0, EDGE, t1)
        top0, top1 = lerp(TOPL, TOPE, t0) + 220, lerp(TOPL, TOPE, t1) + 220
        bot0, bot1 = lerp(BOTL, BOTE, t0) - 40, lerp(BOTL, BOTE, t1) - 40
        d.polygon([(x0, top0), (x1, top1), (x1, bot1), (x0, bot0)], fill=(206, 228, 224))
        d.rectangle([x0 - 16, top0 - 40, x0 + 8, bot0], fill=(226, 150, 136))
        d.polygon([(x0, top0 - 40), ((x0 + x1) / 2, top0 - 120), (x1, top1 - 40)], fill=(170, 206, 176))
    # footlight warmth along the bottom of the front
    arr = np.asarray(im, np.float64) / 255
    glow = np.exp(-((np.arange(H)[:, None] - BOTL) / 260.0) ** 2) * (np.arange(W)[None, :] < EDGE)
    arr = arr + glow[..., None] * np.array([0.25, 0.14, 0.0])
    return np.clip(arr, 0, 1)


def p_back(surf, rng, p, ctx):
    im = Image.fromarray((surf * 255).astype(np.uint8)); d = ImageDraw.Draw(im)
    d.polygon([(EDGE, TOPE), (W, TOPL + 40), (W, BOTL - 20), (EDGE, BOTE)], fill=(104, 78, 54))
    for k in range(4):                                     # rusting sheets nailed on
        x = EDGE + 120 + k * 280
        d.rectangle([x, 320 + 40 * k, x + 230, 720 + 30 * k], fill=(140, 72, 36))
    for x in ctx["battens"]:
        d.rectangle([x, TOPE - 10, x + 34, BOTE + 10], fill=(176, 146, 100))
    d.rectangle([EDGE, 600, W, 640], fill=(176, 146, 100))
    d.polygon([(EDGE + 200, 800), (EDGE + 700, 780), (EDGE + 720, 1060), (EDGE + 180, 1080)], fill=(150, 132, 96))  # sacking
    d.line([(W - 140, 0), (W - 160, 900), (W - 120, 960)], fill=(200, 186, 150), width=8)                          # rope to a cleat
    d.ellipse([W - 360, 40, W - 300, 100], fill=(255, 250, 220))                                                    # work light
    d.line([(EDGE, TOPE), (EDGE, BOTE)], fill=(30, 24, 20), width=6)
    return np.asarray(im, np.float64) / 255


run([("stage", p_stage, {}), ("front", p_front, {}), ("back", p_back, {}), ("finish", p_finish, {})], plan=plan)

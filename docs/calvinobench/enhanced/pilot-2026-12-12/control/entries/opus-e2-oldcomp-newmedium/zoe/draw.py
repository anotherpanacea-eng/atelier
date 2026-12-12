"""Zoe round two, E2 (code over a generated base): etching with aquatint.

The generated base (gen/base.jpg) is read as the drawing's tone map. Every line is bitten here:
hatching sets laid by tone, an aquatint grain in the half-tones, the plate wiped, and a warm
retroussage left only where the base's doorways glow.
"""
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from plate import W, H, run

PAPER = np.array([0.95, 0.92, 0.85])
INK = np.array([0.24, 0.16, 0.10])
WARM = np.array([0.93, 0.62, 0.28])


def plan(rng, ctx):
    im = Image.open("gen/base.jpg").convert("RGB").resize((W, H), Image.LANCZOS)
    base = np.asarray(im, np.float64) / 255.0
    lum = ndi.gaussian_filter(base.mean(2), 1.2)
    lo, hi = np.percentile(lum, 2), np.percentile(lum, 90)   # this plate: stretch the tones
    ctx["dark"] = np.clip((hi - lum) / (hi - lo), 0, 1) ** 0.8
    r, g, b = base[..., 0], base[..., 1], base[..., 2]
    ctx["glow"] = ndi.gaussian_filter(np.clip((r - b - 0.18) * 3, 0, 1) * np.clip((lum - 0.35) * 3, 0, 1), 3)
    yy, xx = np.mgrid[0:H, 0:W]
    ctx["yy"], ctx["xx"] = yy, xx


def hatch(ctx, rng, ang, spacing, width):
    yy, xx = ctx["yy"], ctx["xx"]
    wob = ndi.gaussian_filter(rng.normal(0, 1, (H // 8 + 1, W // 8 + 1)), 3)
    wob = np.kron(wob, np.ones((8, 8)))[:H, :W] * 0.35
    u = (xx * np.cos(ang) + yy * np.sin(ang)) / spacing + wob
    d = np.abs(u - np.round(u))
    return np.clip(1 - d / width, 0, 1) ** 1.5


def p_ground(surf, rng, p, ctx):
    fib = ndi.gaussian_filter(rng.normal(0, 1, (H, W)), 1.4) * 0.01
    return np.clip(PAPER[None, None] + fib[..., None], 0, 1)


def bite(surf, cov):
    return surf * (1 - cov[..., None]) + INK * cov[..., None]


def p_first_bite(surf, rng, p, ctx):
    dark = ctx["dark"]
    cov = hatch(ctx, rng, np.deg2rad(p["angle"]), p["spacing"], 0.22) * np.clip((dark - 0.18) * 4, 0, 1)
    return bite(surf, cov * 0.85)


def p_second_bite(surf, rng, p, ctx):
    dark = ctx["dark"]
    cov = hatch(ctx, rng, np.deg2rad(p["angle"]), p["spacing"], 0.2) * np.clip((dark - 0.42) * 4, 0, 1)
    return bite(surf, cov * 0.85)


def p_third_bite(surf, rng, p, ctx):
    dark = ctx["dark"]
    cov = hatch(ctx, rng, np.deg2rad(p["angle"]), p["spacing"], 0.25) * np.clip((dark - 0.62) * 4, 0, 1)
    return bite(surf, cov * 0.9)


def p_aquatint(surf, rng, p, ctx):
    dark = ctx["dark"]
    grain = ndi.gaussian_filter(rng.random((H, W)), 0.8)
    grain = (grain - grain.min()) / np.ptp(grain)
    cov = (grain < dark * p["depth"]).astype(float) * 0.35
    return bite(surf, ndi.gaussian_filter(cov, 0.6))


def p_wipe(surf, rng, p, ctx):
    # plate tone left on the sheet, then rag-wiped warm where the doorways glow
    tone = ndi.gaussian_filter(rng.random((H, W)), 40)
    tone = (tone - tone.min()) / np.ptp(tone) * p["plate_tone"]
    surf = surf * (1 - tone[..., None]) + INK * tone[..., None] * 0.5 + surf * tone[..., None] * 0.5
    g = ctx["glow"][..., None] * p["warm"]
    return surf * (1 - g) + (surf * 0.4 + WARM * 0.6) * g


run([("ground", p_ground, {}),
     ("first_bite", p_first_bite, {"angle": 18, "spacing": 7.0}),
     ("second_bite", p_second_bite, {"angle": -52, "spacing": 6.5}),
     ("third_bite", p_third_bite, {"angle": 80, "spacing": 5.5}),
     ("aquatint", p_aquatint, {"depth": 0.55}),
     ("wipe", p_wipe, {"plate_tone": 0.08, "warm": 0.8})], plan=plan)

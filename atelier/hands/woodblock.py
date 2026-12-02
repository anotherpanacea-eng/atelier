"""Woodblock (mokuhanga-style) printing: carved blocks, water-based ink, a baren, washi paper.

Reading for a painter, not a renderer. It shows one way to model the moves that make a digital
pull look printed rather than filled: a knife edge that never follows a ruler, wood grain that
lives in the ink, the baren's mottle, goma-zuri speckle where the paper's tooth refuses ink, a
slightly darker ring where ink pools at a block's edge, a hair of misregistration between blocks,
and bokashi (a graded wipe of ink across one block). Read it, then write your own press.

The idea that makes it worth reading: **the blocks are the drawing and the inks are the light.**
Carve a picture once as a set of masks; every time of day or weather is a new pull from the same
blocks with new inks and new densities, the way Yoshida Hiroshi pulled *Sailing Boats* in six
variants. Textures are keyed by block name, so two pulls that ink a block the same way are
identical there to the pixel, which makes controlled comparisons possible.

    paper = washi((H, W))
    sky = carve(sky_mask, "sky")
    img = impress(paper, sky, ink=(0.6, 0.75, 0.88), density=bokashi((H, W), 0, 520), name="sky")

Masks are float arrays 0..1 of shape (rows, columns): 1 where the block is raised and takes ink.
"""
from __future__ import annotations

import zlib

import numpy as np
from PIL import Image


def rng_for(name):
    """A generator seeded by a name, so every pull of a block gets the same texture."""
    return np.random.default_rng(zlib.crc32(name.encode()))


def blur(a, r):
    """Approximate Gaussian blur: three separable box passes of radius ``r`` pixels."""
    r = int(r)
    out = np.asarray(a, np.float32)
    if r < 1:
        return out
    for axis in (0, 1):
        for _ in range(3):
            pad = [(0, 0), (0, 0)]
            pad[axis] = (r + 1, r)
            c = np.cumsum(np.pad(out, pad, mode="edge"), axis=axis)
            if axis == 0:
                out = (c[2 * r + 1:] - c[:-2 * r - 1]) / (2 * r + 1)
            else:
                out = (c[:, 2 * r + 1:] - c[:, :-2 * r - 1]) / (2 * r + 1)
    return out


def noise(shape, name, cell_y, cell_x=None):
    """Smooth value noise 0..1. A wide ``cell_x`` against a short ``cell_y`` stretches it sideways
    (ripples, grain); equal cells give round blotches (baren mottle)."""
    cell_x = cell_y if cell_x is None else cell_x
    h, w = shape
    gy, gx = h // cell_y + 3, w // cell_x + 3
    g = rng_for(name).random((gy, gx)).astype(np.float32)
    im = Image.fromarray((g * 255).astype(np.uint8)).resize((gx * cell_x, gy * cell_y), Image.BICUBIC)
    return np.asarray(im, np.float32)[:h, :w] / 255.0


def shift(a, dx, dy=0):
    """Move an array by whole pixels; what leaves the sheet is lost and nothing wraps round.
    Works on a 2D mask or a single row (``dy`` ignored)."""
    a = np.asarray(a)
    out = np.zeros_like(a)
    if a.ndim == 1:
        w = a.shape[0]
        if abs(dx) < w:
            out[max(dx, 0):w + min(dx, 0)] = a[max(-dx, 0):w - max(dx, 0)]
        return out
    h, w = a.shape[:2]
    if abs(dx) < w and abs(dy) < h:
        out[max(dy, 0):h + min(dy, 0), max(dx, 0):w + min(dx, 0)] = \
            a[max(-dy, 0):h - max(dy, 0), max(-dx, 0):w - max(dx, 0)]
    return out


def carve(mask, name, wobble=0.35):
    """Give a block a knife edge: the boundary wanders a little and stays crisp.

    A mask straight from a polygon fill reads as vector art. The cut edge wobbles with slow noise
    and is then sharpened again, so it stays a printed edge, not a soft airbrushed one.
    """
    mask = np.asarray(mask, np.float32)
    n = noise(mask.shape, name + ":edge", 5) - 0.5
    m = blur(mask, 1) + n * wobble * (mask * (1 - mask) * 4 + 0.15)
    return np.clip((m - 0.5) * 3.0 + 0.5, 0, 1)


def washi(shape, tone=(0.955, 0.935, 0.875), fibres=2600, name="washi"):
    """A sheet of paper: a warm tone, faint long fibres and a little cloudiness. RGB 0..1."""
    h, w = shape
    r = rng_for(name)
    f = np.zeros((h, w), np.float32)
    for _ in range(int(fibres * h * w / (1100 * 1600))):
        x, y, ang, ln = r.uniform(0, w), r.uniform(0, h), r.uniform(0, np.pi), r.uniform(8, 40)
        t = np.linspace(0, 1, max(2, int(ln)))
        xs = np.clip((x + np.cos(ang) * ln * t + 2 * np.sin(t * 6 + x)).astype(int), 0, w - 1)
        ys = np.clip((y + np.sin(ang) * ln * t).astype(int), 0, h - 1)
        f[ys, xs] += r.choice([-1, 1]) * r.uniform(0.02, 0.05)
    f = blur(f, 1) * 2.0 + (noise(shape, name + ":cloud", 3) - 0.5) * 0.025
    return np.ones((h, w, 3), np.float32) * np.asarray(tone, np.float32) * (1 + f[..., None])


def press_texture(shape, name, grain_angle=0.0, grain=0.07, mottle=0.16, goma=0.015):
    """How much ink one block actually leaves, place by place (about 0.8..1.1).

    ``grain`` is the wood: parallel bands at ``grain_angle`` (0 = horizontal) that wander with the
    board. ``mottle`` is the baren's uneven pressure. ``goma`` is the share of tiny spots where the
    paper refuses ink (goma-zuri, "sesame printing"). Keep all three small: a press whose texture
    is louder than its shapes reads as a filter.
    """
    h, w = shape
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    u = yy * np.cos(grain_angle) + xx * np.sin(grain_angle) + noise(shape, name + ":warp", 60) * 14
    g = 0.5 + 0.5 * np.sin(u * 2 * np.pi / 6.5) * (0.6 + 0.4 * noise(shape, name + ":gs", 90))
    m = 0.6 * noise(shape, name + ":m1", 7) + 0.4 * noise(shape, name + ":m2", 34)
    t = 1 - grain * g - mottle * (m - 0.35)
    t = np.where(rng_for(name + ":goma").random(shape) < goma, t * 0.55, t)
    return np.clip(t, 0, 1.15)


def bokashi(shape, start, stop, top=1.0, bottom=0.0, axis=0):
    """A graded wipe of ink across a block: density ``top`` at ``start`` falling to ``bottom`` at
    ``stop`` (rows when ``axis`` is 0, columns when 1). Pass it as ``density`` to ``impress``."""
    n = shape[axis]
    t = np.clip((np.arange(n, dtype=np.float32) - start) / max(1e-6, stop - start), 0, 1)
    d = top + (bottom - top) * t
    return d[:, None] * np.ones((1, shape[1]), np.float32) if axis == 0 else d[None, :] * np.ones((shape[0], 1), np.float32)


def impress(img, mask, ink, density=1.0, name="block", register=1, pool=0.35, **texture):
    """Pull one block onto the sheet. Water-based ink is transparent: it multiplies what is there.

    The block shifts by up to ``register`` pixels (fixed per block name), its coverage is
    ``mask * density * press_texture``, and ink pools a little inside the block's edge. Returns a
    new image; ``img`` is untouched.
    """
    mask = np.asarray(mask, np.float32)
    if register:
        r = rng_for(name + ":reg")
        dx, dy = (int(v) for v in r.integers(-register, register + 1, 2))
        mask = shift(mask, dx, dy)
    edge = np.clip(mask - blur(mask, 3), 0, 1)
    cov = mask * density * press_texture(mask.shape, name, **texture) * (1 + pool * edge * 3)
    cov = np.clip(cov, 0, 1)[..., None]
    return img * (1 - cov * (1 - np.asarray(ink, np.float32)))


def reserve(mask, *others):
    """Carve other blocks' shapes out of a block, so the shapes they cover print on bare paper.

    A sky block is cut away around the sails; otherwise the sails print over the sky and the hills
    show through them like a slide."""
    out = np.asarray(mask, np.float32)
    for o in others:
        out = out * (1 - np.clip(np.asarray(o, np.float32), 0, 1))
    return out


def mirror(mask, waterline, name, squash=0.92, sway=1.0, calm=False):
    """A reflection block: ``mask`` mirrored below ``waterline``.

    By default it is cut into horizontal slivers that slide sideways more the farther they are
    from the waterline (choppy water). With ``calm=True`` every row slides along a slow wave
    instead, so the reflection stays one large shape whose edges ripple, the way calm water
    reflects in Yoshida's harbour prints; break it with a few wide bands, not many slivers, and
    draw its edge with ``contour``."""
    mask = np.asarray(mask, np.float32)
    h = mask.shape[0]
    r = rng_for("mirror:" + name)
    out = np.zeros_like(mask)
    if calm:
        p1, p2 = r.uniform(0, 2 * np.pi, 2)
        for yy in range(int(waterline), h):
            d = yy - waterline
            dx = sway * (1.0 + 0.03 * d) * (2.2 * np.sin(d / 7.0 + p1) + 1.1 * np.sin(d / 2.6 + p2))
            src = int(round(waterline - d / squash))
            if 0 <= src < h:
                out[yy] = shift(mask[src], int(round(dx)))
        return carve(out, "mirror-edge:" + name, 0.2)
    y = int(waterline)
    while y < h:
        band = int(r.integers(2, 6))
        dx = int(round(r.normal(0, 1.0) * (1.5 + 0.06 * (y - waterline)) * sway))
        for yy in range(y, min(h, y + band)):
            src = int(round(waterline - (yy - waterline) / squash))
            if 0 <= src < h:
                out[yy] = shift(mask[src], dx)
        y += band
    return carve(out, "mirror-edge:" + name, 0.25)


def contour(mask, width=1.2):
    """A thin line block along a mask's edge: the key-block line that draws a reflection's wavy
    border in the water. Print it in the dark line ink, a little lighter than the hull lines."""
    m = np.asarray(mask, np.float32)
    edge = np.abs(m - blur(m, 1))
    return np.clip(edge * (4.0 / width), 0, 1)

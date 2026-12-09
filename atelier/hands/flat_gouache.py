"""Opaque gouache with a flat brush: streaked pulls, comb-ended dry strokes, a scumble that catches.

Reading for a painter, not a renderer. Read it with ``flat_gouache.md``, then write your own sheet
and brush. It shows one way to model what makes the manner read: a brush made of bristles that
each carry their own paint (so a pull is streaked along its length and clumps into soft bands), a
dry brush whose bristles run out at different lengths (so the tail breaks into a comb), square cut
ends where a plane is cut in with a loaded brush, and a dry scumble that lands only where the film
under it has ridges, so what is under it shows through in streaks instead of fading evenly.

    rng = np.random.default_rng(7)
    sheet = Sheet(1500, 1000, rng)
    stroke(sheet, [(0, 80), (300, 84)], 70, (70, 140, 215), rng, dry=0.4)          # a sky dab
    fill(sheet, (400, 500, 520, 640), (240, 215, 150), rng, "v", dry=0.03)        # a facade, cut in
    stroke(sheet, [(450, 300), (420, 520)], 50, (245, 240, 222), rng, drag=True, load=0.6)
    img = sheet.image()

Coordinates are picture pixels, (x, y) with y down. Colours are RGB 0..255.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

SS = 3          # strokes are drawn at three times the size and averaged down: soft, true edges
OPACITY = 0.97  # one loaded pull of gouache all but hides what is under it


class Sheet:
    """Paper with a little tooth, and the paint film on it: colour and ridge height (0..1).

    Gouache dries in minutes and dries matte. Every pass of the picture lands on this one sheet;
    nothing is composited from separate layers.
    """

    def __init__(self, width, height, rng, tone=(233, 220, 192), tooth_scale=4):
        self.w, self.h = width, height
        small = rng.random((max(2, height // tooth_scale), max(2, width // tooth_scale)))
        self.tooth = np.asarray(Image.fromarray((small * 255).astype(np.uint8))
                                .resize((width, height), Image.BICUBIC), float) / 255
        self.rgb = np.ones((height, width, 3)) * np.asarray(tone, float)
        self.height = np.zeros((height, width))

    def image(self):
        return Image.fromarray(self.rgb.round().clip(0, 255).astype(np.uint8))


def _resample(pts, step=2.0):
    pts = np.asarray(pts, float)
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    n = max(2, int(seg[-1] / step) + 1)
    s = np.linspace(0, seg[-1], n)
    xy = np.c_[np.interp(s, seg, pts[:, 0]), np.interp(s, seg, pts[:, 1])]
    d = np.gradient(xy, axis=0)
    nrm = np.c_[-d[:, 1], d[:, 0]] / (np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-9)
    return xy, nrm, s


def stroke(sheet, pts, width, colour, rng, load=1.0, dry=0.3, streak=8.0, drag=False,
           avoid=None, pressure=0.0, head=None):
    """One pull of a flat brush along ``pts``; returns the coverage it laid (0..1, full sheet).

    - Each bristle is a line offset across the brush, with its own share of paint. Neighbouring
      bristles carry similar paint, so the streaks come in soft bands, never a barcode.
    - ``dry`` (0..1): how far bristles run short. Near 0 the ends are square (a plane cut in with a
      loaded brush); near 0.5 the tail is a comb. ``head`` sets the start's raggedness alone.
    - ``load`` (0..1): how far the paint lasts along the pull, and for a ``drag`` how high a ridge
      must stand before the dry brush deposits on it.
    - ``drag``: a scumble. Paint lands only where the tooth and the ridges of earlier bristles rise
      above what the load can reach, so the colour under it breaks through in streaks.
    - ``avoid``: a boolean mask the brush stops at, as a painter cuts in around a shape.
    - ``pressure`` > 0 flares the brush wider in the middle of the pull.
    """
    W, H = sheet.w, sheet.h
    xy, nrm, s = _resample(pts)
    L = s[-1]
    nb = int(np.clip(width / 2.2, 3, 48))
    x0, y0 = np.floor(xy.min(0) - width).astype(int)
    x1, y1 = np.ceil(xy.max(0) + width).astype(int)
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    laid = np.zeros((H, W))
    if x1 <= x0 or y1 <= y0:
        return laid
    ids = Image.new("L", ((x1 - x0) * SS, (y1 - y0) * SS), 0)
    d = ImageDraw.Draw(ids)
    bw = max(1, int(round(width / nb * 1.6 * SS)))
    flare = 1 + pressure * np.sin(np.pi * s / max(L, 1))
    for b in rng.permutation(nb):
        v = ((b + 0.5) / nb - 0.5) * width + rng.normal(0, width / nb * 0.25)
        start = abs(rng.normal(0, dry * 0.06 if head is None else head)) * L
        run = L * min(1.0, load * 1.15) * (1 - abs(rng.normal(0, dry * 0.22)))
        keep = (s >= start) & (s <= run)
        if keep.sum() < 2:
            continue
        p = (xy[keep] + nrm[keep] * (v * flare[keep])[:, None] - (x0, y0)) * SS
        d.line([tuple(q) for q in p], fill=int(b + 1), width=bw)
    big = np.asarray(ids).reshape(y1 - y0, SS, x1 - x0, SS)
    which = big.max(axis=(1, 3))
    part = (big > 0).mean(axis=(1, 3))
    region = (slice(y0, y1), slice(x0, x1))
    cov = part > 0
    if avoid is not None:
        cov &= ~avoid[region]
    if drag:
        catch = 0.55 * sheet.tooth[region] + 0.6 * np.clip(sheet.height[region], 0, 1)
        cov &= catch + rng.normal(0, 0.03, cov.shape) > 0.95 - 0.75 * load
    raw = rng.normal(0, 1, nb + 6)
    clump = np.convolve(raw, np.ones(4) / 2.0, "same")[3:3 + nb] + 0.35 * rng.normal(0, 1, nb)
    shade = np.r_[0, clump * 0.5]
    hue = np.r_[np.zeros((1, 3)), rng.normal(0, 0.12, (nb, 3))]
    paint = np.asarray(colour, float) + (shade[:, None] + hue) * streak
    ridge = np.r_[0, rng.uniform(0.2, 1.0, nb)]
    a = cov * part * OPACITY
    sheet.rgb[region] = sheet.rgb[region] * (1 - a[..., None]) + paint[which] * a[..., None]
    sheet.height[region] = np.clip(sheet.height[region] * (1 - 0.6 * a) + a * ridge[which], 0, 1)
    laid[region] = a
    return laid


def fill(sheet, box, colour, rng, direction="v", width=None, overlap=0.75, **kw):
    """Cover a box with parallel pulls, the way a flat brush fills a plane.

    ``direction`` "v" for a wall (pulls up and down), "h" for a window, a garage door or a road.
    The pulls alternate direction at random, as a hand does, and each varies a little in tone.
    """
    x0, y0, x1, y1 = box
    span, length = (x1 - x0, y1 - y0) if direction == "v" else (y1 - y0, x1 - x0)
    w = width or float(np.clip(span / 2.5, 4, 70))
    n = max(1, int(np.ceil(span / (w * overlap))))
    for i in range(n):
        c = span / 2 if n == 1 else (span - w) * i / (n - 1) + w / 2
        c += rng.normal(0, w * 0.06)
        j = rng.normal(0, length * 0.02, 2)
        if direction == "v":
            pts = [(x0 + c, y0 + j[0]), (x0 + c + rng.normal(0, 0.6), y1 + j[1])]
        else:
            pts = [(x0 + j[0], y0 + c), (x1 + j[1], y0 + c + rng.normal(0, 0.6))]
        if rng.random() < 0.5:
            pts = pts[::-1]
        stroke(sheet, pts, w, np.asarray(colour, float) + rng.normal(0, 4), rng, **kw)

"""Oil pastel on rough paper: flecked edges, packed tooth, grouped hatching at one slant.

Reading for a painter, not a renderer. Read it with ``oil_pastel.md``, then write your own paper
and sticks. It shows one way to model what makes the manner read: paper whose tooth has peaks, a
stick that deposits only where its pressure and the tooth's height clear what earlier layers have
already packed in (so every mark breaks into flecks at its edge, and a heavy layer takes less of
the next), and hatching laid in small groups of parallel strokes at one shared slant.

    rng = np.random.default_rng(7)
    sheet = Sheet(2400, 1600, rng)
    stick(sheet, [(0, 200), (500, 150)], 60, (240, 150, 120), rng, pressure=0.75)   # side of the stick
    for x, y in spots:
        hatch_group(sheet, x, y, (90, 110, 190), rng)                                 # one slant
    stick(sheet, [(300, 900), (360, 899)], 6, (247, 200, 74), rng, pressure=1.0)     # a lit window
    img = sheet.image()

Coordinates are picture pixels, (x, y) with y down. Colours are RGB 0..255.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFilter


class Sheet:
    """Rough paper and the pastel on it.

    ``tooth`` is the paper's surface, 1 at a peak: fine grain mixed with a coarser lump, so flecks
    cluster a little instead of reading as salt. ``fill`` is how much of the tooth earlier pastel
    has packed (0..1). A toned sheet (dusk blue here) is the colour that shows between flecks.
    """

    def __init__(self, width, height, rng, tone=(58, 63, 102), lump=3):
        self.w, self.h = width, height
        fine = rng.random((height, width))
        mid = np.asarray(Image.fromarray((rng.random((max(2, height // lump), max(2, width // lump)))
                                          * 255).astype(np.uint8)).resize((width, height),
                                                                          Image.BICUBIC), float) / 255
        t = 0.4 * fine + 0.6 * mid
        self.tooth = (t - t.min()) / (t.max() - t.min())
        self.rgb = np.ones((height, width, 3)) * np.asarray(tone, float)
        self.fill = np.zeros((height, width))

    def image(self):
        return Image.fromarray(self.rgb.round().clip(0, 255).astype(np.uint8))


def stick(sheet, pts, width, colour, rng, pressure=0.75, avoid=None):
    """One pull of an oil pastel stick; returns the coverage it laid (0 or 0.96, full sheet).

    The stick bears less at its edge than in its middle. Pastel lands where bearing plus the
    tooth's height clears a threshold that rises with ``fill``: the middle of a firm stroke is
    nearly solid, its edge is flecks on the peaks, and a stroke over packed pastel breaks up.
    ``pressure`` near 0.6 is the side of the stick laid flat; 1.0 is the point pressed hard.
    ``avoid`` is a boolean mask the stick stays out of, as a painter reserves a light shape.
    """
    W, H = sheet.w, sheet.h
    width = float(width)
    pts = [(float(x), float(y)) for x, y in pts]
    xs, ys = zip(*pts)
    pad = width + 2
    x0, y0 = max(int(min(xs) - pad), 0), max(int(min(ys) - pad), 0)
    x1, y1 = min(int(max(xs) + pad), W), min(int(max(ys) + pad), H)
    laid = np.zeros((H, W))
    if x1 <= x0 or y1 <= y0:
        return laid
    m = Image.new("L", (x1 - x0, y1 - y0), 0)
    d = ImageDraw.Draw(m)
    local = [(x - x0, y - y0) for x, y in pts]
    d.line(local, fill=120, width=max(1, int(width * 1.35)), joint="curve")
    d.line(local, fill=255, width=max(1, int(width * 0.8)), joint="curve")
    if width > 3:
        m = m.filter(ImageFilter.GaussianBlur(width * 0.12))
    bear = np.asarray(m, float) / 255 * pressure
    region = (slice(y0, y1), slice(x0, x1))
    got = (bear + sheet.tooth[region] * 0.7) > (0.72 + 0.3 * sheet.fill[region])
    if avoid is not None:
        got &= ~avoid[region]
    a = got * 0.96
    c = np.asarray(colour, float) + rng.normal(0, 3)
    sheet.rgb[region] = sheet.rgb[region] * (1 - a[..., None]) + c * a[..., None]
    sheet.fill[region] = np.clip(sheet.fill[region] + a * 0.35 * pressure, 0, 1)
    laid[region] = a
    return laid


def hatch_group(sheet, x, y, colour, rng, angle=1.05, length=(10, 26), width=(2.5, 4.5),
                count=(3, 8), pressure=0.8, avoid=None):
    """A few short parallel strokes side by side, running down to the left at ``angle`` (radians
    below the horizontal). One shared slant over the whole picture, varied only a little per group,
    is what holds a wide picture (or several panels) together; single strokes at random reads as
    rain or as noise."""
    a = angle + rng.normal(0, 0.08)
    gx, gy = -np.cos(a), np.sin(a)
    L, w = rng.uniform(*length), rng.uniform(*width)
    for j in range(rng.integers(*count)):
        ox, oy = x + j * w * 1.6 * gy, y - j * w * 1.6 * gx
        LL = L * rng.uniform(0.7, 1.1)
        stick(sheet, [(ox, oy), (ox + gx * LL, oy + gy * LL)], w,
              np.asarray(colour, float) + rng.normal(0, 4, 3), rng, pressure, avoid)

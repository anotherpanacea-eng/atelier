"""Black fineliner and white gel pen on mid-blue paper: the two-ink toned-paper sketch.

Reading for a painter, not a renderer. Read it with ``toned_ink.md``, then write your own paper and
pens. It shows one way to model the moves that make the manner read: a sheet whose own colour is
the middle value, two inks that only go darker or lighter than it, white laid in two passes (sky
behind the ink, snow over it), snow that sits only on the up-facing side of a line, and a hand
that wanders instead of following a ruler.

    rng = np.random.default_rng(7)
    sheet = Sheet(1200, 1700)
    sky, ink, snow = sheet.pen(), sheet.pen(), sheet.pen()
    for seg in sky_ticks(zone, rng):
        sky.stroke(seg, 1.8, 1.2)
    ink.stroke(wobble(limb, 1.0, rng), 6, 2)
    for poly in snow_cap(limb - [0, 2], 5, rng):
        snow.poly(poly)
    near = sheet.pen()          # fill whatever stands in front of the sky (houses, trunk)
    img = lay(paper((1700, 1200), rng), ink.coverage(), back=sky.coverage(), over=snow.coverage(),
              hidden=near.coverage(), tooth=grain((1700, 1200), 3, rng))

Coordinates are picture pixels, (x, y) with y down. Coverage arrays are 0..1, shape (rows, cols).
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

PAPER = (104, 121, 156)    # a mid, slightly grey blue: the sheet is the middle of the value range
INK = (24, 29, 45)         # fineliner black, a little blue once it sits in the paper
GEL = (228, 233, 243)      # white gel pen or gouache: near-opaque, slightly cool


def grain(shape, scale, rng):
    """Smooth noise 0..1 at roughly ``scale`` pixels per cell (paper fibre, tooth, a zone's edge)."""
    rows, cols = shape
    small = rng.random((max(2, rows // scale), max(2, cols // scale)))
    img = Image.fromarray((small * 255).astype(np.uint8)).resize((cols, rows), Image.BICUBIC)
    return np.asarray(img, float) / 255


def paper(shape, rng, colour=PAPER):
    """A toned sheet: one colour, a faint fibre, no gradient. The drawing makes the light."""
    fibre = grain(shape, 2, rng) * 0.6 + grain(shape, 12, rng) * 0.4
    return np.ones((*shape, 3)) * np.asarray(colour, float) * (0.96 + 0.06 * fibre)[..., None]


class Sheet:
    """Picture size and supersample. ``nib`` scales every width: in the study works a pen line is
    about 1/220 of the sheet's width, so a 1200 px picture wants marks two to three pixels wide.
    Thin one-pixel marks read as a print, not a pen."""

    def __init__(self, width, height, supersample=2, nib=None):
        self.w, self.h, self.s = width, height, supersample
        self.nib = nib if nib is not None else width / 520

    def pen(self):
        return Pen(self)


class Pen:
    """One ink's coverage, drawn at supersample with round-jointed, tapering polylines."""

    def __init__(self, sheet):
        self.sheet = sheet
        self.im = Image.new("L", (sheet.w * sheet.s, sheet.h * sheet.s), 0)
        self.draw = ImageDraw.Draw(self.im)

    def stroke(self, pts, w0, w1=None):
        """A pen pull from w0 to w1 (in nib units). A fineliner barely tapers; a gel pen lifts."""
        s, nib = self.sheet.s, self.sheet.nib
        w1 = w0 if w1 is None else w1
        pts = [(float(x), float(y)) for x, y in pts]
        for i in range(len(pts) - 1):
            t = i / max(1, len(pts) - 2)
            w = max(1.0, (w0 + (w1 - w0) * t) * s * nib)
            (x0, y0), (x1, y1) = pts[i], pts[i + 1]
            self.draw.line([(x0 * s, y0 * s), (x1 * s, y1 * s)], fill=255, width=int(round(w)))
            if w > 3:
                r = w / 2
                self.draw.ellipse([x1 * s - r, y1 * s - r, x1 * s + r, y1 * s + r], fill=255)

    def poly(self, pts):
        s = self.sheet.s
        self.draw.polygon([(float(x) * s, float(y) * s) for x, y in pts], fill=255)

    def coverage(self):
        sheet = self.sheet
        return np.asarray(self.im.resize((sheet.w, sheet.h), Image.LANCZOS), float) / 255


def wobble(pts, amp, rng, step=6):
    """Resample a polyline every ``step`` px and let it wander sideways by up to ``amp`` px, with
    both ends kept where they were. A ruled line is the first thing that reads as machine."""
    pts = np.asarray(pts, float)
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    if run[-1] < 1:
        return pts
    n = max(2, int(run[-1] / step))
    at = np.linspace(0, run[-1], n)
    xy = np.c_[np.interp(at, run, pts[:, 0]), np.interp(at, run, pts[:, 1])]
    d = np.gradient(xy, axis=0)
    normal = np.c_[-d[:, 1], d[:, 0]] / (np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-9)
    drift = np.cumsum(rng.normal(0, 1, n))
    drift -= np.linspace(drift[0], drift[-1], n)
    drift *= amp / (np.abs(drift).max() + 1e-9)
    return xy + normal * drift[:, None]


def snow_cap(pts, thick, rng, lump=0.45, steep=2.2):
    """Polygons of snow lying on the up-facing side of a line.

    Snow is thickest where the line is level and gone where it stands upright (thickness follows
    ``|cos(slope)| ** steep``), lumpy along its length, and its lower edge tucks just under the
    line so the black still shows beneath it. A twig thinner than the snow it would carry is
    better left black. Returns a list of polygons (one per unbroken run of snow)."""
    pts = np.asarray(pts, float)
    if len(pts) < 2:
        return []
    d = np.gradient(pts, axis=0)
    level = np.abs(np.cos(np.arctan2(d[:, 1], d[:, 0]))) ** steep
    bumps = grain((1, len(pts) + 8), 3, rng)[0, :len(pts)] - 0.5
    t = thick * level * (1 + 2 * lump * bumps)
    t = np.convolve(t, np.ones(5) / 5, mode="same")
    upper = pts - np.c_[np.zeros(len(pts)), t]
    lower = pts + np.c_[np.zeros(len(pts)), np.minimum(t * 0.2, 1.5)]
    polys, run = [], []
    for i, on in enumerate(t > 0.8):
        if on:
            run.append(i)
        if run and (not on or i == len(pts) - 1):
            if len(run) > 1:
                polys.append([tuple(upper[j]) for j in run] + [tuple(lower[j]) for j in run[::-1]])
            run = []
    return polys


def sky_ticks(zone, rng, row=24, step=(6.5, 9.0), length=(18, 30)):
    """Short vertical white ticks in loose rows: the bright sky of the manner.

    ``zone`` (rows, cols, 0..1) says how likely a tick is at each place; let it fall off in a
    ragged blob so the sky dissolves into bare paper before the sheet's edge. Returns segments."""
    rows, cols = zone.shape
    segs = []
    for y in np.arange(row, rows - row, row):
        x = rng.uniform(0, step[0])
        while x < cols:
            p = zone[int(y), int(x)]
            if rng.random() < min(1.0, 1.5 * p) - 0.05:
                ln = rng.uniform(*length) * (0.7 + 0.5 * p)
                x0 = x + rng.normal(0, 0.4)
                segs.append([(x0, y), (x0 + rng.normal(0, 0.6), y + ln)])
            x += rng.uniform(*step)
    return segs


def lying_strokes(top, bottom, width, rng, shadow=None, near=1.0):
    """Long, nearly flat white pulls for lit snow on the ground, a little slant and an occasional
    hook back at the end, packed in rows that open up toward the viewer. Where ``shadow`` (rows,
    cols, 0..1) is above 0.35 the stroke is left out, so cast shadows stay as bare paper."""
    strokes = []
    y = top
    while y < bottom:
        depth = (y - top) / max(1, bottom - top) * near
        x = rng.uniform(-30, 10)
        while x < width:
            ln = rng.uniform(50, 160) * (0.6 + depth)
            t = np.linspace(0, 1, 12)
            sag = rng.normal(0, 3 + 5 * depth)
            pts = np.c_[x + ln * t, y + rng.normal(-0.12, 0.08) * ln * t + sag * np.sin(np.pi * t)]
            if rng.random() < 0.35:
                pts = np.r_[pts, [[pts[-1, 0] - 8, pts[-1, 1] + 5 + 4 * depth]]]
            if shadow is not None:
                inside = [(px, py) for px, py in pts if 0 <= int(py) < shadow.shape[0]
                          and 0 <= int(px) < shadow.shape[1] and shadow[int(py), int(px)] < 0.35]
                pts = np.asarray(inside, float).reshape(-1, 2)
            if len(pts) > 2 and rng.random() < 0.88:
                strokes.append((pts, 1.2 + 0.9 * depth, 0.8 + 0.4 * depth))
            x += ln + rng.uniform(-10, 25)
        y += (7 + 12 * depth) * rng.uniform(0.8, 1.2)
    return strokes


def slant_groups(top, bottom, width, rng, shadow=None, lit=None, slant=36):
    """Near snow: groups of short parallel white strokes at one slant (degrees, rising to the
    right), longer and wider apart toward the viewer, packed tighter where ``lit`` (rows, cols,
    0..1) is high. Groups sit at scattered heights so they never line up in rows. Strokes that
    would cross into ``shadow`` above 0.35 are dropped. Returns (points, w0, w1) strokes."""
    rows, cols = (bottom, width) if shadow is None else shadow.shape
    strokes = []
    y = top
    while y < bottom:
        depth = (y - top) / max(1, bottom - top)
        row = 10 + 26 * depth
        x = rng.uniform(-20, 0)
        while x < width:
            gw = rng.uniform(30, 70) * (0.6 + depth)
            gy = y + rng.normal(0, row * 0.35)
            yi, xi = min(rows - 1, max(0, int(gy))), min(cols - 1, max(0, int(x)))
            here = 0.6 if lit is None else lit[yi, xi]
            shaded = shadow is not None and shadow[yi, xi] >= 0.35
            if not shaded and rng.random() < 0.25 + 0.85 * here:
                ang = math.radians(rng.normal(slant, 6))
                ln = (12 + 26 * depth) * rng.uniform(0.8, 1.2)
                step = (3.6 + 3.2 * depth) * (1.25 - 0.5 * here)
                bow = rng.normal(0, 4)
                k = 0
                while k * step < gw:
                    sx = x + k * step
                    sy = gy + bow * math.sin(math.pi * k * step / gw) + rng.normal(0, 1)
                    l2 = ln * rng.uniform(0.75, 1.15)
                    pts = np.array([(sx, sy), (sx + l2 * math.cos(ang), sy - l2 * math.sin(ang))])
                    inside = shadow is None or all(
                        0 <= int(py) < rows and 0 <= int(px) < cols and shadow[int(py), int(px)] < 0.35
                        for px, py in pts)
                    if inside:
                        strokes.append((pts, 1.2 + 0.7 * depth, 0.8 + 0.4 * depth))
                    k += 1
            x += gw + rng.uniform(-6, 14) * (0.5 + depth)
        y += row * rng.uniform(0.7, 1.1)
    return strokes


def lay(rgb, ink, back=None, over=None, hidden=None, tooth=None, fade=None):
    """Compose the pulls in the order the hand lays them.

    ``back`` is white that sits behind the ink (sky ticks), cut wherever ``hidden`` marks a nearer
    thing; ``ink`` is the black; ``over`` is white laid last, over the black (snow on a branch, a
    lit edge). ``tooth`` (0..1) lets the gel skip a little on the paper; ``fade`` (0..1) lets the
    whole drawing thin out before the sheet's edge."""
    img = np.array(rgb, float)
    fade = 1.0 if fade is None else fade
    skip = 1.0 if tooth is None else np.clip(0.86 + 0.2 * tooth, 0, 1)
    if back is not None:
        a = back * (1 - (0 if hidden is None else hidden)) * skip * fade * 0.92
        img = img * (1 - a[..., None]) + np.asarray(GEL, float) * a[..., None]
    a = ink * fade * 0.94
    img = img * (1 - a[..., None]) + np.asarray(INK, float) * a[..., None]
    if over is not None:
        a = over * skip * fade * 0.95
        img = img * (1 - a[..., None]) + np.asarray(GEL, float) * a[..., None]
    return np.clip(img, 0, 255).astype(np.uint8)


def edge_fade(shape, rng, margin=18, soft=70):
    """A ragged 0..1 mask that lets the drawing stop short of the sheet's edge, as a sketch does."""
    rows, cols = shape
    yy, xx = np.mgrid[0:rows, 0:cols]
    edge = np.minimum.reduce([xx, cols - xx, yy, rows - yy]).astype(float)
    return np.clip((edge - margin + 40 * grain(shape, 60, rng)) / soft, 0, 1)

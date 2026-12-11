"""Oil against the light: glazed shade, scumbled shafts, birds and seed heads sized by depth.

Reading for a painter, not a renderer. Read it with ``backlit_oil.md``, then write your own canvas
and brushes. It shows one way to model what makes a backlit oil read: an oil film that stays wet
until a drying (so a stroke into wet paint picks some of it up), a transparent glaze that tints
the dried film and never covers it, a dry scumble that deposits most on the ridges and a little
everywhere it passes (so what is under it shows through), and the turbid effect of pale paint
dragged thinly over dark, which reads cooler than the same paint over light.

    rng = np.random.default_rng(7)
    cv = Canvas(600, 600, rng)
    pull(cv, [(0, 300), (600, 300)], 400, (180, 160, 190), rng)              # block-in, wet
    dry(cv)
    shafts = fan((300, 0), [(1.2, 1.35), (1.6, 1.8)])                         # two light wedges
    pull(cv, [(300, 60), (120, 560)], 60, (150, 120, 190), rng, opacity=0.3, glaze=True)
    pull(cv, [(300, 60), (210, 590)], 40, (250, 228, 205), rng, opacity=0.2, drag=True)
    crow(cv, (300, 250), depth=0.3, haze=(205, 190, 210), lift=0.5, rng=rng)

Coordinates are picture pixels, (x, y) with y down. Colours are RGB 0..255. Angles are radians
from +x with y down, so a shaft falling straight down is pi/2.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

SS = 3  # marks are drawn at three times the size and averaged down: soft, true edges


def _smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def weave(width, height, rng, spacing=(2.4, 3.8), drift=0.08):
    """Linen threads, warp and weft, about three pixels apart but never evenly, each wandering.

    A weave with a fixed period reads as a halftone screen. Here each thread has its own width
    and drifts across the other axis, so the weave is felt in thin paint without forming a grid.
    Returns 0..1, high where a thread stands on top.
    """
    def threads(n, other):
        step = rng.uniform(*spacing, n * 2)
        return (np.interp(np.arange(n), np.cumsum(step), np.arange(len(step))),
                np.cumsum(rng.normal(0, drift, other)))

    px, dx = threads(width, height)
    py, dy = threads(height, width)
    X = px[None, :] + 0.35 * dx[:, None]
    Y = py[:, None] + 0.35 * dy[None, :]
    warp = 0.5 + 0.5 * np.cos(2 * np.pi * X)
    weft = 0.5 + 0.5 * np.cos(2 * np.pi * Y)
    over = (np.floor(X) + np.floor(Y)) % 2  # which thread is on top here
    return np.where(over > 0, warp, weft) * 0.7 + 0.15 * (warp + weft)


class Canvas:
    """Primed canvas and the oil film on it: colour, ridge height (0..1) and wetness (0..1).

    The tooth mixes a soft grain with a linen weave (``weave_share``). Keep the weave share low,
    about a third: more, and every scumble prints the threads as a screen.
    """

    def __init__(self, width, height, rng, tone=(239, 230, 214), weave_share=0.3):
        self.w, self.h = width, height
        small = rng.random((max(2, height // 2), max(2, width // 2)))
        grain = np.asarray(Image.fromarray((small * 255).astype(np.uint8))
                           .resize((width, height), Image.BICUBIC), float) / 255
        self.tooth = np.clip(weave_share * weave(width, height, rng)
                             + (1 - weave_share) * grain, 0, 1)
        self.rgb = np.ones((height, width, 3)) * np.asarray(tone, float)
        self.height = np.zeros((height, width))
        self.wet = np.zeros((height, width))

    def image(self):
        return Image.fromarray(self.rgb.round().clip(0, 255).astype(np.uint8))


def dry(cv):
    """Let the film dry: it keeps its colour and relief and stops mixing into the next stroke."""
    cv.wet[:] = 0


def _resample(pts, step=2.0):
    pts = np.asarray(pts, float)
    seg = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    n = max(2, int(seg[-1] / step) + 1)
    s = np.linspace(0, seg[-1], n)
    xy = np.c_[np.interp(s, seg, pts[:, 0]), np.interp(s, seg, pts[:, 1])]
    d = np.gradient(xy, axis=0)
    nrm = np.c_[-d[:, 1], d[:, 0]] / (np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-9)
    return xy, nrm, s


def _box(cv, xy, pad):
    x0, y0 = np.floor(xy.min(0) - pad).astype(int)
    x1, y1 = np.ceil(xy.max(0) + pad).astype(int)
    return max(x0, 0), max(y0, 0), min(x1, cv.w), min(y1, cv.h)


def _lay(cv, region, a, paint, ridge, pick):
    under = cv.rgb[region]
    p = pick * cv.wet[region][..., None]
    col = paint * (1 - p) + under * p  # wet paint under the brush is picked up into the stroke
    cv.rgb[region] = under * (1 - a[..., None]) + col * a[..., None]
    cv.height[region] = np.clip(cv.height[region] * (1 - 0.7 * a) + 0.8 * a * ridge, 0, 1)
    cv.wet[region] = np.maximum(cv.wet[region], a)


def pull(cv, pts, width, colour, rng, load=1.0, dry=0.25, streak=7.0, opacity=0.95, taper=0.0,
         pick=0.35, drag=False, glaze=False, avoid=None):
    """One pull of a bristle brush along ``pts``.

    - Opaque by default: each bristle carries its own share of the paint, varied in value only, so
      a pull shows soft bands along its length; on wet paint it picks some of that paint up.
    - ``glaze``: a transparent film. It multiplies what is under it by its own colour, weighted by
      its thickness (``opacity``), so a dark stays darker than a light under it; on wet paint it
      sinks in and does less; it lies a little thicker in the hollows of the canvas, so the weave
      shows in a glazed haze.
    - ``drag``: a dry scumble. It deposits most where tooth and ridges stand high and about a
      quarter as much in the hollows, so the paint under it shows through in streaks. Pale paint
      laid this way over dark turns cooler (a turbid film), over light it stays warm.
    - ``taper`` > 0 narrows the brush toward the end; < 0 widens it, as a fan of light does.
    - ``avoid``: a boolean mask the brush stops at, as a painter cuts in round a near trunk.
    """
    length = np.hypot(*np.diff(np.asarray(pts, float), axis=0).T).sum()
    xy, nrm, s = _resample(pts, float(np.clip(length / 8, 0.5, 2.0)))  # short dabs keep their ends
    L = max(s[-1], 1)
    nb = int(np.clip(width / 2.0, 3, 40))
    x0, y0, x1, y1 = _box(cv, xy, width * (1 + max(0, -taper)))
    if x1 <= x0 or y1 <= y0:
        return np.zeros((cv.h, cv.w))
    ids = Image.new("L", ((x1 - x0) * SS, (y1 - y0) * SS), 0)
    d = ImageDraw.Draw(ids)
    bw = max(1, int(round(width / nb * 1.7 * SS)))
    prof = 1 - taper * (s / L)
    for b in rng.permutation(nb):
        v = ((b + 0.5) / nb - 0.5) * width + rng.normal(0, width / nb * 0.25)
        start = abs(rng.normal(0, dry * 0.08)) * L
        run = L * min(1.0, load * 1.2) * (1 - abs(rng.normal(0, dry * 0.25)))
        keep = (s >= start) & (s <= run)
        if keep.sum() < 2:
            continue
        p = (xy[keep] + nrm[keep] * (v * prof[keep])[:, None] - (x0, y0)) * SS
        d.line([tuple(q) for q in p], fill=int(b + 1), width=bw)
    big = np.asarray(ids).reshape(y1 - y0, SS, x1 - x0, SS)
    which = big.max(axis=(1, 3))
    part = (big > 0).mean(axis=(1, 3))
    region = (slice(y0, y1), slice(x0, x1))
    cov = (part > 0).astype(float)
    if avoid is not None:
        cov *= ~avoid[region]
    if drag:
        catch = 0.5 * cv.tooth[region] + 0.6 * cv.height[region]
        th = 1.0 - 0.6 * load
        cov *= 0.25 + 0.75 * _smoothstep(th - 0.25, th + 0.15, catch)
    clump = np.convolve(rng.normal(0, 1, nb + 6), np.ones(4) / 2.0, "same")[3:3 + nb]
    shade = np.r_[0, clump * 0.5 + 0.3 * rng.normal(0, 1, nb)]
    paint = np.asarray(colour, float) + shade[:, None] * streak
    a = cov * part * opacity
    laid = np.zeros((cv.h, cv.w))
    laid[region] = a
    if glaze:
        filt = np.clip(paint[which] / 255, 0, 1)
        k = a[..., None] * (1 - 0.6 * cv.wet[region][..., None])
        k = k * (1.12 - 0.25 * cv.tooth[region])[..., None]  # it pools in the hollows of the weave
        cv.rgb[region] = cv.rgb[region] * (1 - k * (1 - filt))
        return laid
    if drag:
        under = cv.rgb[region]
        dark = 1 - (0.3 * under[..., 0] + 0.59 * under[..., 1] + 0.11 * under[..., 2]) / 255
        col = paint[which] + dark[..., None] * np.array([-10.0, -4.0, 14.0])
        cv.rgb[region] = under * (1 - a[..., None]) + col * a[..., None]
        cv.height[region] = np.clip(cv.height[region] + 0.15 * a, 0, 1)
        return laid
    ridge = np.r_[0, rng.uniform(0.25, 1.0, nb)][which] * min(1.0, 0.4 + load)
    _lay(cv, region, a, paint[which], ridge, pick)
    return laid


def fan(source, wedges):
    """Light shafts as wedges fanned from one source, each ``(a0, a1)`` in radians.

    Returns ``light(x, y, soft=0.012)``: 1 inside a wedge, 0 in the shadow between, softened
    over ``soft`` radians either side of each edge. Keep the edge crisp in the air near the sun
    and widen it on the ground, where the light has spread and the meadow is rough.
    Glaze the gaps and scumble the wedges; never paint a shaft as a lighter band on its own.
    """
    sx, sy = source

    def light(x, y, soft=0.012):
        ang = np.arctan2(np.asarray(y, float) - sy, np.asarray(x, float) - sx)
        out = np.zeros_like(ang)
        for a0, a1 in wedges:
            if soft <= 0:  # a hard edge
                out = np.maximum(out, ((ang >= a0) & (ang <= a1)).astype(float))
                continue
            out = np.maximum(out, _smoothstep(a0 - soft, a0 + soft, ang)
                             * (1 - _smoothstep(a1 - soft, a1 + soft, ang)))
        return out

    return light


LIMB_BANDS = (  # across a round limb against the light: (offset toward the sun, share of width, RGB)
    (-0.48, 0.07, (247, 215, 168)),   # warm rim on the sun side
    (-0.38, 0.30, (142, 125, 146)),   # cool lit plane
    (-0.12, 0.30, (126, 108, 132)),
    (0.12, 0.32, (93, 74, 99)),       # darkest, just past the middle
    (0.33, 0.22, (110, 92, 116)),     # reflected light
    (0.46, 0.10, (104, 86, 108)),     # thin far edge, lighter than the core shadow
)


def round_limb(cv, pts, w0, w1, sun_side, rng, value=1.0, load=0.9):
    """A round limb or trunk against the light, painted in bands that follow its own normal.

    ``sun_side`` is +1 when the stroke's left-hand normal (``(-dy, dx)`` along the pull) faces
    the light, -1 when it faces away. ``value`` < 1
    darkens every band together (thin limbs against the sky). The outline swells a little
    along its length; a ruled tube with one offset stripe reads as a pipe.
    """
    xy, nrm, s = _resample(pts, 3.0)
    L = max(s[-1], 1)
    swell = 1 + 0.08 * np.convolve(rng.normal(0, 1, len(s) + 20), np.ones(21) / 4.6,
                                   "same")[10:-10]
    w = (w0 + (w1 - w0) * s / L) * swell
    taper = 1 - w[-1] / w[0]  # brushes start at the sampled width and end at the last one
    pull(cv, [tuple(p) for p in xy], float(w[0]), np.array((138, 122, 142)) * value, rng,
         load=load, dry=0.1, streak=6, taper=taper)
    for off, share, col in LIMB_BANDS:
        line = [tuple(p - n * off * ww * sun_side) for p, n, ww in zip(xy, nrm, w)]
        tint = np.asarray(col, float) * value
        pull(cv, line, max(1.5, float(w[0] * share)), tint, rng, load=load,
             dry=0.3, streak=6, taper=taper, opacity=0.85)


def by_depth(depth, near_size, haze, near_colour=(35, 26, 34)):
    """Size and colour of a dark thing at a depth (0 near, 1 lost in the haze).

    Size falls faster than linearly, so most of a flock is small; the colour moves toward the
    haze, but stops short so even the farthest bird stays a mark.
    """
    size = near_size * (1 - depth) ** 1.8 + 5
    t = min(0.6, depth ** 1.2 * 0.7)
    return size, np.asarray(near_colour, float) * (1 - t) + np.asarray(haze, float) * t


def crow_outline(lift=0.0, turn=0.0):
    """A crow seen from below, in wingspan units, head toward -y: two wings and a body.

    Each wing has a leading edge to the wrist, five splayed primaries with notches between, and a
    trailing edge back to the body. ``lift`` (+1 up, -1 down) shortens and sweeps the wings;
    ``turn`` makes one wing shorter than the other, as the bird banks.
    """
    edge = [(0.03, -0.07), (0.12, -0.11), (0.24, -0.12), (0.34, -0.09), (0.42, -0.05)]
    fingers = [(0.50, -0.03), (0.445, -0.01), (0.515, 0.015), (0.45, 0.025), (0.505, 0.055),
               (0.445, 0.06), (0.48, 0.09), (0.43, 0.09), (0.445, 0.115)]
    trail = [(0.38, 0.13), (0.27, 0.15), (0.16, 0.15), (0.06, 0.12)]
    out = []
    for side in (-1, 1):
        span = (0.62 + 0.38 * (1 - abs(lift))) * (1 + 0.35 * turn * side)
        out.append([(side * u * span, v - 0.35 * lift * (u * span / 0.5) ** 1.5)
                    for u, v in edge + fingers + trail])
    out.append([(0.0, -0.21), (0.03, -0.18), (0.05, -0.12), (0.06, 0.0), (0.04, 0.12),
                (0.07, 0.24), (0.0, 0.26), (-0.07, 0.24), (-0.04, 0.12), (-0.06, 0.0),
                (-0.05, -0.12), (-0.03, -0.18)])
    return out


def crow(cv, at, depth, haze, lift, rng, near_size=125, heading=0.6):
    """Paint one crow: a far one as a flick of two short pulls, a near one as a loaded silhouette."""
    size, col = by_depth(depth, near_size, haze)
    R = np.array([[np.cos(heading), -np.sin(heading)], [np.sin(heading), np.cos(heading)]])

    def place(p):
        return np.asarray(p, float) * size @ R.T + np.asarray(at, float)

    if size < 14:
        for side in (-1, 1):
            pts = place([(side * 0.5, -0.25 * lift - 0.05), (side * 0.15, -0.05 * lift), (0, 0)])
            pull(cv, pts, 1.0 + size * 0.1, col, rng, dry=0.1, streak=1, taper=-0.3)
        return
    x0, y0, x1, y1 = _box(cv, place([(-0.6, -0.6), (0.6, 0.6)]), 2)
    if x1 <= x0 or y1 <= y0:
        return
    im = Image.new("L", ((x1 - x0) * SS, (y1 - y0) * SS), 0)
    d = ImageDraw.Draw(im)
    for poly in crow_outline(lift):
        d.polygon([tuple((q - (x0, y0)) * SS) for q in place(poly)], fill=255)
    a = np.asarray(im, float).reshape(y1 - y0, SS, x1 - x0, SS).mean(axis=(1, 3)) / 255
    _lay(cv, (slice(y0, y1), slice(x0, x1)), 0.97 * a, col, 0.5 * a, 0.1)

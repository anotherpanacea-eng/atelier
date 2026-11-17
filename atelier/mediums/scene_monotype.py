"""Monotype and mezzotint: subtractive prints made from a kit Scene by taking ink away.

Dark-field monotype. A plate is rolled up with one continuous film of ink (roller bands, laps where
passes overlap, slow density drift). Light is made only by removing ink, with real tools, planned
from the Scene's light and form:

- turpentine blooms in the broadest lights (soft feathered clearings with a tide line of ink);
- broad rag wipes, then a folded rag corner: soft-edged swathes dragged along the form or round the
  light (along the Scene's isophotes), with drag streaks from the cloth, a pressed-in start and a
  tail where the loaded rag lifts less;
- finger and thumb lifts (small soft ovals with whorl ridges and ink pushed to their rims);
- stick scratches for the thin, sharp lights, with a little burr of ink pushed up on each side.

The plate is then printed once onto damp paper: the film squashes a little, splits in its middle
values (a blotted, reticulated texture), paper grain is pressed into it, and the plate's bevel and
edge leave an embossed plate mark. Wipes are never fully clean, so a haze of ink stays in the lights.

Mezzotint (`preset="mezzotint"`) shares the plan and the press. The plate starts as a rocked ground
of fine burr (velvet black), and the lights are scraped and burnished out: smooth graded strokes, no
streaks, fingers or blooms. Burnished passages print glassy-smooth; half-tones keep the broken
rocker texture.

    from atelier.mediums.scene_monotype import render_monotype
    rgb = render_monotype(scene, "monotype", seed=1)                      # H x W x 3 uint8
    rgb = render_monotype(scene, "mezzotint", seed=1, paper=(236, 236, 232))
    rgb = render_monotype(scene, accent=("drape", (176, 34, 30)))        # one red, a la poupee

`scene` is a kit Scene (`.want` Lab, `.ids`, `.form`, `.parts`) or a dict with those keys
("want" or "lab"). Every random choice comes from one seeded numpy generator.
"""
from dataclasses import dataclass, replace
import time

import numpy as np
from scipy import ndimage


@dataclass(frozen=True)
class Preset:
    """Process parameters. Sizes are in pixels at the reference width of 580."""

    process: str = "monotype"     # "monotype" (rolled film, rag and finger) or "mezzotint" (rocked burr)
    margin: float = .055          # paper margin round the plate, as a fraction of the short side; 0: no plate mark
    mirror: bool = False          # print the plate mirror-reversed
    # value plan
    lo_pct: float = 1.0           # scene lightness percentiles taken as full ink and as bare paper
    hi_pct: float = 99.6
    gamma: float = 1.15           # wanted fraction of ink removed = t ** gamma (t: 0 dark .. 1 light)
    tolerance: float = .10        # how far a wipe may overshoot the wanted ink before it is held back
    warp: float = 1.2             # how far (px) the hand strays from the drawn edges
    # the ground
    film: float = 1.0
    roller_width: float = 150.0   # brayer width (px)
    roller_band: float = .055     # thickness difference between brayer passes
    roller_lap: float = .06       # extra ink where passes overlap
    roller_turn: float = 92.0     # brayer circumference (px): faint repeating bars along the roll
    drift: float = .07            # slow density drift of the film
    rocker: float = 0.0           # mezzotint: amplitude of the rocked burr texture (0: no ground texture)
    rocker_pitch: float = 1.7     # spacing of the rocker teeth (px)
    # tools (counts are maxima; the plan stops when the plate is as light as wanted)
    blooms: int = 4
    bloom_r: tuple = (26.0, 58.0)
    rags: int = 700
    rag_w: tuple = (30.0, 58.0)
    rag_bite: float = .55         # most of the ink one pass can lift
    corners: int = 1200
    corner_w: tuple = (9.0, 17.0)
    corner_bite: float = .62
    streak: float = .55           # drag streaks of the cloth across the swathe (0: smooth, a scraper)
    feather: float = .35          # soft part of a swathe's edge, as a fraction of its half-width
    cross: float = 0.0            # degrees: strokes turned this far either way off the field (cross-scraping)
    fingers: int = 120
    finger_r: tuple = (4.0, 7.5)
    whorl: float = .45            # strength of the fingerprint ridges
    scratches: int = 90
    scratch_w: float = 1.2
    scratch_bite: float = .93
    burr: float = .18             # ink pushed up beside a scratch
    burnish: float = 0.0          # mezzotint: polish of the lightest passages (0..1)
    # the press
    transfer: float = .82
    density: float = 2.3          # optical density per unit film
    dmax: float = .965
    squash: float = .5            # blur of the film under pressure (px)
    grain: float = .06            # paper grain pressed into the ink
    reticulation: float = .10     # film splitting in the middle values
    blot: float = .05
    bevel_ink: float = .45        # ink held by the plate's bevelled edge
    emboss: float = .12           # shading of the plate mark


PRESETS = {
    "monotype": Preset(),
    "mezzotint": Preset(
        process="mezzotint", gamma=1.4, feather=1.0, cross=25.0, tolerance=.06, warp=1.2, roller_band=0, roller_lap=0, drift=.025,
        rocker=.32, blooms=0, rags=0, corners=0, fingers=0, scratches=60, streak=.06,
        scratch_w=1.6, scratch_bite=.8, burr=0, burnish=.85, transfer=.9, density=2.8, dmax=.975, squash=.45,
        grain=.12, reticulation=0, blot=0, bevel_ink=.25, emboss=.09),
}
# The mezzotint's scraper and burnisher: smooth swathes (set in _plan from the preset's process).
SCRAPER = dict(n=1800, w=(18.0, 38.0), bite=.42)
BURNISHER = dict(n=1400, w=(7.0, 14.0), bite=.4)
REF_WIDTH = 580
PAPER = (236, 230, 216)
INK = (24, 22, 22)


# ----------------------------------------------------------------------------- colour helpers
def _lin(c):
    c = np.asarray(c, float) / 255
    return np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)


def _srgb(lin):
    lin = np.clip(lin, 0, 1)
    return np.where(lin <= .0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - .055)


def _rgb_param(c, name):
    c = np.asarray(c, float)
    if c.shape != (3,) or not np.isfinite(c).all() or (c < 0).any() or (c > 255).any():
        raise ValueError(f"{name} must be three numbers in 0..255")
    return c


# ----------------------------------------------------------------------------- reading the scene
def _read(scene):
    """(L HxW, ids HxW, form HxW, parts dict)."""
    get = scene.get if isinstance(scene, dict) else (lambda k, d=None: getattr(scene, k, d))
    lab = get("want")
    if lab is None:
        lab = get("lab")
    if lab is None:
        raise ValueError("scene needs a Lab colour array (want)")
    lab = np.asarray(lab, float)
    if lab.ndim != 3 or lab.shape[2] != 3:
        raise ValueError("scene colour must be H x W x 3 Lab")
    H, W = lab.shape[:2]
    if H < 32 or W < 32:
        raise ValueError("scene must be at least 32 x 32 pixels")
    ids = get("ids")
    ids = np.zeros((H, W), np.int64) if ids is None else np.asarray(ids, np.int64)
    form = get("form")
    form = np.zeros((H, W)) if form is None else np.asarray(form, float)
    if ids.shape != (H, W) or form.shape != (H, W):
        raise ValueError("ids and form must match the colour's H x W")
    L = lab[..., 0]
    if not np.isfinite(L).all():
        raise ValueError("scene lightness must be finite")
    return L, ids, np.where(np.isfinite(form), form, 0.0), dict(get("parts", {}) or {})


def _plate_box(H, W, margin):
    """The plate's rectangle (y0, x0, ph, pw) on the H x W sheet: the scene scaled uniformly to fit."""
    m = int(round(margin * min(H, W)))
    if m <= 0:
        return 0, 0, H, W
    s = min((W - 2 * m) / W, (H - 2 * m) / H)
    pw, ph = max(16, int(round(W * s))), max(16, int(round(H * s)))
    return (H - ph) // 2, (W - pw) // 2, ph, pw


def _to_plate(L, ids, form, ph, pw):
    H, W = L.shape
    if (ph, pw) == (H, W):
        return L, ids, form
    yy, xx = np.mgrid[0:ph, 0:pw].astype(float)
    sy, sx = (yy + .5) * H / ph - .5, (xx + .5) * W / pw - .5
    co = np.stack([sy, sx])
    Lp = ndimage.map_coordinates(L, co, order=1, mode="nearest")
    idp = ndimage.map_coordinates(ids, co, order=0, mode="nearest")
    c = ndimage.map_coordinates(np.cos(2 * form), co, order=1, mode="nearest")
    s = ndimage.map_coordinates(np.sin(2 * form), co, order=1, mode="nearest")
    return Lp, idp, .5 * np.arctan2(s, c)


# ----------------------------------------------------------------------------- noise
def _noise(rng, shape, sigma):
    n = ndimage.gaussian_filter(rng.standard_normal(shape), sigma, mode="wrap")
    return n / max(n.std(), 1e-9)


def _fibres(rng, shape, k):
    """Paper: short fibres at every angle over a fine felt."""
    g = .6 * _noise(rng, shape, .7 * max(k, .6))
    for a in np.linspace(0, np.pi, 6, endpoint=False):
        s = [2.4 * k, .5 * k]
        n = ndimage.gaussian_filter(rng.standard_normal(shape), s, mode="wrap")
        n = ndimage.rotate(n, np.degrees(a), reshape=False, order=1, mode="wrap")
        g += .35 * n / max(n.std(), 1e-9)
    return g / max(g.std(), 1e-9)


# ----------------------------------------------------------------------------- the ground
def _roll_up(p, rng, shape, k):
    """The rolled film: brayer passes (top to bottom), laps, repeating bars and slow drift."""
    H, W = shape
    film = np.full(shape, float(p.film))
    if p.roller_band or p.roller_lap:
        bw = p.roller_width * k
        x = np.arange(W, dtype=float)
        x0 = -rng.uniform(0, .5) * bw
        prof = np.zeros(W)
        cover = np.zeros(W)
        while x0 < W:
            inside = np.clip(np.minimum(x - x0, x0 + bw - x) / (3 * k), 0, 1)
            prof += inside * (1 + p.roller_band * rng.standard_normal())
            cover += inside
            x0 += bw * rng.uniform(.62, .8)
        lap = np.clip(cover - 1, 0, 1)
        prof = prof / np.maximum(cover, 1e-6) + p.roller_lap * ndimage.gaussian_filter1d(lap, 2 * k)
        bars = 1 + .5 * p.roller_band * np.cos(2 * np.pi * np.arange(H) / (p.roller_turn * k) + rng.uniform(0, 6.3))
        wob = ndimage.gaussian_filter1d(rng.standard_normal(H), 18 * k) * 3 * k
        cols = np.clip(np.arange(W)[None, :] + wob[:, None], 0, W - 1)
        film = film * np.interp(cols, np.arange(W), prof) * bars[:, None]
    film *= 1 + p.drift * _noise(rng, shape, 60 * k)
    film *= 1 + .015 * _noise(rng, shape, 2.0 * k)           # tack: a fine orange peel
    return film


def _rocker(p, rng, shape, k):
    """The rocked ground's texture: rows of pits from rocker passes at many angles, in [-1, 1]."""
    H, W = shape
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    tex = np.zeros(shape)
    pitch = max(1.6, p.rocker_pitch * k)
    for a in rng.uniform(0, np.pi, 7):
        u = xx * np.cos(a) + yy * np.sin(a)
        v = -xx * np.sin(a) + yy * np.cos(a)
        walk = ndimage.gaussian_filter1d(rng.standard_normal(int(abs(u).max()) + 3), 6) * 1.5
        ph = np.interp(u, np.arange(len(walk)) - (len(walk) - 1) / 2, walk)
        tex += np.cos(2 * np.pi * v / pitch + ph) * (.6 + .4 * np.cos(2 * np.pi * u / (1.3 * pitch)))
    tex += 1.2 * _noise(rng, shape, .55)
    return np.tanh(1.4 * tex / max(tex.std(), 1e-9))


# ----------------------------------------------------------------------------- direction field
def _directions(t, form, k):
    """Unit wipe directions (y, x): along the form, turned round the light where the light changes."""
    tb = ndimage.gaussian_filter(t, 6 * k)
    gy, gx = np.gradient(tb)
    g = np.hypot(gx, gy)
    w = np.clip(g / (np.percentile(g, 80) + 1e-9), 0, 1) * .8
    iso = np.arctan2(gy, gx) + np.pi / 2
    c = (1 - w) * np.cos(2 * form) + w * np.cos(2 * iso)
    s = (1 - w) * np.sin(2 * form) + w * np.sin(2 * iso)
    c, s = ndimage.gaussian_filter(c, 4 * k), ndimage.gaussian_filter(s, 4 * k)
    a = .5 * np.arctan2(s, c)
    return np.sin(a), np.cos(a)


def _trace(y, x, dy, dx, field_ok, step, maxlen, rng, bend=.06):
    """A streamline through (y, x) in both directions; field_ok(y, x) says whether to keep going."""
    H, W = dy.shape

    def walk(sy, sx, vy, vx, n):
        pts = []
        misses = 0
        for _ in range(n):
            iy, ix = int(sy), int(sx)
            fy, fx = dy[iy, ix], dx[iy, ix]
            if fy * vy + fx * vx < 0:
                fy, fx = -fy, -fx
            vy, vx = .55 * vy + .45 * fy, .55 * vx + .45 * fx
            a = rng.normal(0, bend)
            vy, vx = vy * np.cos(a) + vx * np.sin(a), vx * np.cos(a) - vy * np.sin(a)
            nv = np.hypot(vy, vx) + 1e-12
            vy, vx = vy / nv, vx / nv
            sy, sx = sy + step * vy, sx + step * vx
            if not (0 <= sy < H - 1 and 0 <= sx < W - 1):
                break
            pts.append((sy, sx))
            misses = 0 if field_ok(sy, sx) else misses + 1
            if misses >= 2:
                pts = pts[:-2]
                break
        return pts

    n = max(1, int(maxlen / step))
    vy, vx = dy[int(y), int(x)], dx[int(y), int(x)]
    if rng.random() < .5:
        vy, vx = -vy, -vx
    back = walk(y, x, -vy, -vx, max(1, n // 3))
    fwd = walk(y, x, vy, vx, n - len(back))
    return np.array(back[::-1] + [(y, x)] + fwd)


def _path_frame(path, y0, y1, x0, x1):
    """For the box's pixels: signed distance across the path, arc length along it."""
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(float)
    best = np.full(yy.shape, np.inf)
    across = np.zeros(yy.shape)
    along = np.zeros(yy.shape)
    s0 = 0.0
    for (ay, ax), (by, bx) in zip(path[:-1], path[1:]):
        vy, vx = by - ay, bx - ax
        L2 = vy * vy + vx * vx
        if L2 < 1e-9:
            continue
        t = np.clip(((yy - ay) * vy + (xx - ax) * vx) / L2, 0, 1)
        qy, qx = ay + t * vy, ax + t * vx
        d2 = (yy - qy) ** 2 + (xx - qx) ** 2
        better = d2 < best
        best = np.where(better, d2, best)
        sign = np.sign(vx * (yy - ay) - vy * (xx - ax))
        across = np.where(better, sign * np.sqrt(d2), across)
        along = np.where(better, s0 + t * np.sqrt(L2), along)
        s0 += np.sqrt(L2)
    return across, along, s0


# ----------------------------------------------------------------------------- the plan
def _film_for(light, p, tone):
    """The fraction of the full film that prints at lightness `light` (0: full ink .. 1: bare paper),
    lightness running evenly in L* between the ink and the paper (`tone` = (L* of ink, L* of paper))."""
    Li, Lp = tone
    Ls = Li + light * (Lp - Li)
    fy = (Ls + 16) / 116
    Y = np.where(fy > 6 / 29, fy ** 3, 3 * (6 / 29) ** 2 * (fy - 4 / 29))
    Yi, Yp = max(_Y(Li), 1e-4), max(_Y(Lp), 1e-4)   # the same floor as the press's colour model
    D = np.clip(np.log(np.maximum(Y, 1e-6) / Yp) / np.log(Yi / Yp), 0, 1)
    a = p.density * p.film * p.transfer
    norm = 1 - np.exp(-a)
    x = np.clip(D / p.dmax * norm, 0, norm)
    return np.clip(-np.log(1 - x) / a, 0, 1)


def _Y(Lstar):
    fy = (Lstar + 16) / 116
    return fy ** 3 if fy > 6 / 29 else 3 * (6 / 29) ** 2 * (fy - 4 / 29)


def _Lstar(rgb):
    Y = float(_lin(rgb) @ (.2126, .7152, .0722))
    return 116 * Y ** (1 / 3) - 16 if Y > (6 / 29) ** 3 else Y * (29 / 3) ** 3


class _Plate:
    def __init__(self, p, rng, t, form, k, tone=(10.0, 92.0)):
        self.p, self.rng, self.k = p, rng, k
        shape = t.shape
        self.H, self.W = shape
        if p.process == "mezzotint":
            self.ink = np.full(shape, float(p.film)) * (1 + p.drift * _noise(rng, shape, 60 * k))
        else:
            self.ink = _roll_up(p, rng, shape, k)
        self.full = self.ink.copy()
        self.want = self.full * _film_for(np.clip(t, 0, 1) ** p.gamma, p, tone)
        # The hand strays a little from the drawn edges: the guard reads a warped, softened target.
        if p.warp > 0:
            yy, xx = np.mgrid[0:self.H, 0:self.W].astype(float)
            wy = _noise(rng, shape, 9 * k) * p.warp * k
            wx = _noise(rng, shape, 9 * k) * p.warp * k
            guard = ndimage.map_coordinates(self.want, [yy + wy, xx + wx], order=1, mode="nearest")
        else:
            guard = self.want
        self.guard_want = ndimage.gaussian_filter(guard, .8 * k)
        self.dy, self.dx = _directions(t, form, k)
        self.t = t
        edges = ndimage.gaussian_gradient_magnitude(t, 1.0)
        self.same = np.clip(1 - edges / .04, 0, 1)
        self.marks = {}

    def deficit(self):
        return np.maximum(self.ink - self.want, 0)

    def guard(self, y0, y1, x0, x1, tol):
        d = self.ink[y0:y1, x0:x1] - self.guard_want[y0:y1, x0:x1]
        return np.clip((d + tol) / (2 * tol), 0, 1)

    def lift(self, y0, y1, x0, x1, frac, add=None):
        """Remove frac (0..1) of the ink in the box; add ink pushed aside (burr, tide lines)."""
        sl = (slice(y0, y1), slice(x0, x1))
        self.ink[sl] *= 1 - np.clip(frac, 0, 1)
        if add is not None:
            self.ink[sl] += add

    def count(self, name):
        self.marks[name] = self.marks.get(name, 0) + 1

    # -- seeds
    def seeds(self, sigma, thr, power=2.0, small=None):
        """The deficit (fraction of the film still to lift) blurred to the tool's size, and seed
        probabilities. With `small`, only lights smaller than about that size count."""
        d = ndimage.gaussian_filter(self.deficit() / np.maximum(self.full, 1e-6), sigma)
        if small is not None:
            d = np.minimum(d, small)
        w = (np.maximum(d - thr, 0) ** power).ravel()
        tot = w.sum()
        return d, (None if tot <= 0 else w / tot)

    def pick(self, prob):
        i = self.rng.choice(prob.size, p=prob)
        return i // self.W + self.rng.uniform(0, 1), i % self.W + self.rng.uniform(0, 1)

    # -- tools
    def swathe(self, name, n, wr, bite, streak, maxlen_w=6.0, tol=None, every=12):
        """Rag wipes (or scraper strokes): soft swathes dragged along the direction field."""
        p, k, rng = self.p, self.k, self.rng
        tol = p.tolerance if tol is None else tol
        w_lo, w_hi = wr[0] * k, wr[1] * k
        cloth = ndimage.gaussian_filter1d(rng.standard_normal(4096), 1.1 * k)
        cloth = cloth / max(cloth.std(), 1e-9)
        fine = rng.standard_normal(4096) * .35
        fields = [(self.dy, self.dx)]
        if p.cross:
            for c in np.deg2rad([-p.cross, p.cross]):
                fields.append((self.dy * np.cos(c) + self.dx * np.sin(c), self.dx * np.cos(c) - self.dy * np.sin(c)))
        d = prob = None
        for i in range(n):
            if i % every == 0:
                d, prob = self.seeds(.5 * w_hi, .05)
                if prob is None:
                    break
            y, x = self.pick(prob)
            w = rng.uniform(w_lo, w_hi)
            half = w / 2

            def ok(sy, sx, d=d):
                return d[int(sy), int(sx)] > .03

            fy, fx = fields[int(rng.integers(len(fields)))] if len(fields) > 1 else fields[0]
            path = _trace(y, x, fy, fx, ok, .5 * w, rng.uniform(2.5, maxlen_w) * w, rng)
            if len(path) < 2:
                path = np.array([[y, x], [y + .5 * w * self.dy[int(y), int(x)], x + .5 * w * self.dx[int(y), int(x)]]])
            y0 = int(max(path[:, 0].min() - half - 2, 0))
            y1 = int(min(path[:, 0].max() + half + 3, self.H))
            x0 = int(max(path[:, 1].min() - half - 2, 0))
            x1 = int(min(path[:, 1].max() + half + 3, self.W))
            if y1 <= y0 or x1 <= x0:
                continue
            across, along, length = _path_frame(path, y0, y1, x0, x1)
            # Pressure along the stroke follows how much light is still wanted under it.
            pts = np.clip(path.astype(int), 0, [self.H - 1, self.W - 1])
            need = d[pts[:, 0], pts[:, 1]] / max(bite, 1e-6)
            need = np.clip(ndimage.gaussian_filter1d(need, 1.0, mode="nearest"), .3, 1)
            sp = np.concatenate([[0], np.cumsum(np.hypot(*np.diff(path, axis=0).T))])
            press = np.interp(along, sp, need)
            u = np.abs(across) / half
            edge = np.clip((1 - u) / max(p.feather, .05), 0, 1)
            edge = edge * edge * (3 - 2 * edge)
            # Leading edge pressed in, a long tail as the rag loads with ink.
            s = along / max(length, 1e-6)
            prof = np.clip(along / (.25 * w + 1e-6), 0, 1) * (1 - .55 * np.clip((s - .45) / .55, 0, 1))
            off = rng.integers(0, 2000)
            idx = np.clip((across + half) / max(k, .5) * 2.2 + off, 0, 4095).astype(int)
            ridx = np.clip((across + half) * 3.5 / max(k, .5) + off, 0, 4095).astype(int)
            st = np.clip(1 - streak * (.5 + .5 * np.tanh(cloth[idx])) + streak * .25 * fine[ridx], 0, 1.2)
            frac = bite * press * edge * prof * st * self.guard(y0, y1, x0, x1, tol)
            self.lift(y0, y1, x0, x1, frac)
            self.count(name)

    def blooms(self):
        """Turpentine dropped into the broadest lights: a feathered clearing with a tide line."""
        p, k, rng = self.p, self.k, self.rng
        if p.blooms <= 0:
            return
        tb = ndimage.gaussian_filter(self.t, 14 * k)
        tb = np.where(tb > .45, tb, 0)
        for _ in range(p.blooms):
            if tb.max() <= 0:
                break
            cy, cx = np.unravel_index(int(np.argmax(tb)), tb.shape)
            r = rng.uniform(*p.bloom_r) * k * (.6 + .5 * tb[cy, cx])
            r2 = int(1.6 * r) + 1
            tb[max(cy - r2, 0):cy + r2, max(cx - r2, 0):cx + r2] = 0
            y = float(np.clip(cy + rng.normal(0, .25 * r), 0, self.H - 1))
            x = float(np.clip(cx + rng.normal(0, .25 * r), 0, self.W - 1))
            R = int(1.5 * r) + 2
            y0, y1 = int(max(y - R, 0)), int(min(y + R, self.H))
            x0, x1 = int(max(x - R, 0)), int(min(x + R, self.W))
            if y1 <= y0 or x1 <= x0:
                continue
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(float)
            rho = np.hypot(yy - y, xx - x) / r
            th = np.arctan2(yy - y, xx - x)
            lobes = sum(rng.normal(0, .09) * np.cos(m * th + rng.uniform(0, 6.3)) for m in range(2, 7))
            feather = .18 * _noise(rng, yy.shape, 1.5 * k) + .1 * _noise(rng, yy.shape, 4 * k)
            q = rho * (1 + lobes) + feather
            inside = np.clip((1 - q) / .25, 0, 1)
            mottle = 1 - .3 * (.5 + .5 * np.tanh(1.5 * _noise(rng, yy.shape, 2.5 * k)))
            frac = .55 * inside * mottle * self.guard(y0, y1, x0, x1, .3)
            # The dissolved ink gathers at the edge as a dark tide line.
            tide = .18 * np.exp(-((q - 1) / .06) ** 2) * (.5 + .5 * np.tanh(_noise(rng, yy.shape, 1 * k)))
            self.lift(y0, y1, x0, x1, frac, add=tide * self.ink[y0:y1, x0:x1] * .5)
            self.count("bloom")

    def fingers(self):
        """Finger and thumb lifts: soft ovals with whorl ridges, ink pushed to the rim."""
        p, k, rng = self.p, self.k, self.rng
        # Fingers go only to the small lights: the target's white top-hat at a fingertip's size.
        size = max(3, int(round(4 * p.finger_r[1] * k)) | 1)
        small = ndimage.gaussian_filter(self.t - ndimage.grey_opening(self.t, size=(size, size)), 1.5 * k)
        d = prob = None
        for i in range(p.fingers):
            if i % 10 == 0:
                d, prob = self.seeds(2.5 * k, .06, 1.5, small=small)
                if prob is None:
                    break
            y, x = self.pick(prob)
            r = rng.uniform(*p.finger_r) * k
            e = rng.uniform(1.15, 1.5)                    # long axis / short axis
            a = np.arctan2(self.dy[int(y), int(x)], self.dx[int(y), int(x)]) + rng.normal(0, .5)
            R = int(e * r * 1.4) + 2
            y0, y1 = int(max(y - R, 0)), int(min(y + R, self.H))
            x0, x1 = int(max(x - R, 0)), int(min(x + R, self.W))
            yy, xx = np.mgrid[y0:y1, x0:x1].astype(float)
            u = (xx - x) * np.cos(a) + (yy - y) * np.sin(a)
            v = -(xx - x) * np.sin(a) + (yy - y) * np.cos(a)
            rho = np.hypot(u / e, v) / r
            body = np.clip((1.05 - rho) / .45, 0, 1) ** 1.5
            # Whorl: ridges round a core a little off centre, about 2 px apart at the reference size.
            cu, cv = rng.normal(0, .25 * r), rng.normal(0, .2 * r)
            ang = np.arctan2(v - cv, u - cu)
            rr = np.hypot((u - cu) / 1.15, v - cv)
            ridge = .5 + .5 * np.cos(2 * np.pi * (rr + .9 * k * ang / np.pi) / (2.0 * k))
            frac = min(.95, .55 + .6 * float(d[int(y), int(x)])) * body * (1 - p.whorl * ridge)
            rim = .12 * np.exp(-((rho - 1.0) / .12) ** 2)
            frac = frac * self.guard(y0, y1, x0, x1, p.tolerance)
            self.lift(y0, y1, x0, x1, frac, add=rim * self.ink[y0:y1, x0:x1])
            self.count("finger")

    def scratches(self, name="scratch"):
        """Stick (or burnisher point) lines on the thin lights: white top-hat ridges of the target."""
        p, k, rng = self.p, self.k, self.rng
        if p.scratches <= 0:
            return
        size = max(3, int(round(5 * k)) | 1)
        top = self.t - ndimage.grey_opening(self.t, size=(size, size))
        top = ndimage.gaussian_filter(top, .6)
        ty, tx = np.gradient(ndimage.gaussian_filter(top, 1.2))
        jyy = ndimage.gaussian_filter(ty * ty, 2)
        jxx = ndimage.gaussian_filter(tx * tx, 2)
        jxy = ndimage.gaussian_filter(tx * ty, 2)
        # Ridge direction: across the strongest gradient.
        a = .5 * np.arctan2(2 * jxy, jxx - jyy) + np.pi / 2
        ry, rx = np.sin(a), np.cos(a)
        thr = .12
        left = top.copy()
        for _ in range(p.scratches):
            i = int(np.argmax(left))
            if left.flat[i] < thr:
                break
            y, x = i // self.W + .5, i % self.W + .5

            def ok(sy, sx):
                return top[int(sy), int(sx)] > .6 * thr

            path = _trace(y, x, ry, rx, ok, 1.0, 140 * k, rng, bend=.02)
            if len(path) < 3:
                left[int(y), int(x)] = 0
                continue
            w = p.scratch_w * k * rng.uniform(.8, 1.25)
            y0 = int(max(path[:, 0].min() - w - 3, 0))
            y1 = int(min(path[:, 0].max() + w + 4, self.H))
            x0 = int(max(path[:, 1].min() - w - 3, 0))
            x1 = int(min(path[:, 1].max() + w + 4, self.W))
            across, along, length = _path_frame(path, y0, y1, x0, x1)
            nj = int(length // 3) + 3
            jit = np.interp(along, np.arange(nj) * 3.0, 1 + .25 * rng.standard_normal(nj))
            wl = w * .5 * np.clip(jit, .5, 1.5) * np.clip(np.minimum(along, length - along) / (3 * w) + .4, .4, 1)
            line = np.clip((wl + .6 - np.abs(across)) / 1.2, 0, 1)
            frac = p.scratch_bite * line
            burr = p.burr * np.exp(-((np.abs(across) - wl - 1.0 * k) / (.7 * k)) ** 2) * (1 - line)
            self.lift(y0, y1, x0, x1, frac, add=burr * self.ink[y0:y1, x0:x1])
            done = np.abs(across) < 2.5 * k + w
            left[y0:y1, x0:x1][done] = 0
            self.count(name)

    def polish(self):
        """Mezzotint: the burnisher polishes the lightest passages smooth."""
        if self.p.burnish <= 0:
            return
        h = self.ink / np.maximum(self.full, 1e-6)
        # Within one part only: the burnisher does not drag light across an edge.
        for _ in range(2):
            sm = ndimage.gaussian_filter(h, 3.5 * self.k)
            w = self.p.burnish * np.clip((.97 - h) / .4, 0, 1) * self.same
            h = (1 - w) * h + w * sm
        self.ink = self.full * h


def _plan(p, rng, t, form, k, tone):
    P = _Plate(p, rng, t, form, k, tone)
    if p.process == "mezzotint":
        P.swathe("scraper", SCRAPER["n"], SCRAPER["w"], SCRAPER["bite"], p.streak, maxlen_w=5, tol=p.tolerance)
        P.swathe("burnisher", BURNISHER["n"], BURNISHER["w"], BURNISHER["bite"], p.streak * .5, maxlen_w=4,
                 tol=p.tolerance)
        P.scratches("burnished line")
        P.polish()
    else:
        P.blooms()
        P.swathe("rag", p.rags, p.rag_w, p.rag_bite, p.streak)
        P.swathe("rag corner", p.corners, p.corner_w, p.corner_bite, p.streak * .8, maxlen_w=5)
        P.fingers()
        P.scratches()
    return P


# ----------------------------------------------------------------------------- the press
def _print(p, rng, ink, full, k, mezzo_tex=None):
    """Film on the plate -> optical density on the paper (0..dmax)."""
    film = ndimage.gaussian_filter(ink, p.squash * k) if p.squash > 0 else ink.copy()
    h = np.clip(film / np.maximum(full, 1e-6), 0, 1.5)
    if mezzo_tex is not None:
        # Burr: full ground prints velvet; half-tones break into the rocker's pits; burnished is glassy.
        film = film * (1 + p.rocker * 4 * h * (1 - h) * mezzo_tex + .08 * h * mezzo_tex)
    if p.reticulation > 0:
        n = _noise(rng, ink.shape, 1.6 * k) - .6 * _noise(rng, ink.shape, 3.5 * k)
        mid = np.clip(4 * h * (1 - h), 0, 1)
        film = film * (1 + p.reticulation * mid * np.tanh(2 * n / max(n.std(), 1e-9)))
    if p.blot > 0:
        film = film * (1 + p.blot * np.clip(4 * h * (1 - h), 0, 1) * _noise(rng, ink.shape, 4 * k))
    return np.maximum(film, 0) * p.transfer


def render_monotype(scene, preset="monotype", seed=1, paper=PAPER, ink=INK, accent=None, *, stats=None,
                    **overrides):
    """Print a Scene as a dark-field monotype (or a mezzotint). Returns an H x W x 3 uint8 array.

    scene     a kit Scene (or dict) with Lab `want`, `ids`, `form` (screen angle, radians) and `parts`.
    preset    "monotype", "mezzotint" or a `Preset`; keyword overrides change single fields
              (e.g. margin=0 for a plate the size of the sheet, mirror=True, rags=120, streak=.3).
    seed      the one random seed.
    paper     the paper's colour (sRGB 0..255); warm or cool.
    ink       the ink's colour at full density (sRGB 0..255).
    accent    None, or (part_prefix, (r, g, b)): a second ink laid a la poupee on the parts whose names
              start with part_prefix, after the black there has been wiped back. It never leaves them.
    stats     an optional dict that receives mark counts and timings.
    """
    t0 = time.time()
    if isinstance(preset, Preset):
        p = preset
    elif preset in PRESETS:
        p = PRESETS[preset]
    else:
        raise ValueError(f"unknown preset {preset!r}; one of {sorted(PRESETS)} or a Preset")
    if overrides:
        p = replace(p, **overrides)
    if not 0 <= p.margin <= .25:
        raise ValueError("margin must be between 0 and .25")
    for name in ("roller_width", "roller_turn", "film", "density", "transfer", "dmax"):
        v = getattr(p, name)
        if not np.isfinite(v) or v <= 0:
            raise ValueError(f"{name} must be a positive number")
    for name in ("bloom_r", "rag_w", "corner_w", "finger_r"):
        lo_, hi_ = getattr(p, name)
        if not (np.isfinite(lo_) and np.isfinite(hi_) and 0 < lo_ <= hi_):
            raise ValueError(f"{name} must be two positive sizes, smallest first")
    if p.dmax > 1:
        raise ValueError("dmax must be at most 1")
    if p.process not in ("monotype", "mezzotint"):
        raise ValueError("process must be 'monotype' or 'mezzotint'")
    if isinstance(seed, bool) or not isinstance(seed, (int, np.integer)) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    paper_c, ink_c = _rgb_param(paper, "paper"), _rgb_param(ink, "ink")
    if _Lstar(paper_c) < _Lstar(ink_c) + 10:
        raise ValueError("the paper must be clearly lighter than the ink (by at least 10 L*)")
    L, ids, form, parts = _read(scene)
    H, W = L.shape
    k = W / REF_WIDTH
    rng = np.random.default_rng([int(seed), 11])

    y0, x0, ph, pw = _plate_box(H, W, p.margin)
    Lp, idp, fp = _to_plate(L, ids, form, ph, pw)
    lo, hi = np.percentile(Lp, [p.lo_pct, p.hi_pct])
    t = np.clip((Lp - lo) / max(hi - lo, 1e-6), 0, 1)

    acc_mask = None
    if accent is not None:
        prefix, acc_col = accent
        acc_col = _rgb_param(acc_col, "accent colour")
        pids = [v for n, v in parts.items() if str(n).startswith(str(prefix))]
        if not pids:
            raise ValueError(f"no scene part starts with {prefix!r}")
        acc_mask = np.isin(idp, pids)

    plate = _plan(p, rng, t, fp, k, (_Lstar(ink_c), _Lstar(paper_c)))
    t1 = time.time()
    ink_film = plate.ink
    acc_film = None
    if acc_mask is not None and acc_mask.any():
        # A la poupee: the black is wiped back off the part with a clean rag, the second ink dabbed
        # in with a small dolly, and the plate's wiping lifts both alike (the same removal fraction).
        left = ink_film / np.maximum(plate.full, 1e-6)
        # Its own generator, so an accent changes nothing in the print away from its part.
        dab = 1 + .22 * _noise(np.random.default_rng([int(seed), 12]), acc_mask.shape, 2.0 * k)
        acc_film = np.where(acc_mask, plate.full * left * dab, 0.0)
        inner = ndimage.binary_erosion(acc_mask, iterations=max(1, int(round(k))))
        keep_black = np.where(inner, .3, np.where(acc_mask, .5, 1.0))
        ink_film = ink_film * keep_black

    mezzo = _rocker(p, rng, (ph, pw), k) if p.process == "mezzotint" and p.rocker > 0 else None
    film = _print(p, rng, ink_film, plate.full, k, mezzo)
    grain = _fibres(rng, (H, W), k)
    gp = grain[y0:y0 + ph, x0:x0 + pw]
    # Damp paper is pressed into the ink, but its valleys still take a little less.
    contact = np.clip(1 + p.grain * .5 * gp - p.grain * .5 * np.clip(-gp, 0, None) ** 1.5, .2, 1.2)
    film = film * contact
    dens = p.dmax * (1 - np.exp(-p.density * film)) / (1 - np.exp(-p.density * p.film * p.transfer))
    dens = np.clip(dens, 0, 1)
    da = None
    if acc_film is not None:
        af = acc_film * p.transfer * contact
        da = np.clip(p.dmax * (1 - np.exp(-p.density * af)) / (1 - np.exp(-p.density * p.film * p.transfer)), 0, 1)
        da = np.where(acc_mask, da, 0.0)

    # The plate's bevelled edge holds a little ink of its own.
    bev = max(1.5, 2.2 * k)
    if (ph, pw) != (H, W):
        yy, xx = np.mgrid[0:ph, 0:pw].astype(float)
        di = np.minimum(np.minimum(yy + .5, ph - .5 - yy), np.minimum(xx + .5, pw - .5 - xx))
        edge_ink = p.bevel_ink * np.exp(-(di / bev) ** 2) * np.clip(1 + .5 * _noise(rng, (ph, pw), 6 * k), 0, 2)
        dens = np.clip(dens + (1 - dens) * edge_ink, 0, 1)

    if p.mirror:
        dens = dens[:, ::-1]
        da = None if da is None else da[:, ::-1]
    D = np.zeros((H, W))
    D[y0:y0 + ph, x0:x0 + pw] = dens
    DA = np.zeros((H, W))
    if da is not None:
        DA[y0:y0 + ph, x0:x0 + pw] = da

    pl, il = _lin(paper_c), _lin(ink_c)
    ln_ink = np.log(np.maximum(il, 1e-4) / np.maximum(pl, 1e-4))
    expo = D[..., None] * ln_ink
    if accent is not None:
        al = _lin(acc_col)
        expo = expo + DA[..., None] * np.log(np.maximum(al, 1e-4) / np.maximum(pl, 1e-4))
    out = pl * np.exp(expo)
    # Paper: its own faint grain, and the embossed plate mark (light from the upper left).
    shade = 1 + .012 * grain
    if (ph, pw) != (H, W):
        yy, xx = np.mgrid[0:H, 0:W].astype(float)
        dy_ = np.minimum(yy - y0 + .5, y0 + ph - .5 - yy)
        dx_ = np.minimum(xx - x0 + .5, x0 + pw - .5 - xx)
        inside = np.minimum(dy_, dx_)
        height = -np.clip(inside / bev + .5, 0, 1)        # sunk where the plate pressed the paper
        gy, gx = np.gradient(ndimage.gaussian_filter(height, .7 * k))
        shade = shade * (1 + p.emboss * 4 * (gy + gx) / np.sqrt(2)) * np.where(inside > 0, .985, 1.0)
    out = out * shade[..., None]
    rgb = (_srgb(out) * 255 + .5).astype(np.uint8)
    if stats is not None:
        stats.update(marks=dict(plate.marks), plan_s=round(t1 - t0, 2), total_s=round(time.time() - t0, 2),
                     plate=(int(y0), int(x0), int(ph), int(pw)))
    return rgb


def main():
    import argparse
    from PIL import Image

    ap = argparse.ArgumentParser(description="Print the lamp-lit object-kit interior as a monotype.")
    ap.add_argument("out")
    ap.add_argument("--preset", default="monotype")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--size", default="580x435")
    args = ap.parse_args()
    from atelier.builders import object_kit_room as R
    W, H = (int(v) for v in args.size.split("x"))
    st = {}
    Image.fromarray(render_monotype(R.lamp_interior_scene(W, H), args.preset, args.seed, stats=st)).save(args.out)
    print(st)


if __name__ == "__main__":
    main()

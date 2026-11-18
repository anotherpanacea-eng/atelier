"""Photogram: a cameraless contact print.

Objects lie on (or just above) a sheet of photographic paper and a light above exposes it.
The physics, in order:

1. **Shadow.** Each ``ContactShape`` blocks ``cover * (1 - transmittance)`` of the light. That
   attenuation is blurred per pixel by a penumbra of width ``lift * source`` (source diameter over
   source height), so a pressed edge is a razor and a lifted one fades. A living object (``tremor``)
   is averaged over small rotations about its pivot, so its blur grows away from the pivot.
2. **Exposure.** Shapes in one exposure multiply; exposures add. Light creeps a little way under
   lifted objects (more the higher they are), the emulsion scatters a weak halo, and the lamp
   falls off toward the corners. Dust and lint on the paper are tiny opaque shapes.
3. **Print.** The paper's characteristic curve maps exposure to density. Paper fibres and
   formation, a hand-brushed developer (bristle streaks, laps, ragged dry-brush margins, a pooled
   rim, a faint stain) and developer splashes give the print its material irregularity.
4. **Positive.** ``mode="positive"`` prints the paper negative through its own paper base onto a
   second sheet, which reverses the tones and brings the fibres of the negative through.
5. **Accent.** ``accent()`` lays a transparent hand-applied dye inside one named part or mask.

Everything is deterministic for a given seed.
"""

from __future__ import annotations

import math
import zlib
from dataclasses import dataclass, field

import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from atelier.builders.contact_shapes import ContactShape, Plate

F = np.float32

__all__ = ["Exposure", "Print", "PAPER", "DEVELOPER", "expose", "print_photogram", "accent",
           "penumbra"]

PAPER = {
    "white": (241, 238, 230),     # fibre-base paper white, slightly warm
    "black": (17, 16, 19),        # maximum black
    "e50": 0.34,                  # exposure giving half density
    "gamma": 2.1,                 # contrast of the characteristic curve
    "fog": 0.03,                  # chemical fog where developer reached
    "fibre": 1.0,                 # strength of fibre and formation texture
}
DEVELOPER = {
    "direction": "h",             # brush strokes run horizontally ("h") or vertically ("v")
    "margin": (7.0, 13.0),        # dry margin width range at the sheet edge, mm
    "strokes": 5,                 # overlapping brush laps across the sheet
    "streak": 1.0,                # bristle streak strength
    "pool": 0.10,                 # extra density in the pooled rim of the wet area
    "stain": 1.0,                 # warm stain strength
    "splashes": 5,                # small developer spatters outside the wet area
}


@dataclass
class Exposure:
    """One exposure: the shapes on the paper and how much light (relative) it gives."""
    shapes: list
    amount: float = 1.0

    def __post_init__(self):
        if isinstance(self.shapes, ContactShape):
            self.shapes = [self.shapes]
        self.shapes = list(self.shapes)
        if not (math.isfinite(self.amount) and self.amount >= 0):
            raise ValueError("exposure amount must be finite and >= 0")


@dataclass
class Print:
    rgb: np.ndarray
    density: np.ndarray
    E: np.ndarray
    plate: Plate
    mode: str
    shapes: dict = field(default_factory=dict)

    def part(self, name):
        """A plate-sized mask for ``"<shape name>"`` or ``"<shape name>.<part>"``."""
        if name in self.shapes:
            return self.shapes[name].full("cover")
        head, _, rest = name.partition(".")
        if head not in self.shapes:
            raise KeyError(f"no shape named {head!r}; shapes: {sorted(self.shapes)}")
        return self.shapes[head].part(rest)

    def save(self, path):
        Image.fromarray(self.rgb).save(path)


# ----------------------------------------------------------------------------- helpers

def _smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _noise(shape, sigma, rng, aniso=None):
    n = rng.standard_normal(shape).astype(F)
    n = ndi.gaussian_filter(n, aniso if aniso is not None else sigma, mode="wrap")
    n -= n.mean()
    return (n / (n.std() + 1e-9)).astype(F)


def penumbra(a, width_px):
    """Blur field ``a`` with a per-pixel Gaussian whose 10-90% edge width is ``width_px``."""
    sig = ndi.gaussian_filter(np.asarray(width_px, F) / 2.563, 1.5).astype(F)
    smax = float(sig.max())
    if smax < 0.35:
        return a.astype(F)
    levels = [0.0]
    s = 0.35
    while levels[-1] < smax:
        levels.append(s)
        s *= 1.45
    stack = [a.astype(F)] + [ndi.gaussian_filter(a, lv, mode="nearest").astype(F) for lv in levels[1:]]
    idx = np.interp(sig, levels, np.arange(len(levels))).astype(F)
    i0 = np.clip(np.floor(idx).astype(int), 0, len(levels) - 2)
    f = idx - i0
    out = np.zeros_like(a, dtype=F)
    for i in range(len(levels) - 1):
        m = i0 == i
        if m.any():
            out[m] = stack[i][m] * (1 - f[m]) + stack[i + 1][m] * f[m]
    return out


def _pad_box(plate, box, pad_px):
    y0, y1, x0, x1 = box
    return (max(0, y0 - pad_px), min(plate.H, y1 + pad_px), max(0, x0 - pad_px), min(plate.W, x1 + pad_px))


def _shape_transmission(shape, source, seed):
    """(box, transmission) of one shape over its padded box, with penumbra and tremor."""
    plate = shape.plate
    ppm = plate.ppm
    pad = int(math.ceil((float(shape.lift.max()) * source * 1.6 + 2.0) * ppm)) + 4
    tdeg, tmm = shape.tremor
    if shape.pivot is not None and (tdeg > 0 or tmm > 0):
        y0, y1, x0, x1 = shape.box
        reach = math.hypot(max(abs(x0 / ppm - shape.pivot[0]), abs(x1 / ppm - shape.pivot[0])),
                           max(abs(y0 / ppm - shape.pivot[1]), abs(y1 / ppm - shape.pivot[1])))
        pad += int(math.ceil((reach * math.radians(tdeg) * 3 + tmm * 3) * ppm))
    box = _pad_box(plate, shape.box, pad)
    y0, y1, x0, x1 = box
    att = np.zeros((y1 - y0, x1 - x0), F)
    lift = np.zeros_like(att)
    sy0, sy1, sx0, sx1 = shape.box
    sl = (slice(sy0 - y0, sy1 - y0), slice(sx0 - x0, sx1 - x0))
    att[sl] = shape.attenuation
    lift[sl] = shape.lift
    # outside the object the edge height is the height of the nearest covered pixel, so the
    # penumbra is symmetric about the edge whatever the lift map holds outside the outline
    inside = np.zeros(att.shape, bool)
    inside[sl] = shape.attenuation > 0.01
    if inside.any() and not inside.all():
        _, (iy, ix) = ndi.distance_transform_edt(~inside, return_indices=True)
        lift = lift[iy, ix]
    blurred = penumbra(att, np.maximum(lift * source, 0.05) * ppm)
    if shape.pivot is not None and (tdeg > 0 or tmm > 0):
        rng = np.random.default_rng(seed)
        n = 7
        gy, gx = np.mgrid[y0:y1, x0:x1].astype(F)
        px, py = shape.pivot[0] * ppm - 0.5, shape.pivot[1] * ppm - 0.5
        acc = np.zeros_like(blurred)
        # a slow sway plus a faster shiver: sample a short random walk, not independent jitters
        walk = np.cumsum(rng.standard_normal((n, 3)), axis=0)
        walk -= walk.mean(axis=0)
        walk /= walk.std(axis=0) + 1e-9
        for j in range(n):
            th = math.radians(tdeg * walk[j, 0])
            dx, dy = tmm * walk[j, 1] * ppm, tmm * walk[j, 2] * ppm
            c, s = math.cos(th), math.sin(th)
            # inverse map: where did this pixel come from
            xr, yr = gx - px - dx, gy - py - dy
            sx = c * xr + s * yr + px - x0
            sy = -s * xr + c * yr + py - y0
            # nearest: where the box was clipped by the plate edge the object carries on beyond it
            acc += ndi.map_coordinates(blurred, [sy, sx], order=1, mode="nearest")
        blurred = acc / n
    return box, (1 - np.clip(blurred, 0, 1)).astype(F)


def _dust(plate, rng, amount):
    """Dust specks and lint hairs lying on the paper: an opaque-ish contact field (0..1)."""
    if amount <= 0:
        return plate.zeros()
    ss = 3
    img = Image.new("L", (plate.W * ss, plate.H * ss), 0)
    dr = ImageDraw.Draw(img)
    k = plate.ppm * ss
    area = plate.w * plate.h
    for _ in range(int(area * 0.0035 * amount)):
        x, y = rng.uniform(0, plate.w), rng.uniform(0, plate.h)
        r = min(float(np.exp(rng.normal(math.log(0.05), 0.5))), 0.22)
        # an irregular grain, sometimes with a smaller one stuck to it
        for _ in range(1 + int(rng.random() < 0.3)):
            m = 7
            ang = np.sort(rng.uniform(0, 2 * math.pi, m))
            rad = r * rng.uniform(0.5, 1.3, m)
            pts = [((x + rr * math.cos(t)) * k, (y + rr * math.sin(t)) * k) for t, rr in zip(ang, rad)]
            dr.polygon(pts, fill=int(rng.uniform(150, 255)))
            x, y, r = x + rng.normal(0, r * 1.5), y + rng.normal(0, r * 1.5), r * 0.6
    for _ in range(max(1, int(area * 0.00008 * amount))):
        x, y = rng.uniform(0, plate.w), rng.uniform(0, plate.h)
        L = rng.uniform(3, 16)
        heading = rng.uniform(0, 2 * math.pi)
        bend = rng.choice((-1, 1)) * rng.uniform(1.0, 2.4) / 24   # lint hairs curl, never ruled
        pts = []
        for i in range(24):
            pts.append((x * k, y * k))
            heading += bend + rng.normal(0, 0.18)
            x += math.cos(heading) * L / 24
            y += math.sin(heading) * L / 24
        dr.line(pts, fill=int(rng.uniform(170, 240)), width=max(1, int(rng.uniform(0.02, 0.045) * k)))
    img = img.resize((plate.W, plate.H), Image.BOX)
    return (np.asarray(img, F) / 255.0).astype(F)


def _fibres(plate, rng, density=1.2):
    """Paper fibre map: many short curved fibres at random angles, zero mean, unit std."""
    ss = 2
    img = Image.new("L", (plate.W * ss, plate.H * ss), 128)
    dr = ImageDraw.Draw(img)
    k = plate.ppm * ss
    n = int(plate.w * plate.h * density)
    xs = rng.uniform(0, plate.w, n)
    ys = rng.uniform(0, plate.h, n)
    ang = rng.uniform(0, math.pi, n)
    ln = rng.uniform(0.5, 2.6, n)
    bend = rng.normal(0, 0.35, n)
    val = rng.integers(70, 190, n)
    for i in range(n):
        a0 = ang[i]
        x0, y0 = xs[i], ys[i]
        x1, y1 = x0 + math.cos(a0) * ln[i] / 2, y0 + math.sin(a0) * ln[i] / 2
        a1 = a0 + bend[i]
        x2, y2 = x1 + math.cos(a1) * ln[i] / 2, y1 + math.sin(a1) * ln[i] / 2
        dr.line([(x0 * k, y0 * k), (x1 * k, y1 * k), (x2 * k, y2 * k)], fill=int(val[i]), width=1)
    img = img.resize((plate.W, plate.H), Image.BILINEAR)
    f = np.asarray(img, F)
    f = ndi.gaussian_filter(f, 0.45)
    f -= f.mean()
    return (f / (f.std() + 1e-9)).astype(F)


def _developer(plate, rng, dev):
    """Hand-brushed developer: development factor (0..~1.05), pooled rim and stain maps."""
    X, Y = plate.grid()
    ppm = plate.ppm
    horiz = dev.get("direction", "h") == "h"
    along, across = (X, Y) if horiz else (Y, X)
    L_along, L_across = (plate.w, plate.h) if horiz else (plate.h, plate.w)
    aniso = (0.35 * ppm, 30 * ppm) if horiz else (30 * ppm, 0.35 * ppm)
    streak = _noise(plate.shape, 0, rng, aniso=aniso) * 0.7 + \
        _noise(plate.shape, 0, rng, aniso=(aniso[0] * 3, aniso[1] * 0.5)) * 0.3
    # bristle tracks follow a hand-held stroke, so they undulate, and they come and go in patches
    n_al = plate.W if horiz else plate.H
    sway = ndi.gaussian_filter1d(rng.standard_normal(n_al), n_al / 9, mode="wrap")
    sway = (sway / (sway.std() + 1e-9) * 2.5 * ppm).astype(F)
    gy, gx = np.mgrid[0:plate.H, 0:plate.W].astype(F)
    if horiz:
        gy = gy + sway[None, :]
    else:
        gx = gx + sway[:, None]
    streak = ndi.map_coordinates(streak, [gy, gx], order=1, mode="wrap").astype(F)
    patch = np.clip(0.55 + 0.6 * _noise(plate.shape, 18 * ppm, rng), 0.1, 1.3)
    streak = (streak * patch * dev.get("streak", 1.0)).astype(F)
    lo, hi = dev.get("margin", (7.0, 13.0))
    # a small sheet cannot hold the full dry margin: keep at least a third of it wet
    cap = min(plate.w, plate.h) / 3
    lo, hi = min(lo, cap), min(hi, cap)
    hi = max(hi, lo)
    n = max(1, int(dev.get("strokes", 5)))
    # brush laps across the sheet: each stroke is a band in `across`, its two ends ragged in `along`
    edges = np.linspace(lo, L_across - lo, n + 1)
    fine_aniso = (0.22 * ppm, 9 * ppm) if horiz else (9 * ppm, 0.22 * ppm)
    fine = (_noise(plate.shape, 0, rng, aniso=fine_aniso) * 0.6
            + _noise(plate.shape, 0, rng, aniso=(fine_aniso[0] * 5, fine_aniso[1] * 2)) * 0.8)
    n_across_px = plate.H if horiz else plate.W

    def _wobble():
        v = ndi.gaussian_filter1d(rng.standard_normal(n_across_px), n_across_px / 14, mode="wrap")
        v = v / (v.std() + 1e-9)
        return v[:, None] if horiz else v[None, :]
    wob_s = [_wobble() for _ in range(n)]
    wob_e = [_wobble() for _ in range(n)]
    wet = np.zeros(plate.shape, F)
    m_start, m_end = rng.uniform(lo, hi), rng.uniform(lo, hi)
    n_along = plate.W if horiz else plate.H
    n_across = plate.H if horiz else plate.W
    for i in range(n):
        a0 = edges[i] - rng.uniform(4.0, 7.0)
        a1 = edges[i + 1] + rng.uniform(4.0, 7.0)
        if i == 0:
            a0 = edges[0] + rng.uniform(-1.0, 1.0)
        if i == n - 1:
            a1 = max(edges[-1] + rng.uniform(-1.0, 1.0), a0 + 1.0)
        wob_c = ndi.gaussian_filter1d(rng.standard_normal(n_along), n_along / 25, mode="wrap")
        wob_c = (wob_c / (wob_c.std() + 1e-9)) * 1.0
        wob_c = wob_c[None, :] if horiz else wob_c[:, None]
        start = m_start + rng.normal(0, 0.8) + 1.6 * wob_s[i]
        end = L_along - m_end - rng.normal(0, 0.8) - 1.6 * wob_e[i]
        # where the brush lands and lifts the developer thins over a few mm; the bristles make
        # that thinning streaky, and a few stray bristles drag a fine line further out
        soft_a, soft_l = 1.4, 3.2
        m_across = (_smoothstep(a0 - soft_a, a0 + soft_a, across + wob_c)
                    * (1 - _smoothstep(a1 - soft_a, a1 + soft_a, across + wob_c)))
        m_along = (_smoothstep(start - soft_l, start + soft_l, along)
                   * (1 - _smoothstep(end - soft_l, end + soft_l, along)))
        zone = 4 * m_along * (1 - m_along)
        m_along = np.clip(m_along * (1 + 0.55 * zone * fine), 0, 1)
        drag = np.zeros(plate.shape, F)
        for _ in range(rng.integers(2, 6)):
            pos = rng.uniform(a0, a1)
            half = rng.uniform(0.08, 0.25)
            ln = rng.uniform(2, 6)
            at_start = rng.random() < 0.5
            dist = (start - along) if at_start else (along - end)
            lane = np.exp(-((across - pos) / half) ** 2)
            drag = np.maximum(drag, lane * np.clip(1 - dist / ln, 0, 1) * (dist > -soft_l)
                              * rng.uniform(0.4, 0.8))
        m_along = np.maximum(m_along, drag)
        wet += (m_across * m_along).astype(F)
    covered = np.clip(wet, 0, 1)
    lap = np.clip(wet - 1, 0, 1)
    # inside the wet area: laps develop a little further, bristles leave streaks
    lap_s = ndi.gaussian_filter(lap, 1.5 * ppm)
    modul = (1 + 0.06 * lap_s + 0.03 * np.clip(streak, -2, 2)).astype(F)
    # pooled rim where the wet area stops
    inside = covered > 0.5
    dist_in = ndi.distance_transform_edt(inside) / ppm
    rim = (np.exp(-dist_in / 1.3) * inside).astype(F)
    rim = ndi.gaussian_filter(rim, 0.6 * ppm).astype(F)
    dist_out = ndi.distance_transform_edt(~inside) / ppm
    stain = (np.exp(-dist_out / 2.0) * (~inside) * 0.6 + rim).astype(F)
    # splashes: small droplets thrown off the brush
    splash = np.zeros(plate.shape, F)
    for _ in range(int(dev.get("splashes", 5))):
        edge = rng.integers(4)
        d = rng.uniform(1.0, lo + 4)
        t = rng.uniform(0.05, 0.95)
        x, y = [(t * plate.w, d), (t * plate.w, plate.h - d), (d, t * plate.h), (plate.w - d, t * plate.h)][edge]
        r = rng.uniform(0.12, 0.4)
        th = rng.uniform(0, math.pi)
        du = (X - x) * math.cos(th) + (Y - y) * math.sin(th)
        dv = -(X - x) * math.sin(th) + (Y - y) * math.cos(th)
        tail = np.where(du > 0, du / rng.uniform(2.0, 4.0), du)   # a drop lands with a short tail
        splash = np.maximum(splash, _smoothstep(r + 0.12, r - 0.08, np.hypot(tail, dv)))
        for _ in range(rng.integers(0, 4)):   # satellite droplets
            sx, sy = x + rng.normal(0, 1.6), y + rng.normal(0, 1.6)
            rr = r * rng.uniform(0.2, 0.5)
            splash = np.maximum(splash, _smoothstep(rr + 0.1, rr - 0.05, np.hypot(X - sx, Y - sy)))
    covered = np.maximum(covered, splash * 0.85)
    return covered.astype(F), modul, rim, stain, streak


def _curve(E, e50, gamma):
    E = np.maximum(E, 1e-6)
    d = 1 / (1 + (e50 / E) ** gamma)
    return d.astype(F)


# ----------------------------------------------------------------------------- exposure

def expose(plate, exposures, *, source=0.08, scatter=0.03, creep=0.22, falloff=0.10,
           seed=0, dust=1.0, _return_parts=False):
    """Relative exposure E for a list of ``Exposure``s (exposures add)."""
    if not exposures:
        raise ValueError("at least one exposure is needed")
    for value, label in ((source, "source"), (scatter, "scatter"), (creep, "creep")):
        if not (math.isfinite(value) and value >= 0):
            raise ValueError(f"{label} must be finite and >= 0")
    rng = np.random.default_rng(seed)
    ppm = plate.ppm
    X, Y = plate.grid()
    # the lamp is not perfectly even: a broad off-centre falloff
    cx, cy = plate.w * rng.uniform(0.35, 0.65), plate.h * rng.uniform(0.35, 0.65)
    rr = np.hypot((X - cx) / plate.w, (Y - cy) / plate.h)
    lamp = (1 - falloff * rr ** 2 * 2).astype(F)
    dust_t = 1 - 0.95 * _dust(plate, rng, dust)
    cache = {}
    E = plate.zeros()
    for ei, ex in enumerate(exposures):
        trs = []
        t = dust_t.copy()
        for sh in ex.shapes:
            if sh.plate is not plate:
                raise ValueError(f"shape {sh.name!r} belongs to another plate")
            key = id(sh)
            if key not in cache:
                cache[key] = _shape_transmission(sh, source, (seed * 7919 + zlib.crc32(sh.name.encode('utf-8'))) % (2 ** 32))
            (y0, y1, x0, x1), tr = cache[key]
            trs.append((sh, (y0, y1, x0, x1), tr))
            t[y0:y1, x0:x1] *= tr
        # light creeping under each lifted object from the open light nearby; applied to that
        # object's own transmission, so another object pressed flat still blocks it
        if creep > 0 and trs:
            near = 0.5 * ndi.gaussian_filter(t, 3 * ppm) + 0.5 * ndi.gaussian_filter(t, 10 * ppm)
            t = dust_t.copy()
            for sh, (y0, y1, x0, x1), tr in trs:
                tr = tr.copy()
                sy0, sy1, sx0, sx1 = sh.box
                sl = (slice(sy0 - y0, sy1 - y0), slice(sx0 - x0, sx1 - x0))
                g = sh.gap / (sh.gap + 5.0) * sh.attenuation
                tr[sl] += creep * g * near[sy0:sy1, sx0:sx1] * (1 - tr[sl])
                t[y0:y1, x0:x1] *= tr
        E += ex.amount * t
    E *= lamp
    if scatter > 0:   # halation in the emulsion and scatter in the paper base: two scales
        E = E + scatter * (0.6 * ndi.gaussian_filter(E, 1.5 * ppm) + 0.4 * ndi.gaussian_filter(E, 7 * ppm))
    return E.astype(F)


# ----------------------------------------------------------------------------- print

def _develop(plate, E, rng, paper, dev, fibres, formation):
    sens = 1 + 0.05 * paper["fibre"] * formation
    d = _curve(E * sens, paper["e50"], paper["gamma"])
    covered, modul, rim, stain, streak = _developer(plate, rng, dev)
    # unevenness shows in the mid-tones; a fully developed black saturates and hides it
    d = d * covered * np.power(modul, 2.2 * (1 - d) + 0.1)
    d = d + dev.get("pool", 0.1) * rim * d * (1 - d) * 4
    soft_streak = ndi.gaussian_filter(streak, 2.0 * plate.ppm)
    soft_streak /= soft_streak.std() + 1e-9
    fog = paper["fog"] * covered * (1 + 0.45 * np.clip(soft_streak, -2, 2)) * modul ** 4
    d = np.clip(d + fog * (1 - d), 0, 1)
    # matte fibre paper: the emulsion lies thinner on fibre ridges
    d = np.clip(d * (1 - 0.008 * paper["fibre"] * np.clip(fibres, -2.0, 2.0)), 0, 1)
    return d.astype(F), stain


def _to_rgb(d, paper, fibres, formation, stain, stain_amt):
    white = np.array(paper["white"], F)
    black = np.array(paper["black"], F)
    base = white[None, None, :] * (1 + (0.006 * formation + 0.004 * fibres)[..., None] * paper["fibre"])
    tone = np.power(d, 0.92)[..., None]
    rgb = base + (black - base) * tone
    # a faint warm developer stain where the wet area stopped
    warm = np.array((0.0, -6.0, -16.0), F) * stain_amt
    rgb = rgb + (stain * (1 - d))[..., None] * warm
    return np.clip(np.round(rgb), 0, 255).astype(np.uint8)


def print_photogram(plate, exposures, *, mode="negative", seed=0, paper=None, developer=None,
                    dust=1.0, exposure=1.0, source=0.08, scatter=0.08, creep=0.35,
                    positive_exposure=2.2):
    """Expose and develop a photogram. Returns a ``Print``.

    ``mode="negative"`` is the paper negative itself: what blocked the light stays white.
    ``mode="positive"`` contact-prints that negative through its paper base onto a second sheet,
    so objects print dark on a light ground (not mirrored: base to emulsion).
    """
    if mode not in ("negative", "positive"):
        raise ValueError("mode must be 'negative' or 'positive'")
    if isinstance(exposures, Exposure):
        exposures = [exposures]
    shapes = {}
    for ex in exposures:
        for sh in ex.shapes:
            if sh.name in shapes and shapes[sh.name] is not sh:
                raise ValueError(f"two different shapes are named {sh.name!r}")
            shapes[sh.name] = sh
    paper = {**PAPER, **(paper or {})}
    dev = {**DEVELOPER, **(developer or {})}
    rng = np.random.default_rng(seed + 1000)
    E = expose(plate, exposures, source=source, scatter=scatter, creep=creep, seed=seed,
               dust=dust) * float(exposure)
    fibres = _fibres(plate, rng)
    formation = _noise(plate.shape, 1.2 * plate.ppm, rng) * 0.6 + \
        _noise(plate.shape, 5 * plate.ppm, rng) * 0.4
    d, stain = _develop(plate, E, rng, paper, dev, fibres, formation)
    if mode == "negative":
        rgb = _to_rgb(d, paper, fibres, formation, stain, dev.get("stain", 1.0))
        return Print(rgb, d, E, plate, mode, shapes)
    # positive: light through the negative's base, then its emulsion, onto a fresh sheet
    base_t = 0.62 * (1 - 0.10 * paper["fibre"] * np.clip(formation, -2.5, 2.5)
                     - 0.05 * paper["fibre"] * np.clip(fibres, -2.5, 2.5))
    t_neg = np.power(10.0, -2.0 * d) * base_t
    t_neg = ndi.gaussian_filter(t_neg, 0.16 * plate.ppm)       # spread through the paper's thickness
    rng2 = np.random.default_rng(seed + 2000)
    dust2 = 1 - 0.9 * _dust(plate, rng2, dust * 0.6)
    E2 = t_neg / 0.62 * dust2 * positive_exposure
    E2 = E2 + 0.02 * ndi.gaussian_filter(E2, 2.0 * plate.ppm)
    fibres2 = _fibres(plate, rng2)
    formation2 = _noise(plate.shape, 1.2 * plate.ppm, rng2) * 0.6 + \
        _noise(plate.shape, 5 * plate.ppm, rng2) * 0.4
    dev2 = {**dev, "direction": "v" if dev.get("direction", "h") == "h" else "h"}
    d2, stain2 = _develop(plate, E2.astype(F), rng2, paper, dev2, fibres2, formation2)
    rgb = _to_rgb(d2, paper, fibres2, formation2, stain2, dev.get("stain", 1.0))
    return Print(rgb, d2, E2.astype(F), plate, mode, shapes)


# ----------------------------------------------------------------------------- accent

def accent(prt, part, color=(184, 92, 78), strength=0.5, *, seed=0, inset=0.35, feather=0.35,
           pool=0.35):
    """Hand-applied transparent dye over a finished print, confined to ``part``.

    ``part`` is a name (``"<shape>.<part>"``, see ``Print.part``) or a plate-sized mask. The dye
    stays inside an inset of the mask with a slightly ragged soft edge, pools darker along its own
    boundary, shows brush streaks, and takes less on dense blacks. Returns a new RGB array.
    """
    if not (0 <= strength <= 1):
        raise ValueError("strength must be within 0..1")
    plate = prt.plate
    ppm = plate.ppm
    mask = prt.part(part) if isinstance(part, str) else np.asarray(part, F)
    if mask.shape != plate.shape:
        raise ValueError("mask must have the plate's shape")
    inside = mask > 0.5
    if not inside.any():
        return prt.rgb.copy()
    rng = np.random.default_rng(seed + 4242)
    dist = ndi.distance_transform_edt(inside) / ppm
    rag = _noise(plate.shape, 0.5 * ppm, rng) * 0.12
    cover = _smoothstep(inset, inset + feather, dist + rag) * inside
    rim = np.exp(-np.clip(dist + rag - inset, 0, None) / 0.45) * cover
    # dye goes on unevenly: broad wetter and drier passes, and a little granulation
    streak = (1 + 0.16 * _noise(plate.shape, 9 * ppm, rng) + 0.07 * _noise(plate.shape, 2.5 * ppm, rng)
              + 0.025 * _noise(plate.shape, 0.4 * ppm, rng))
    lum = prt.rgb.astype(F).mean(axis=2) / 255.0
    alpha = np.clip(strength * cover * (1 + pool * rim) * streak * (0.35 + 0.65 * lum), 0, 1)
    tint = np.array(color, F) / 255.0
    out = prt.rgb.astype(F) * (1 - alpha[..., None] * (1 - tint[None, None, :]))
    return np.clip(np.round(out), 0, 255).astype(np.uint8)

"""Flat contact shapes for cameraless prints (photograms).

Everything is seen straight down onto a sheet of paper, in millimetres, with y pointing down.
A ``ContactShape`` is one object lying on (or just above) the paper, described by fields over a
bounding box of the plate:

- ``cover``: how much of each pixel the object covers, 0..1;
- ``transmittance``: how much light the covered part lets through, 0 (opaque) .. 1 (clear);
- ``lift``: height in mm of the edge that casts the shadow (0 = pressed flat on the paper);
- ``gap``: height in mm of the object's underside (how far light can creep beneath it).

Shapes also carry named part masks, a ``pivot`` and a ``tremor`` (how much a living object
shivers during an exposure). The photogram medium (``atelier.kit.mediums.photogram``) exposes them.
"""

from __future__ import annotations

import math
import zlib

import numpy as np
from scipy import ndimage as ndi

F = np.float32

__all__ = ["Plate", "ContactShape", "hand", "lace_strip", "key", "folded_sheet", "from_mask"]


# ----------------------------------------------------------------------------- plate and shape

class Plate:
    """A sheet of paper ``width_mm`` by ``height_mm`` sampled at ``ppm`` pixels per mm."""

    def __init__(self, width_mm, height_mm, ppm=6.0):
        for value, label in ((width_mm, "width_mm"), (height_mm, "height_mm"), (ppm, "ppm")):
            if not (isinstance(value, (int, float)) and math.isfinite(value) and value > 0):
                raise ValueError(f"{label} must be a positive finite number")
        self.w, self.h, self.ppm = float(width_mm), float(height_mm), float(ppm)
        self.W = max(8, int(round(self.w * self.ppm)))
        self.H = max(8, int(round(self.h * self.ppm)))

    @property
    def shape(self):
        return (self.H, self.W)

    def grid(self, box=None):
        """Pixel-centre coordinates in mm over ``box`` = (y0, y1, x0, x1) pixels (default: all)."""
        y0, y1, x0, x1 = box if box is not None else (0, self.H, 0, self.W)
        ys = ((np.arange(y0, y1, dtype=F) + 0.5) / self.ppm)[:, None]
        xs = ((np.arange(x0, x1, dtype=F) + 0.5) / self.ppm)[None, :]
        return np.broadcast_to(xs, (y1 - y0, x1 - x0)), np.broadcast_to(ys, (y1 - y0, x1 - x0))

    def box_around(self, points, pad_mm):
        """Clipped pixel box around points (mm) with padding; None when off the plate."""
        p = np.asarray(points, float).reshape(-1, 2)
        x0 = int(math.floor((p[:, 0].min() - pad_mm) * self.ppm))
        x1 = int(math.ceil((p[:, 0].max() + pad_mm) * self.ppm))
        y0 = int(math.floor((p[:, 1].min() - pad_mm) * self.ppm))
        y1 = int(math.ceil((p[:, 1].max() + pad_mm) * self.ppm))
        x0, x1 = max(0, x0), min(self.W, x1)
        y0, y1 = max(0, y0), min(self.H, y1)
        if x1 - x0 < 2 or y1 - y0 < 2:
            return None
        return (y0, y1, x0, x1)

    def zeros(self):
        return np.zeros(self.shape, F)


class ContactShape:
    """One object on the paper. Fields are cropped to ``box``; use ``full()`` for plate size."""

    def __init__(self, plate, box, cover, transmittance, lift, gap=None, parts=None, *,
                 name="shape", pivot=None, tremor=(0.0, 0.0), joints=None):
        self.plate, self.name = plate, str(name)
        if box is None:
            box = (0, 1, 0, 1)
            cover = np.zeros((1, 1), F)
        self.box = tuple(int(b) for b in box)
        shp = (self.box[1] - self.box[0], self.box[3] - self.box[2])
        self.cover = np.clip(np.asarray(cover, F), 0, 1)
        self.transmittance = np.clip(np.broadcast_to(np.asarray(transmittance, F), shp), 0, 1).copy()
        self.lift = np.maximum(np.broadcast_to(np.asarray(lift, F), shp), 0).copy()
        self.gap = self.lift.copy() if gap is None else \
            np.maximum(np.broadcast_to(np.asarray(gap, F), shp), 0).copy()
        if self.cover.shape != shp:
            raise ValueError("cover does not match box")
        self.parts = dict(parts or {})
        self.pivot = pivot
        self.tremor = (float(tremor[0]), float(tremor[1]))   # (degrees about pivot, mm)
        self.joints = joints or {}

    def full(self, field):
        out = self.plate.zeros()
        y0, y1, x0, x1 = self.box
        out[y0:y1, x0:x1] = getattr(self, field) if isinstance(field, str) else field
        return out

    def part(self, name):
        if name not in self.parts:
            raise KeyError(f"{self.name} has no part {name!r}; parts: {sorted(self.parts)}")
        return self.full(self.parts[name])

    @property
    def attenuation(self):
        return self.cover * (1 - self.transmittance)


# ----------------------------------------------------------------------------- SDF primitives

def _capsule(X, Y, a, b, ra, rb):
    """Distance to a tapered capsule from a (radius ra) to b (radius rb), and the param 0..1."""
    bx, by = b[0] - a[0], b[1] - a[1]
    px, py = X - a[0], Y - a[1]
    h = np.clip((px * bx + py * by) / (bx * bx + by * by + 1e-9), 0, 1)
    d = np.hypot(px - bx * h, py - by * h) - (ra + (rb - ra) * h)
    return d.astype(F), h.astype(F)


def _ellipse(X, Y, c, rx, ry, ang_deg=0.0):
    ca, sa = math.cos(math.radians(ang_deg)), math.sin(math.radians(ang_deg))
    dx, dy = X - c[0], Y - c[1]
    u = dx * ca + dy * sa
    v = -dx * sa + dy * ca
    k = np.hypot(u / rx, v / ry)
    g = np.hypot(u / rx ** 2, v / ry ** 2) + 1e-9
    d = k * (k - 1) / g
    return np.where(k < 1e-6, -min(rx, ry), d).astype(F)     # the formula is 0/0 at the centre


def _polygon(X, Y, pts):
    pts = [tuple(map(float, p)) for p in pts]
    d = (X - pts[0][0]) ** 2 + (Y - pts[0][1]) ** 2
    s = np.ones(X.shape, F)
    j = len(pts) - 1
    for i in range(len(pts)):
        ex, ey = pts[j][0] - pts[i][0], pts[j][1] - pts[i][1]
        wx, wy = X - pts[i][0], Y - pts[i][1]
        h = np.clip((wx * ex + wy * ey) / (ex * ex + ey * ey + 1e-9), 0, 1)
        d = np.minimum(d, (wx - ex * h) ** 2 + (wy - ey * h) ** 2)
        c1, c2, c3 = Y >= pts[i][1], Y < pts[j][1], ex * wy > ey * wx
        s = np.where((c1 & c2 & c3) | (~c1 & ~c2 & ~c3), -s, s)
        j = i
    return (s * np.sqrt(d)).astype(F)


def _coverage(d, ppm):
    return np.clip(0.5 - d * ppm, 0, 1).astype(F)


class _Union:
    """Smooth union of SDF primitives carrying lift and gap, plus hard-min part distances."""

    def __init__(self, shape):
        self.d = np.full(shape, 1e4, F)
        self.lift = np.zeros(shape, F)
        self.gap = np.zeros(shape, F)
        self.parts = {}

    def add(self, d, lift, gap=None, k=0.0, parts=()):
        gap = lift if gap is None else gap
        if k <= 0:
            m = d < self.d
            self.lift = np.where(m, lift, self.lift).astype(F)
            self.gap = np.where(m, gap, self.gap).astype(F)
            self.d = np.minimum(self.d, d)
        else:
            h = np.clip(0.5 + 0.5 * (self.d - d) / k, 0, 1)
            self.d = (self.d * (1 - h) + d * h - k * h * (1 - h)).astype(F)
            self.lift = (self.lift * (1 - h) + lift * h).astype(F)
            self.gap = (self.gap * (1 - h) + gap * h).astype(F)
        for p in parts:
            self.parts[p] = np.minimum(self.parts[p], d) if p in self.parts else d


def _empty_parts(names):
    return {n: np.zeros((1, 1), F) for n in names}


def _fill_outside(field, inside):
    """Extend a field from inside a mask to every pixel (nearest inside value)."""
    if inside.all() or not inside.any():
        return field
    _, (iy, ix) = ndi.distance_transform_edt(~inside, return_indices=True)
    return field[iy, ix]


def _stable_seed(*parts):
    """A seed that is the same in every process (Python's str hash is salted per process)."""
    return zlib.crc32("|".join(map(str, parts)).encode("utf-8"))


def _noise(shape, sigma, seed, aniso=None):
    rng = np.random.default_rng(seed)
    n = rng.standard_normal(shape).astype(F)
    n = ndi.gaussian_filter(n, aniso if aniso is not None else sigma, mode="wrap")
    n -= n.mean()
    return n / (n.std() + 1e-9)


# ----------------------------------------------------------------------------- hand

# Adult hand proportions, mm, for a palm about 84 mm wide. Local frame: u across the hand
# (toward the thumb positive), v along it from the wrist crease toward the fingertips.
_FINGERS = {
    #          MCP (u, v)   base angle  spread angle  phalanx lengths   radii base, PIP, DIP, tip
    "index":  ((25.0, 97.0), 4.0, 14.0, (42.0, 25.0, 20.0), (9.3, 8.5, 7.7, 6.8)),
    "middle": ((7.5, 102.0), 0.5, 3.0, (46.0, 28.0, 21.0), (9.5, 8.8, 7.9, 7.0)),
    "ring":   ((-10.0, 98.0), -3.5, -9.0, (43.0, 27.0, 20.0), (9.0, 8.3, 7.5, 6.6)),
    "little": ((-25.5, 88.0), -8.0, -20.0, (34.0, 20.0, 18.0), (7.9, 7.2, 6.5, 5.8)),
}
_PHALANGES = ("proximal", "middle", "distal")
_THUMB_LEN = (44.0, 32.0, 27.0)
_THUMB_R = (12.0, 10.2, 9.2, 8.0)


def _hand_axes(side, palm):
    if side not in ("left", "right"):
        raise ValueError("side must be 'left' or 'right'")
    if palm not in ("down", "up"):
        raise ValueError("palm must be 'down' or 'up'")
    # Seen from above with the fingers pointing up the sheet: a right hand palm down has its
    # thumb on the left; turning the hand over or swapping hands moves the thumb across.
    return -1.0 if (side == "right") == (palm == "down") else 1.0


def hand(plate, wrist, angle=0.0, *, side="right", palm="down", spread=0.3, curl=0.0,
         thumb=0.3, thumb_curl=0.2, length=1.0, forearm=110.0, arm_rise=8.0, press=0.75,
         name="hand", tremor=(0.35, 0.12), tent=0.0, thumb_lift=0.0):
    """A hand silhouette with wrist and forearm, lying on the paper.

    ``wrist`` is the wrist-crease centre in mm, ``angle`` the direction the fingers point
    (degrees clockwise from up the sheet). ``spread`` (0..1) fans the fingers, ``curl`` (0..1,
    or a dict per finger) flexes them, ``thumb`` (0..1) abducts the thumb and ``thumb_curl``
    bends it across the palm. Palm down, curled fingers keep their tips on the paper and raise
    the knuckles; palm up, curled fingers rise off the paper. ``press`` (0..1) is how flat the
    flesh is pressed at its outline; ``forearm`` is its length in mm and ``arm_rise`` the angle
    in degrees at which it leaves the paper. ``length`` scales the whole hand.

    ``tent`` (mm, palm down only) holds the wrist crease that far above the paper with only the
    fingertip pads touching down: every part's height, and so its edge penumbra, grows with its
    distance back from the pads, and the pads are pressed flat. A tented hand trembles about its
    pads rather than its wrist. ``thumb_lift`` (mm) raises the thumb tip off the paper, rising
    along the thumb from its base.
    """
    for value, label in ((spread, "spread"), (thumb, "thumb"), (thumb_curl, "thumb_curl"),
                         (press, "press")):
        if not (0 <= float(value) <= 1):
            raise ValueError(f"{label} must be within 0..1")
    if not (0.4 <= float(length) <= 2.5):
        raise ValueError("length must be within 0.4..2.5")
    if not (0 <= float(tent) <= 80) or not (0 <= float(thumb_lift) <= 80):
        raise ValueError("tent and thumb_lift must be within 0..80 mm")
    if tent > 0 and palm != "down":
        raise ValueError("tent needs palm='down'")
    if forearm < 0 or not (0 <= arm_rise < 80):
        raise ValueError("forearm must be >= 0 and arm_rise within 0..80 degrees")
    curls = {f: float(curl.get(f, 0.0)) if isinstance(curl, dict) else float(curl) for f in _FINGERS}
    if any(not (0 <= c <= 1) for c in curls.values()):
        raise ValueError("curl must be within 0..1")
    ts = _hand_axes(side, palm)
    up = palm == "up"
    S = float(length)
    a = math.radians(angle)
    fx, fy = math.sin(a), -math.cos(a)          # fingers direction
    rx, ry = math.cos(a), math.sin(a)           # right of the fingers direction
    wx, wy = float(wrist[0]), float(wrist[1])

    def W(u, v):
        u, v = u * S * ts, v * S
        return (wx + u * rx + v * fx, wy + u * ry + v * fy)

    # ---- digit chains (local u, v, z): z is the axis height above the paper
    chains = {}
    knuckle_rise = []
    for fname, ((mu, mv), base, spr, lens, radii) in _FINGERS.items():
        c = curls[fname]
        ang = math.radians(base + spr * spread)
        du, dv = math.sin(ang), math.cos(ang)
        flex = [math.radians(x) for x in (4 + 62 * c, 8 + 92 * c, 5 + 58 * c)]
        if up:
            flex = [f + math.radians(3) for f in flex]
        pts = [(mu, mv, radii[0])]
        phi = 0.0
        for L, th in zip(lens, flex):
            phi += th
            u, v, z = pts[-1]
            dz = L * math.sin(phi)
            pts.append((u + du * L * math.cos(phi), v + dv * L * math.cos(phi), z + (dz if up else -dz)))
        z = np.array([p[2] for p in pts])
        r = np.array(radii)
        off = max(0.0, float(np.max(r - z)))
        z = z + off
        if not up:
            knuckle_rise.append(off)
        chains[fname] = [(p[0], p[1], zz) for p, zz in zip(pts, z)]
    rise = float(np.mean(knuckle_rise)) if knuckle_rise else 0.0
    # tented: the hand pivots up about its fingertip pads; height grows back toward the wrist
    tent_u = float(tent) / S          # local (unscaled) units, like the chain heights
    # the pad-contact changes fade in over the first few mm of tent, so a sweep through 0 is smooth
    tw = min(float(tent) / 5.0, 1.0)
    v_ref = float(np.mean([ch[-1][1] for ch in chains.values()]))
    if tent_u > 0:
        for fname, ch in chains.items():
            # stand the finger on its tip: lower a curled chain until the pad meets the paper
            r = _FINGERS[fname][4]
            drop = tw * (ch[-1][2] - r[3])
            vt = ch[-1][1]
            # height grows with distance from the tip either way, so a knuckle curled out past
            # the tip is raised with the hand rather than left on the paper
            chains[fname] = [(u, v, max(z - drop, ri) + tent_u * min(abs(vt - v) / vt, 1.0))
                             for (u, v, z), ri in zip(ch, r)]

    tang = math.radians(32 + 34 * thumb)
    tpts = [(22.0, 16.0, 11.0)]
    heading = tang
    for i, L in enumerate(_THUMB_LEN):
        if i:
            heading -= math.radians(10 + 34 * thumb_curl)
        u, v, z = tpts[-1]
        tpts.append((u + L * math.sin(heading), v + L * math.cos(heading), z + (2.5 * i if up else 0.0)))
    if tent_u > 0 or thumb_lift > 0:
        tl = float(thumb_lift) / S
        tpts = [(u, v, z + tent_u * min(abs(v_ref - v) / v_ref, 1.0) + tl * i / 3)
                for i, (u, v, z) in enumerate(tpts)]
    chains["thumb"] = tpts

    # ---- bounding box
    world_pts = [W(u, v) for ch in chains.values() for (u, v, _) in ch]
    world_pts += [W(0, -forearm), W(-40, 0), W(40, 0), W(-40, -forearm), W(40, -forearm)]
    box = plate.box_around(world_pts, pad_mm=40 * S)   # covers the widest radius (forearm end)
    joints = {k: [(*W(u, v), float(z * S)) for (u, v, z) in ch] for k, ch in chains.items()}
    joints["wrist"] = (wx, wy, float(tent))
    if box is None:   # entirely off the plate: empty, but its parts still exist
        names = ["palm", "thumb", "wrist", "forearm"] + [f"thumb.{p}" for p in ("metacarpal", "proximal", "distal")]
        names += [n for f in _FINGERS for n in [f] + [f"{f}.{p}" for p in _PHALANGES]]
        return ContactShape(plate, None, None, 0.0, 0.0, parts=_empty_parts(names), name=name,
                            pivot=(wx, wy), tremor=tremor, joints=joints)
    X, Y = plate.grid(box)
    U = _Union(X.shape)

    def lift_of(z, r):
        return max(z - press * r, 0.15) * S

    # ---- palm, thenar and hypothenar masses
    palm_poly = [(-27, 2), (-32, 26), (-36, 52), (-36, 72), (-31, 86), (-18, 97), (-1, 104),
                 (16, 103), (32, 96), (36, 80), (35, 62), (30, 34), (26, 2)]
    hollow = np.zeros(X.shape, F)
    # local coords of the grid, for the hollow of the palm
    gx, gy = X - wx, Y - wy
    lu = (gx * rx + gy * ry) / (S * ts)
    lv = (gx * fx + gy * fy) / S
    hollow = np.exp(-((lu - 3) / 21) ** 2 - ((lv - 58) / 27) ** 2).astype(F)
    knuck = np.clip((lv - 70) / 30, 0, 1).astype(F)
    # as for the fingers: height grows with distance from the pad line on either side (a fist
    # whose tips curl back under the palm still lifts the knuckle end of the palm)
    tilt = (float(tent) * np.clip(np.abs(v_ref - lv) / v_ref, 0, 1)).astype(F) if tent > 0 else 0.0
    palm_edge = (2.6 if not up else 3.6) + rise * 0.8 * knuck
    palm_gap = (0.4 + (7.0 if not up else 2.5) * hollow + rise * knuck) * S
    d = _polygon(X, Y, [W(u, v) for u, v in palm_poly])
    U.add(d, palm_edge * S + tilt, palm_gap + tilt, parts=("palm",))
    U.add(_ellipse(X, Y, W(26, 38), 14 * S, 28 * S, ang_deg=math.degrees(a) + ts * 24),
          2.4 * S + tilt, 0.5 * S + palm_gap * 0.3 + tilt, k=6 * S, parts=("palm",))
    U.add(_ellipse(X, Y, W(-24, 50), 14 * S, 37 * S, ang_deg=math.degrees(a) - ts * 5),
          2.4 * S + tilt, 0.5 * S + tilt, k=6 * S, parts=("palm",))

    # ---- wrist and forearm
    tan_rise = math.tan(math.radians(arm_rise))
    if forearm > 0:
        d, h = _capsule(X, Y, W(0, 8), W(-2, -forearm), 28.5 * S, 34 * S)
        dist = h * (forearm + 8) * S
        arm_lift = (11.0 * S + tan_rise * np.maximum(dist - 25 * S, 0)).astype(F)
        if tent > 0:   # the forearm carries on the tilt of the hand behind the wrist
            arm_lift = (arm_lift + tent * (1 + np.maximum(-lv, 0) / v_ref)).astype(F)
        U.add(d, arm_lift, arm_lift + 2 * S, k=8 * S, parts=("forearm",))
        d, _ = _capsule(X, Y, W(0, 12), W(0, -12), 27.5 * S, 28 * S)
        U.add(d, 6.0 * S + tilt, 4 * S + tilt, k=8 * S, parts=("wrist",))
        U.add(_ellipse(X, Y, W(-26.5, -6), 5.5 * S, 7 * S), 6.0 * S + tilt, 4 * S + tilt, k=4 * S,
              parts=("wrist",))

    # ---- thumb (metacarpal fused with the thenar mass)
    for i, ph in enumerate(("metacarpal", "proximal", "distal")):
        (u0, v0, z0), (u1, v1, z1) = tpts[i], tpts[i + 1]
        r0, r1 = _THUMB_R[i] * S, _THUMB_R[i + 1] * S
        if ph == "distal":
            r1 *= 0.92
        d, h = _capsule(X, Y, W(u0, v0), W(u1, v1), r0, r1)
        lf = lift_of(z0, _THUMB_R[i]) + (lift_of(z1, _THUMB_R[i + 1]) - lift_of(z0, _THUMB_R[i])) * h
        U.add(d, lf, lf * 0.6, k=(7 if i == 0 else 2.2) * S, parts=("thumb", f"thumb.{ph}"))
        if i < 2:   # joint knuckle
            U.add(_ellipse(X, Y, W(u1, v1), r1 * 1.04, r1 * 1.04), lift_of(z1, _THUMB_R[i + 1]),
                  k=1.5 * S, parts=("thumb",))

    # ---- fingers: three tapered phalanges, knuckle swellings, a pad at the tip
    for fname, (_, _, _, lens, radii) in _FINGERS.items():
        ch = chains[fname]
        for i, ph in enumerate(_PHALANGES):
            (u0, v0, z0), (u1, v1, z1) = ch[i], ch[i + 1]
            r0, r1 = radii[i] * S, radii[i + 1] * S
            if i == 2:
                r1 *= 0.94
            d, h = _capsule(X, Y, W(u0, v0), W(u1, v1), r0, r1)
            l0, l1 = lift_of(z0, radii[i]), lift_of(z1, radii[i + 1])
            if tent > 0 and i == 2:   # the flesh flattens smoothly onto the pad it stands on
                l1 = l1 + tw * (max(z1 - radii[3], 0.0) * S + 0.1 - l1)
            g0, g1 = max(z0 - radii[i], 0) * S + 0.2, max(z1 - radii[i + 1], 0) * S + 0.2
            U.add(d, l0 + (l1 - l0) * h, g0 + (g1 - g0) * h, k=(2.5 if i == 0 else 2.0) * S,
                  parts=(fname, f"{fname}.{ph}"))
            if i < 2:   # PIP / DIP swelling
                U.add(_ellipse(X, Y, W(u1, v1), r1 * 1.015, r1 * 1.015), l1, g1, k=2.5 * S,
                      parts=(fname, f"{fname}.{_PHALANGES[i + 1]}"))
        # finger pad: slightly fuller just short of the tip
        (u2, v2, _), (u3, v3, z3) = ch[2], ch[3]
        pu, pv = u2 + (u3 - u2) * 0.72, v2 + (v3 - v2) * 0.72
        # a tented hand bears its weight on the pads, which are pressed flat to the paper
        pad_lift = lift_of(z3, radii[3])
        if tent > 0:
            pad_lift = pad_lift + tw * (max(z3 - radii[3], 0.0) * S + 0.1 - pad_lift)
        U.add(_ellipse(X, Y, W(pu, pv), radii[3] * 1.04 * S, radii[3] * 1.04 * S),
              pad_lift, k=(3.0 + 2.0 * tw) * S, parts=(fname, f"{fname}.distal"))

    # ---- outline micro-irregularity: skin is not a vector curve
    ppm = plate.ppm
    wob = _noise(X.shape, 1.2 * ppm, _stable_seed(name, "wob")) * 0.06 * S
    d = U.d + wob
    cover = _coverage(d, ppm)
    inside = d < 0
    lift = _fill_outside(U.lift, inside)
    gap = _fill_outside(U.gap, inside)
    # contact pressure is never even: along the outline the flesh is pressed flat in some
    # places and rolls away from the paper in others, so edge softness wanders
    pressure = _noise(X.shape, 14 * ppm, _stable_seed(name, "press"))
    lift = (lift * np.clip(1 + 0.45 * pressure, 0.35, 2.0)).astype(F)
    # flesh passes a little light where it is thin: near the outline and in narrow digits
    depth = np.clip(-d, 0, None)
    radius = ndi.maximum_filter(depth, size=int(9 * S * ppm) | 1)
    radius = ndi.gaussian_filter(radius, 2 * ppm)
    thick = 2 * np.sqrt(np.clip(depth * (2 * radius - depth), 0, None))
    T = (0.30 * np.exp(-thick / (3.2 * S))).astype(F)
    parts = {k: np.minimum(_coverage(v, ppm), cover) for k, v in U.parts.items()}
    pivot = (wx, wy)
    if tent > 0:   # a tented hand sways about the pads it stands on
        tips = [W(ch[-1][0], ch[-1][1]) for f, ch in chains.items() if f != "thumb"]
        px, py = float(np.mean([t[0] for t in tips])), float(np.mean([t[1] for t in tips]))
        pivot = (wx + tw * (px - wx), wy + tw * (py - wy))
    return ContactShape(plate, box, cover, T, lift, gap, parts, name=name, pivot=pivot,
                        tremor=tremor, joints=joints)


# ----------------------------------------------------------------------------- lace

def _vesica(X, Y, c, length, width, ang_deg):
    """Pointed leaf (intersection of two circles), ``length`` tip to tip, ``width`` across."""
    ca, sa = math.cos(math.radians(ang_deg)), math.sin(math.radians(ang_deg))
    u = (X - c[0]) * ca + (Y - c[1]) * sa
    v = -(X - c[0]) * sa + (Y - c[1]) * ca
    R = (length ** 2 / 4 + width ** 2 / 4) / width
    off = R - width / 2
    return np.maximum(np.hypot(u, v - off) - R, np.hypot(u, v + off) - R).astype(F), u, v


def lace_strip(plate, start, end, width, *, wave=4.0, seed=0, name="lace"):
    """A strip of bobbin-style lace from ``start`` to ``end`` (mm), ``width`` mm wide.

    A torchon net ground of twisted thread pairs, five-petal flowers and single leaves worked in
    close cloth stitch (fine parallel threads), a wavy trail joining them, heavier outlining
    threads, a scalloped headside with picots and a straight footing. The lace rests loosely,
    rippling off the paper along its length (up to ``wave`` mm), most at the free scalloped edge.
    Parts: ``cloth`` (the solid motifs and trail) and ``ground`` (the net).
    """
    sx, sy = map(float, start)
    ex, ey = map(float, end)
    L = math.hypot(ex - sx, ey - sy)
    if L <= 0 or width <= 0:
        raise ValueError("lace_strip needs a positive length and width")
    ax, ay = (ex - sx) / L, (ey - sy) / L
    nx, ny = -ay, ax
    corners = [(sx - nx * 4, sy - ny * 4), (sx + nx * (width + 4), sy + ny * (width + 4)),
               (ex - nx * 4, ey - ny * 4), (ex + nx * (width + 4), ey + ny * (width + 4))]
    box = plate.box_around(corners, pad_mm=4)
    if box is None:
        return ContactShape(plate, None, None, 0.0, 0.0, parts=_empty_parts(["cloth", "ground"]), name=name)
    X, Y = plate.grid(box)
    ppm = plate.ppm
    rng = np.random.default_rng(seed)
    # handmade: every thread wanders a little from the pattern
    jit = 0.10
    s = (X - sx) * ax + (Y - sy) * ay + jit * _noise(X.shape, 1.2 * ppm, seed + 11)
    t = (X - sx) * nx + (Y - sy) * ny + jit * _noise(X.shape, 1.2 * ppm, seed + 12)
    t = t - 1.0 * np.sin(s / L * 2 * math.pi * 0.7 + rng.uniform(0, 6))   # it does not lie dead straight
    w = float(width)
    period = 0.92 * w
    thread = 0.075                                    # thread radius, mm
    k = s / period
    ls = (k - np.floor(k) - 0.5) * period            # coords within one repeat
    lt = t

    def line(dist, r=thread):
        return _coverage(dist - r, ppm)

    # headside: scallops with a picot at each point
    scallop = w * (0.90 + 0.06 * np.cos(2 * math.pi * k))
    pk = np.hypot(np.abs(ls) - period * 0.5, t - (w * 0.96 + 0.75))
    body = (t >= 0) & (t <= scallop)

    # --- motifs (signed distances, negative inside)
    fc = (0.0, 0.58 * w)                              # flower centre in repeat coords
    petals = []
    stripes = []
    for i in range(5):
        th = 2 * math.pi * i / 5 + 0.3
        c = (fc[0] + 0.15 * w * math.cos(th), fc[1] + 0.15 * w * math.sin(th))
        d, u, v = _vesica(ls, lt, c, 0.24 * w, 0.13 * w, math.degrees(th))
        d = np.maximum(d, -(np.hypot(ls - fc[0], lt - fc[1]) - 0.075 * w))   # leave the eye open
        petals.append(d)
        stripes.append((d, v))                        # cloth threads run along the petal
    leaves = []
    for (cu, cv, ang, ln) in ((-0.5 * period + 0.04 * w, 0.66 * w, 62, 0.25 * w),
                              (0.5 * period - 0.05 * w, 0.40 * w, -48, 0.21 * w)):
        d, u, v = _vesica(ls, lt, (cu, cv), ln, 0.085 * w, ang)
        leaves.append(d)
        stripes.append((np.maximum(d, -(np.abs(v) - 0.012 * w)), v))   # open vein down the middle
    # trail: a wavy band of cloth stitch along the strip below the flowers
    tc = 0.24 * w + 0.07 * w * np.sin(2 * math.pi * k + 0.6)
    trail = np.abs(lt - tc) - 0.028 * w
    motif = np.minimum.reduce(petals + leaves + [trail])
    # cloth stitch: fine parallel threads, a pair every ~0.6 mm
    weave = np.zeros(X.shape, F)
    for d, v in stripes:
        m = d < 0
        weave = np.where(m, 0.5 + 0.5 * np.cos(2 * math.pi * v / 0.6), weave)
    tm = trail < 0
    weave = np.where(tm, 0.5 + 0.5 * np.cos(2 * math.pi * (s * 0.5 + lt * 0.866) / 0.6), weave)
    cloth = (motif < 0) & body

    # --- torchon ground: two families of twisted pairs at 45 degrees with a twist at each crossing
    pitch = 1.75
    g1 = (s + t) / math.sqrt(2)
    g2 = (s - t) / math.sqrt(2)
    d1 = np.abs(g1 - pitch * np.round(g1 / pitch))
    d2 = np.abs(g2 - pitch * np.round(g2 / pitch))
    open_ground = body & (motif > 0.35)
    ground = np.maximum(line(np.minimum(d1, d2), thread * 1.15) * 0.72,
                        line(np.hypot(d1, d2), thread * 3.0) * 0.9) * open_ground

    # --- outlines: gimp around motifs, footing, headside, picots
    gimp = line(np.abs(motif), thread * 1.7) * body
    foot = np.maximum(line(np.abs(t)), line(np.abs(t - 2.2))) * (t > -0.5) * (t < 2.7)
    foot_cloth = (_coverage(np.abs(t - 1.1) - 1.0, ppm) * (0.55 + 0.3 * (0.5 + 0.5 * np.cos(2 * math.pi * s / 0.34))))
    head = line(np.abs(t - scallop), thread * 1.3) * (t > 0)
    picot = line(np.abs(pk - 0.6), thread) * (pk < 1.2) * (t > scallop - 0.3)

    att = np.maximum.reduce([
        ground,
        _coverage(motif, ppm) * body * np.where(tm, 0.56 + 0.3 * weave, 0.52 + 0.36 * weave),
        0.95 * gimp, 0.92 * foot, foot_cloth, 0.9 * head, 0.85 * picot,
    ]).astype(F)
    att = np.clip(att * (1 + 0.05 * _noise(X.shape, 0.25 * ppm, seed + 1)), 0, 1)   # cotton slubs
    s0 = (X - sx) * ax + (Y - sy) * ay
    att = (att * _coverage(np.maximum(-s0, s0 - L), ppm)).astype(F)    # cut ends at start/end
    cover = (att > 0.01).astype(F)
    T = np.where(cover > 0, 1 - att, 1).astype(F)
    # the lace lifts gently off the paper in long ripples, more at the free scalloped edge
    rip = 0.5 + 0.5 * np.sin(s / L * 2 * math.pi * 2.3 + rng.uniform(0, 6)) * \
        np.cos(s / L * 2 * math.pi * 0.9 + rng.uniform(0, 6))
    lift = (0.12 + wave * rip ** 2 * (0.35 + 0.65 * np.clip(t / w, 0, 1))).astype(F)
    parts = {"cloth": cloth.astype(F) * cover, "ground": (ground > 0.05).astype(F) * cover}
    return ContactShape(plate, box, cover, T, lift, lift * 0.8, parts, name=name)


# ----------------------------------------------------------------------------- key

def key(plate, center, angle=0.0, *, length=78.0, name="key", tilt=1.5):
    """A bit key: a three-lobed bow with a round hole, collar rings, a round shank and a
    stepped bit. ``center`` is the middle of the key in mm, ``angle`` the direction from bow to
    bit (degrees clockwise from the +x axis). The key rests on its bow and bit with the shank
    lifted by its own thickness; ``tilt`` mm raises the bit end a little further.
    Parts: ``bow``, ``shank``, ``bit``.
    """
    cx, cy = map(float, center)
    S = length / 78.0
    a = math.radians(angle)
    ux, uy = math.cos(a), math.sin(a)
    vx, vy = -uy, ux

    def W(p, q):
        return (cx + (p * ux + q * vx) * S, cy + (p * uy + q * vy) * S)

    box = plate.box_around([W(-46, -18), W(40, 18), W(-46, 18), W(40, -18)], pad_mm=6)
    if box is None:
        return ContactShape(plate, None, None, 0.0, 0.0, parts=_empty_parts(["bow", "shank", "bit"]), name=name)
    X, Y = plate.grid(box)
    U = _Union(X.shape)
    P = ((X - cx) * ux + (Y - cy) * uy) / S
    rise = (0.9 * np.clip((P + 40) / 75, 0, 1) * tilt).astype(F)
    # bow: three lobes around a round hole
    lobes = [_ellipse(X, Y, W(-31 + 7.5 * math.cos(t), 7.5 * math.sin(t)), 8.2 * S, 8.2 * S)
             for t in (0.0, 2.2, -2.2)]
    lobes.append(_ellipse(X, Y, W(-30, 0), 9.5 * S, 9.5 * S))
    bow = np.minimum.reduce(lobes)
    bow = np.maximum(bow, -_ellipse(X, Y, W(-30.5, 0), 4.6 * S, 4.6 * S))
    U.add(bow, 0.6 * S, parts=("bow",))
    d, _ = _capsule(X, Y, W(-20, 0), W(31, 0), 3.5 * S, 3.0 * S)
    U.add(d, 3.4 * S + rise, k=2.0 * S, parts=("shank",))
    for p0 in (-17.0, -13.8):
        d, _ = _capsule(X, Y, W(p0, -4.8), W(p0, 4.8), 1.2 * S, 1.2 * S)
        U.add(d, 3.2 * S + rise, k=0.9 * S, parts=("shank",))
    d, _ = _capsule(X, Y, W(31, 0), W(34, 0), 2.8 * S, 2.3 * S)
    U.add(d, 3.0 * S + rise, k=0.6 * S, parts=("shank",))
    # bit: one plate with a stepped edge, no separate pieces
    bit = _polygon(X, Y, [W(18.5, 1.5), W(31.5, 1.5), W(31.5, 9.5), W(28.5, 9.5), W(28.5, 12.5),
                          W(25.0, 12.5), W(25.0, 10.5), W(21.5, 10.5), W(21.5, 13.5), W(18.5, 13.5)])
    U.add(bit, 0.6 * S + rise, k=0.4 * S, parts=("bit",))
    d = U.d + _noise(X.shape, 0.5 * plate.ppm, 77) * 0.025    # worn, slightly pitted metal
    cover = _coverage(d, plate.ppm)
    lift = _fill_outside(U.lift, d < 0)
    parts = {k: np.minimum(_coverage(v, plate.ppm), cover) for k, v in U.parts.items()}
    return ContactShape(plate, box, cover, 0.0, lift, lift, parts, name=name)


# ----------------------------------------------------------------------------- folded sheet

def folded_sheet(plate, center, size, angle=0.0, *, fold=((0.52, 0.0), (1.0, 0.45)), crease=0.5,
                 transmittance=0.55, name="sheet", seed=0, flap_lift=10.0, torn="bottom"):
    """A thin translucent sheet (tracing or tissue paper) with one corner folded over.

    The sheet is ``size`` = (w, h) mm, centred on ``center`` and turned by ``angle`` degrees.
    ``fold`` gives two points on the sheet's edge as fractions of (w, h) from its top-left
    corner; the corner beyond that line is folded back over the sheet, so the flap and the sheet
    under it print as two layers. ``crease`` (0..1) adds one old, flattened crease across the
    middle. Each layer passes ``transmittance`` of the light, mottled by the paper's formation;
    the flap springs up off the paper away from the fold and the free edges curl a little.
    ``torn`` names one edge ("top", "bottom", "left", "right") that was torn rather than cut:
    it wanders, thins to a lighter fibrous fringe, and has loose fibres standing off it.
    Parts: ``sheet`` (the flat part) and ``flap``.
    """
    cx, cy = map(float, center)
    w, h = map(float, size)
    if w <= 0 or h <= 0 or not (0 < transmittance <= 1):
        raise ValueError("folded_sheet needs a positive size and transmittance within (0, 1]")
    a = math.radians(angle)
    ux, uy, vx, vy = math.cos(a), math.sin(a), -math.sin(a), math.cos(a)
    R = 0.5 * math.hypot(w, h)
    box = plate.box_around([(cx - R, cy - R), (cx + R, cy + R)], pad_mm=6 + flap_lift)
    if box is None:
        return ContactShape(plate, None, None, 0.0, 0.0, parts=_empty_parts(["sheet", "flap"]), name=name)
    X, Y = plate.grid(box)
    ppm = plate.ppm
    p = (X - cx) * ux + (Y - cy) * uy        # sheet coords, origin at the centre
    q = (X - cx) * vx + (Y - cy) * vy
    rag = _noise(X.shape, 0.3 * ppm, seed + 5) * 0.05
    rect = np.maximum(np.abs(p) - w / 2, np.abs(q) - h / 2)
    fringe = np.ones(X.shape, F)
    if torn is not None:
        if torn not in ("top", "bottom", "left", "right"):
            raise ValueError("torn must be None or one of top, bottom, left, right")
        rng = np.random.default_rng(seed + 61)
        run, depth = (p, q) if torn in ("top", "bottom") else (q, p)
        sgn = 1.0 if torn in ("bottom", "right") else -1.0
        half = (h if torn in ("top", "bottom") else w) / 2
        xs = np.linspace(-R, R, 512)
        tear = np.zeros_like(xs)
        for sig, amp in ((40, 1.6), (8, 0.7), (1.5, 0.25)):
            v = ndi.gaussian_filter1d(rng.standard_normal(xs.size), sig * 512 / (2 * R), mode="nearest")
            tear += amp * v / (v.std() + 1e-9)
        edge = half + np.interp(run, xs, tear) - 1.0
        dt = sgn * depth - edge                            # > 0 outside the torn edge
        streaks = _noise(X.shape, 0, seed + 62, aniso=(0.12 * ppm, 0.12 * ppm))
        loose = (dt > 0) & (dt < 0.9 + 0.6 * streaks) & (streaks > 1.3)
        tdist = np.where(loose, -0.01, dt)
        thin = np.clip(-dt / 1.6, 0, 1) ** 0.7
        fringe = np.where(loose, 0.35, 0.35 + 0.65 * thin).astype(F)
        other = np.maximum(np.abs(run) - (w / 2 if torn in ("top", "bottom") else h / 2),
                           -sgn * depth - half)
        rect = np.maximum(other, tdist)
    (f0x, f0y), (f1x, f1y) = fold
    A = np.array([(f0x - 0.5) * w, (f0y - 0.5) * h])
    B = np.array([(f1x - 0.5) * w, (f1y - 0.5) * h])
    dvec = (B - A) / (np.linalg.norm(B - A) + 1e-9)
    nvec = np.array([dvec[1], -dvec[0]])
    corner = np.array([w / 2 if (f0x + f1x) > 1 else -w / 2, -h / 2 if (f0y + f1y) < 1 else h / 2])
    if np.dot(corner - A, nvec) < 0:
        nvec = -nvec
    side = (p - A[0]) * nvec[0] + (q - A[1]) * nvec[1]        # > 0 on the folded-away corner
    flat = np.maximum(rect, side) + rag
    pr, qr = p - 2 * side * nvec[0], q - 2 * side * nvec[1]
    flap = np.maximum(np.maximum(np.abs(pr) - w / 2, np.abs(qr) - h / 2), side) + rag
    cov_flat = _coverage(flat, ppm)
    cov_flap = _coverage(flap, ppm)

    def formation(sd):
        return (_noise(X.shape, 0.5 * ppm, sd) * 0.55 + _noise(X.shape, 1.6 * ppm, sd + 1) * 0.45)
    a1 = (1 - transmittance) * (1 + 0.07 * formation(seed + 20))
    a2 = (1 - transmittance) * (1 + 0.07 * formation(seed + 30))
    # the fold is a tight rolled edge; the old crease is a faint line of broken fibres
    fold_line = np.exp(-(side / 0.35) ** 2) * cov_flap
    along = p * nvec[1] - q * nvec[0]
    old = np.exp(-((q - 0.03 * p) / 0.3) ** 2) * crease * cov_flat
    t1 = 1 - np.clip(a1 * cov_flat * fringe * (1 + 0.25 * old), 0, 1)
    t2 = 1 - np.clip(a2 * cov_flap + 0.3 * fold_line, 0, 1)
    cover = np.maximum(cov_flat, cov_flap)
    T = np.clip(np.where(cover > 1e-3, 1 - (1 - t1 * t2) / np.maximum(cover, 1e-3), 1), 0, 1).astype(F)
    # lift: the sheet lies close but cockles and its free edges curl; the flap springs up
    edge_in = np.clip(-rect, 0, None)
    curl = np.clip(0.6 + 0.8 * _noise(X.shape, 25 * ppm, seed + 9), 0, None)
    lift_flat = 0.2 + 0.6 * np.clip(_noise(X.shape, 9 * ppm, seed + 8), 0, None) + \
        2.5 * curl * np.exp(-edge_in / 5.0)
    flap_edge_in = np.clip(-np.maximum(np.abs(pr) - w / 2, np.abs(qr) - h / 2), 0, None)
    lift_flap = 0.4 + flap_lift * np.clip(-side / (0.5 * min(w, h)), 0, 1) ** 1.2 + \
        1.5 * np.exp(-flap_edge_in / 4.0)
    del along
    lift = np.where(cov_flap > 0.5, lift_flap, lift_flat).astype(F)
    lift = _fill_outside(lift, cover > 0.5)
    lift = ndi.gaussian_filter(lift, 1.0 * ppm).astype(F)
    parts = {"sheet": cov_flat, "flap": cov_flap}
    return ContactShape(plate, box, cover, T, lift, lift, parts, name=name)


# ----------------------------------------------------------------------------- any mask

def from_mask(plate, mask, transmittance=0.0, lift=0.3, *, name="mask", gap=None):
    """Wrap a plate-sized 2D mask (0..1) as a contact shape. ``transmittance`` and ``lift``
    may be scalars or plate-sized arrays."""
    mask = np.asarray(mask, F)
    if mask.shape != plate.shape:
        raise ValueError(f"mask must have the plate's shape {plate.shape}")
    box = (0, plate.H, 0, plate.W)
    return ContactShape(plate, box, mask, transmittance, lift, gap, {"all": mask}, name=name)

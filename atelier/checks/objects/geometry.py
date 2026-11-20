"""Mesh-building helpers shared by the object builders.

World metres, x right, y up, z away from the default eye, floor at y=0. Every helper
appends triangles to a `Parts` collector, which turns into one named `Mesh`. Triangles
are wound so that their normal points away from the solid (or toward an `outward`
hint), because `render_scene` lights a face by its winding normal.
"""
from dataclasses import dataclass, field

import numpy as np

from atelier.kit.scene_kit import lch
from atelier.hands.pastel import lab2rgb
from atelier.checks.objects.camera import Mesh


def color(L, C, h):
    """sRGB in [0,1] of a Lab colour given as lightness, chroma and hue in degrees."""
    return tuple(float(v) for v in np.clip(lab2rgb(lch(L, C, h)), 0, 1))


def unit(v):
    v = np.asarray(v, dtype=float)
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return v / np.maximum(n, 1e-12)


# ----------------------------------------------------------------------------- turning points
def turn_y(v, yaw):
    """Turn points about the vertical by yaw degrees; local +x goes toward +z as yaw grows."""
    c, s = np.cos(np.deg2rad(yaw)), np.sin(np.deg2rad(yaw))
    v = np.asarray(v, dtype=float)
    return np.stack([c * v[..., 0] - s * v[..., 2], v[..., 1], s * v[..., 0] + c * v[..., 2]], -1)


def turn_x(v, roll):
    """Turn points about the x axis by roll degrees."""
    c, s = np.cos(np.deg2rad(roll)), np.sin(np.deg2rad(roll))
    v = np.asarray(v, dtype=float)
    return np.stack([v[..., 0], c * v[..., 1] - s * v[..., 2], s * v[..., 1] + c * v[..., 2]], -1)


def place(pts, yaw=0.0, at=(0, 0, 0), roll=0.0, pitch=0.0):
    """Roll about local x, pitch about z, then yaw about y (degrees, yaw turns +x toward -z), then move."""
    p = np.asarray(pts, dtype=float)
    r, q, y = np.deg2rad([roll, pitch, yaw])
    Rx = np.array([[1, 0, 0], [0, np.cos(r), -np.sin(r)], [0, np.sin(r), np.cos(r)]])
    Rz = np.array([[np.cos(q), -np.sin(q), 0], [np.sin(q), np.cos(q), 0], [0, 0, 1]])
    Ry = np.array([[np.cos(y), 0, np.sin(y)], [0, 1, 0], [-np.sin(y), 0, np.cos(y)]])
    return p @ (Ry @ Rz @ Rx).T + np.asarray(at, dtype=float)


# ----------------------------------------------------------------------------- collecting triangles
@dataclass
class Parts:
    """Triangles, colours and stroke directions collected for one named Mesh."""

    vertices: list = field(default_factory=list)
    colors: list = field(default_factory=list)
    tangents: list = field(default_factory=list)

    def tri(self, a, b, c, col, tangent, outward=None):
        a, b, c = (np.asarray(p, dtype=float) for p in (a, b, c))
        n = np.cross(b - a, c - a)
        area = np.linalg.norm(n)
        if not np.isfinite(area) or area < 1e-12:
            return
        if outward is not None and n @ np.asarray(outward, dtype=float) < 0:
            b, c = c, b
        self.vertices.extend((a, b, c))
        self.colors.append(col)
        self.tangents.append(np.asarray(tangent, dtype=float))

    def poly(self, pts, col, tangent=None, outward=None):
        """A fan of triangles over a convex (or gently warped) polygon."""
        pts = [np.asarray(p, dtype=float) for p in pts]
        if tangent is None:
            edges = [pts[(i + 1) % len(pts)] - pts[i] for i in range(len(pts))]
            tangent = max(edges, key=lambda e: float(e @ e))
        if outward is None:
            outward = _newell(pts)
        for i in range(1, len(pts) - 1):
            self.tri(pts[0], pts[i], pts[i + 1], col, tangent, outward)

    def extend(self, other):
        self.vertices.extend(other.vertices)
        self.colors.extend(other.colors)
        self.tangents.extend(other.tangents)

    def __len__(self):
        return len(self.colors)

    def placed(self, yaw=0.0, at=(0, 0, 0), roll=0.0, pitch=0.0):
        """The same triangles turned and moved by `place` (a rotation keeps the winding)."""
        out = Parts(colors=list(self.colors))
        if self.vertices:
            out.vertices = list(place(np.array(self.vertices), yaw, at, roll, pitch))
            out.tangents = list(place(np.array(self.tangents), yaw, (0, 0, 0), roll, pitch))
        return out

    def mesh(self, name, size=2, firm=True):
        if not self.colors:
            raise ValueError(f"{name}: no triangles")
        v = np.array(self.vertices)
        t = np.arange(len(v)).reshape(-1, 3)
        return Mesh(name, v, t, np.array(self.colors), np.array(self.tangents), size, firm)


def _newell(pts):
    n = np.zeros(3)
    for i in range(len(pts)):
        n += np.cross(pts[i], pts[(i + 1) % len(pts)])
    return n


# ----------------------------------------------------------------------------- solids
def cuboid(parts, corners, col, tangent=None, skip=(), cols=None):
    """Six faces of a (possibly turned) box from its eight corners, ordered as
    x0y0z0, x1y0z0, x1y1z0, x0y1z0, x0y0z1, x1y0z1, x1y1z1, x0y1z1."""
    c = np.asarray(corners, dtype=float)
    mid = c.mean(0)
    faces = {"front": (0, 1, 2, 3), "back": (4, 5, 6, 7), "left": (0, 4, 7, 3),
             "right": (1, 5, 6, 2), "bottom": (0, 1, 5, 4), "top": (3, 2, 6, 7)}
    if tangent is None:
        spans = [c[1] - c[0], c[3] - c[0], c[4] - c[0]]
        tangent = max(spans, key=lambda e: float(e @ e))
    for name, idx in faces.items():
        if name in skip:
            continue
        q = c[list(idx)]
        fc = (cols or {}).get(name, col)
        parts.poly(q, fc, tangent, outward=q.mean(0) - mid)


def box_corners(lo, size, yaw=0.0, pivot=None):
    """Corners of an upright box with low corner `lo`, turned by yaw about a vertical through pivot."""
    lo, size = np.asarray(lo, dtype=float), np.asarray(size, dtype=float)
    hi = lo + size
    pv = lo + size / 2 if pivot is None else np.asarray(pivot, dtype=float)
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    c = np.array([(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0),
                  (x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)])
    return turn_y(c - pv, yaw) + pv


def beam(parts, a, b, wa, wb, col, up=False, caps=True):
    """A square-section stick from a to b, wa across and wb the other way.
    up=True stands the wa side upright (a rail on edge)."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    t = unit(b - a)
    if up:
        e1, e2 = frame(t, (0.0, 1.0, 0.0))
    else:
        ref = np.array([0.0, 1.0, 0.0]) if abs(t[1]) < 0.9 else np.array([0.0, 0.0, 1.0])
        e1 = unit(np.cross(t, ref))
        e2 = np.cross(t, e1)
    h1, h2 = 0.5 * wa * e1, 0.5 * wb * e2
    C = [-h1 - h2, h1 - h2, h1 + h2, -h1 + h2]
    centre = 0.5 * (a + b)
    for i in range(4):
        p, q = C[i], C[(i + 1) % 4]
        parts.poly([a + p, a + q, b + q, b + p], col, t, outward=p + q)
    if caps:
        parts.poly([a + p for p in C], col, e1, outward=a - centre)
        parts.poly([b + p for p in C], col, e1, outward=b - centre)


def frame(axis, ref=None):
    """Two unit vectors across `axis`, the first as near `ref` as the axis allows."""
    a = unit(axis)
    if ref is None:
        ref = (0.0, 0.0, -1.0) if abs(a[2]) < 0.9 else (1.0, 0.0, 0.0)
    e1 = np.asarray(ref, dtype=float) - (np.asarray(ref, dtype=float) @ a) * a
    if np.linalg.norm(e1) < 1e-9:
        e1 = np.cross(a, (1.0, 0.0, 0.0) if abs(a[0]) < 0.9 else (0.0, 1.0, 0.0))
    e1 = unit(e1)
    return e1, np.cross(a, e1)


def lathe(parts, base, axis, profile, cols, n=24, ref=None, top=None, bottom=None,
          inner=False, tangent="axis", radius_fn=None, span=(0.0, 2 * np.pi)):
    """A turned surface: profile = [(h, r), ...] along `axis` from `base`. cols = one colour or
    one per segment. top/bottom = colours of end discs. inner=True winds it to face the axis
    (the inside wall of a cup). radius_fn(theta) multiplies the radius (flutes on a cap).
    Returns the rings of points, (len(profile), n+1, 3)."""
    base, a = np.asarray(base, dtype=float), unit(axis)
    e1, e2 = frame(a, ref)
    prof = np.asarray(profile, dtype=float)
    segs = len(prof) - 1
    cols = [cols] * segs if np.ndim(cols[0]) == 0 else list(cols)
    closed = np.isclose(span[1] - span[0], 2 * np.pi)
    th = np.linspace(span[0], span[1], n + 1)
    k = np.ones_like(th) if radius_fn is None else np.asarray(radius_fn(th), dtype=float)
    radial = np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2
    rings = np.array([base + a * h + (r * k)[:, None] * radial for h, r in prof])
    sgn = -1.0 if inner else 1.0
    for i in range(segs):
        for j in range(n):
            q = [rings[i, j], rings[i, j + 1], rings[i + 1, j + 1], rings[i + 1, j]]
            mid = 0.25 * sum(q)
            out = sgn * (mid - (base + a * ((mid - base) @ a)))
            tg = a if tangent == "axis" else radial[j + 1] - radial[j]
            parts.poly(q, cols[i], tg, outward=out)
    if closed:
        for colr, i, s in ((top, segs, 1.0), (bottom, 0, -1.0)):
            if colr is not None and prof[i, 1] > 1e-6:
                ring = rings[i, :-1]
                c = base + a * prof[i, 0]
                for j in range(n):
                    parts.tri(c, ring[j], ring[(j + 1) % n], colr, e1, outward=s * a)
    return rings


def tube(parts, path, r, col, n=8, caps=False, tangent=None):
    """A round thing along a 3D path (a pole, a hook, a sleeve, a strap). r may vary per point."""
    path = np.asarray(path, dtype=float)
    rr = np.broadcast_to(np.asarray(r, dtype=float), (len(path),))
    th = np.linspace(0, 2 * np.pi, n + 1)
    rings = []
    prev = None
    for i in range(len(path)):
        t = unit(path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)])
        if prev is None:
            e1, e2 = frame(t)
        else:                                   # carry the previous frame along, so the tube does not twist
            e1 = unit(prev - (prev @ t) * t)
            e2 = np.cross(t, e1)
        prev = e1
        rings.append(path[i] + rr[i] * (np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2))
    for i in range(len(path) - 1):
        A, B = rings[i], rings[i + 1]
        tg = path[i + 1] - path[i] if tangent is None else tangent
        for j in range(n):
            q = [A[j], A[j + 1], B[j + 1], B[j]]
            mid = 0.25 * sum(q)
            parts.poly(q, col, tg, outward=mid - 0.5 * (path[i] + path[i + 1]))
    if caps:
        for i, s in ((0, -1.0), (len(path) - 1, 1.0)):
            t = unit(path[min(i + 1, len(path) - 1)] - path[max(i - 1, 0)])
            for j in range(n):
                parts.tri(path[i], rings[i][j], rings[i][j + 1], col, rings[i][j] - path[i], outward=s * t)
    return rings


def sheet(parts, grid, col, back, thickness=0.002, toward=None, tangent=None, cols=None):
    """Cloth as a grid of points (rows, cols, 3): a front face and, `thickness` behind it, a back
    face of colour `back` wound the other way, so either side reads lit from its own side.
    toward = a direction the front faces (the room); cols(i, j) may give a per-quad colour."""
    G = np.asarray(grid, dtype=float)
    rows, ncol = G.shape[:2]
    for i in range(rows - 1):
        for j in range(ncol - 1):
            q = [G[i, j], G[i, j + 1], G[i + 1, j + 1], G[i + 1, j]]
            nrm = _newell(q)
            if toward is not None and nrm @ np.asarray(toward, dtype=float) < 0:
                nrm = -nrm
            nrm = unit(nrm)
            tg = (G[i + 1, j] - G[i, j]) if tangent is None else tangent
            fc = col if cols is None else cols(i, j)
            parts.poly(q, fc, tg, outward=nrm)
            parts.poly([p - thickness * nrm for p in q], back, tg, outward=-nrm)

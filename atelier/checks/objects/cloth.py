"""Shared helpers for garments: two-faced cloth panels, vertex normals, sewing buttons and part names.

A garment panel is a grid of points (rows, cols, 3). Its right side is the side its own
orientation points to: the cross product of the column derivative and the row derivative.
`cloth` lays the right face into one Parts collector and the reverse face, a fraction of a
millimetre behind it, into another, so the right side and the inside are separate named meshes.
Turning a section inside out swaps the two faces; what shows is then decided by the geometry.
"""
from dataclasses import dataclass

import numpy as np

from atelier.checks.objects.geometry import frame, unit


@dataclass(frozen=True)
class PartNames:
    """Mesh names for one garment. No name is a prefix of another, so the palette tools (which
    match parts by prefix) can pick out one of them."""

    name: str

    @property
    def body(self):
        return self.name + "_body"

    @property
    def lining(self):
        return self.name + "_lining"

    @property
    def collar(self):
        return self.name + "_collar"

    @property
    def cuff(self):
        return self.name + "_cuff"

    @property
    def button(self):
        return self.name + "_button"

    @property
    def strap(self):
        return self.name + "_strap"

    def all(self):
        return (self.body, self.lining, self.collar, self.cuff, self.button, self.strap)


def grid_normals(grid, closed=False):
    """Unit vertex normals of a grid (rows, cols, 3): cross(d/dcol, d/drow). closed wraps the columns."""
    G = np.asarray(grid, dtype=float)
    if closed:
        dc = (np.roll(G, -1, axis=1) - np.roll(G, 1, axis=1)) / 2
    else:
        dc = np.gradient(G, axis=1)
    dr = np.gradient(G, axis=0)
    n = np.cross(dc, dr)
    bad = np.linalg.norm(n, axis=-1) < 1e-14
    if bad.any():                                    # a pinched row (a tube's tip): borrow a neighbour's normal
        n[bad] = np.cross(np.gradient(G, axis=1)[bad] + 1e-9, np.array([0.0, 0.0, 1.0]))
    return unit(n)


def orient(grid, outward, closed=False):
    """The grid, its columns reversed if need be, so that its right side faces `outward` (one
    direction, or one per point) on the whole."""
    G = np.asarray(grid, dtype=float)
    N = grid_normals(G, closed)
    out = np.broadcast_to(np.asarray(outward, dtype=float), G.shape)
    return G if float((N * out).sum()) >= 0 else G[:, ::-1]


def _quads(G, closed):
    rows, ncol = G.shape[:2]
    cmax = ncol if closed else ncol - 1
    for i in range(rows - 1):
        for j in range(cmax):
            k = (j + 1) % ncol
            yield i, j, (G[i, j], G[i, k], G[i + 1, k], G[i + 1, j])


def _face(parts, q, col, tangent, outward):
    a, b, c, d = q
    parts.tri(a, b, c, col, tangent, outward)
    parts.tri(a, c, d, col, tangent, outward)


def cloth(outer, inner, grid, col, back, *, thickness=.001, closed=False, inside_out=False, cols=None,
          back_cols=None, tangent=None):
    """A two-faced panel: the right face (colour col, or cols(i, j) per quad) into `outer` and
    the reverse face (back, or back_cols(i, j)), `thickness` behind it along the vertex normals,
    into `inner`. inside_out=True turns the panel: the reverse face goes outward (into `inner`
    still, so the inside stays its own part) and the right face faces in. Returns the vertex
    normals of the right side."""
    G = np.asarray(grid, dtype=float)
    N = grid_normals(G, closed)
    sgn = -1.0 if inside_out else 1.0
    R = G
    B = G - sgn * thickness * N
    for i, j, q in _quads(R, closed):
        k = (j + 1) % G.shape[1]
        n = sgn * (N[i, j] + N[i, k] + N[i + 1, k] + N[i + 1, j])
        tg = (G[i + 1, j] - G[i, j]) if tangent is None else tangent
        _face(outer, q, col if cols is None else cols(i, j), tg, n)
        qb = (B[i, j], B[i, k], B[i + 1, k], B[i + 1, j])
        _face(inner, qb, back if back_cols is None else back_cols(i, j), tg, -n)
    return N


def button(parts, centre, normal, col, *, r=.0055, h=.0024, holes=4, sink=.0008, hole_col=None, ref=None, n=20):
    """A sewing button sitting in the cloth: its underside `sink` below the surface point
    `centre`, a rounded rim, a shallow dished face and `holes` thread holes (small dark discs on
    the face). Returns the button's top centre."""
    c = np.asarray(centre, dtype=float)
    a = unit(normal)
    e1, e2 = frame(a, ref)
    hole_col = tuple(.45 * v for v in col) if hole_col is None else hole_col
    base = c - a * sink
    th = np.linspace(0, 2 * np.pi, n + 1)
    radial = np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2
    # profile from the underside out to the rim and up over it into the dish: (height, radius)
    prof = [(0.0, .78 * r), (.25 * h, .97 * r), (.6 * h, r), (.9 * h, .93 * r), (h, .8 * r),
            (.82 * h, .62 * r), (.74 * h, .0)]
    rings = [base + a * hh + rr * radial for hh, rr in prof]
    shade = [col, col, col, col, tuple(min(1.0, 1.06 * v) for v in col), col]
    for i in range(len(rings) - 1):
        A, B = rings[i], rings[i + 1]
        for j in range(n):
            q = (A[j], A[j + 1], B[j + 1], B[j])
            mid = .25 * sum(q)
            axis_pt = base + a * ((mid - base) @ a)
            out = mid - axis_pt
            if i >= 4:                                # the dish faces up, toward the axis
                out = a * 1.0 + .3 * unit(-(mid - axis_pt))
            _face(parts, q, shade[i], radial[j], out)
    top = base + a * .74 * h
    if holes:
        hr = .11 * r
        # the dish rises from .74 h at the centre to .82 h at .62 r: sit each hole on it, just proud
        lift = (.74 + .08 * (.3 + .11) / .62) * h + 4e-5
        for k in range(holes):
            ang = np.pi / 4 + 2 * np.pi * k / holes
            hc = base + a * lift + .3 * r * (np.cos(ang) * e1 + np.sin(ang) * e2)
            pts = [hc + hr * (np.cos(t) * e1 + np.sin(t) * e2) for t in np.linspace(0, 2 * np.pi, 9)[:-1]]
            for m in range(len(pts)):
                parts.tri(hc, pts[m], pts[(m + 1) % len(pts)], hole_col, e1, a)
    return top


def smoothstep(e0, e1, x):
    t = np.clip((np.asarray(x, dtype=float) - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def ridges(u, centres, widths, amps, sharp=1.6):
    """A sum of soft ridges across u: each is a raised cosine of its width, sharpened so the crest
    is narrower than the valley (cloth folds are round on top and open below)."""
    u = np.asarray(u, dtype=float)
    out = np.zeros_like(u)
    for c, w, a in zip(centres, widths, amps):
        x = np.clip((u - c) / w, -1, 1)
        out = out + a * ((.5 + .5 * np.cos(np.pi * x)) ** sharp)
    return out

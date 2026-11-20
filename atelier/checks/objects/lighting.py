"""Point lights (lamps) for the object kit: inverse-square falloff, a soft radius and cast shadows.

A `Lamp` is a small round source at a world position. It lights a surface point p with normal n by

    E = power / (d**2 + radius**2) * max(0, n . l) * visible

where d is the distance from p to the lamp, l the unit direction from p to the lamp, and
`visible` the fraction of the lamp's sample points that p can see (1 when shadows are off).
E = 1 is the strength of `render_scene`'s directional key light on a face turned straight
toward it, so `power` reads as "how far away, in metres squared, the lamp matches the key light".
The soft radius keeps E finite at the lamp and spreads its shadows into a penumbra.

Shadows are ray tests against the scene's own opaque triangles (the same ones the depth buffer
uses), from each surface point to `samples` fixed points on the lamp's sphere. The tests are culled
per cube face as seen from the lamp: straight segments from the lamp project to straight lines on
a cube face, so a triangle's projected corners bound every segment that can cross it. Everything is
deterministic: the sample points are a fixed spiral, and no random generator is used.
"""
from dataclasses import dataclass

import numpy as np

from atelier.checks.objects.camera import _linear, _triangle_depth, _vector3


@dataclass(frozen=True)
class Lamp:
    """A round light at `position` (metres). color: sRGB tint of the light (white by default);
    power: E at one metre, in key-light units; radius: soft radius in metres (falloff and
    penumbra); shadows: cast shadows; samples: points on the lamp sampled for soft shadows
    (1 = a hard shadow from its centre); ignore: mesh names that throw no shadow from this lamp
    (a shade around its own bulb, for instance)."""

    position: tuple
    color: tuple = (1.0, 1.0, 1.0)
    power: float = 1.0
    radius: float = .05
    shadows: bool = True
    samples: int = 4
    ignore: tuple = ()

    def __post_init__(self):
        object.__setattr__(self, "position", tuple(_vector3(self.position, "lamp position")))
        col = _vector3(self.color, "lamp color")
        if not np.all((col >= 0) & (col <= 1)):
            raise ValueError("lamp color must be sRGB in [0,1]")
        object.__setattr__(self, "color", tuple(col))
        if not (np.isfinite(self.power) and self.power >= 0 and np.isfinite(self.radius) and self.radius >= 0):
            raise ValueError("lamp power and radius must be finite and not negative")
        if isinstance(self.samples, bool) or not isinstance(self.samples, int) or self.samples < 1:
            raise ValueError("lamp samples must be a positive integer")
        object.__setattr__(self, "ignore", tuple(self.ignore))

    def direction_from(self, point):
        """Unit direction from a world point toward the lamp (for a builder's `light=`)."""
        d = np.asarray(self.position) - np.asarray(point, dtype=float)
        return d / max(np.linalg.norm(d), 1e-12)

    def sample_points(self):
        """The fixed points on the lamp used for soft shadows: its centre when samples == 1 or
        radius == 0, otherwise a Fibonacci spiral over the sphere of `radius`."""
        c = np.asarray(self.position, dtype=float)
        if self.samples == 1 or self.radius == 0:
            return c[None]
        k = np.arange(self.samples) + .5
        y = 1 - 2 * k / self.samples
        ring = np.sqrt(np.maximum(0, 1 - y * y))
        th = np.pi * (3 - np.sqrt(5)) * k
        return c + self.radius * np.stack([ring * np.cos(th), y, ring * np.sin(th)], -1)


def falloff(lamp, points):
    """power / (d^2 + radius^2) at world points, before the angle and shadow terms."""
    d = np.asarray(points, dtype=float) - np.asarray(lamp.position)
    return lamp.power / (np.einsum("...i,...i->...", d, d) + lamp.radius ** 2)


def occluded(points, target, triangles, *, lift=1e-5):
    """Boolean per point: does any triangle cross the segment from the point to `target`?

    The segment's first `lift` metres are skipped so a surface does not shadow itself."""
    points = np.asarray(points, dtype=float)
    target = np.asarray(target, dtype=float)
    out = np.zeros(len(points), bool)
    if not len(points) or not len(triangles):
        return out
    v = points - target                         # from the lamp to the point
    dist = np.linalg.norm(v, axis=1)
    axis = np.argmax(np.abs(v), axis=1)
    sign = np.sign(v[np.arange(len(v)), axis])
    face = axis * 2 + (sign < 0)
    rel = triangles - target                    # (T, 3, 3)
    centre = rel.mean(1)
    reach = np.linalg.norm(centre, axis=1) - np.linalg.norm(rel - centre[:, None], axis=2).max(1)
    for f in range(6):
        idx = np.flatnonzero(face == f)
        if not idx.size:
            continue
        a, s = f // 2, (1.0 if f % 2 == 0 else -1.0)
        o1, o2 = [k for k in range(3) if k != a]
        major = s * v[idx, a]
        pu, pw = v[idx, o1] / major, v[idx, o2] / major
        order = np.argsort(pu, kind="stable")
        idx, pu, pw = idx[order], pu[order], pw[order]
        pd = dist[idx]
        tmaj = s * rel[:, :, a]                 # (T, 3)
        front = (tmaj > 1e-12).all(1)
        some = (tmaj > 1e-12).any(1)
        for t in np.flatnonzero(some):
            if front[t]:
                tu, tw = rel[t, :, o1] / tmaj[t], rel[t, :, o2] / tmaj[t]
                lo = np.searchsorted(pu, tu.min() - 1e-9, "left")
                hi = np.searchsorted(pu, tu.max() + 1e-9, "right")
                if hi <= lo:
                    continue
                sl = np.arange(lo, hi)
                sl = sl[(pw[sl] >= tw.min() - 1e-9) & (pw[sl] <= tw.max() + 1e-9)]
            else:                               # straddles the lamp's plane: test the whole face
                sl = np.arange(len(idx))
            if not sl.size:
                continue
            sl = sl[pd[sl] > reach[t] - 1e-9]
            sl = sl[~out[idx[sl]]]
            if not sl.size:
                continue
            p = points[idx[sl]]
            seg = target - p
            length = np.maximum(pd[sl], 1e-12)
            hit = _triangle_depth(p, seg, triangles[t], 0.0)
            out[idx[sl]] = (hit > lift / length) & (hit < 1 - lift / length)
    return out


def visibility(lamp, points, triangles):
    """Fraction of the lamp's sample points each world point can see (1 without shadows)."""
    points = np.asarray(points, dtype=float)
    if not lamp.shadows or not len(triangles) or not len(points):
        return np.ones(len(points))
    seen = np.zeros(len(points))
    for s in lamp.sample_points():
        seen += ~occluded(points, s, triangles)
    return seen / len(lamp.sample_points())


def irradiance(lamp, points, normals, triangles=None):
    """Light from one lamp on world points with unit normals, in key-light units (no colour)."""
    points = np.asarray(points, dtype=float)
    to = np.asarray(lamp.position) - points
    d = np.maximum(np.linalg.norm(to, axis=1, keepdims=True), 1e-12)
    facing = np.clip(np.einsum("ij,ij->i", np.asarray(normals, dtype=float), to / d), 0, 1)
    e = falloff(lamp, points) * facing
    lit = e > 0
    if triangles is not None and lit.any():
        e[lit] *= visibility(lamp, points[lit], triangles)
    return e


def shade_lamps(lamps, points, normals, meshes, *, unit=.68):
    """Linear-RGB light factor added by lamps at surface points: unit * E * lamp colour, where
    unit = .68 is the key light's full diffuse strength in render_scene.

    meshes give the opaque geometry; a lamp ignores the meshes named in its `ignore`."""
    out = np.zeros((len(points), 3))
    for lamp in lamps:
        casters = [m for m in meshes if m.name not in lamp.ignore]
        tris = np.concatenate([m.vertices[m.triangles] for m in casters]) if casters else np.empty((0, 3, 3))
        e = irradiance(lamp, points, normals, tris)
        out += unit * e[:, None] * _linear(np.asarray(lamp.color))
    return out

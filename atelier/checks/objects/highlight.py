"""Light-driven highlight paths: the one primitive for a rim, an edge or the length of a bottle.

A highlight is not a mark laid on a thing. It is a curve on the thing's surface (the rim of a
glass, a line down a bottle) with the surface normal at each point. Its strength at each point
comes from the same light `render_scene` uses: how near the normal is to the half-way vector
between the light and the eye, faded to nothing where the surface turns from the light. Where it
is strong enough (above `threshold` and above 0.3 of the path's own peak) it is drawn as one to
four broken streaks along the projected curve:

- streak lengths and gaps are drawn at random from wide ranges, so no two are alike and they are
  never evenly spaced; no streak is shorter than about a dozen of its half-widths;
- each streak goes thin, thick, thin. The end nearer the brightest point is crisp (cut square
  across the path at about half width and full opacity); the other end is a lost edge, tapering
  to nothing at low opacity;
- width and opacity follow the light's strength and a slow wobble along the streak.

Streaks go into the Scene as regions, never as dabs: the Lab field is mixed toward the highlight
colour by coverage, and the solid core takes its own ID, stroke size 3 and a stroke direction
along the curve, so a medium lays small strokes along it and nothing from the thing beneath
paints over it. Points that the depth buffer shows are hidden, or that lie in a cast shadow, give
no light.
"""
from dataclasses import dataclass

import numpy as np

from atelier.hands.pastel import rgb2lab
from atelier.checks.objects.camera import _shadowed, _unit, _vector3


@dataclass
class HighlightPath:
    """A curve on a surface that may catch the light.

    points, normals: (n, 3) along the curve, in order; width: widest streak in metres;
    color: sRGB of the light at full strength; shine: how tightly the light gathers;
    gain: optional (n,) multiplier (a matte label on a glossy bottle); seed: the streak layout.
    """

    name: str
    points: np.ndarray
    normals: np.ndarray
    color: tuple = (1.0, .97, .9)
    width: float = .002
    shine: float = 30.0
    gain: np.ndarray | None = None
    seed: int = 0
    threshold: float = .1

    def __post_init__(self):
        self.points = np.array(self.points, dtype=float)
        self.normals = np.array(self.normals, dtype=float)
        if (self.points.ndim != 2 or self.points.shape[1] != 3 or len(self.points) < 2
                or self.normals.shape != self.points.shape
                or not np.isfinite(self.points).all() or not np.isfinite(self.normals).all()):
            raise ValueError("a highlight path needs two or more finite points with one normal each")
        self.normals = self.normals / np.maximum(np.linalg.norm(self.normals, axis=1, keepdims=True), 1e-12)
        if not (np.isfinite(self.width) and self.width > 0 and np.isfinite(self.shine) and self.shine > 0):
            raise ValueError("width and shine must be positive")
        if self.gain is not None:
            self.gain = np.broadcast_to(np.asarray(self.gain, dtype=float), (len(self.points),)).copy()


def _sstep(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def strength(path, eye, light):
    """Per-point light on the path in 0..1: specular toward the eye, zero on the shadow side."""
    L = _unit(_vector3(light, "light"), "light")
    V = np.asarray(eye, dtype=float) - path.points
    V = V / np.linalg.norm(V, axis=1, keepdims=True)
    H = V + L
    H = H / np.maximum(np.linalg.norm(H, axis=1, keepdims=True), 1e-12)
    n = path.normals
    facing = n @ L
    spec = np.clip(np.einsum("ij,ij->i", n, H), 0, 1) ** path.shine
    s = spec * _sstep(facing, 0.0, 0.25) * (facing > 0)
    if path.gain is not None:
        s = s * path.gain
    return s


def strength_toward(path, eye, L):
    """As `strength`, with a per-point unit light direction L (n, 3), for a lamp."""
    V = np.asarray(eye, dtype=float) - path.points
    V = V / np.linalg.norm(V, axis=1, keepdims=True)
    H = V + L
    H = H / np.maximum(np.linalg.norm(H, axis=1, keepdims=True), 1e-12)
    n = path.normals
    facing = np.einsum("ij,ij->i", n, L)
    spec = np.clip(np.einsum("ij,ij->i", n, H), 0, 1) ** path.shine
    s = spec * _sstep(facing, 0.0, 0.25) * (facing > 0)
    if path.gain is not None:
        s = s * path.gain
    return s


def _lamp_strength(path, eye, lamps, casters):
    """Highlight strength from lamps: each lamp's specular term times min(1, its falloff) times
    the fraction of the lamp the point sees. casters = {lamp index: opaque triangles}."""
    from atelier.checks.objects.lighting import falloff, visibility
    total = np.zeros(len(path.points))
    for k, lamp in enumerate(lamps):
        to = np.asarray(lamp.position) - path.points
        L = to / np.maximum(np.linalg.norm(to, axis=1, keepdims=True), 1e-12)
        from atelier.checks.objects.camera import _linear
        lum = float(_linear(np.asarray(lamp.color)) @ np.array([.2126, .7152, .0722]))
        s = strength_toward(path, eye, L) * np.minimum(1.0, lum * falloff(lamp, path.points))
        lit = np.flatnonzero(s > 0)
        tris = casters.get(k) if casters else None
        if lit.size and tris is not None and len(tris):
            s[lit] *= visibility(lamp, path.points[lit] + path.normals[lit] * 2e-4, tris)
        total += s
    return total


@dataclass
class Streak:
    """One broken piece of a highlight, in picture space: xy (k, 2), half-widths and opacities."""

    xy: np.ndarray
    half: np.ndarray
    alpha: np.ndarray
    crisp_first: bool


def _resample(xy, values, spacing=.6):
    """Points along a picture-space polyline every `spacing` pixels, with values interpolated."""
    seg = np.linalg.norm(np.diff(xy, axis=0), axis=1)
    s = np.r_[0, np.cumsum(seg)]
    if s[-1] < spacing:
        return xy[:1], values[:1], s[:1]
    t = np.arange(0, s[-1], spacing)
    out = np.stack([np.interp(t, s, xy[:, i]) for i in range(2)], -1)
    return out, np.interp(t, s, values), t


def layout(xy, light, width_px, rng, threshold=.1):
    """Break the lit stretches of a projected path into streaks.

    xy: (n, 2) picture points; light: (n,) strength in 0..1 (zero where hidden);
    width_px: (n,) widest half-width in pixels at each point. Returns a list of Streaks.
    """
    pts, lit, s = _resample(xy, light)
    wpx = _resample(xy, width_px)[1]
    on = lit > max(threshold, .3 * float(lit.max(initial=0)))
    streaks = []
    i, n = 0, len(lit)
    while i < n:
        if not on[i]:
            i += 1
            continue
        j = i
        while j < n and on[j]:
            j += 1
        run = s[j - 1] - s[i]
        if run >= 1.5:
            streaks.extend(_break_run(pts[i:j], lit[i:j], wpx[i:j], s[i:j] - s[i], rng))
        i = j
    return streaks


def _break_run(pts, lit, wpx, s, rng):
    """Cut one lit stretch into one to four streaks of unlike length with irregular gaps.
    A piece is never shorter than about a dozen of its half-widths, so none reads as a dot."""
    total = s[-1]
    hw = max(float(np.median(wpx)), .5)
    most = int(np.clip(total / (12 * hw), 1, 4))
    k = int(rng.integers(1, most + 1))
    lengths = rng.uniform(.45, 1.55, k)
    gaps = rng.uniform(.12, .55, k - 1) * lengths.mean()
    lead = rng.uniform(0, .1)
    used = rng.uniform(.82, .97) - lead
    scale = used * total / (lengths.sum() + gaps.sum())
    lengths, gaps = lengths * scale, gaps * scale
    out, start = [], lead * total
    for i in range(k):
        k0, k1 = np.searchsorted(s, start), np.searchsorted(s, start + lengths[i])
        k1 = min(max(k1, k0 + 2), len(s))
        if k1 - k0 >= 2:
            out.append(_streak(pts[k0:k1], lit[k0:k1], wpx[k0:k1], rng))
        start += lengths[i] + (gaps[i] if i < k - 1 else 0)
    return out


def _streak(pts, lit, wpx, rng):
    k = len(pts)
    peak = int(np.argmax(lit))
    crisp_first = peak <= (k - 1) / 2
    t = np.linspace(0, 1, k) if crisp_first else np.linspace(1, 0, k)
    # thin (but cut, not rounded) at the crisp end, thick a quarter of the way, thin and lost at the far end
    body = (.55 + .45 * _sstep(t, 0, .2)) * (1 - .9 * _sstep(t, .3, 1.0))
    wobble = 1 + .2 * np.sin(2 * np.pi * (rng.uniform(.6, 1.6) * t + rng.uniform(0, 1)))
    rel = np.clip(lit / max(lit.max(), 1e-9), 0, 1)
    half = wpx * body * wobble * (.5 + .5 * rel)
    alpha = np.clip(lit * 1.4, 0, .96) * (1 - .8 * _sstep(t, .45, 1.0))
    return Streak(pts, np.maximum(half, .3), alpha, crisp_first)


def coverage(streak, shape):
    """Coverage in 0..1 of one streak over a window; returns (window slices, coverage, angle)."""
    H, W = shape
    pad = float(streak.half.max()) + 2
    x0, y0 = np.floor(streak.xy.min(0) - pad).astype(int)
    x1, y1 = np.ceil(streak.xy.max(0) + pad).astype(int) + 1
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
    if x1 <= x0 or y1 <= y0 or len(streak.xy) < 2:
        return None
    yy, xx = np.mgrid[y0:y1, x0:x1]
    p = np.stack([xx.ravel() + 0.0, yy.ravel() + 0.0], -1)
    a, b = streak.xy[:-1], streak.xy[1:]
    d = b - a
    dd = np.maximum((d * d).sum(1), 1e-12)
    u = np.clip(((p[:, None, :] - a[None]) * d[None]).sum(-1) / dd[None], 0, 1)
    near = a[None] + u[..., None] * d[None]
    dist = np.linalg.norm(p[:, None, :] - near, axis=-1)
    half = streak.half[:-1][None] * (1 - u) + streak.half[1:][None] * u
    alpha = streak.alpha[:-1][None] * (1 - u) + streak.alpha[1:][None] * u
    cov_seg = np.clip(half - dist + .5, 0, 1) * alpha
    best = cov_seg.argmax(1)
    cov = cov_seg[np.arange(len(p)), best]
    # the ends are cut square across the path, not rounded: nothing past the first or last point
    k = min(len(streak.xy) - 1, 4)
    t0 = streak.xy[k] - streak.xy[0]
    t1 = streak.xy[-1] - streak.xy[-1 - k]
    t0, t1 = t0 / max(np.linalg.norm(t0), 1e-12), t1 / max(np.linalg.norm(t1), 1e-12)
    cov = cov * np.clip((p - streak.xy[0]) @ t0 + .5, 0, 1) * np.clip((streak.xy[-1] - p) @ t1 + .5, 0, 1)
    ang = np.arctan2(d[best, 1], d[best, 0])
    return np.s_[y0:y1, x0:x1], cov.reshape(yy.shape), ang.reshape(yy.shape)


def paint(scene, paths, light, triangles=None, *, core=.35, size=3, lamps=(), key=1.0, casters=None):
    """Draw highlight paths into a Scene made by render_scene. Returns {name: list of Streaks}.

    triangles = the opaque triangles (for cast shadows on the path); scene.projection gives
    the camera and the depth buffer that hides points behind nearer things. With lamps
    (atelier.checks.objects.lighting.Lamp), the path also catches each lamp's light; key scales the
    directional light's share, and casters = {lamp index: triangles} gives each lamp's shadows.
    """
    camera, depth = scene.projection.camera, scene.projection.depth
    H, W = depth.shape
    out = {}
    lamps = tuple(lamps)
    for path in paths:
        light_on = strength(path, camera.eye, light)
        xy, z = camera.project(path.points, W, H)
        ok = np.isfinite(xy).all(1)
        if not ok.any():
            out[path.name] = []
            continue
        first = int(np.argmax(ok))
        for i in range(len(xy)):              # a point behind the eye stands in place, unlit
            if not ok[i]:
                xy[i] = xy[i - 1] if i > first else xy[first]
        px = np.clip(np.round(np.nan_to_num(xy[:, 0])).astype(int), 0, W - 1)
        py = np.clip(np.round(np.nan_to_num(xy[:, 1])).astype(int), 0, H - 1)
        inside = ok & (xy[:, 0] >= -.5) & (xy[:, 0] < W - .5) & (xy[:, 1] >= -.5) & (xy[:, 1] < H - .5)
        tol = .004 + .004 * np.nan_to_num(z)
        seen = inside & (z <= depth[py, px] + tol)
        light_on = np.where(seen, light_on, 0.0)
        if triangles is not None and len(triangles) and (light_on > 0).any():
            lit_idx = np.flatnonzero(light_on > 0)
            L = _unit(_vector3(light, "light"), "light")
            lifted = path.points[lit_idx] + path.normals[lit_idx] * 2e-4
            light_on[lit_idx[_shadowed(lifted, L, triangles)]] = 0.0
        if lamps or key != 1.0:
            light_on = key * light_on
            if lamps:
                lamp_on = _lamp_strength(path, camera.eye, lamps, casters)
                light_on = np.clip(light_on + np.where(seen, lamp_on, 0.0), 0, 1)
        focal = H / (2 * np.tan(np.deg2rad(camera.vfov) / 2))
        width_px = .5 * path.width * focal / np.maximum(np.nan_to_num(z, nan=1.0), camera.near)
        rng = np.random.default_rng(path.seed)
        streaks = layout(np.nan_to_num(xy), light_on, width_px, rng, path.threshold)
        target = rgb2lab(np.asarray(path.color, dtype=float))
        scene.nid += 1
        nid = scene.nid
        drawn = False
        for st in streaks:
            got = coverage(st, (H, W))
            if got is None:
                continue
            win, cov, ang = got
            # Clip the whole streak, including its width and the gaps between authored
            # points, against opaque geometry. Point visibility alone misses thin occluders.
            yy, xx = np.nonzero(cov)
            pixels = np.stack([xx + win[1].start, yy + win[0].start], -1)
            a, d = xy[:-1], np.diff(xy, axis=0)
            u = np.clip(((pixels[:, None] - a) * d).sum(-1)
                        / np.maximum((d * d).sum(-1), 1e-12), 0, 1)
            distance = ((pixels[:, None] - (a + u[..., None] * d)) ** 2).sum(-1)
            distance[:, ~(ok[:-1] & ok[1:])] = np.inf
            nearest = distance.argmin(1)
            t = u[np.arange(len(pixels)), nearest]
            # Reciprocal depth is linear along the projected segment.
            safe_z = np.maximum(z, camera.near)
            pixel_z = 1 / ((1 - t) / safe_z[nearest] + t / safe_z[nearest + 1])
            cov[yy, xx] *= (np.isfinite(distance[np.arange(len(pixels)), nearest])
                           & (pixel_z <= depth[win][yy, xx] + .004 + .004 * pixel_z))
            want = scene.want[win]
            want += cov[..., None] * (target - want)
            solid = cov > core
            if solid.any():
                drawn = True
                scene.ids[win][solid] = nid
                scene.form[win][solid] = ang[solid]
                scene.hatch[win][solid] = ang[solid]
                scene.size[win][solid] = size
                scene.firm[win][solid] = False
        if drawn and hasattr(scene, "parts"):
            scene.parts[path.name] = nid
        out[path.name] = streaks
    return out

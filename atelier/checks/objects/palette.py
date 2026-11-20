"""A neutral palette preset, a neutral grade, and a hue lock for one accent.

`NEUTRAL` is a ladder of true greys from black to white (Lab a = b = 0: no warm or cool cast)
with one slot for an accent colour. `neutralize(items, palette, accent=...)` recolours an object
kit scene's meshes onto that ladder by value, and gives the one accent part the accent colour.
`grade_neutral(scene, keep=...)` takes the chroma out of a rendered Scene everywhere except the
kept parts, which removes a cast left by a tinted light, a painted patch or a highlight.

`lock_hue(scene, part)` holds a part's hue fixed and its chroma up after shading and grading.
Shading in linear RGB and a tinted lamp both pull a saturated red toward orange and grey in the
shadows, which reads as brown; the lock puts every pixel of the part back on the part's own
hue at no less than `keep` of its own chroma (within the sRGB gamut at that lightness).
"""
from dataclasses import dataclass, field, replace

import numpy as np

from atelier.hands.pastel import lab2rgb, rgb2lab
from atelier.checks.objects.camera import Mesh
from atelier.checks.objects.kit import Item


def grey(L):
    """sRGB of a true grey of Lab lightness L."""
    return tuple(float(v) for v in np.clip(lab2rgb(np.array([float(L), 0.0, 0.0])), 0, 1))


@dataclass(frozen=True)
class Palette:
    """Named greys (sRGB) and at most one accent colour (sRGB or None)."""

    greys: dict = field(default_factory=dict)
    accent: tuple | None = None
    lo: float = 10.0               # darkest lightness a recoloured mesh may take
    hi: float = 94.0               # lightest

    def __getitem__(self, name):
        return self.greys[name]

    def with_accent(self, rgb):
        """The same palette with its one accent set (or cleared with None)."""
        return replace(self, accent=None if rgb is None else tuple(float(v) for v in rgb))


NEUTRAL = Palette({
    "black": grey(12), "dark": grey(26), "floor": grey(38), "mid": grey(52),
    "wall": grey(70), "light": grey(82), "paper": grey(88), "white": grey(95),
    "glass": grey(80), "drink": grey(30), "highlight": (1.0, 1.0, 1.0),
})

RED = tuple(float(v) for v in np.clip(lab2rgb(np.array([42.0, 62.0, 46.0])), 0, 1))


def _neutral_mesh(mesh, palette, color=None):
    if color is not None:
        col = np.asarray(color, dtype=float)
    else:
        L = np.clip(rgb2lab(mesh.color)[:, 0], palette.lo, palette.hi)
        col = np.clip(lab2rgb(np.stack([L, 0 * L, 0 * L], -1)), 0, 1)
    return Mesh(mesh.name, mesh.vertices, mesh.triangles, col, mesh.tangents, mesh.size, mesh.firm)


def neutralize(items, palette=NEUTRAL, *, accent=None, room=None):
    """Recolour items onto the palette's greys by lightness (the same value, no chroma); the meshes
    whose names start with `accent` take the palette's accent colour instead. Pane meshes become a
    neutral filter; highlight paths take the palette's highlight colour. Painted patches (a glass
    rim) keep their own colours: follow with grade_neutral on the rendered Scene.
    room = {mesh name: palette grey name} sets room meshes (floor, wall) to named greys.
    Returns new Items (or Meshes, for plain Mesh entries); the inputs are not changed."""
    if accent is not None and palette.accent is None:
        raise ValueError("this palette has no accent colour; use palette.with_accent(rgb)")
    room = room or {}

    def one_mesh(m):
        if accent is not None and m.name.startswith(accent):
            return _neutral_mesh(m, palette, palette.accent)
        if m.name in room:
            return _neutral_mesh(m, palette, palette[room[m.name]])
        return _neutral_mesh(m, palette)

    out = []
    for it in items:
        if isinstance(it, Mesh):
            out.append(one_mesh(it))
            continue
        hl = [replace(h, color=palette.greys.get("highlight", (1.0, 1.0, 1.0))) for h in it.highlights]
        t = float(np.mean(it.transmission))
        out.append(Item([one_mesh(m) for m in it.meshes], [_neutral_mesh(m, palette) for m in it.panes],
                        (t, t, t), hl, dict(it.info), list(it.patches)))
    return out


def part_mask(scene, prefix):
    """Pixels whose part name starts with prefix."""
    ids = [n for name, n in scene.parts.items() if name.startswith(prefix)]
    return np.isin(scene.ids, ids)


def grade_neutral(scene, keep=(), strength=1.0):
    """Scale the chroma of every pixel except the parts named (by prefix) in keep by 1 - strength.
    Works in place on scene.want; returns the scene."""
    if isinstance(keep, str):
        keep = (keep,)
    m = np.ones(scene.ids.shape, bool)
    for k in keep:
        m &= ~part_mask(scene, k)
    scene.want[m, 1:] *= 1 - float(strength)
    return scene


_M = np.array([[3.2404542, -1.5371385, -0.4985314], [-0.9692660, 1.8760108, 0.0415560],
               [0.0556434, -0.2040259, 1.0572252]])


def _in_gamut(L, C, h):
    fy = (L + 16) / 116
    f = np.stack([fy + C * np.cos(h) / 500, fy, fy - C * np.sin(h) / 200], -1)
    xyz = np.where(f > 0.206893, f ** 3, (f - 16 / 116) / 7.787) * np.array([0.95047, 1.0, 1.08883])
    rgb = xyz @ _M.T
    return np.all((rgb >= -1e-6) & (rgb <= 1 + 1e-6), -1)


def max_chroma(L, h, top=160.0, steps=16, grid=.1, chunk=2048):
    """The end of the in-gamut chroma run that starts at grey, at lightness L and hue h (radians).

    Every chroma from 0 up to the result is inside sRGB, to the `grid` step. (Near white the
    in-gamut chromas at a hue can split into separate runs, so a plain bisection over [0, top]
    can land past a gap.) A scan in `grid` steps, `chunk` pixels at a time, finds the first
    chroma outside, then bisection refines it."""
    L = np.asarray(L, dtype=float)
    h = np.broadcast_to(np.asarray(h, dtype=float), L.shape)
    flat_L, flat_h = L.ravel(), h.ravel()
    cs = np.arange(0.0, top + grid, grid)
    lo, hi = np.zeros(flat_L.shape), np.full(flat_L.shape, top)
    for a in range(0, len(flat_L), chunk):
        b = min(a + chunk, len(flat_L))
        shape = (b - a, len(cs))
        ok = _in_gamut(np.broadcast_to(flat_L[a:b, None], shape), np.broadcast_to(cs, shape),
                       np.broadcast_to(flat_h[a:b, None], shape))
        first_bad = np.where(ok.all(-1), len(cs), np.argmin(ok, -1))
        lo[a:b] = np.where(first_bad > 0, cs[np.maximum(first_bad - 1, 0)], 0.0)
        hi[a:b] = np.where(first_bad < len(cs), cs[np.minimum(first_bad, len(cs) - 1)], top)
    for _ in range(steps):
        mid = (lo + hi) / 2
        good = _in_gamut(flat_L, mid, flat_h)
        lo, hi = np.where(good, mid, lo), np.where(good, hi, mid)
    return lo.reshape(L.shape)


def lock_hue(scene, part, *, hue=None, chroma=None, keep=.9, min_L=None):
    """Hold the hue of a part (all parts whose names start with `part`) fixed and its chroma up.

    hue: Lab hue in degrees (default: the chroma-weighted mean hue of the part's most saturated
    quarter of pixels); chroma: the part's reference chroma (default: the 90th percentile of its
    pixels). Each pixel keeps its lightness (raised to min_L if given), takes the hue, and takes
    max(its chroma, keep * chroma), limited to the sRGB gamut at that lightness. In place;
    returns the (hue degrees, chroma) used, or None if the part has no pixels."""
    m = part_mask(scene, part)
    if not m.any():
        return None
    lab = scene.want[m]
    C = np.hypot(lab[:, 1], lab[:, 2])
    if hue is None:
        top = C >= np.percentile(C, 75)
        hue = float(np.degrees(np.arctan2((lab[top, 2] * C[top]).sum(), (lab[top, 1] * C[top]).sum())))
    if chroma is None:
        chroma = float(np.percentile(C, 90))
    h = np.deg2rad(hue)
    L = lab[:, 0] if min_L is None else np.maximum(lab[:, 0], float(min_L))
    target = np.minimum(np.maximum(C, keep * chroma), .995 * max_chroma(L, h))
    scene.want[m] = np.stack([L, target * np.cos(h), target * np.sin(h)], -1)
    return hue % 360, chroma

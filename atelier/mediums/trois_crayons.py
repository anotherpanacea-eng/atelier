"""Red, black and white chalk on toned paper, drawn the way the medium is made.

The toned sheet is the middle value. Shadows and half-tones are laid in
lightly and rubbed with a stump inside each form, then hatched in
parallel strokes that follow the Scene's hatch directions, with crossing
strokes only in the deepest darks. Red chalk (sanguine) models flesh and
warm half-tones; black takes the shadow cores, the darks and the accents;
white goes only where light falls. Contours are broken pulls that fade
into the paper on the light side.

All pigment is laid by `ToolSheet.mark` with one fixed colour per role, so
the paper's tooth decides how much chalk each stroke leaves.
"""

from collections.abc import Sequence
from numbers import Integral
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from PIL import Image
from scipy import ndimage as ndi

from atelier.builders.scene_regions import _scene_array, _selected_parts, _visible_parts
from atelier.mediums.drytools import ToolSheet


PAPER = (.81, .736, .622)
SWATCHES = {
    "sanguine": (.59, .266, .196),
    "dark": (.15, .119, .108),
    "white": (.981, .958, .885),
}
# Red chalk dipped in water lays a deeper, stronger red. Used only by the
# sanguine role inside an accent part.
WET_SANGUINE = (.60, .16, .105)
_TOOLS = {"sanguine": "conte", "dark": "charcoal", "white": "pastel_pencil"}
_PAPER_PROFILE = {"paper": {"color": PAPER, "grit": .9, "slow": 7.0,
                            "slow_part": .2, "soft": .11, "relief": .07}}
# The paper's place on the normalised value scale of the subject.
PAPER_VALUE = .64
# The share of a region's own light that its deepest shadow keeps.
SHADE_FLOOR = .5
# Hatching runs lower left to upper right unless the form turns it.
HAND_DIAGONAL = np.deg2rad(-58.0)
# Stroke length (px at plate size) by the Scene's stroke size 0..3.
_HATCH_LENGTH = np.array((30., 25., 19., 12.))
_HATCH_SPACING = np.array((3.5, 3.2, 2.8, 2.25))


# --------------------------------------------------------------------------- reading the Scene
def _drawn_mask(scene):
    """Everything but ID 0 and the visible `ground` part (resolved through any source IDs)."""
    drawn = scene.ids != 0
    if "ground" in getattr(scene, "parts", {}):
        try:
            masks, _ = _visible_parts(scene, ["ground"], scene.ids)
        except ValueError as error:
            if "no visible pixels" not in str(error):
                raise
        else:
            drawn &= ~masks["ground"]
    return drawn


def _masked_blur(field, mask, sigma):
    weight = ndi.gaussian_filter(mask.astype(float), sigma)
    return ndi.gaussian_filter(np.where(mask, field, 0.), sigma) / np.maximum(weight, 1e-6)


def _values(scene, drawn, unit):
    """Lightness keyed to the drawn subject: 0 for its darks, 1 for its lights.

    A draughtsman models each form through its own light and shade and only
    partly records how dark its local colour is. So the light on a region is
    taken against the region's own lightest light (stretched, since a drawing
    exaggerates modelling), and its local colour only lowers the scale."""
    L = _masked_blur(np.asarray(scene.want[..., 0], float), drawn, max(.6, .9 * unit)) / 100
    L = np.clip(L, 1e-3, 1)
    # Compact labels, so sparse or very large IDs cost nothing extra.
    _, ids = np.unique(scene.ids, return_inverse=True)
    ids = ids.reshape(scene.ids.shape)
    regions = np.unique(ids[drawn]) if drawn.any() else np.zeros(0, int)
    ref = np.ones(int(ids.max()) + 1)
    floor = np.full(int(ids.max()) + 1, SHADE_FLOOR)
    for r in regions:
        lo, hi = np.percentile(L[ids == r], (5, 97))
        ref[r] = max(float(hi), .05)
        # A form with a deep shadow plane keeps that plane short of black.
        floor[r] = min(SHADE_FLOOR, .85 * lo / ref[r])
    key, low = ref[ids], floor[ids]
    shade = np.clip((L / key - low) / (1 - low), 0, 1.05) ** 1.3
    return np.where(drawn, np.clip(shade * (.35 + .65 * key ** .6), 0, 1), 0.)


def _warmth(scene, drawn, unit):
    """How much a place reads as flesh or a warm earth (0..1), from its Lab hue and chroma."""
    a, b = scene.want[..., 1], scene.want[..., 2]
    chroma = np.hypot(a, b)
    hue = np.degrees(np.arctan2(b, a))
    warm = np.clip((chroma - 4) / 8, 0, 1) * np.clip(1.25 - np.abs(hue - 50) / 50, 0, 1)
    return np.clip(_masked_blur(warm, drawn, max(.6, 1.2 * unit)), 0, 1)


def _nearness(scene):
    """A depth map, larger toward the viewer, or None."""
    depth = getattr(scene, "figure_depth", None)
    if depth is not None and np.shape(depth) == scene.ids.shape:
        return np.asarray(depth, float)
    projection = getattr(scene, "projection", None)
    depth = getattr(projection, "depth", None)
    if depth is not None and np.shape(depth) == scene.ids.shape:
        return -np.asarray(depth, float)
    return None


def _normals(scene, drawn, value, unit):
    """Screen normals from the Scene's depth, the light's direction in that frame, and a
    light-facing term in -1..1. Without depth, value stands in for facing and light is None."""
    near = _nearness(scene)
    fallback = 2 * value - 1
    if near is None:
        return fallback, None
    finite = np.isfinite(near) & drawn
    if finite.sum() < 64:
        return fallback, None
    filled = np.where(finite, near, 0.)
    smooth = _masked_blur(filled, finite, max(.8, 1.5 * unit))
    gy, gx = np.gradient(smooth)
    same = np.ones_like(finite)
    ids = scene.ids
    same[:, 1:] &= ids[:, 1:] == ids[:, :-1]
    same[:, :-1] &= ids[:, :-1] == ids[:, 1:]
    same[1:] &= ids[1:] == ids[:-1]
    same[:-1] &= ids[:-1] == ids[1:]
    grad = np.hypot(gx, gy)
    ok = finite & same & np.isfinite(grad)
    if ok.sum() < 64:
        return fallback, None
    scale = np.median(grad[ok]) + 1e-9
    ok &= grad < 8 * scale
    n = np.stack((-gx / scale, -gy / scale, np.ones_like(gx)), -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    pick = np.flatnonzero(ok.ravel())[::max(1, int(ok.sum() // 40000))]
    rows = n.reshape(-1, 3)[pick]
    design = np.column_stack((np.ones(len(pick)), rows))
    coef, *_ = np.linalg.lstsq(design, value.ravel()[pick], rcond=None)
    light = coef[1:]
    if not np.isfinite(light).all() or np.linalg.norm(light) < 1e-6:
        return fallback, None
    light = light / np.linalg.norm(light)
    facing = np.where(ok, n @ light, np.nan)
    facing = np.where(ok, _masked_blur(np.nan_to_num(facing), ok, max(.8, 1.4 * unit)), fallback)
    flat = light[:2]
    norm = np.linalg.norm(flat)
    return np.clip(facing, -1, 1), (flat / norm if norm > 1e-6 else None)


def _axial_blend(angle, toward, weight):
    """Blend stroke axes (mod pi) through their doubled angles."""
    x = weight * np.cos(2 * angle) + (1 - weight) * np.cos(2 * toward)
    y = weight * np.sin(2 * angle) + (1 - weight) * np.sin(2 * toward)
    return .5 * np.arctan2(y, x)


# --------------------------------------------------------------------------- planning marks
class _Plan:
    """Marks and rubbing steps, planned in full before anything is drawn."""

    def __init__(self):
        self.steps = []

    def marks(self, role, kind, x, y, angle, half, width, press, opacity, curv, phase, swatch=None):
        n = len(x)
        if n:
            sw = np.asarray(SWATCHES[role] if swatch is None else swatch, float)
            sw = np.broadcast_to(sw, (n, 3)) if sw.ndim == 1 else sw
            self.steps.append(("marks", role, kind, dict(
                x=np.asarray(x, float), y=np.asarray(y, float), angle=np.asarray(angle, float),
                half=np.asarray(half, float), width=np.asarray(width, float),
                press=np.asarray(press, float), opacity=np.asarray(opacity, float),
                curv=np.asarray(curv, float), phase=np.asarray(phase, float), swatch=sw)))

    def rub(self, sigma, strength, where=None):
        self.steps.append(("rub", sigma, strength, where))


def _jittered_grid(H, W, cell, rng, jitter=.45):
    rows, cols = np.mgrid[0:int(H / cell) + 1, 0:int(W / cell) + 1]
    offsets = .5 + rng.uniform(-jitter, jitter, (rows.size, 2))
    pts = (np.column_stack((cols.ravel(), rows.ravel())) + offsets) * cell
    return pts


def _sample(field, x, y):
    H, W = field.shape
    return field[np.clip(y.astype(np.intp), 0, H - 1), np.clip(x.astype(np.intp), 0, W - 1)]


def _lay_in(plan, ctx, role, density, rng, *, swatch=None, press=.62):
    """`swatch` may be an (H, W, 3) field sampled at each stroke, or None for the role's own."""
    # Broad, light strokes for a tone that the stump will rub into the paper.
    u = ctx["unit"]
    pts = _jittered_grid(ctx["H"], ctx["W"], max(1.1, 3.6 * u), rng)
    x, y = pts.T
    n = len(x)
    draw = rng.random(n)
    jitter = rng.normal(0, .14, n)
    lengths = rng.uniform(.7, 1.25, n)
    widths = rng.uniform(.8, 1.2, n)
    presses = rng.uniform(.9, 1.06, n)
    phase = rng.uniform(0, 4096, n)
    inside = (x < ctx["W"]) & (y < ctx["H"])
    x, y = np.minimum(x, ctx["W"] - 1), np.minimum(y, ctx["H"] - 1)
    dens = _sample(density, x, y)
    # Every place with tone gets its strokes; the tone sets their weight, not their number,
    # so the rubbed result is even rather than blotched.
    keep = inside & _sample(ctx["drawn"], x, y) & (draw < np.clip(12 * dens, 0, 1))
    size = np.clip(_sample(ctx["size"], x, y), 0, 3).astype(int)
    angle = _sample(ctx["angle"], x, y) + jitter
    half = np.maximum(1., .5 * u * np.array((22., 19, 14, 8))[size] * lengths)
    width = np.maximum(1., u * np.array((6., 5.5, 4.5, 3.2))[size] * widths)
    op = np.clip(.75 * dens, 0, .8)
    pr = press * (.75 + .35 * np.clip(dens, 0, 1)) * presses * _sample(ctx["press"], x, y)
    sw = None if swatch is None else swatch[y[keep].astype(np.intp), x[keep].astype(np.intp)]
    plan.marks(role, "lay_in", x[keep], y[keep], angle[keep], half[keep], width[keep],
               pr[keep], op[keep],
               np.zeros(keep.sum()), phase[keep], sw)


def _hatch(plan, ctx, role, density, rng, *, offset=0., spacing=1., weight=1., kind="hatch",
           swatch=None, length=1.):
    """Patches of parallel strokes along the local hatch direction, as dense as `density`."""
    u = ctx["unit"]
    cell = max(2., 15. * u * spacing)
    # Patches nearly tile the plane, so a dense tone is even, with the seams of
    # hand hatching between patches rather than blotches where they pile up.
    pts = _jittered_grid(ctx["H"], ctx["W"], cell, rng, jitter=.18)
    x0, y0 = pts.T
    m = len(x0)
    accept = rng.random(m)
    n_extra = rng.integers(0, 2, m)
    patch_jit = rng.normal(0, .07, m)
    patch_len = rng.uniform(.9, 1.1, m)
    inside = (x0 < ctx["W"]) & (y0 < ctx["H"])
    x0, y0 = np.minimum(x0, ctx["W"] - 1), np.minimum(y0, ctx["H"] - 1)
    d0 = _sample(density, x0, y0)
    keep = inside & _sample(ctx["drawn"], x0, y0) & (accept < np.clip(4 * (d0 - .06), 0, 1))
    size = np.clip(_sample(ctx["size"], x0, y0), 0, 3).astype(int)
    theta = _sample(ctx["angle"], x0, y0) + offset + patch_jit
    gap = u * _HATCH_SPACING[size] * spacing
    n_lines = np.maximum(2, np.round(cell / gap).astype(int) + n_extra)
    span = np.maximum(u * _HATCH_LENGTH[size], 1.2 * cell) * length * patch_len
    # Each patch: lines offset across the axis, their ends staggered along it.
    total = int(n_lines.sum())
    owner = np.repeat(np.arange(m), n_lines)
    index = np.arange(total) - np.repeat(np.cumsum(n_lines) - n_lines, n_lines)
    across = (index - .5 * (n_lines[owner] - 1) + rng.normal(0, .12, total)) * gap[owner]
    along = rng.normal(0, .16, total) * span[owner]
    lens = span[owner] * rng.uniform(.6, 1.05, total)
    tilt = rng.normal(0, .035, total)
    curv = rng.normal(0, .0035, total) / max(u, .2)
    press = rng.uniform(.82, 1.08, total)
    gate = rng.random(total)
    phase = rng.uniform(0, 4096, total)
    widths = rng.uniform(.85, 1.2, total)
    c, s = np.cos(theta[owner]), np.sin(theta[owner])
    x = x0[owner] + along * c - across * s
    y = y0[owner] + along * s + across * c
    ok = keep[owner] & (x >= 0) & (y >= 0) & (x < ctx["W"]) & (y < ctx["H"])
    d = _sample(density, x, y)
    ok &= _sample(ctx["drawn"], x, y) & (gate < np.clip(1.5 * d, 0, 1))
    pr = press * (.45 + .55 * np.clip(d, 0, 1)) * weight * np.clip(_sample(ctx["press"], x, y), .7, 1.25)
    op = np.clip(.45 + .55 * d, 0, 1)
    width = np.maximum(.9, u * 1.15 * widths)
    sw = None if swatch is None else swatch[y[ok].astype(np.intp), x[ok].astype(np.intp)]
    plan.marks(role, kind, x[ok], y[ok], (theta[owner] + tilt)[ok], np.maximum(1., .5 * lens[ok]),
               width[ok], pr[ok], op[ok], curv[ok], phase[ok], sw)


def _region_edges(scene, drawn, unit):
    """Boundary pixels of every drawn region with the outward normal and the ID across."""
    ids = scene.ids
    out = []
    sigma = max(.7, 1.3 * unit)
    for r in np.unique(ids[drawn]):
        mask = ids == r
        ys, xs = np.nonzero(mask)
        pad = int(4 * sigma) + 3
        y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad + 1, ids.shape[0])
        x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad + 1, ids.shape[1])
        m = mask[y0:y1, x0:x1]
        inner = ndi.binary_erosion(m, border_value=0)
        edge = m & ~inner
        ey, ex = np.nonzero(edge)
        if not len(ey):
            continue
        soft = ndi.gaussian_filter(m.astype(float), sigma)
        gy, gx = np.gradient(soft)
        nx, ny = -gx[ey, ex], -gy[ey, ex]
        norm = np.hypot(nx, ny)
        good = norm > 1e-4
        ey, ex, nx, ny, norm = ey[good], ex[good], nx[good], ny[good], norm[good]
        out.append((int(r), ex + x0, ey + y0, nx / norm, ny / norm))
    return out


def _contours(plan, ctx, rng):
    """Broken pulls along region edges: found where an edge turns from the light or covers a
    farther form, lost into the paper where it meets the light."""
    scene, u = ctx["scene"], ctx["unit"]
    H, W = ctx["H"], ctx["W"]
    near = ctx["near"]
    cell = max(1.5, 4.2 * u)
    found = ndi.gaussian_filter(ctx["noise"], max(2., 14 * u))
    found = (found - found.mean()) / (found.std() + 1e-9)
    rows = []
    for r, ex, ey, nx, ny in ctx["edges"]:
        # One pull per cell along the edge.
        key = (ey // cell).astype(np.int64) * 100003 + (ex // cell).astype(np.int64)
        _, first = np.unique(key, return_index=True)
        rows.append(np.column_stack((np.full(len(first), r), ex[first], ey[first], nx[first], ny[first])))
    if not rows:
        return
    e = np.concatenate(rows)
    r, ex, ey, nx, ny = e[:, 0].astype(int), e[:, 1], e[:, 2], e[:, 3], e[:, 4]
    k = len(r)
    skip, jl, jw, jp, ph, jo = (rng.random(k), rng.uniform(.65, 1.2, k), rng.uniform(.85, 1.15, k),
                                rng.uniform(.85, 1.1, k), rng.uniform(0, 4096, k), rng.normal(0, .08, k))
    step = max(1.5, 2.2 * u)
    ox = np.clip(np.round(ex + step * nx), 0, W - 1).astype(int)
    oy = np.clip(np.round(ey + step * ny), 0, H - 1).astype(int)
    xi, yi = ex.astype(int), ey.astype(int)
    other = scene.ids[oy, ox]
    outside = ~ctx["drawn"][oy, ox]
    if near is not None:
        here, there = near[yi, xi], near[oy, ox]
        jump = np.where(np.isfinite(here) & np.isfinite(there), here - there, np.where(np.isfinite(here), 1e9, -1e9))
        scale = ctx["near_scale"]
        occl = np.clip(jump / (6 * scale), 0, 1)
        own = outside | (jump > 0) | ((jump == 0) & (r < other))
    else:
        dv = ctx["value"][oy, ox] - ctx["value"][yi, xi]
        occl = np.clip(2.5 * np.abs(dv), 0, 1)
        own = outside | (dv > 0) | ((dv == 0) & (r < other))
    occl = np.where(outside, 1., occl)
    dark_here = ctx["dark"][yi, xi]
    if ctx["light2"] is not None:
        turn = np.clip(.5 - .85 * (nx * ctx["light2"][0] + ny * ctx["light2"][1]), 0, 1)
    else:
        turn = np.clip(1.6 * dark_here, 0, 1)
    shade = np.maximum(turn * (.35 + .65 * np.clip(2 * dark_here + .25, 0, 1)), dark_here)
    shade = np.where(outside, np.maximum(shade, .2), shade)  # a lost edge still leaves a trace
    strength = occl * shade * np.clip(.75 + .45 * found[yi, xi], .1, 1.2)
    keep = own & (strength > .16) & (skip > .2)
    warm = ctx["warm"][yi, xi] > .45
    accent = ctx["accent"][yi, xi]
    tx, ty = -ny, nx
    angle = np.arctan2(ty, tx) + jo
    inset = .6 * max(1., 1.2 * u)
    cx, cy = ex - inset * nx, ey - inset * ny
    # A pull starts inside its own region, never on the paper beyond it.
    keep &= _sample(scene.ids, cx, cy) == r
    half = np.maximum(1.2, .5 * u * 11 * jl)
    width = np.maximum(.95, u * 1.35 * jw)
    press = (.62 + .5 * np.clip(strength, 0, 1)) * jp
    for role, sel in (("sanguine", keep & (warm | accent) & (dark_here < .78)),
                      ("dark", keep & ~((warm | accent) & (dark_here < .78)))):
        sw = None
        if role == "sanguine":
            sw = np.where(accent[sel, None], np.asarray(WET_SANGUINE), np.asarray(SWATCHES["sanguine"]))
        plan.marks(role, "contour", cx[sel], cy[sel], angle[sel], half[sel], width[sel],
                   press[sel], np.clip(.55 + .45 * strength[sel], 0, 1), np.zeros(sel.sum()),
                   ph[sel], sw)
    # Black accents where a found edge falls into deep shadow or covers a deeper form.
    hard = keep & (strength > .62) & ((dark_here > .5) | (occl > .9) & (dark_here > .3)) & (skip > .45)
    plan.marks("dark", "accent", cx[hard], cy[hard], angle[hard], .55 * half[hard],
               np.maximum(1., 1.25 * width[hard]), 1.05 * press[hard], np.ones(hard.sum()),
               np.zeros(hard.sum()), ph[hard])


# --------------------------------------------------------------------------- drawing
def _rub(sheet, ids, drawn, regions, sigma, strength, where):
    """Rub with a stump inside each region: tone runs together; nothing crosses a region edge."""
    for r in regions:
        mask = (ids == r) & drawn
        if where is not None:
            mask &= where
        if mask.any():
            sheet.smudge(mask, sigma, strength)


def _draw(sheet, plan, ctx, omitted):
    # Every place counts as a firm edge, so each mark stays inside the region it
    # starts in: soft transitions come from value and stumping, never from
    # pigment crossing into a neighbouring form or onto the paper.
    ids, firm = ctx["scene"].ids, ctx["firm"]
    regions = np.unique(ids[ctx["drawn"]])
    for step in plan.steps:
        if step[0] == "rub":
            _, sigma, strength, where = step
            _rub(sheet, ids, ctx["drawn"], regions, sigma, strength, where)
            continue
        _, role, kind, m = step
        if role in omitted:
            continue
        tool = _TOOLS[role]
        region = _sample(ids, m["x"], m["y"])
        for i in range(len(m["x"])):
            sheet.mark(tool, m["x"][i], m["y"][i], m["angle"][i], m["half"][i], m["half"][i],
                       m["width"][i], m["swatch"][i], m["press"][i], m["curv"][i], m["phase"][i],
                       m["opacity"][i], lift=.15, streak=.3, ids=ids, firm=firm, r=region[i])


def _validate_arrays(scene):
    """Shapes, types and finiteness of the Scene buffers the medium reads."""
    shape = (scene.H, scene.W)
    for name in ("ids", "want", "form", "hatch", "press", "size", "firm"):
        if not isinstance(getattr(scene, name, None), np.ndarray):
            raise ValueError(f"scene.{name} must be a numpy array")
    _scene_array(scene, "ids", shape, id_map=True)
    _scene_array(scene, "want", shape + (3,))
    for name in ("form", "hatch", "press", "size"):
        _scene_array(scene, name, shape)
    firm = np.asarray(getattr(scene, "firm", None))
    if firm.shape != shape or firm.dtype != bool:
        raise ValueError(f"scene.firm must be a boolean array of shape {shape}")


def _accent_mask(scene, accent):
    if accent is None:
        return np.zeros(scene.ids.shape, bool), ()
    names = (accent,) if isinstance(accent, str) else accent
    if not isinstance(names, Sequence) or not names:
        raise ValueError("accent must be a part name or a sequence of part names")
    parts = getattr(scene, "parts", {})
    for name in names:
        if not isinstance(name, str) or name not in parts:
            raise ValueError(f"unknown accent part {name!r}")
    _selected_parts(names)
    mask = np.zeros(scene.ids.shape, bool)
    for name in names:  # a union: overlapping names are fine
        mask |= _visible_parts(scene, [name], scene.ids)[0][name]
    return mask, tuple(names)


def render(scene, out_path=None, *, seed=1, omit=(), accent=None):
    """Write a chalk PNG and return (mark statistics, RGB in 0..1).

    Name the paper region ground or leave it at Scene's default ID 0; it stays
    bare paper. The omit collection suppresses named chalks after all marks are
    planned, so the surviving marks are the same as in the complete plate.
    `accent` names one part (or several) to push to a stronger red.
    """
    if isinstance(seed, bool) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if any(not isinstance(n, Integral) or isinstance(n, bool) or n < 32
           for n in (scene.W, scene.H)):
        raise ValueError("scene dimensions must be integers of at least 32")
    if scene.dabs:
        raise ValueError("three-chalk rendering requires a region-only Scene")
    _validate_arrays(scene)
    if isinstance(omit, str):
        raise ValueError("omit requires a collection of chalk roles")
    try:
        omitted = set(omit)
    except TypeError:
        raise ValueError("omit requires a collection of chalk roles") from None
    if omitted - SWATCHES.keys():
        raise ValueError("unknown chalk role in omit")
    accent_mask, accent_names = _accent_mask(scene, accent)

    paper_rng, marks_rng = (np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(2))
    H, W = scene.H, scene.W
    unit = (W * H / (1200 * 1600)) ** .5
    sheet = ToolSheet(H, W, _PAPER_PROFILE, unit, paper_rng)
    drawn = _drawn_mask(scene)
    accent_mask &= drawn
    # Draw against compact labels with the resolved ground as its own label 0,
    # so clipping respects the ground even where source IDs share a native ID,
    # and large IDs stay exact integers.
    _, labels = np.unique(scene.ids, return_inverse=True)
    labels = np.where(drawn, labels.reshape(scene.ids.shape) + 1, 0).astype(np.int64)
    scene = SimpleNamespace(**{**vars(scene), "ids": labels, "W": W, "H": H})
    value = _values(scene, drawn, unit)
    warm = np.maximum(_warmth(scene, drawn, unit), accent_mask.astype(float))
    facing, light2 = _normals(scene, drawn, value, unit)
    near = _nearness(scene)
    near_scale = 1.
    if near is not None:
        fin = np.isfinite(near) & drawn
        g = np.hypot(*np.gradient(np.where(fin, near, 0.)))
        g = g[fin & (g > 0)]
        near_scale = float(np.median(g)) if g.size else 1.
        near_scale = near_scale if near_scale > 0 else 1.

    dark = np.where(drawn, np.clip((PAPER_VALUE - value) / PAPER_VALUE, 0, 1), 0.)
    hi = max(.74, float(np.percentile(value[drawn], 80))) if drawn.any() else 1.
    light = np.clip((value - hi) / max(1 - hi, 1e-3), 0, 1)
    light = np.where(drawn, light * np.clip((facing + .05) / .45, 0, 1), 0.)
    angle = _axial_blend(np.asarray(scene.hatch, float), HAND_DIAGONAL, .6)
    ctx = {"scene": scene, "unit": unit, "H": H, "W": W, "drawn": drawn, "value": value,
           "warm": warm, "dark": dark, "angle": angle, "size": np.asarray(scene.size),
           "press": np.asarray(scene.press, float), "firm": np.ones((H, W), bool),
           "near": near, "near_scale": near_scale, "light2": light2, "accent": accent_mask,
           "noise": marks_rng.standard_normal((H, W))}
    ctx["edges"] = _region_edges(scene, drawn, unit)
    plan = _Plan()
    neutral = 1 - warm
    accent_f = accent_mask.astype(float)
    sanguine_sw = np.where(accent_mask[..., None], np.asarray(WET_SANGUINE), np.asarray(SWATCHES["sanguine"]))

    # 1. Lay-in, then the stump: a continuous half-tone that carries small forms.
    half_tone = np.clip(dark / .5, 0, 1) ** .8
    red_lay = warm * half_tone * (1 - .45 * np.clip((dark - .7) / .3, 0, 1)) * (1 + .35 * accent_f)
    black_lay = .4 * np.clip((dark - .22) / .3, 0, 1) * (1 - .45 * np.clip((dark - .6) / .4, 0, 1)) * (.4 + .6 * neutral) * (1 - .85 * accent_f)
    _lay_in(plan, ctx, "sanguine", red_lay, marks_rng, swatch=sanguine_sw)
    _lay_in(plan, ctx, "dark", black_lay, marks_rng, press=.6)
    # A broad stump on large planes, a fine one on small forms (fingers, features).
    broad = np.asarray(scene.size) <= 1
    plan.rub(max(1., 6.5 * unit), .97, where=broad)
    plan.rub(max(.8, 3.2 * unit), .95, where=~broad)
    plan.rub(max(.6, 1.2 * unit), .6)

    # 2. Hatching: red over the warm half-tones and shadows, black over the shadow cores,
    #    crossing strokes only in the deepest darks.
    red_hatch = warm * np.clip((dark - .1) / .5, 0, 1) * (1 - .35 * np.clip((dark - .75) / .25, 0, 1))
    red_hatch = np.clip(red_hatch * (1 + .4 * accent_f), 0, 1)
    black_hatch = np.clip((dark - (.42 - .22 * neutral)) / .4, 0, 1) * (1 - .75 * accent_f * (dark < .78))
    deep = .7 * np.clip((dark - .8) / .15, 0, 1)
    _hatch(plan, ctx, "sanguine", red_hatch, marks_rng, swatch=sanguine_sw)
    _hatch(plan, ctx, "dark", black_hatch, marks_rng, weight=.9, spacing=1.15)
    _hatch(plan, ctx, "dark", deep, marks_rng, offset=.72, spacing=1.1, weight=.9, kind="cross",
           length=.8)

    # 3. Contours, found and lost, with black accents.
    _contours(plan, ctx, marks_rng)

    # 4. White on the lit planes, hatched and lightly rubbed.
    _hatch(plan, ctx, "white", light, marks_rng, spacing=1.05, weight=.95, length=.85)
    _lay_in(plan, ctx, "white", .3 * np.clip((light - .7) / .3, 0, 1), marks_rng, press=.45)
    plan.rub(max(.6, 1.1 * unit), .45, where=light > .2)

    _draw(sheet, plan, ctx, omitted)
    rgb = sheet.finish(_PAPER_PROFILE["paper"]["relief"])
    if out_path is not None:
        path = Path(out_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray((255 * rgb + .5).astype(np.uint8)).save(path, format="PNG")
    kinds = {}
    for step in plan.steps:
        if step[0] == "marks" and step[1] not in omitted:
            kinds[step[2]] = kinds.get(step[2], 0) + len(step[3]["x"])
    stats = {"size": [scene.W, scene.H], "seed": int(seed),
             "marks_by_role": {role: sheet.count[tool] for role, tool in _TOOLS.items()},
             "marks_by_kind": kinds, "accent_parts": list(accent_names)}
    return stats, rgb

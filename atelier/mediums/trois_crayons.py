"""Red, black and white chalk on toned paper, drawn the way the medium is made.

The toned sheet is the middle value. Half-tones are laid in lightly and
rubbed a little inside each form, then modelled with irregular strokes
whose pressure swells and fades along their length. Red chalk (sanguine)
models flesh and warm colour; black is saved for the turns of form (the
core of a shadow just past the light) and for contact and occlusion,
where one form presses on or hides another; reflected light inside a
shadow stays open. White goes only where light falls. Contours are
broken pulls on the shadow side only: an edge that meets the light is
left to the paper.

All pigment is laid by `ToolSheet.mark` with one fixed colour per role, so
the paper's tooth decides how much chalk each stroke leaves. A Scene may
carry `mark_hints`, a dict of weighted masks that strengthen the darks
(contact, occlusion, crease ...) or lose edges and darks (lost, light ...).
"""

from collections.abc import Mapping, Sequence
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
# Depth jumps (in multiples of the median surface slope per pixel) past which a
# form is too far in front of another to cast a contact shadow on it.
CONTACT_REACH = 400.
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


def _region_blur(field, ids, mask, sigma, share=None):
    """`field` blurred within each region of `ids` under `mask`, never across a region edge.

    With `share`, a region's blur is at most that share of its own size (the square
    root of its area), so a narrow form keeps some modelling across it."""
    out = np.array(field, float)
    H, W = ids.shape
    labels = np.where(mask, ids, 0)
    boxes = ndi.find_objects(labels)
    areas = np.bincount(labels.ravel())
    for r, found in enumerate(boxes, start=1):
        if found is None:
            continue
        sig = sigma if share is None else max(1., min(sigma, share * areas[r] ** .5))
        pad = int(3 * sig) + 2
        box = (slice(max(found[0].start - pad, 0), min(found[0].stop + pad, H)),
               slice(max(found[1].start - pad, 0), min(found[1].stop + pad, W)))
        m = labels[box] == r
        out[box] = np.where(m, _masked_blur(out[box], m, sig), out[box])
    return out


def _own_light(field, ids, mask, q=92):
    """Each place's region's own light: the `q`th percentile of `field` over the region."""
    out = np.zeros(field.shape)
    labels = np.where(mask, ids, 0)
    for r, found in enumerate(ndi.find_objects(labels), start=1):
        if found is not None:
            m = labels[found] == r
            out[found][m] = np.percentile(field[found][m], q)
    return out


def _shadow_side_band(ids, drawn, warm, accent, light2, unit):
    """A band inside each flesh region along its edges that turn from the light: 1 at the
    edge, 0 some way in. A region counts as flesh by its own median warmth (not the warmth
    blurred in from a neighbour); its inward normal comes from its own smoothed mask."""
    band = np.zeros(ids.shape)
    sigma = max(1., 2 * unit)
    reach = max(3., 12 * unit)
    pad = int(3 * sigma + reach) + 2
    for r in np.unique(ids[drawn & ~accent]):
        mask = (ids == r) & drawn
        if np.median(warm[mask]) < .5:
            continue
        ys, xs = np.nonzero(mask)
        y0, y1 = max(ys.min() - pad, 0), min(ys.max() + pad + 1, ids.shape[0])
        x0, x1 = max(xs.min() - pad, 0), min(xs.max() + pad + 1, ids.shape[1])
        m = mask[y0:y1, x0:x1]
        gy, gx = np.gradient(ndi.gaussian_filter(m.astype(float), sigma))
        away = np.clip(2.5 * (gx * light2[0] + gy * light2[1]) / (np.hypot(gx, gy) + 1e-6), 0, 1)
        near = 1 - np.clip(ndi.distance_transform_edt(m) / reach, 0, 1)
        sub = band[y0:y1, x0:x1]
        sub[m] = (away * near)[m]
    return band


def _edge_feather(ids, drawn, unit, width=6.):
    """0 on a region's edge rising to 1 a few pixels inside it, so a tone or a white
    is laid up to an edge and fades there instead of stopping on a ruled line."""
    edge = np.zeros(ids.shape, bool)
    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        edge |= _shift(ids, dy, dx) != ids
    dist = ndi.distance_transform_edt(~edge)
    return np.where(drawn, np.clip(dist / max(2., width * unit), 0, 1), 0.)


def _massed_parts(scene):
    """Parts drawn as a few massed tones (hair): every visible part whose name says so,
    as a map of 1, 2, ... (one number per part, so two such parts stay apart) and 0."""
    names = [n for n in getattr(scene, "parts", {}) if "hair" in str(n).lower()]
    mask = np.zeros(scene.ids.shape, np.int64)
    for k, name in enumerate(names, start=1):
        try:
            mask[_visible_parts(scene, [name], scene.ids)[0][name]] = k
        except ValueError:
            # Massing is a manner of drawing, not a requirement: a hair part that is not
            # visible (or whose source IDs are absent) is simply not massed.
            continue
    return mask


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


# Names in `scene.mark_hints` that call for the darkest marks, and names that lose edges
# and darks into the paper. Other names are ignored.
HINT_DARK = frozenset(("contact", "occlusion", "weight", "pressure", "crease", "fold", "turn",
                       "core", "shadow", "accent", "dark", "emphasis"))
HINT_LOST = frozenset(("lost", "lost_edge", "light", "lit", "highlight", "soft"))


def _hint_fields(scene, shape):
    """(dark, lost) fields in 0..1 from the optional `scene.mark_hints`, or (None, None).

    Each entry is a mask (bool or float weights) of the plate's shape, or a
    `(mask, weight)` pair. Unrecognised names are ignored."""
    hints = getattr(scene, "mark_hints", None)
    if hints is None:
        return None, None
    if not isinstance(hints, Mapping):
        raise ValueError("scene.mark_hints must be a dict of masks")
    dark, lost = np.zeros(shape), np.zeros(shape)
    seen = set()
    for name, entry in hints.items():
        key = str(name).lower()
        target = dark if key in HINT_DARK else lost if key in HINT_LOST else None
        if target is None:
            continue
        seen.add(id(target))
        weight = 1.
        if isinstance(entry, tuple) and len(entry) == 2:
            entry, weight = entry
        try:
            arr = np.asarray(entry, float) * float(weight)
        except (TypeError, ValueError):
            raise ValueError(f"scene.mark_hints[{name!r}] must be a numeric mask") from None
        if arr.shape != shape or not np.isfinite(arr).all():
            raise ValueError(f"scene.mark_hints[{name!r}] must be a finite array of shape {shape}")
        np.maximum(target, np.clip(arr, 0, 1), out=target)
    # A field nothing was named for is absent, so the plate is exactly as without hints.
    return (dark if id(dark) in seen else None), (lost if id(lost) in seen else None)


def _surface_slope(near, fin, ids):
    """Typical depth change per pixel within one surface (same region, both finite), so a
    discontinuity is judged against the surface's own slope. Where most neighbours lie
    level (flat planes, whose only steps are the discontinuities themselves) it falls
    back to a fixed share of the depth range, independent of the plate's size, so a
    jump across the whole range sits well inside `CONTACT_REACH`."""
    nz = np.where(fin, near, 0.)
    diffs = []
    for dy, dx in ((1, 0), (0, 1)):
        same = fin & _shift(fin, dy, dx) & (ids == _shift(ids, dy, dx))
        diffs.append(np.abs(_shift(nz, dy, dx) - nz)[same])
    d = np.concatenate(diffs)
    span = float(np.ptp(near[fin])) if fin.any() else 0.
    # A step far below the depth range (rounding, a hair of tilt) does not make a slope.
    sloped = d[d > 1e-6 * span]
    if sloped.size > .25 * max(d.size, 1):
        # Sum of both axes' typical step, close to the gradient magnitude on a slope.
        return float(np.median(sloped)) * 1.4
    return span / (CONTACT_REACH / 4) if span > 0 else 1.


def _shift(a, dy, dx):
    """out[y, x] = a[y + dy, x + dx], with zeros (False) off the plate."""
    out = np.zeros_like(a)
    H, W = a.shape
    ys, yd = (slice(dy, H), slice(0, H - dy)) if dy >= 0 else (slice(0, H + dy), slice(-dy, H))
    xs, xd = (slice(dx, W), slice(0, W - dx)) if dx >= 0 else (slice(0, W + dx), slice(-dx, W))
    out[yd, xd] = a[ys, xs]
    return out


def _structure(scene, drawn, facing, near, near_scale, unit):
    """Where the darkest marks belong, and where a shadow is opened by reflected light.

    `core` is the band just past the terminator, where a form turns from the light.
    `contact` is occlusion: the farther side of a depth discontinuity (a form lying
    on or in front of another), fading with distance, plus concave creases. Both are
    0..1. `reflected` is the far side of a shadow, which stays lighter."""
    core = np.exp(-((facing + .12) / .2) ** 2) * drawn
    reflected = np.clip((-facing - .45) / .35, 0, 1) * drawn
    contact = np.zeros(drawn.shape)
    if near is not None:
        fin = np.isfinite(near) & drawn
        nz = np.where(fin, near, 0.)
        ids = scene.ids
        seeds = np.zeros(drawn.shape)
        # A pixel whose neighbour (one or two steps off) is nearer by far more than the
        # surface's own slope lies just behind an occluding edge, in its shadow, provided
        # its own surface carries on smoothly on the other side: a silhouette's rim, where
        # depth falls away within one form, is not the far side of anything. A form
        # resting on or just before another casts a strong contact shadow; one far in
        # front of it, little.
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            back = _shift(nz, -dy, -dx)
            smooth = fin & _shift(fin, -dy, -dx) & (np.abs(nz - back) < 4 * near_scale)
            for step in (1, 2):
                jump = (_shift(nz, step * dy, step * dx) - nz) / (near_scale + 1e-12)
                hit = smooth & _shift(fin, step * dy, step * dx) & (jump > 6 * step)
                strength = np.clip((CONTACT_REACH - jump) / (.85 * CONTACT_REACH), 0, 1) ** 1.5
                seeds = np.maximum(seeds, np.where(hit, strength, 0.))
        if seeds.any():
            reach = max(1.5, 6. * unit)
            dist, (iy, ix) = ndi.distance_transform_edt(seeds == 0, return_indices=True)
            # The shadow falls on the far surface only: it spreads through pixels joined
            # without crossing a discontinuity (the near side of every jump is a wall)
            # and stays in the seed's region.
            wall = np.zeros(drawn.shape, bool)
            for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                wall |= _shift(fin, dy, dx) & (nz - _shift(nz, dy, dx) > 6 * near_scale)
            surface, _ = ndi.label(fin & ~wall)
            # A fold that ends inside a form leaves both sides joined round its end, so the
            # shadowed place must also lie no nearer than its seed plus the surface's slope.
            behind = nz <= nz[iy, ix] + 1.5 * near_scale * (dist + 1)
            same = (ids[iy, ix] == ids) & (surface[iy, ix] == surface) & (surface > 0) & behind
            contact = np.where(same, seeds[iy, ix] * np.exp(-dist / reach), 0.)
        # Concave creases: a place lying behind its surroundings (judged only where the
        # surroundings are fully sampled, so a silhouette's rim is not taken for a crease).
        # Each region is judged against itself, so a near neighbour is not a crease.
        sigma = max(2., 9. * unit)
        pad = int(3 * sigma) + 2
        crease = np.zeros(drawn.shape)
        for r in np.unique(ids[fin]):
            ys, xs = np.nonzero((ids == r) & fin)
            box = (slice(max(ys.min() - pad, 0), ys.max() + pad + 1),
                   slice(max(xs.min() - pad, 0), xs.max() + pad + 1))
            m = (ids[box] == r) & fin[box]
            cover = ndi.gaussian_filter(m.astype(float), sigma)
            around = ndi.gaussian_filter(nz[box] * m, sigma) / np.maximum(cover, 1e-6)
            c = np.clip((around - nz[box]) / (near_scale * sigma * 1.2) - .25, 0, 1)
            c *= np.clip((cover - .85) / .1, 0, 1)
            crease[box] = np.where(m, c, crease[box])
        contact = np.where(fin, np.maximum(contact, .75 * crease), 0.)
    return core, np.clip(contact, 0, 1), reflected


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
    keep = inside & _sample(ctx["drawn"], x, y) & (dens > .02 + .03 * draw)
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
    patch_jit = rng.normal(0, .13, m)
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
    across = (index - .5 * (n_lines[owner] - 1) + rng.normal(0, .26, total)) * gap[owner]
    along = rng.normal(0, .16, total) * span[owner]
    lens = span[owner] * rng.uniform(.45, 1.1, total)
    tilt = rng.normal(0, .06, total)
    curv = rng.normal(0, .008, total) / max(u, .2)
    press = rng.lognormal(0, .22, total)
    gate = rng.random(total)
    phase = rng.uniform(0, 4096, total)
    widths = rng.uniform(.85, 1.2, total)
    c, s = np.cos(theta[owner]), np.sin(theta[owner])
    x = x0[owner] + along * c - across * s
    y = y0[owner] + along * s + across * c
    ok = keep[owner] & (x >= 0) & (y >= 0) & (x < ctx["W"]) & (y < ctx["H"])
    d = _sample(density, x, y)
    ok &= _sample(ctx["drawn"], x, y) & (gate < np.clip(1.5 * d, 0, 1))
    pr = (press * (.45 + .55 * np.clip(d, 0, 1)) * weight * np.clip(_sample(ctx["press"], x, y), .7, 1.25)
          * _sample(ctx["grain"], x, y))
    op = np.clip(.45 + .55 * d, 0, 1)
    width = np.maximum(.9, u * 1.15 * widths)
    sw = None if swatch is None else swatch[y[ok].astype(np.intp), x[ok].astype(np.intp)]
    plan.marks(role, kind, x[ok], y[ok], (theta[owner] + tilt)[ok], np.maximum(1., .5 * lens[ok]),
               width[ok], pr[ok], op[ok], curv[ok], phase[ok], sw)


def _strokes(plan, ctx, role, density, rng, *, cell=11., length=(11., 24.), group=(3, 6), gap=(2.2, 3.4),
             weight=1., spread=.16, width=(1., 1.9), kind="stroke", swatch=None, pulls=3, breaks=0.):
    """Free chalk strokes in small loose groups, irregular in angle, length, bend and pressure.

    Each seed lays a few roughly parallel strokes, as a hand does before it moves on.
    Each stroke is three overlapping pulls along one curved path whose pressure rises
    from a light touch, swells and lifts again by its own amounts. How many seeds take
    and how hard they press both follow `density`. Every random number is drawn for
    every possible stroke before `density` is read, so a change of tone in one place
    leaves the strokes everywhere else exactly as they were."""
    u = ctx["unit"]
    H, W = ctx["H"], ctx["W"]
    pts = _jittered_grid(H, W, max(1.5, cell * u), rng, jitter=.5)
    gx, gy = pts.T
    m = len(gx)
    most = group[1]
    accept = rng.random(m)
    spin = rng.normal(0, spread, m)
    count = rng.integers(group[0], group[1] + 1, m)
    spacing = u * rng.uniform(*gap, m)
    shape = (m, most)
    jit_across = rng.normal(0, .2, shape)
    half = u * rng.uniform(*length, shape) * .5
    along = rng.normal(0, .25, shape) * half
    tilt = rng.normal(0, .05, shape)
    bend = rng.normal(0, .012, shape) / max(u, .2)
    mid = rng.lognormal(0, .3, shape)
    ends = np.stack((mid * rng.uniform(.25, .9, shape), mid, mid * rng.uniform(.15, .8, shape)), -1)
    wid = u * rng.uniform(*width, shape)
    phase = rng.uniform(0, 4096, shape)
    # A tapered stroke (pulls > 3) fades in and out at both ends, and may break.
    gaps = rng.random(shape + (pulls,)) < breaks if breaks > 0 else None

    inside = (gx < W) & (gy < H)
    gx, gy = np.minimum(gx, W - 1), np.minimum(gy, H - 1)
    dg = _sample(density, gx, gy)
    take = inside & _sample(ctx["drawn"], gx, gy) & (accept < np.clip(2.4 * dg - .02, 0, 1))
    # A light tone is lighter, fewer strokes, but still a hatched patch, not lone lines.
    count = np.maximum(1, np.round(count * np.clip(1.2 * dg + .35, .5, 1))).astype(int)
    used = take[:, None] & (np.arange(most)[None, :] < count[:, None])
    owner, index = np.nonzero(used)
    count = count[owner]
    across = (index - .5 * (count - 1) + jit_across[used]) * spacing[owner]
    half, along, bend, ends, wid, phase = half[used], along[used], bend[used], ends[used], wid[used], phase[used]
    if gaps is not None:
        gaps = gaps[used]
    theta = _sample(ctx["angle"], gx[owner], gy[owner]) + spin[owner] + tilt[used]
    c, s = np.cos(theta), np.sin(theta)
    x0 = gx[owner] + along * c - across * s
    y0 = gy[owner] + along * s + across * c
    x0c, y0c = np.clip(x0, 0, W - 1), np.clip(y0, 0, H - 1)
    d0 = _sample(density, x0c, y0c)
    pfield = np.clip(_sample(ctx["press"], x0c, y0c), .7, 1.25) * _sample(ctx["grain"], x0c, y0c)
    xs, ys, angs, halves, widths, presses, ops, curvs, phs = ([] for _ in range(9))
    stations = (-2 / 3, 0., 2 / 3) if pulls == 3 else tuple(np.linspace(-1, 1, pulls) * (pulls - 1) / pulls)
    keeps = []
    for k, t in enumerate(stations):
        a = t * half
        side = bend * a * a
        xs.append(x0 + a * c - side * s)
        ys.append(y0 + a * s + side * c)
        angs.append(theta + np.arctan(2 * bend * a))
        if pulls == 3:
            level = ends[:, k]
        else:
            # Pressure eases from a light touch at each end to the stroke's swell.
            f = abs(t) / max(stations[-1], 1e-6)
            level = (1 - f ** 1.5) * ends[:, 1] + f ** 1.5 * .5 * ends[:, 0 if t < 0 else 2]
        halves.append(np.maximum(1., half * (.45 if pulls == 3 else 1.35 / pulls)))
        widths.append(np.maximum(.9, wid * (.75 + .25 * level / np.maximum(ends[:, 1], 1e-6))))
        presses.append(level * (.3 + .7 * np.clip(d0, 0, 1)) * weight * pfield)
        keeps.append(np.ones(len(x0), bool) if gaps is None or k in (0, len(stations) - 1) else ~gaps[:, k])
        ops.append(np.clip(.35 + .65 * d0, 0, 1))
        curvs.append(bend)
        phs.append(phase + 97 * k)
    x, y = np.concatenate(xs), np.concatenate(ys)
    ok = (x >= 0) & (y >= 0) & (x < W) & (y < H) & np.concatenate(keeps)
    # Every pull stays in the region where its group was begun.
    home = np.tile(_sample(ctx["scene"].ids, gx[owner], gy[owner]), len(stations))
    ok[ok] = (_sample(ctx["drawn"], x[ok], y[ok]) & (_sample(ctx["scene"].ids, x[ok], y[ok]) == home[ok])
              & (_sample(density, x[ok], y[ok]) > 0))
    x, y = x[ok], y[ok]
    pick = lambda parts: np.concatenate(parts)[ok]  # noqa: E731
    sw = None if swatch is None else swatch[y.astype(np.intp), x.astype(np.intp)]
    plan.marks(role, kind, x, y, pick(angs), pick(halves), pick(widths), pick(presses), pick(ops),
               pick(curvs), pick(phs), sw)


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
    skip, jl, jw, jp, ph, jo = (rng.random(k), rng.uniform(.5, 1.6, k), rng.uniform(.75, 1.3, k),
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
    lit_here = ctx["lit"][yi, xi]
    if ctx["light2"] is not None:
        # Only an edge that turns away from the light is found; one facing it is lost.
        turn = np.clip(-1.4 * (nx * ctx["light2"][0] + ny * ctx["light2"][1]) - .05, 0, 1)
    else:
        turn = np.clip(1.8 * dark_here - .35, 0, 1)
    shade = turn * (.3 + .7 * np.clip(2 * dark_here + .1, 0, 1))
    # A dark form is found on its shadow side only: an outer edge facing the light is lost
    # however dark the form, never ruled.
    shade = np.maximum(shade, np.clip(1.6 * dark_here - .5, 0, 1) * np.clip(4 * turn, 0, 1))
    # Contact shadow is laid as tone on the far form, not as a line round the near one.
    shade = shade * (1 - lit_here) * (1 - ctx["lost"][yi, xi])
    strength = occl * shade * np.clip(.7 + .5 * found[yi, xi], 0, 1.2)
    keep = own & (strength > .2) & (skip > .3)
    warm = ctx["warm"][yi, xi] > .45
    accent = ctx["accent"][yi, xi]
    tx, ty = -ny, nx
    angle = np.arctan2(ty, tx) + jo
    inset = .6 * max(1., 1.2 * u)
    cx, cy = ex - inset * nx, ey - inset * ny
    # A pull starts inside its own region, never on the paper beyond it.
    keep &= _sample(scene.ids, cx, cy) == r
    # An edge facing the light is never ruled where its pull would sit in the light: it is
    # found only here and there, faintly, so the form keeps its shape (lost and found).
    lit_edge = keep_lit = (turn == 0) & (_sample(ctx["lit"], cx, cy) > .2)
    keep &= ~lit_edge
    # Set a little further in, so a stepped (aliased) edge does not drop every other pull.
    deep_in = max(1.6, 2.2 * u)
    fx, fy = ex - deep_in * nx, ey - deep_in * ny
    # Long found runs and long losses, with small breaks inside a run: noise at two scales.
    runs = ndi.gaussian_filter(ctx["noise"], max(4., 45 * u))
    runs = ((runs - runs.mean()) / (runs.std() + 1e-9))[yi, xi]
    # Only a silhouette against the paper, turned toward the light.
    facing = (nx * ctx["light2"][0] + ny * ctx["light2"][1] > .05) if ctx["light2"] is not None else True
    keep_lit = (outside & facing & lit_edge & (runs > -.15) & (found[yi, xi] > -.9) & (skip > .12)
                & (_sample(ctx["lost"], fx, fy) < .99) & (_sample(scene.ids, fx, fy) == r))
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
    # Faint by a light opacity, not a light touch: a light touch on toothed paper
    # leaves a dotted line.
    soft = ((.25 + .3 * np.clip(.5 * (runs + .15) + .2 * found[yi, xi], 0, 1))
            # A lost hint fades the found outline (it is what makes an edge lost and found)
            # and erases it only at full strength.
            * np.clip(1 - _sample(ctx["lost"], fx, fy), 0, 1) ** .2)
    for role, sel in (("sanguine", keep_lit & (warm | accent)), ("dark", keep_lit & ~(warm | accent))):
        sw = None
        if role == "sanguine":
            sw = np.where(accent[sel, None], np.asarray(WET_SANGUINE), np.asarray(SWATCHES["sanguine"]))
        plan.marks(role, "found", fx[sel], fy[sel], angle[sel], 1.6 * half[sel], .8 * width[sel],
                   (.55 + .4 * (soft[sel] - .3)) * jp[sel], soft[sel], np.zeros(sel.sum()), ph[sel], sw)
    # Black accents only where an edge is the turn of a form deep in shadow.
    hard = keep & (ctx["turn"][yi, xi] > .5) & (strength > .45) & (dark_here > .35) & (skip > .45)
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


def _local_value(value, ids, mask):
    """Value stretched to 0..1 within each region under `mask` (an accent's own range)."""
    out = np.zeros(value.shape)
    for r in np.unique(ids[mask]):
        m = (ids == r) & mask
        lo, hi = np.percentile(value[m], (4, 97))
        if hi - lo < .02:  # no modelling of its own: keep its place on the subject's scale
            out[m] = np.clip(value[m], 0, 1)
        else:
            out[m] = np.clip((value[m] - lo) / (hi - lo), 0, 1)
    return out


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
    hint_dark, hint_lost = _hint_fields(scene, (scene.H, scene.W))
    massed_part = _massed_parts(scene)

    # The hint passes draw from their own stream, so adding or moving a hint leaves every
    # other mark exactly where it was.
    paper_rng, marks_rng, hint_rng = (np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(3))
    H, W = scene.H, scene.W
    unit = (W * H / (1200 * 1600)) ** .5
    sheet = ToolSheet(H, W, _PAPER_PROFILE, unit, paper_rng)
    drawn = _drawn_mask(scene)
    accent_mask &= drawn
    massed_part *= drawn
    massed = massed_part > 0
    # Draw against compact labels with the resolved ground as its own label 0,
    # so clipping respects the ground even where source IDs share a native ID,
    # and large IDs stay exact integers.
    _, labels = np.unique(scene.ids, return_inverse=True)
    labels = np.where(drawn, labels.reshape(scene.ids.shape) + 1, 0).astype(np.int64)
    # A massed part is its own label, so no stroke crosses between it and a part that
    # shares its native ID.
    labels = np.where(massed, labels + (int(labels.max()) + 1) * massed_part, labels)
    scene = SimpleNamespace(**{**vars(scene), "ids": labels, "W": W, "H": H})
    value = _values(scene, drawn, unit)
    if massed.any():
        # Hair is drawn as a few massed tones: its strands' stripes are not drawn.
        mass = _region_blur(value, scene.ids, massed, max(16., 45 * unit))
        value = np.where(massed, mass, value)
    warm = np.maximum(_warmth(scene, drawn, unit), accent_mask.astype(float))
    warm = warm * ~massed
    facing, light2 = _normals(scene, drawn, value, unit)
    near = _nearness(scene)
    near_scale = 1.
    if near is not None:
        fin = np.isfinite(near) & drawn
        near_scale = _surface_slope(near, fin, scene.ids)

    dark = np.where(drawn, np.clip((PAPER_VALUE - value) / PAPER_VALUE, 0, 1), 0.)
    core, contact, reflected = _structure(scene, drawn, facing, near, near_scale, unit)
    lost = np.zeros((H, W)) if hint_lost is None else hint_lost * drawn
    if hint_dark is not None:
        contact = np.maximum(contact, hint_dark * drawn)
    contact *= 1 - lost
    # The darkest marks go to a form's turn from the light where it is in shadow, and to
    # contact. A fold or turn that lives only in the value (a painted fold, or a Scene
    # without depth) is a place darker than its own surroundings.
    valley = np.clip((_masked_blur(value, drawn, max(2., 10 * unit)) - value) / .12, 0, 1) * drawn
    # A massed part keeps its few big tones: no accents for turns inside it.
    turn = np.maximum(core, valley) * np.clip((dark - .15) / .35, 0, 1) * ~massed
    emph = np.clip(np.maximum(contact, turn), 0, 1) * (1 - lost)
    # Reflected light opens the far side of a shadow.
    shadow = dark * (1 - .45 * reflected * (1 - contact))
    hi = max(.7, float(np.percentile(value[drawn], 75))) if drawn.any() else 1.
    light = np.clip((value - hi) / max(1 - hi, 1e-3), 0, 1)
    light = np.where(drawn, light * np.clip((facing + .05) / .45, 0, 1), 0.)
    vloc = _local_value(value, scene.ids, accent_mask)
    # An accent (a red cloth) keeps its fold crests open and lit.
    light = np.maximum(light, accent_mask * .6 * np.clip((vloc - .62) / .3, 0, 1)
                       * np.clip((facing + .15) / .45, 0, 1))
    # Flesh takes white only in small touches on its top lights.
    light = np.where(warm * (1 - accent_mask) > .5, light ** 2.2, light)
    # A plane turned to the light and a little above the paper's value takes white too,
    # so a form whose lit edge is left without a line still separates from the sheet.
    light = np.maximum(light, .55 * np.clip((facing - .35) / .4, 0, 1)
                       * np.clip((value - PAPER_VALUE + .02) / .12, 0, 1) * (1 - warm))
    lit = np.where(drawn, np.clip((value - .58) / .22, 0, 1) * np.clip((facing + .1) / .4, 0, 1), 0.)
    angle = _axial_blend(np.asarray(scene.hatch, float), HAND_DIAGONAL, .6)
    grain = ndi.gaussian_filter(marks_rng.standard_normal((H, W)), max(2., 11 * unit))
    grain = np.clip(1 + .32 * grain / (grain.std() + 1e-9), .5, 1.5)
    ctx = {"scene": scene, "unit": unit, "H": H, "W": W, "drawn": drawn, "value": value,
           "warm": warm, "dark": dark, "angle": angle, "size": np.asarray(scene.size),
           "press": np.asarray(scene.press, float), "firm": np.ones((H, W), bool),
           "near": near, "near_scale": near_scale, "light2": light2, "accent": accent_mask,
           "noise": marks_rng.standard_normal((H, W)), "contact": np.clip(contact, 0, 1),
           "turn": turn, "lit": lit, "lost": lost, "grain": grain}
    ctx["edges"] = _region_edges(scene, drawn, unit)
    plan = _Plan()
    neutral = 1 - warm
    accent_f = accent_mask.astype(float)
    sanguine_sw = np.where(accent_mask[..., None], np.asarray(WET_SANGUINE), np.asarray(SWATCHES["sanguine"]))

    feather = _edge_feather(scene.ids, drawn, unit)
    # An outer edge facing the light is lost into the paper: no black tone gathers along it,
    # whatever value the Scene gives its rim.
    lit_rim = np.zeros(drawn.shape)
    if light2 is not None and drawn.any() and not drawn.all():
        to_paper = ndi.distance_transform_edt(drawn)
        gy, gx = np.gradient(ndi.gaussian_filter(to_paper, max(1., 2 * unit)))
        norm = np.hypot(gx, gy) + 1e-9
        out = -(gx * light2[0] + gy * light2[1]) / norm
        lit_rim = (np.clip(3 * out, 0, 1) * (1 - np.clip((to_paper - 20 * unit) / max(2., 16 * unit), 0, 1)) * drawn)
        # A mark reaches past its centre, so no dark mark is centred near enough to reach
        # the rim either; contact and occlusion shadow is kept wherever it falls.
        reach = int(2 * max(2., 12 * unit)) + 1
        lit_rim = ndi.maximum_filter(lit_rim, size=reach) * drawn * (1 - np.clip(contact, 0, 1))
    rim_keep = 1 - lit_rim
    # A fold: a place darker than its surroundings within its own region, judged on the
    # value before any tone is chosen, so a fold on a lit plane is still drawn.
    fold = _region_blur(value, scene.ids, drawn & ~massed, max(2., 14 * unit))
    # A form's rim, darker only because it turns away at the silhouette, is not a fold.
    fold = (np.clip((fold - value) / .05 - .1, 0, 1) * drawn * ~massed * (1 - lost)
            * _edge_feather(scene.ids, drawn, unit, 22.) ** 2 * rim_keep)
    # Flesh is toned against its own light, continuously, so a small step in the Scene's
    # value never splits a form into a lit half and a red half: the strokes thicken as
    # the form turns away, and only the top lights stay bare paper and take white.
    fleshy = drawn & (warm > .05)
    flesh_v = _region_blur(value, scene.ids, fleshy, max(2., 90 * unit), share=.3)
    flesh = np.clip((_own_light(flesh_v, scene.ids, fleshy) - flesh_v) / .5, 0, 1) * fleshy
    flesh = np.maximum(flesh, .6 * turn)
    # The terminator is one soft band across the form: the tone is spread over a band of
    # strokes whose number follows it, and the shadow side lightens again near its far
    # edge, where light comes back off the surroundings.
    flesh = _region_blur(flesh, scene.ids, fleshy, max(2., 55 * unit), share=.3) * fleshy
    reflect = (np.clip((flesh - .4) / .25, 0, 1) * (1 - _edge_feather(scene.ids, drawn, unit, 34.))
               * fleshy)
    flesh = flesh * (1 - .4 * reflect)
    ctx["flesh"] = flesh
    # 1. A light lay-in, rubbed a little: a half-tone that the strokes model over.
    red_lay = .4 * warm * flesh ** 1.4 * (.4 + .6 * feather)
    red_lay = np.where(accent_mask, .06 + .8 * (1 - vloc) ** 2, red_lay)
    # A large neutral plane (a sweater, a skirt) is a massed, rubbed tone, not a speckle
    # of hatching: more of its tone goes into the lay-in, less into the strokes.
    plane = (np.asarray(scene.size) <= 1) * neutral * ~massed
    black_lay = ((.4 + .25 * plane) * np.clip((shadow - .25) / .3, 0, 1) * (.6 + .4 * emph) * (.4 + .6 * neutral)
                 * (1 - .85 * accent_f * (1 - emph)) * (.35 + .65 * feather) * ~massed * rim_keep)
    _lay_in(plan, ctx, "sanguine", red_lay, marks_rng, swatch=sanguine_sw, press=.55)
    _lay_in(plan, ctx, "dark", black_lay, marks_rng, press=.55)
    # A broad stump on large neutral planes; flesh and the accent keep their strokes.
    broad = np.asarray(scene.size) <= 1
    soft = warm < .5
    plan.rub(max(1., 8. * unit), .78, where=broad & soft)
    plan.rub(max(.8, 3.2 * unit), .6, where=~broad & soft)
    plan.rub(max(.8, 2.6 * unit), .5, where=~soft & ~accent_mask)
    plan.rub(max(1., 5. * unit), .85, where=accent_mask)

    # 2. Modelling: irregular red strokes over flesh and warm colour; black hatching in the
    #    shadows, heaviest at the turns and contacts and open in reflected light; crossing
    #    strokes only in the deepest darks at a turn or contact.
    # Lit flesh stays bare paper: strokes begin only where the form starts to turn.
    # The half-tones are carried by the lay-in; strokes start where the form has clearly
    # turned, so a lit plane is never peppered with a few isolated, hair-like strokes.
    red_str = .8 * warm * np.clip((flesh - .06) / .7, 0, 1) ** 1.2 * (.5 + .5 * feather)
    # However lit, a hand keeps a few modelling strokes on the sides of its forms that
    # turn from the light (between the fingers, along the shadow edge of the back).
    if light2 is not None:
        presence = _shadow_side_band(scene.ids, drawn, warm, accent_mask, light2, unit)
        red_str = np.maximum(red_str, .42 * presence)
    # Flesh strokes follow the form: along the lines of equal tone where the tone turns,
    # the Scene's own hatch direction where it is flat.
    fy, fx = np.gradient(ndi.gaussian_filter(flesh_v, max(1., 4 * unit)))
    turning = np.clip(np.hypot(fx, fy) / (.0015 / max(unit, .2)), 0, 1)
    flow = _axial_blend(np.arctan2(fy, fx) + np.pi / 2, angle, turning)
    ctx["angle"] = np.where(warm > .5, flow, angle)
    red_str = np.where(accent_mask, np.clip(.04 + .96 * (1 - vloc) ** 2.2, 0, 1), red_str)
    _strokes(plan, ctx, "sanguine", red_str, marks_rng, swatch=sanguine_sw, weight=2.1, cell=12.,
             length=(18., 36.), group=(4, 8), gap=(1.6, 2.4), spread=.08, width=(.8, 1.25))
    ctx["angle"] = angle
    black_body = (np.clip((shadow - (.42 - .22 * neutral)) / .4, 0, 1) * (.55 + .45 * emph)
                  * (1 - .8 * accent_f * (1 - emph)) * (1 - .5 * plane * (1 - emph)))
    _hatch(plan, ctx, "dark", black_body * ~massed * (.5 + .5 * feather) * rim_keep, marks_rng, weight=.85,
           spacing=1.15)
    # Massed parts: long directional strokes, their number set by the massed tone.
    own = np.clip((_own_light(value, scene.ids, massed, 95) - value) / .45, 0, 1)
    hair = massed * np.clip(.2 + .6 * own + .4 * np.clip((shadow - .2) / .6, 0, 1), 0, 1)
    _strokes(plan, ctx, "dark", hair, marks_rng, cell=11., length=(30., 64.), group=(4, 8),
             gap=(1.8, 2.8), weight=1.5, spread=.07, width=(.9, 1.5), kind="mass")
    accents = emph * np.clip((shadow - .12) / .3, 0, 1) * (.55 + .45 * neutral) * rim_keep
    _strokes(plan, ctx, "dark", accents, marks_rng, cell=7., length=(5., 12.), group=(2, 4),
             gap=(2., 3.2), weight=1.05, spread=.3, width=(.9, 1.6), kind="turn")
    if hint_dark is not None:
        # Hinted creases and contacts take the darkest marks whatever their value: short,
        # pressed sanguine on flesh, black elsewhere and in the strongest flesh creases.
        hinted = hint_dark * drawn * (1 - lost)
        # Pressed strokes go along a hint's narrow ridges (a joint line, the gap between
        # fingers); a broad, soft hint (a palm's hollow) only deepens the tone a little.
        ridge = np.clip(2.5 * (hinted - ndi.gaussian_filter(hinted, max(1.5, 6 * unit))), 0, 1)
        hinted = np.clip(np.maximum(ridge, .35 * hinted), 0, 1)
        _strokes(plan, ctx, "sanguine", np.clip(1.3 * hinted * warm, 0, 1), hint_rng, cell=3.,
                 length=(3., 8.), group=(1, 3), gap=(1.4, 2.2), weight=1.3, spread=.35,
                 width=(.9, 1.5), kind="crease", swatch=sanguine_sw)
        _strokes(plan, ctx, "dark", np.clip(hinted * (neutral + .6 * warm * np.clip((hinted - .5) / .4, 0, 1)), 0, 1),
                 hint_rng, cell=3.5, length=(3., 7.), group=(1, 3), gap=(1.4, 2.2), weight=.9,
                 spread=.35, width=(.9, 1.4), kind="crease")
    # Folds inside a lit form keep their relative darks: a place darker than its own
    # surroundings takes light strokes along the fold, however light the form.
    # The pass runs even with no fold, so a fold appearing moves no other stroke.
    vy, vx = np.gradient(ndi.gaussian_filter(value, max(1., 3 * unit)))
    along = np.arctan2(vy, vx) + np.pi / 2
    ctx["angle"] = _axial_blend(along, angle, np.clip(np.hypot(vx, vy) / (.004 / max(unit, .2)), 0, 1))
    # Varied lengths, pressure tapering at both ends, a few broken: drawn, not ruled.
    _strokes(plan, ctx, "dark", .75 * fold * neutral, marks_rng, cell=8., length=(6., 40.),
             group=(1, 3), gap=(1.8, 3.2), weight=1.15, spread=.14, width=(.75, 1.35), kind="fold",
             pulls=6, breaks=.18)
    _strokes(plan, ctx, "sanguine", .6 * fold * warm * (1 - accent_f), marks_rng, cell=8.,
             length=(5., 26.), group=(1, 3), gap=(1.8, 3.2), weight=1.3, spread=.14,
             width=(.75, 1.3), kind="fold", swatch=sanguine_sw, pulls=6, breaks=.18)
    ctx["angle"] = angle
    deep = .7 * np.clip((dark - .8) / .15, 0, 1) * np.clip(1.8 * emph - .2, 0, 1) * rim_keep
    _hatch(plan, ctx, "dark", deep, marks_rng, offset=.72, spacing=1.1, weight=.9, kind="cross",
           length=.8)

    # 3. Contours, on the shadow side only, with black accents at the deepest turns.
    _contours(plan, ctx, marks_rng)

    # 4. White on the lit planes, in strokes, lightly rubbed.
    # A fold takes no white: not on it, and not from a stroke group seeded beside it.
    no_white = ndi.maximum_filter(np.clip(2 * fold, 0, 1), size=int(2 * max(6., 10 * unit)) + 1)
    light = light * (.3 + .7 * feather) * (1 - no_white)
    # White on flesh only where the graded tone is at its lightest.
    light = np.where((warm > .5) & ~accent_mask, light * np.clip(1 - flesh / .3, 0, 1), light)
    _strokes(plan, ctx, "white", light, marks_rng, cell=6.5, length=(5., 11.), group=(2, 4),
             weight=.95, spread=.25, width=(.8, 1.4), kind="light")
    _lay_in(plan, ctx, "white", .3 * np.clip((light - .7) / .3, 0, 1), marks_rng, press=.45)
    plan.rub(max(.6, 1.1 * unit), .4, where=light > .2)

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

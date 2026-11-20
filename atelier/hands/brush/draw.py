"""Stroke planning and drawing helpers for the loaded brush.

- `plan_strokes`: Hertzmann (1998) curved strokes for one brush radius.
- `hair_locks`: clumped, tapering strands along a flow field.
- `form_strokes`: strokes along or across a form, from a normal map or a shading image.

Every helper returns `Stroke`s; the painter chooses colours and calls `OilCanvas.drag`.
All coordinates are image pixels, x right and y down.
"""
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage as ndi


@dataclass
class Stroke:
    """A planned stroke. `width` and `pressure` are profiles along the path (a scalar or a
    short sequence); `width` is a share of the brush width. `size` suggests a brush width in
    px; `color` is an sRGB triple or None; `group` ties strands of one lock together;
    `relief` is the height scale to pass to `OilCanvas.drag(..., relief=)`."""
    path: np.ndarray
    width: object = 1.0
    pressure: object = 1.0
    size: float = None
    color: tuple = None
    group: int = 0
    relief: float = 1.0
    meta: dict = field(default_factory=dict)


def sample(image, stroke, how="start"):
    """The sRGB colour of `image` (H, W, 3) at a stroke's start, or its mean along the path."""
    raw = np.asarray(image)
    img = raw.astype(np.float64) / 255.0 if raw.dtype == np.uint8 else raw.astype(np.float64)
    p = np.asarray(stroke.path if isinstance(stroke, Stroke) else stroke, np.float64)
    xi = np.clip(np.rint(p[:, 0]).astype(int), 0, img.shape[1] - 1)
    yi = np.clip(np.rint(p[:, 1]).astype(int), 0, img.shape[0] - 1)
    if how == "start":
        return tuple(img[yi[0], xi[0]])
    if how == "mean":
        return tuple(img[yi, xi].mean(0))
    raise ValueError("how must be 'start' or 'mean'")


def _at(a, x, y):
    H, W = a.shape[:2]
    return a[min(max(int(round(y)), 0), H - 1), min(max(int(round(x)), 0), W - 1)]


def _inside(mask, x, y):
    if mask is None:
        return True
    H, W = mask.shape
    xi, yi = int(round(x)), int(round(y))
    return 0 <= xi < W and 0 <= yi < H and bool(mask[yi, xi])


# ----------------------------------------------------------------------------- Hertzmann
def plan_strokes(target, radius, canvas=None, *, threshold=0.06, mask=None, max_len=10, min_len=3,
                 curvature=0.6, f_sigma=0.5, f_grid=1.0, rng=None):
    """Hertzmann's curved strokes for one radius. `target` and `canvas` are sRGB (H, W, 3)
    in 0..1; `canvas=None` paints everywhere (the first layer). Grid cells whose mean colour
    error exceeds `threshold` get a stroke starting at their worst pixel; strokes step
    `radius` px along the normal to the blurred target's luminance gradient, low-passed by
    `curvature`, and stop after `max_len` points or once the canvas there already matches
    the target better than the stroke colour would."""
    R = float(radius)
    if R <= 0:
        raise ValueError("radius must be positive")
    rng = np.random.default_rng(0) if rng is None else rng
    tgt = np.asarray(target, np.float64)
    if tgt.ndim != 3 or tgt.shape[2] != 3:
        raise ValueError("target must be (H, W, 3)")
    H, W = tgt.shape[:2]
    if mask is not None and np.shape(mask) != (H, W):
        raise ValueError("mask must be (H, W)")
    if canvas is not None and np.shape(canvas) != (H, W, 3):
        raise ValueError("canvas must match the target")
    ref = np.stack([ndi.gaussian_filter(tgt[..., k], f_sigma * R) for k in range(3)], -1)
    lum = ref @ np.array([0.3, 0.59, 0.11])
    gx = ndi.sobel(lum, 1) / 8.0
    gy = ndi.sobel(lum, 0) / 8.0
    if canvas is None:
        diff = np.full((H, W), np.inf)
    else:
        diff = np.linalg.norm(np.asarray(canvas, np.float64) - ref, axis=-1)
    g = max(int(round(f_grid * R)), 1)
    out = []
    for y0 in range(0, H, g):
        for x0 in range(0, W, g):
            cell = diff[y0:y0 + g, x0:x0 + g]
            ok = np.ones(cell.shape, bool) if mask is None else np.asarray(mask[y0:y0 + g, x0:x0 + g], bool)
            if not ok.any():
                continue
            if canvas is not None and cell[ok].mean() <= threshold:
                continue
            cand = np.flatnonzero(ok)
            if canvas is None:
                k = int(cand[rng.integers(len(cand))])
            else:
                k = int(cand[np.argmax(cell.ravel()[cand])])
            yy, xx = y0 + k // cell.shape[1], x0 + k % cell.shape[1]
            col = ref[yy, xx]
            pts = [(float(xx), float(yy))]
            x, y = float(xx), float(yy)
            lx = ly = 0.0
            for i in range(1, max_len):
                rc = _at(ref, x, y)
                if i > min_len:
                    if canvas is not None:
                        if np.linalg.norm(rc - _at(canvas, x, y)) < np.linalg.norm(rc - col):
                            break
                    elif np.linalg.norm(rc - col) > 2.0 * threshold:
                        break
                gxx, gyy = _at(gx, x, y), _at(gy, x, y)
                if np.hypot(gxx, gyy) < 1e-4:
                    if i == 1:
                        a = rng.uniform(0, np.pi)
                        dx, dy = np.cos(a), np.sin(a)
                    else:
                        dx, dy = lx, ly
                else:
                    gn = np.hypot(gxx, gyy)
                    dx, dy = -gyy / gn, gxx / gn
                    if lx * dx + ly * dy < 0:
                        dx, dy = -dx, -dy
                    if i > 1:
                        dx = curvature * dx + (1 - curvature) * lx
                        dy = curvature * dy + (1 - curvature) * ly
                n = np.hypot(dx, dy) + 1e-12
                dx, dy = dx / n, dy / n
                x, y = x + R * dx, y + R * dy
                if not (-0.5 <= x < W - 0.5 and -0.5 <= y < H - 0.5):
                    break
                if mask is not None and not all(_inside(mask, x - R * dx * f, y - R * dy * f)
                                                for f in np.linspace(0, 1, int(np.ceil(R)) + 1)):
                    break
                lx, ly = dx, dy
                pts.append((x, y))
            out.append(Stroke(np.asarray(pts), size=2 * R, color=tuple(np.clip(col, 0, 1))))
    return out


# ----------------------------------------------------------------------------- fields
def _angles(flow):
    f = np.asarray(flow, np.float64)
    if f.ndim == 2:
        return np.cos(f), np.sin(f)
    if f.ndim == 3 and f.shape[2] == 2:
        n = np.hypot(f[..., 0], f[..., 1]) + 1e-12
        return f[..., 0] / n, f[..., 1] / n
    raise ValueError("flow must be an (H, W) angle field or (H, W, 2) vectors")


def _trace(fx, fy, mask, x, y, d0, n_steps, step, wave=None):
    """Integrate a path from (x, y) along the field (RK2), keeping the sense of travel."""
    pts = [(x, y)]
    dx, dy = d0
    for i in range(n_steps):
        def dirn(px, py, ref):
            vx, vy = _at(fx, px, py), _at(fy, px, py)
            if vx * ref[0] + vy * ref[1] < 0:
                vx, vy = -vx, -vy
            if wave is not None:
                a = wave(len(pts) * step)
                ca, sa = np.cos(a), np.sin(a)
                vx, vy = ca * vx - sa * vy, sa * vx + ca * vy
            return vx, vy
        k1 = dirn(x, y, (dx, dy))
        k2 = dirn(x + 0.5 * step * k1[0], y + 0.5 * step * k1[1], k1)
        nx_, ny_ = x + step * k2[0], y + step * k2[1]
        if not _inside(mask, nx_, ny_):
            break
        x, y = nx_, ny_
        dx, dy = k2
        pts.append((x, y))
    return np.asarray(pts)


def _seeds(mask, n, rng, H, W):
    if mask is None:
        return np.stack([rng.uniform(0, W, n), rng.uniform(0, H, n)], 1)
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return np.zeros((0, 2))
    k = rng.integers(len(xs), size=n)
    return np.stack([xs[k] + rng.random(n), ys[k] + rng.random(n)], 1) - 0.5


# ----------------------------------------------------------------------------- hair
def hair_locks(flow, mask=None, *, n=40, length=80.0, width=14.0, strands=5, clump=0.7,
               curl=0.25, wave=40.0, step=1.5, roots=None, seed=0):
    """Locks of hair as clumped, tapering strands along a flow field.

    `flow` is an (H, W) angle field (radians, the direction the hair grows) or (H, W, 2)
    vectors. Each lock starts inside `mask`, grows along the flow for about `length` px with a
    slow wave (`curl` radians, `wave` px period), and is split into `strands` strokes whose
    spread across the lock narrows toward the tip by `clump` (0 = parallel, 1 = meeting at a
    point). `roots` (a mask) says where locks may start, if not anywhere in `mask`; they
    then grow anywhere inside `mask`. Strands are staggered in length and taper to a point.
    Returns `Stroke`s with
    `group` set to the lock's index and `size` a suggested brush width.
    """
    if n < 0 or length <= 0 or width <= 0 or strands < 1 or not 0 <= clump <= 1:
        raise ValueError("bad hair_locks parameters")
    if not np.isfinite(step) or step <= 0 or not np.isfinite(wave) or wave <= 0 or not np.isfinite(curl):
        raise ValueError("step and wave must be positive, curl finite")
    rng = np.random.default_rng(seed)
    fx, fy = _angles(flow)
    H, W = fx.shape
    if mask is not None and np.shape(mask) != (H, W) or roots is not None and np.shape(roots) != (H, W):
        raise ValueError("mask and roots must match the flow field")
    out = []
    start = mask if roots is None else (np.asarray(roots, bool) if mask is None else np.asarray(roots, bool) & mask)
    for li, (x0, y0) in enumerate(_seeds(start, n, rng, H, W)):
        Ll = length * rng.uniform(0.6, 1.25)
        wl = width * rng.uniform(0.7, 1.3)
        ph = rng.uniform(0, 2 * np.pi)
        lam = wave * rng.uniform(0.7, 1.4)
        amp = curl * rng.uniform(0.5, 1.2)
        d0 = (_at(fx, x0, y0), _at(fy, x0, y0))
        spine = _trace(fx, fy, mask, x0, y0, d0, int(Ll / step), step,
                       wave=lambda s, ph=ph, lam=lam, amp=amp: amp * np.sin(2 * np.pi * s / lam + ph))
        if len(spine) < 4:
            continue
        seg = np.hypot(*np.diff(spine, axis=0).T)
        s = np.concatenate([[0], np.cumsum(seg)])
        t = s / s[-1]
        tx, ty = np.gradient(spine[:, 0]), np.gradient(spine[:, 1])
        tn = np.hypot(tx, ty) + 1e-9
        nx, ny = -ty / tn, tx / tn
        base = np.linspace(-0.5, 0.5, strands) * wl if strands > 1 else np.zeros(1)
        base = base + rng.normal(0, 0.08 * wl, strands)
        for k in range(strands):
            frac = rng.uniform(0.7, 1.0) if strands > 1 else 1.0
            keep = t <= frac
            if keep.sum() < 3:
                continue
            tk = t[keep] / frac
            wander = np.cumsum(rng.normal(0, 1, keep.sum()))
            wander = ndi.gaussian_filter1d(wander - wander.mean(), 3.0) * 0.02 * wl
            o = base[k] * (1 - clump * tk ** 1.2) + wander
            path = np.stack([spine[keep, 0] + nx[keep] * o, spine[keep, 1] + ny[keep] * o], 1)
            if mask is not None:
                inside = np.array([_inside(mask, px, py) for px, py in path])
                if not inside[0]:
                    continue
                stop = np.flatnonzero(~inside)
                if len(stop):
                    path = path[:stop[0]]
                if len(path) < 3:
                    continue
            out.append(Stroke(path, width=[0.7, 1.0, 0.85, 0.55, 0.25, 0.08],
                              pressure=[0.7, 0.95, 0.8, 0.55, 0.3],
                              size=max(1.5, 1.8 * wl / max(strands, 1)), group=li))
    return out


# ----------------------------------------------------------------------------- form
def form_strokes(guide, mask=None, *, mode="along", spacing=8.0, length=30.0, size=6.0,
                 smooth=2.0, step=1.0, encoded=False, seed=0):
    """Strokes that follow a form. `guide` is a normal map (H, W, 3; signed components in
    -1..1, or 0..1 encoded with `encoded=True`; x right, y down) or a shading image (H, W). The across-form direction is
    the normal's (nx, ny), or the shading gradient; `mode="across"` follows it (cross-contour
    strokes that turn the form), `mode="along"` follows its perpendicular (the isophotes,
    strokes that run the length of the form). Strokes are seeded on a jittered grid of
    `spacing` px inside `mask` and run `length` px centred on the seed."""
    if mode not in ("along", "across"):
        raise ValueError("mode must be 'along' or 'across'")
    if spacing <= 0 or length <= 0 or size <= 0 or not np.isfinite(step) or step <= 0:
        raise ValueError("spacing, length, size and step must be positive")
    rng = np.random.default_rng(seed)
    g = np.asarray(guide, np.float64)
    if g.ndim == 3:
        if g.shape[2] < 2:
            raise ValueError("a normal map needs at least x and y channels")
        n = g[..., :2] * 2.0 - 1.0 if encoded else g[..., :2]
        dx, dy = n[..., 0], n[..., 1]
    elif g.ndim == 2:
        s = ndi.gaussian_filter(g, smooth)
        dy, dx = np.gradient(s)
    else:
        raise ValueError("guide must be (H, W, 3) normals or (H, W) shading")
    H, W = dx.shape
    if mask is not None and np.shape(mask) != (H, W):
        raise ValueError("mask must match the guide")
    # smooth the direction as an orientation (doubled angle), so signs do not cancel
    mag = np.hypot(dx, dy)
    th = np.arctan2(dy, dx)
    c2 = ndi.gaussian_filter(mag * np.cos(2 * th), smooth)
    s2 = ndi.gaussian_filter(mag * np.sin(2 * th), smooth)
    th = 0.5 * np.arctan2(s2, c2)
    if mode == "along":
        th = th + np.pi / 2
    fx, fy = np.cos(th), np.sin(th)
    out = []
    ys = np.arange(spacing * 0.5, H, spacing)
    xs = np.arange(spacing * 0.5, W, spacing)
    for y0 in ys:
        for x0 in xs:
            x = x0 + rng.uniform(-0.45, 0.45) * spacing
            y = y0 + rng.uniform(-0.45, 0.45) * spacing
            if not (0 <= x < W and 0 <= y < H) or not _inside(mask, x, y):
                continue
            Lk = length * rng.uniform(0.7, 1.2)
            d0 = (_at(fx, x, y), _at(fy, x, y))
            a = _trace(fx, fy, mask, x, y, d0, int(Lk / 2 / step), step)
            b = _trace(fx, fy, mask, x, y, (-d0[0], -d0[1]), int(Lk / 2 / step), step)
            path = np.vstack([b[::-1], a[1:]])
            if len(path) < 3:
                continue
            if rng.random() < 0.5:
                path = path[::-1]
            out.append(Stroke(path, width=[0.75, 1.0, 1.0, 0.7], pressure=[0.6, 1.0, 0.9, 0.5],
                              size=size * rng.uniform(0.85, 1.15)))
    rng.shuffle(out)
    return out

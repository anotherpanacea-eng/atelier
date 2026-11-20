"""Shade cloth with interpolated normals: an opt-in pass after `render_items`.

`render_scene` lights each triangle by its own winding normal, which is right for furniture and
wrong for cloth: at a close crop a folded sheet shows its facets. A builder can give a mesh
per-vertex normals (`mesh.vertex_normals`, an array shaped like `mesh.vertices`, which the
renderer ignores). `soft_render` renders as `render_items` does, then, for every pixel that shows
one of those meshes, finds the triangle it shows (a second depth pass over those triangles only),
interpolates the vertex normals across it, and recomputes the light with the same ambient, key
light, lamps and cast shadows. The colours, ids, depth and form of the Scene stay as rendered.
"""
import numpy as np

from atelier.hands.pastel import rgb2lab
from atelier.checks.objects.camera import _linear, _primary, _shadowed, _srgb, _unit, _vector3
from atelier.checks.objects.kit import LIGHT, collect, render_items
from atelier.checks.objects.lighting import irradiance, visibility


def vertex_normals(vertices, triangles, outward, *, weld=1e-7):
    """Per-vertex normals for triangles that do not share vertices (as `Parts` builds them):
    vertices at the same place (within `weld`) are welded, the area-weighted face normals
    around each are averaged, and each corner keeps the side of its own face's winding normal.
    Corners whose neighbours turn by more than ~70 degrees keep their face normal (a hard edge)."""
    v = np.asarray(vertices, dtype=float)
    t = np.asarray(triangles)
    tri = v[t]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    unit_fn = fn / np.maximum(np.linalg.norm(fn, axis=1, keepdims=True), 1e-18)
    if outward is not None:
        unit_fn = unit_fn * np.sign(np.einsum("ij,ij->i", unit_fn, outward) + 1e-30)[:, None]
    key = np.round(v / weld).astype(np.int64)
    _, inv = np.unique(key, axis=0, return_inverse=True)
    inv = inv.ravel()
    acc = np.zeros((inv.max() + 1, 3))
    corner = t.ravel()
    np.add.at(acc, inv[corner], np.repeat(fn * np.sign(np.einsum("ij,ij->i", fn, unit_fn))[:, None], 3, 0))
    out = np.zeros_like(v)
    smooth = _unit_rows(acc[inv[corner]])
    face = np.repeat(unit_fn, 3, 0)
    hard = np.einsum("ij,ij->i", smooth, face) < .35
    smooth[hard] = face[hard]
    out[corner] = smooth
    return out


def _lab_to_linear(lab):
    """Linear RGB of Lab colours, the exact inverse of rgb2lab(_srgb(.)) with no clipping."""
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f > 0.206893, f ** 3, (f - 16 / 116) / 7.787) * np.array([0.95047, 1.0, 1.08883])
    M = np.array([[3.2404542, -1.5371385, -0.4985314], [-0.9692660, 1.8760108, 0.0415560],
                  [0.0556434, -0.2040259, 1.0572252]])
    return xyz @ M.T


def _soften(values, ys, xs, ids, shape, sigma):
    """Gaussian-blur per-pixel values within each part's own pixels (normalised convolution)."""
    from scipy import ndimage as ndi
    out = values.copy()
    for part in np.unique(ids):
        own = ids == part
        img = np.zeros(shape)
        wt = np.zeros(shape)
        img[ys[own], xs[own]] = values[own]
        wt[ys[own], xs[own]] = 1.0
        num = ndi.gaussian_filter(img, sigma)
        den = ndi.gaussian_filter(wt, sigma)
        out[own] = num[ys[own], xs[own]] / np.maximum(den[ys[own], xs[own]], 1e-9)
    return out


def _unit_rows(a):
    return a / np.maximum(np.linalg.norm(a, axis=-1, keepdims=True), 1e-18)


def soft_meshes(meshes):
    return [m for m in meshes if getattr(m, "vertex_normals", None) is not None]


def soft_render(camera, items, width, height, *, light=LIGHT, extra=(), lamps=(), ambient=.32, key=.68,
                glow=None, even=0.0, hue_lock=None, soften=1.5):
    """`render_items` with every mesh that carries `vertex_normals` shaded smoothly (see the module
    notes); soften as in `reshade`. With no such mesh the result is exactly `render_items`'s."""
    lamps, items, extra = tuple(lamps), list(items), list(extra)
    scene = render_items(camera, items, width, height, light=light, extra=extra, lamps=lamps, ambient=ambient,
                         key=key, glow=glow, even=even)
    meshes = extra + collect(items).meshes
    reshade(scene, camera, meshes, light=light, lamps=lamps, ambient=ambient, key=key, glow=glow, soften=soften)
    if hue_lock:
        from atelier.checks.objects.palette import lock_hue
        for prefix, options in hue_lock.items():
            lock_hue(scene, prefix, **(options or {}))
    return scene


def reshade(scene, camera, meshes, *, light=LIGHT, lamps=(), ambient=.32, key=.68, glow=None, soften=1.5,
            readback=True):
    """Re-light the pixels of the soft meshes in place. Returns the boolean mask it changed.

    soften (pixels) blurs each lamp's shadow visibility within each soft part, which melts the
    steps a few shadow samples leave in a penumbra and the facets of the casting edge."""
    H, W = scene.ids.shape
    soft = soft_meshes(meshes)
    changed = np.zeros((H, W), bool)
    if not soft:
        return changed
    tris = np.concatenate([m.vertices[m.triangles] for m in soft])
    corner_n = np.concatenate([m.vertex_normals[m.triangles] for m in soft])
    colors = np.concatenate([m.color for m in soft])
    owner = np.concatenate([np.full(len(m.triangles), k) for k, m in enumerate(soft)])
    ids = np.array([scene.parts[m.name] for m in soft])
    rays = camera.rays(W, H)
    depth, face = _primary(camera, tris, rays, W, H)
    shown = np.isin(scene.ids, ids) & (face >= 0)
    if getattr(scene, "projection", None) is not None:
        ref = scene.projection.depth
        with np.errstate(invalid="ignore"):
            shown &= np.isfinite(ref) & (np.abs(depth - ref) <= 1e-6 * np.maximum(1, np.abs(ref)))
        shown &= ~scene.projection.pane
    f = face[shown]
    shown_ids = scene.ids[shown]
    good = ids[owner[f]] == shown_ids
    ys, xs = np.nonzero(shown)
    ys, xs, f = ys[good], xs[good], f[good]
    if not len(f):
        return changed
    ray = rays[ys, xs]
    pts = camera.eye + ray * depth[ys, xs, None]
    a, b, c = tris[f, 0], tris[f, 1], tris[f, 2]
    v0, v1, v2 = b - a, c - a, pts - a
    d00, d01, d11 = (np.einsum("ij,ij->i", p, q) for p, q in ((v0, v0), (v0, v1), (v1, v1)))
    d20, d21 = np.einsum("ij,ij->i", v2, v0), np.einsum("ij,ij->i", v2, v1)
    den = np.where(np.abs(d00 * d11 - d01 * d01) > 1e-30, d00 * d11 - d01 * d01, 1.0)
    wb = (d11 * d20 - d01 * d21) / den
    wc = (d00 * d21 - d01 * d20) / den
    w = np.clip(np.stack([1 - wb - wc, wb, wc], 1), 0, 1)
    n = _unit_rows(np.einsum("ik,ikj->ij", w, corner_n[f]))

    light = _unit(_vector3(light, "light"), "light")
    lamps = tuple(lamps)
    legacy = not lamps and not glow and ambient == .32 and key == .68
    all_tris = np.concatenate([m.vertices[m.triangles] for m in meshes])
    factor = np.full((len(f), 3), float(ambient))
    if legacy or key:
        diffuse = np.clip(n @ light, 0, 1)
        cast = diffuse > 0
        if cast.any():
            diffuse[cast] *= ~_shadowed(pts[cast], light, all_tris)
        factor += key * diffuse[:, None]
    if lamps:
        col_lin = _linear(colors[f])
        face_n = _unit_rows(np.cross(b - a, c - a))
        cast = [k for k, lamp in enumerate(lamps) if lamp.shadows]
        # With no key light and one shadow-casting lamp, the rendered pixel already holds that
        # lamp's visibility: read it back where the face is lit well enough to read it, and test
        # shadows afresh only for the rest.
        readback = readback and len(cast) == 1 and not (legacy or key) and not glow
        for k, lamp in enumerate(lamps):
            lc = _linear(np.asarray(lamp.color))
            e_soft = irradiance(lamp, pts, n)
            vis = np.ones(len(f))
            if lamp.shadows:
                todo = e_soft > 0
                if readback:
                    ch = int(np.argmax(lc * col_lin.mean(0)))
                    rendered = _lab_to_linear(scene.want[ys, xs])[:, ch]
                    other = np.zeros(len(f))
                    for j, o in enumerate(lamps):
                        if j != k:
                            other += irradiance(o, pts, face_n) * .68 * _linear(np.asarray(o.color))[ch]
                    e_face = irradiance(lamp, pts, face_n) * .68 * lc[ch] * col_lin[:, ch]
                    readable = e_face > 1e-4
                    base = col_lin[readable, ch] * (ambient + other[readable])
                    vis[readable] = np.clip((rendered[readable] - base) / e_face[readable], 0, 1)
                    todo &= ~readable
                if todo.any():
                    casters = [m for m in meshes if m.name not in lamp.ignore]
                    ctris = (np.concatenate([m.vertices[m.triangles] for m in casters]) if casters
                             else np.empty((0, 3, 3)))
                    vis[todo] = visibility(lamp, pts[todo], ctris)
                if soften > 0:
                    vis = _soften(vis, ys, xs, scene.ids[ys, xs], (H, W), soften)
            factor += .68 * (e_soft * vis)[:, None] * lc
    rgb = _linear(colors[f]) * factor
    for name, strength in (glow or {}).items():
        own = np.array([m.name == name for m in soft])[owner[f]]
        rgb += own[:, None] * strength * _linear(colors[f])
    scene.want[ys, xs] = rgb2lab(_srgb(rgb))
    changed[ys, xs] = True
    return changed

"""Splat: surfels sampled from a perspective Scene, drawn as anisotropic Gaussian splats.

An experimental medium. The visible surfaces of an object-kit Scene (or of plain G-buffers) are
sampled into small oriented discs (surfels): position, normal, colour, and two radii, the long one
along the surface's form direction. Each disc is projected to the screen as an elliptical Gaussian
(EWA splatting: the disc's covariance through the Jacobian of the perspective projection), so it is
foreshortened by the angle between its normal and the view. Discs are sorted far to near and
alpha-blended. An optional screen-space pixel grid and an optional degraded, low-light camera pass
follow.

    from atelier.kit.mediums.scene_splat import render_splat
    rgb = render_splat(scene, preset="cctv", seed=1, accent=("coat",))   # H x W x 3 uint8

`scene` is a Scene from `atelier.checks.objects.camera.render_scene` (or `kit.render_items`), which carries
`projection.camera` and `projection.depth`, or a dict of buffers; see `render_splat`.
Every random choice comes from one seeded numpy generator; the same inputs give the same pixels.
"""
from dataclasses import dataclass, replace
import io
import time

import numpy as np
from PIL import Image
from scipy import ndimage
from scipy.spatial import cKDTree

from atelier.hands.pastel import lab2rgb, rgb2lab


@dataclass(frozen=True)
class Preset:
    """Splat parameters. Sizes are in pixels at the reference width of 580."""

    spacing: float = 3.0       # sample spacing across the form, before size variation (px)
    cover: float = .75         # disc half-width across the form, as a multiple of the spacing
    elong: float = 2.6         # long radius along the form / short radius
    dist_pow: float = .7       # 0: same screen size at every depth; 1: same world size
    curv: float = 1.2          # how strongly curvature shrinks discs
    size_min: float = .5       # clamp of the size factor
    size_max: float = 2.4
    size_jitter: float = .22   # lognormal sigma of each disc's size
    angle_jitter: float = 7.0  # degrees of each disc's turn about its normal
    tone_jitter: float = .035  # lightness jitter of each disc (fraction)
    opacity: float = .92
    edge: float = .35          # 0: soft Gaussian; toward 1: a firmer edge
    tilt_comp: float = .5      # partial compensation of foreshortening, so grazing planes still tile
    edge_keep: float = .12     # smallest fraction of the long radius kept at a part's outline
    pixel: int = 0             # screen-space block size (0 or None: no grid)
    pixel_mode: str = "mean"   # "mean" (block average) or "nearest"
    night: float = 0.0         # 0: the scene's own light only; 1: that light times a lamp at the camera
    lamp: tuple | None = None  # world position of a point lamp; None with night>0 puts it beside the lens
    lamp_power: float = 11.0   # the lamp's fixed intensity: unit light at sqrt(lamp_power) metres
    degrade: bool = False      # sensor noise, channel offset, crushed blacks, compression blocks, scanlines
    ground: float = .55        # the toned ground under the discs: blurred scene colour times this


PRESETS = {
    "pointillist": Preset(spacing=3.6, cover=.6, elong=2.4, edge=.7, opacity=.95, tone_jitter=.09),
    "mosaic": Preset(spacing=4.5, cover=.85, elong=2.2, edge=.2, size_max=2.0, pixel=9),
    "cctv": Preset(spacing=3.5, cover=.85, elong=2.2, edge=.15, tone_jitter=.02, pixel=3,
                   night=1.0, degrade=True),
}
REF_WIDTH = 580


# ----------------------------------------------------------------------------- reading the scene
def _buffers(scene):
    """(srgb HxWx3 in [0,1], depth HxW, ids HxW, form HxW or None, camera, parts dict)."""
    if isinstance(scene, dict):
        b = scene
        depth = np.asarray(b["depth"], float)
        H, W = depth.shape
        if "lab" in b:
            rgb = lab2rgb(np.asarray(b["lab"], float))
        else:
            raw = np.asarray(b["color"])
            rgb = raw.astype(float)
            # Integers are 0..255. Floats are [0,1], or 0..255 when anything is above 1.
            if np.issubdtype(raw.dtype, np.integer) or rgb.max(initial=0.0) > 1.0:
                rgb = rgb / 255.0
        ids = np.asarray(b.get("ids", np.where(np.isfinite(depth), 1, 0)), np.int64)
        form = b.get("form")
        cam = b["camera"]
        parts = dict(b.get("parts", {}))
    else:
        proj = getattr(scene, "projection", None)
        if proj is None:
            raise ValueError("scene needs a projection (camera and depth); render it with the object kit")
        depth = np.asarray(proj.depth, float)
        rgb = lab2rgb(np.asarray(scene.want, float))
        ids = np.asarray(scene.ids, np.int64)
        form = getattr(scene, "form", None)
        cam = proj.camera
        parts = dict(getattr(scene, "parts", {}))
    if rgb.shape[:2] != depth.shape or ids.shape != depth.shape:
        raise ValueError("colour, depth and ids must share one H x W")
    return np.clip(rgb, 0, 1), depth, ids, (None if form is None else np.asarray(form, float)), cam, parts


def _palette(rgb, ids, parts, accent):
    """Greys for everything except the accent parts, which keep their colour."""
    if accent is None:
        return rgb
    lab = rgb2lab(rgb)
    keep = np.zeros(ids.shape, bool)
    for name in accent:
        if name in parts:
            keep |= ids == parts[name]
    lab[~keep, 1:] = 0
    return np.clip(lab2rgb(lab), 0, 1)


def _focal(cam, H):
    return H / (2 * np.tan(np.deg2rad(cam.vfov) / 2))


def _geometry(cam, depth, ids):
    """World points, unit normals toward the eye, the pixel derivatives of position, and a validity mask.

    Every valid pixel gets a finite unit normal and finite derivatives, however thin its part."""
    H, W = depth.shape
    valid = np.isfinite(depth)
    rays = cam.rays(W, H)
    P = cam.eye + rays * np.where(valid, depth, 0)[..., None]
    back = -rays / np.linalg.norm(rays, axis=-1, keepdims=True)    # unit, toward the eye
    f = _focal(cam, H)
    foot = np.where(valid, depth, 1) / f                    # metres per pixel at that depth

    def deriv(axis):
        fwd = np.roll(P, -1, axis) - P
        bwd = P - np.roll(P, 1, axis)
        idf = np.roll(ids, -1, axis) == ids
        idb = np.roll(ids, 1, axis) == ids
        edge_hi = np.zeros(ids.shape, bool)
        edge_lo = np.zeros(ids.shape, bool)
        if axis == 0:
            edge_hi[-1], edge_lo[0] = True, True
        else:
            edge_hi[:, -1], edge_lo[:, 0] = True, True
        lim = 6 * foot
        okf = idf & ~edge_hi & valid & np.roll(valid, -1, axis) & (np.linalg.norm(fwd, axis=-1) < lim)
        okb = idb & ~edge_lo & valid & np.roll(valid, 1, axis) & (np.linalg.norm(bwd, axis=-1) < lim)
        both = okf & okb
        d = np.where(both[..., None], (fwd + bwd) / 2, np.where(okf[..., None], fwd, np.where(okb[..., None], bwd, 0)))
        return d, okf | okb

    dx, okx = deriv(1)
    dy, oky = deriv(0)
    n = np.cross(dx, dy)
    ln = np.linalg.norm(n, axis=-1)
    good = valid & okx & oky & (ln > 1e-14)
    n = n / np.maximum(ln, 1e-14)[..., None]
    # Pixels without a usable normal (one-pixel slivers, thin poles, isolated pixels) take it from the
    # nearest good pixel of the same part at about the same depth, never from another part.
    need = valid & ~good
    if need.any():
        n, dx, dy, filled = _recover(n, dx, dy, good, need, ids, depth)
        need &= ~filled
    if need.any():
        # Nothing to borrow: a missing derivative is the screen step at that depth (the surface
        # faces the view along that axis), and the normal comes from the derivatives so completed.
        sx = cam.right[None, None] * foot[..., None]
        sy = -cam.up[None, None] * foot[..., None]
        fx = np.where((need & ~okx)[..., None], sx, dx)
        fy = np.where((need & ~oky)[..., None], sy, dy)
        m = np.cross(fx, fy)
        lm = np.linalg.norm(m, axis=-1, keepdims=True)
        m = np.where(lm > 1e-14, m / np.maximum(lm, 1e-14), back)
        n = np.where(need[..., None], m, n)
        dx = np.where(need[..., None], fx, dx)
        dy = np.where(need[..., None], fy, dy)
    toward = np.where(valid[..., None], cam.eye - P, back)
    n = np.where((np.einsum("...i,...i->...", n, toward) < 0)[..., None], -n, n)
    return P, n, dx, dy, foot, valid


def _recover(n, dx, dy, good, need, ids, depth, depth_tol=.1):
    """Copy normal and derivatives into `need` pixels from the nearest `good` pixel of the same part
    whose depth is within depth_tol (a fraction of the depth). Returns n, dx, dy and the filled mask."""
    n, dx, dy = n.copy(), dx.copy(), dy.copy()
    filled = np.zeros(need.shape, bool)
    for pid in np.unique(ids[need]):
        part = ids == pid
        gy, gx = np.nonzero(good & part)
        if not len(gy):
            continue
        ty, tx = np.nonzero(need & part)
        dg, dt = depth[gy, gx], depth[ty, tx]
        # The nearest few donors first; the first of them at a compatible depth wins.
        k = min(16, len(gy))
        _, j = cKDTree(np.stack([gy, gx], 1)).query(np.stack([ty, tx], 1), k=k)
        j = np.asarray(j).reshape(len(ty), k)
        ok = np.abs(dg[j] - dt[:, None]) <= depth_tol * dt[:, None]
        pick = np.where(ok.any(1), j[np.arange(len(ty)), ok.argmax(1)], -1)
        # Otherwise the nearest of all donors at a compatible depth, if any (an exact search).
        if k < len(gy):
            for i in np.flatnonzero(pick < 0):
                cand = np.flatnonzero(np.abs(dg - dt[i]) <= depth_tol * dt[i])
                if len(cand):
                    pick[i] = cand[np.argmin((gy[cand] - ty[i]) ** 2 + (gx[cand] - tx[i]) ** 2)]
        sel = pick >= 0
        ty, tx, sy, sx = ty[sel], tx[sel], gy[pick[sel]], gx[pick[sel]]
        n[ty, tx], dx[ty, tx], dy[ty, tx] = n[sy, sx], dx[sy, sx], dy[sy, sx]
        filled[ty, tx] = True
    return n, dx, dy, filled


def _curvature(n, ids, valid):
    """Normal change per pixel, smoothed, zero across part boundaries."""
    c = np.zeros(ids.shape)
    for axis in (0, 1):
        same = (np.roll(ids, -1, axis) == ids) & valid
        dn = np.linalg.norm(np.roll(n, -1, axis) - n, axis=-1)
        c += np.where(same, dn, 0)
    return ndimage.gaussian_filter(c, 1.5)


def _form_dir(form, n, dx, dy):
    """A unit world tangent in the surface along the authored screen form direction.

    Without an authored form, the direction of least normal change (the long axis of a cylinder)."""
    if form is None:
        gx = np.roll(n, -1, 1) - n
        gy = np.roll(n, -1, 0) - n
        jxx = ndimage.gaussian_filter(np.einsum("...i,...i->...", gx, gx), 2)
        jyy = ndimage.gaussian_filter(np.einsum("...i,...i->...", gy, gy), 2)
        jxy = ndimage.gaussian_filter(np.einsum("...i,...i->...", gx, gy), 2)
        form = .5 * np.arctan2(2 * jxy, jxx - jyy) + np.pi / 2
    t = np.cos(form)[..., None] * dx + np.sin(form)[..., None] * dy
    t = t - np.einsum("...i,...i->...", t, n)[..., None] * n
    lt = np.linalg.norm(t, axis=-1, keepdims=True)
    # Fallback: a unit vector in the surface plane, from the world axis least along the normal.
    axis = np.where((np.abs(n[..., 1]) < .9)[..., None], (0.0, 1.0, 0.0), (1.0, 0.0, 0.0))
    fallback = np.cross(n, axis)
    lf = np.linalg.norm(fallback, axis=-1, keepdims=True)
    fallback = np.where(lf > 1e-12, fallback / np.maximum(lf, 1e-12), (1.0, 0.0, 0.0))
    return np.where(lt > 1e-12, t / np.maximum(lt, 1e-12), fallback)


def _edge_distance(ids):
    """Pixels from each pixel to the nearest pixel of another part."""
    edge = np.zeros(ids.shape, bool)
    edge[:, :-1] |= ids[:, :-1] != ids[:, 1:]
    edge[:, 1:] |= ids[:, :-1] != ids[:, 1:]
    edge[:-1] |= ids[:-1] != ids[1:]
    edge[1:] |= ids[:-1] != ids[1:]
    if not edge.any():
        return np.full(ids.shape, 1e6)
    return ndimage.distance_transform_edt(~edge)


# ----------------------------------------------------------------------------- surfels
def _sample(size_px, valid, spacing, rng):
    """Stratified samples whose local spacing follows size_px: a jittered grid per size octave."""
    H, W = size_px.shape
    level = np.floor(np.log2(np.maximum(size_px, 1e-6)))
    ys, xs = [], []
    for L in np.unique(level[valid]):
        s = max(1.0, spacing * 2.0 ** L)
        gy, gx = np.mgrid[0:H:s, 0:W:s]
        gx = gx + rng.random(gx.shape) * s
        gy = gy + rng.random(gy.shape) * s
        xi, yi = np.clip(gx.astype(int), 0, W - 1), np.clip(gy.astype(int), 0, H - 1)
        keep = valid[yi, xi] & (level[yi, xi] == L)
        xs.append(gx[keep])
        ys.append(gy[keep])
    if not xs:                      # nothing visible: no samples
        return np.zeros(0), np.zeros(0)
    return np.concatenate(xs), np.concatenate(ys)


def surfels(scene, preset="pointillist", seed=1, accent=None, **overrides):
    """Sample the visible surfaces into surfels. Returns a dict of arrays (one row per surfel)."""
    p = _preset(preset, overrides)
    rgb, depth, ids, form, cam, parts = _buffers(scene)
    rgb = _palette(rgb, ids, parts, accent)
    H, W = depth.shape
    rng = np.random.default_rng(seed)
    scale = W / REF_WIDTH
    P, n, dx, dy, foot, valid = _geometry(cam, depth, ids)
    curv = _curvature(n, ids, valid)
    zref = np.median(depth[valid]) if valid.any() else 1.0
    zz = np.where(valid, depth, zref)
    size = (zref / zz) ** p.dist_pow / (1 + p.curv * 6 * curv)
    size = np.clip(size, p.size_min, p.size_max)
    spacing = p.spacing * scale
    # Near a part's outline the discs shrink (the long radius most) and are sampled more densely,
    # so silhouettes stay drawn and thin parts stay continuous.
    reach = p.cover * spacing * size * p.elong
    shrink = np.clip((_edge_distance(ids) + .5) / np.maximum(reach, 1e-6), p.edge_keep, 1)
    size = size * np.sqrt(shrink)
    x, y = _sample(size, valid, spacing, rng)
    xi, yi = np.clip(x.astype(int), 0, W - 1), np.clip(y.astype(int), 0, H - 1)
    t = _form_dir(form, n, dx, dy)
    nn, tt = n[yi, xi], t[yi, xi]
    # A little turn of each disc about its own normal.
    a = np.deg2rad(rng.normal(0, p.angle_jitter, len(x)))
    bb = np.cross(nn, tt)
    tt = np.cos(a)[:, None] * tt + np.sin(a)[:, None] * bb
    bb = np.cross(nn, tt)
    # Screen size -> world radius at that depth; partial compensation of foreshortening.
    view = cam.eye - P[yi, xi]
    view /= np.maximum(np.linalg.norm(view, axis=-1, keepdims=True), 1e-12)
    cos = np.clip(np.abs(np.einsum("ij,ij->i", nn, view)), .08, 1)
    jit = np.exp(rng.normal(0, p.size_jitter, len(x)))
    across = p.cover * spacing * size[yi, xi] * jit * foot[yi, xi] / cos ** p.tilt_comp
    along = across * p.elong * np.sqrt(shrink[yi, xi])
    # Colour: the scene's lit colour under the sample as it is (nothing renormalised), with a little
    # tone jitter, so a dim scene stays dim and a bright one bright.
    col = rgb[yi, xi].copy()
    tone = 1 + rng.normal(0, p.tone_jitter, len(x))
    return {
        "pos": P[yi, xi], "normal": nn, "tangent": tt, "bitangent": bb,
        "r_along": along, "r_across": across,
        "color": np.clip(col * tone[:, None], 0, 1), "id": ids[yi, xi], "xy": np.stack([x, y], 1),
        "camera": cam, "shape": (H, W), "rgb": rgb, "depth": depth, "valid": valid,
    }


# ----------------------------------------------------------------------------- lighting
def lamp_position(cam, lamp=None):
    """The night lamp's world position: `lamp`, or beside the lens, .35 m above and .25 m to the
    left of the eye, so its shading is not quite flat and faces turned up and left catch more of it."""
    if lamp is not None:
        return np.asarray(lamp, float)
    return cam.eye + .35 * cam.up - .25 * cam.right


def _relight(S, p):
    """The scene's own lit colour, unchanged unless night > 0 or a lamp is given.

    Then that colour is multiplied by a low ambient plus a lambert point lamp of fixed intensity
    (lamp_power / d^2, d in metres, capped at 2.5). The lamp works on top of the scene's light rather
    than renormalising it, so a dimmer scene still comes out dimmer."""
    col = S["color"]
    if (p.night <= 0 and p.lamp is None) or not len(col):
        return col
    lamp = lamp_position(S["camera"], p.lamp)
    to = lamp - S["pos"]
    d = np.maximum(np.linalg.norm(to, axis=-1), 1e-6)
    lam = np.clip(np.einsum("ij,ij->i", S["normal"], to / d[:, None]), 0, 1)
    fall = np.clip(p.lamp_power / d ** 2, 0, 2.5)
    lit = col * (.05 + .8 * lam * fall)[:, None]
    k = p.night if p.night > 0 else 1.0
    return np.clip((1 - k) * col + k * lit, 0, 1)


# ----------------------------------------------------------------------------- rasteriser
def _project_cov(S):
    """2D screen covariances of the discs (EWA): J (r_a^2 t t' + r_b^2 b b') J' plus a pixel low-pass."""
    cam = S["camera"]
    H, W = S["shape"]
    f = _focal(cam, H)
    rel = S["pos"] - cam.eye
    z = rel @ cam.forward
    xc = (rel @ cam.right) / z
    yc = (rel @ cam.up) / z
    # d(screen)/d(world): rows for screen x and screen y (image down).
    jx = f / z[:, None] * (cam.right[None] - xc[:, None] * cam.forward[None])
    jy = -f / z[:, None] * (cam.up[None] - yc[:, None] * cam.forward[None])
    ta = np.stack([np.einsum("ij,ij->i", jx, S["tangent"]), np.einsum("ij,ij->i", jy, S["tangent"])], 1) * S["r_along"][:, None]
    tb = np.stack([np.einsum("ij,ij->i", jx, S["bitangent"]), np.einsum("ij,ij->i", jy, S["bitangent"])], 1) * S["r_across"][:, None]
    cxx = ta[:, 0] ** 2 + tb[:, 0] ** 2 + .3
    cyy = ta[:, 1] ** 2 + tb[:, 1] ** 2 + .3
    cxy = ta[:, 0] * ta[:, 1] + tb[:, 0] * tb[:, 1]
    sx = (W - 1) / 2 + f * xc
    sy = (H - 1) / 2 - f * yc
    return sx, sy, z, cxx, cxy, cyy


def _rasterise(S, colors, p, ground):
    H, W = S["shape"]
    canvas = ground.astype(np.float64).copy()
    sx, sy, z, cxx, cxy, cyy = _project_cov(S)
    det = cxx * cyy - cxy ** 2
    ia, ib, ic = cyy / det, -cxy / det, cxx / det
    lmax = .5 * (cxx + cyy) + np.sqrt(.25 * (cxx - cyy) ** 2 + cxy ** 2)
    reach = 2.6 * np.sqrt(lmax)
    order = np.argsort(-z, kind="stable")          # far first
    cut = .5 * p.edge
    gain = 1 / (1 - cut)
    for i in order:
        r = reach[i]
        x0, x1 = int(max(sx[i] - r, 0)), int(min(sx[i] + r + 1, W))
        y0, y1 = int(max(sy[i] - r, 0)), int(min(sy[i] + r + 1, H))
        if x1 <= x0 or y1 <= y0:
            continue
        u = np.arange(x0, x1) - sx[i]
        v = (np.arange(y0, y1) - sy[i])[:, None]
        q = ia[i] * u * u + 2 * ib[i] * u * v + ic[i] * v * v
        g = np.exp(-.5 * q)
        a = np.clip((g - cut) * gain, 0, 1) * p.opacity
        win = canvas[y0:y1, x0:x1]
        win += a[..., None] * (colors[i] - win)
    return canvas


# ----------------------------------------------------------------------------- screen passes
def _pixelate(img, block, mode):
    H, W = img.shape[:2]
    hb, wb = -(-H // block), -(-W // block)
    pad = np.pad(img, ((0, hb * block - H), (0, wb * block - W), (0, 0)), mode="edge")
    if mode == "nearest":
        small = pad[block // 2::block, block // 2::block]
    else:
        small = pad.reshape(hb, block, wb, block, 3).mean(axis=(1, 3))
    return small


def _upscale(small, block, H, W):
    return np.repeat(np.repeat(small, block, 0), block, 1)[:H, :W]


def _degrade(small, rng):
    """A low-light sensor on a small image in [0,1]: noise, a channel offset, crushed blacks, compression."""
    h, w = small.shape[:2]
    lum = small @ np.array([.299, .587, .114])
    # Mostly grey: a night camera keeps little colour.
    small = lum[..., None] + .45 * (small - lum[..., None])
    # Lens fall-off toward the corners.
    yy, xx = np.mgrid[0:h, 0:w]
    r2 = ((xx - (w - 1) / 2) / (w / 2)) ** 2 + ((yy - (h - 1) / 2) / (h / 2)) ** 2
    small = small * (1 - .22 * r2)[..., None]
    shot = rng.normal(0, 1, (h, w, 1)) * np.sqrt(np.clip(small, 0, None) * .004)
    read = rng.normal(0, .018, (h, w, 1)) + rng.normal(0, .012, (h, w, 3))
    small = small + shot + read
    # Faint fixed horizontal banding of the read-out.
    small = small + rng.normal(0, .008, (h, 1, 1))
    # The red channel lags by one pixel (no wrap: the first column repeats).
    small[..., 0] = _shift_right(small[..., 0])
    # Crushed blacks and a lifted, flat top.
    small = np.clip((small - .06) / .85, 0, 1) ** 1.1
    small = .015 + .92 * small
    # Compression: a low-quality JPEG round trip (8 x 8 blocks, chroma subsampling).
    buf = io.BytesIO()
    Image.fromarray((np.clip(small, 0, 1) * 255 + .5).astype(np.uint8)).save(buf, "JPEG", quality=22, subsampling=2)
    buf.seek(0)
    with Image.open(buf) as im:
        small = np.asarray(im.convert("RGB"), float) / 255
    return small


def _shift_right(a, k=1):
    """Shift a 2D array k columns to the right, filling the first k columns with the first column."""
    out = a.copy()
    k = min(int(k), a.shape[1])
    if k <= 0 or a.shape[1] == 0:
        return out
    out[:, k:] = a[:, :a.shape[1] - k]
    out[:, :k] = a[:, :1]
    return out


def _scanlines(img):
    H = img.shape[0]
    row = np.where(np.arange(H) % 2 == 1, .9, 1.0)
    return img * row[:, None, None]


# ----------------------------------------------------------------------------- entry point
def _preset(preset, overrides):
    if isinstance(preset, Preset):
        p = preset
    elif preset in PRESETS:
        p = PRESETS[preset]
    else:
        raise ValueError(f"unknown preset {preset!r}; one of {sorted(PRESETS)} or a Preset")
    return replace(p, **overrides) if overrides else p


def render_splat(scene, preset="pointillist", seed=1, accent=None, *, stats=None, **overrides):
    """Draw a perspective Scene as splatted surfels. Returns an H x W x 3 uint8 array.

    scene    an object-kit Scene (has `.projection.camera`, `.projection.depth`, `.want`, `.ids`,
             `.form`, `.parts`), or a dict of buffers: "depth" (H x W camera-axis metres, inf for
             nothing), "color" (H x W x 3 sRGB, floats in [0,1] or 0..255) or "lab", "camera"
             (an `atelier.checks.objects.camera.Camera`), and optionally "ids", "form" (screen angle of
             the surface's form direction, radians, image y down) and "parts" (name -> id).
    preset   "pointillist", "mosaic", "cctv" or a `Preset`; keyword overrides change single fields
             (e.g. pixel=6, pixel=0 for no grid, night=.5, lamp=(0, 1.5, 0)). The scene's own
             lighting is kept as it is; of the presets only cctv (night=1) adds a lamp.
    seed     the one random seed.
    accent   part names that keep their colour; every other part is turned to grey. None keeps all colour.
    stats    an optional dict that receives the surfel count and timings.
    """
    t0 = time.time()
    p = _preset(preset, overrides)
    rng = np.random.default_rng([seed, 7])
    S = surfels(scene, p, seed=seed, accent=accent)
    t1 = time.time()
    colors = _relight(S, p)
    H, W = S["shape"]
    # The toned ground: the scene's colour, heavily blurred and dimmed, so any gap reads as shadow
    # between marks rather than a hole. Under the night lamp it dims further, toward that lamp's ambient.
    base = S["rgb"]
    if p.night > 0:
        base = base * (1 - .75 * min(p.night, 1.0))
    ground = ndimage.gaussian_filter(base, (6, 6, 0)) * p.ground
    canvas = _rasterise(S, colors, p, ground)
    t2 = time.time()
    if p.pixel and p.pixel > 1:
        block = max(2, int(round(p.pixel * W / REF_WIDTH)))
        small = _pixelate(canvas, block, p.pixel_mode)
        if p.degrade:
            small = _degrade(small, rng)
        canvas = _upscale(small, block, H, W)
        if p.degrade:
            canvas = _scanlines(canvas)
    elif p.degrade:
        canvas = _scanlines(_degrade(canvas, rng))
    out = (np.clip(canvas, 0, 1) * 255 + .5).astype(np.uint8)
    if stats is not None:
        stats.update(surfels=int(len(S["xy"])), sample_s=round(t1 - t0, 2), raster_s=round(t2 - t1, 2),
                     total_s=round(time.time() - t0, 2))
    return out


def main():
    import argparse

    ap = argparse.ArgumentParser(description="Render the object-kit interior as splats.")
    ap.add_argument("out")
    ap.add_argument("--preset", default="pointillist")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--size", default="580x435")
    args = ap.parse_args()
    from atelier.checks import object_kit_room as R
    W, H = (int(v) for v in args.size.split("x"))
    scene = R.interior_scene(W, H)
    st = {}
    Image.fromarray(render_splat(scene, args.preset, args.seed, accent=("coat",), stats=st)).save(args.out)
    print(st)


if __name__ == "__main__":
    main()

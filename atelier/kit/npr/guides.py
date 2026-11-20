"""Guidance passes from a depth map: normals, shading, shadow, occlusion and an LPE-style set.

Screen axes throughout: x right, y down, z toward the viewer. Off-surface depth is nan or -inf.
"""
import numpy as np
from scipy import ndimage as ndi


def _unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    if v.shape != (3,) or not np.isfinite(v).all() or n == 0:
        raise ValueError("light must be a finite nonzero 3-vector")
    return v / n


def _valid(depth):
    depth = np.asarray(depth, float)
    if depth.ndim != 2:
        raise ValueError("depth must be a 2-D array")
    return depth, np.isfinite(depth)


def _default_jump(depth, ok):
    if not ok.any():
        return 1.0
    span = np.ptp(depth[ok])
    return max(4.0, .04 * span)


def normals_from_depth(depth, *, z_scale=1.0, jump=None):
    """Unit normals (H, W, 3). Differences never straddle a depth jump or leave the surface."""
    depth, ok = _valid(depth)
    jump = _default_jump(depth, ok) if jump is None else float(jump)
    z = np.where(ok, depth, 0.0) * float(z_scale)
    grads = []
    for axis in (1, 0):
        fwd = np.roll(z, -1, axis) - z
        bwd = z - np.roll(z, 1, axis)
        okf = ok & np.roll(ok, -1, axis) & (np.abs(fwd) <= jump * z_scale)
        okb = ok & np.roll(ok, 1, axis) & (np.abs(bwd) <= jump * z_scale)
        idx = [slice(None)] * 2
        idx[axis] = slice(-1, None)
        okf[tuple(idx)] = False          # np.roll wraps; the far edge has no forward neighbour
        idx[axis] = slice(0, 1)
        okb[tuple(idx)] = False
        g = np.where(okf & okb, .5 * (fwd + bwd), np.where(okf, fwd, np.where(okb, bwd, 0.0)))
        grads.append(g)
    gx, gy = grads
    n = np.stack((-gx, -gy, np.ones_like(gx)), -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    n[~ok] = (0, 0, 1)
    return n.astype(np.float32)


def inflate(mask, *, height=1.0):
    """Rounded pseudo-depth for a flat region: zero on its boundary, a dome inside."""
    mask = np.asarray(mask, bool)
    if not mask.any():
        return np.zeros(mask.shape)
    # Distance to the nearest outside pixel, less one, so the boundary pixels sit at zero.
    d = np.maximum(ndi.distance_transform_edt(np.pad(mask, 1))[1:-1, 1:-1] - 1, 0)
    peak = max(float(d.max()), 1e-9)
    return float(height) * np.sqrt(d / peak) * peak


def scene_depth(ids, depth=None, *, inflate_ids=(), background=None, lift=None):
    """A complete depth map: given depth where finite, inflated regions elsewhere.

    ids: (H, W) ints. inflate_ids: region ids to inflate where depth is missing; each is a dome of
    height `.5 * sqrt(area)` over a base `lift[id]` (default: just below the given surface).
    background: id of the flat far plane (default: whatever is left), placed below everything.
    """
    ids = np.asarray(ids)
    out = np.full(ids.shape, np.nan)
    if depth is not None:
        depth = np.asarray(depth, float)
        if depth.shape != ids.shape:
            raise ValueError("depth and ids must have the same shape")
        out = np.where(np.isfinite(depth), depth, np.nan)
    have = np.isfinite(out)
    base = np.nanmin(out) if have.any() else 0.0
    lift = dict(lift or {})
    for i in inflate_ids:
        m = (ids == i) & ~have
        if m.any():
            dome = inflate(m, height=.5)
            out[m] = lift.get(i, base) + dome[m]
    have = np.isfinite(out)
    floor = (np.nanmin(out) if have.any() else 0.0) - 1.0
    if background is not None:
        out[(ids == background) & ~have] = floor
    out[~np.isfinite(out)] = floor
    return out


def cast_shadow(depth, light, *, steps=64, step=1.5, softness=1.0, bias=.5):
    """0..1 shadow from a height field: march toward the light, test whether the field rises
    above the ray. Pixels off the surface receive shadow too (a ground plane)."""
    depth, ok = _valid(depth)
    light = _unit(light)
    z = np.where(ok, depth, np.nanmin(depth[ok]) if ok.any() else 0.0)
    planar = np.hypot(light[0], light[1])
    if planar < 1e-6:
        return np.zeros(depth.shape, np.float32)
    dx, dy = light[0] / planar, light[1] / planar
    rise = light[2] / planar          # height gained per pixel travelled toward the light
    H, W = z.shape
    yy, xx = np.mgrid[0:H, 0:W].astype(float)
    occ = np.zeros(z.shape)
    for k in range(1, steps + 1):
        t = k * step
        sy, sx = yy + dy * t, xx + dx * t
        sample = ndi.map_coordinates(z, (sy, sx), order=1, mode="nearest")
        inside = (sy >= 0) & (sy <= H - 1) & (sx >= 0) & (sx <= W - 1)
        above = np.where(inside, sample - (z + rise * t + bias), 0)
        soft = softness * (1 + .05 * t)
        occ = np.maximum(occ, np.clip(above / soft, 0, 1) if soft > 0 else (above > 0).astype(float))
    return occ.astype(np.float32)


def ambient_occlusion(depth, *, radii=(4, 12, 32)):
    """0..1 occlusion: how far each point sits below blurred neighbourhoods of its depth."""
    depth, ok = _valid(depth)
    z = np.where(ok, depth, np.nanmin(depth[ok]) if ok.any() else 0.0)
    occ = np.zeros(z.shape)
    for r in radii:
        mean = ndi.gaussian_filter(z, r)
        occ += np.clip((mean - z) / (2.0 * r), 0, 1)
    return np.clip(occ / len(radii), 0, 1).astype(np.float32)


def lpe_guides(depth, light, *, z_scale=1.0, mask=None, jump=None, shadow_steps=64, view=(0, 0, 1)):
    """StyLit-style guide set from a depth map.

    full     composed shading (direct diffuse, shadowed, plus occluded ambient and a little spec)
    diffuse  direct diffuse N.L clamped at zero, unshadowed
    shade    signed N.L in -1..1
    split    soft light/shadow split (1 lit, 0 shadow, including cast shadow)
    shadow   cast shadow 0..1
    ao       ambient occlusion 0..1
    rim      grazing-view term (1 at a silhouette)
    spec     Blinn-Phong highlight
    normal   (H, W, 3) unit normals
    """
    light = _unit(light)
    depth, ok = _valid(depth)
    if mask is None:
        mask = ok
    n = normals_from_depth(depth, z_scale=z_scale, jump=jump)
    shade = n @ light
    diffuse = np.clip(shade, 0, 1)
    shadow = cast_shadow(depth * z_scale, light, steps=shadow_steps) if ok.any() else np.zeros(depth.shape)
    ao = ambient_occlusion(depth * z_scale)
    v = _unit(view)
    hv = light + v
    if np.linalg.norm(hv) > 1e-9:
        spec = np.clip(n @ (hv / np.linalg.norm(hv)), 0, 1) ** 40
    else:                                   # light straight from behind: no highlight
        spec = np.zeros(depth.shape)
    rim = 1 - np.clip(n @ v, 0, 1)
    split = 1 / (1 + np.exp(-shade / .06)) * (1 - shadow)
    full = .78 * diffuse * (1 - shadow) + .22 * (1 - ao) + .15 * spec * (1 - shadow)
    out = {"full": full, "diffuse": diffuse, "shade": shade, "split": split, "shadow": shadow,
           "ao": ao, "rim": rim, "spec": spec}
    out = {k: np.where(mask, v, 0).astype(np.float32) for k, v in out.items()}
    out["normal"] = n
    out["mask"] = np.asarray(mask, bool)
    return out

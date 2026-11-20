"""Tone masses (X-Toon) and hatching directions from principal curvature.

X-Toon: Barla, Thollot and Markosian, "X-Toon: An Extended Toon Shader", NPAR 2006. A toon
texture indexed by shading and a second, abstraction axis; here the abstraction blends fine and
coarse shading (their "detail by normal smoothing") before a soft quantisation to a few values.

Directions: Hertzmann and Zorin, "Illustrating Smooth Surfaces", SIGGRAPH 2000. Hatching follows
principal curvature directions where the surface is clearly anisotropic; elsewhere the field is
smoothed in from its neighbours (here a weighted smoothing in doubled-angle space).
"""
import numpy as np
from scipy import ndimage as ndi


def _quantise(x, levels, softness):
    """Soft staircase on 0..1 with `levels` plateaus at 0, 1/(levels-1), ..., 1."""
    if not 2 <= levels <= 8:
        raise ValueError("levels must be between 2 and 8")
    x = np.clip(x, 0, 1) * (levels - 1)
    base = np.floor(x)
    frac = x - base
    soft = max(float(softness), 1e-4) * (levels - 1)
    step = 1 / (1 + np.exp(-(frac - .5) / soft))
    lo = 1 / (1 + np.exp(.5 / soft))
    hi = 1 / (1 + np.exp(-.5 / soft))
    step = (step - lo) / (hi - lo)
    return np.clip((base + step) / (levels - 1), 0, 1)


def xtoon(shade, abstraction=None, *, levels=3, softness=.06, coarse_sigma=12.0, mask=None):
    """Tone (0 dark .. 1 light) in `levels` values.

    shade: 0..1 lightness of the form (for example `full` or `diffuse` from lpe_guides).
    abstraction: 0..1 per pixel (default 0): 1 takes the shading from a blurred copy, so broad
    planes read as one mass; 0 keeps the form's turns.
    """
    shade = np.clip(np.asarray(shade, float), 0, 1)
    if mask is not None:
        m = np.asarray(mask, float)
        num = ndi.gaussian_filter(shade * m, coarse_sigma)
        den = ndi.gaussian_filter(m, coarse_sigma)
        coarse = np.where(den > 1e-3, num / np.maximum(den, 1e-6), shade)
    else:
        coarse = ndi.gaussian_filter(shade, coarse_sigma)
    a = np.zeros_like(shade) if abstraction is None else np.clip(abstraction, 0, 1)
    mixed = (1 - a) * shade + a * coarse
    return _quantise(mixed, levels, softness).astype(np.float32)


def principal_directions(depth, *, sigma=3.0, z_scale=1.0):
    """(angle, strength): screen angle of the most curved principal direction (radians, y down)
    and the anisotropy |k1 - k2| / (|k1| + |k2|), from the Hessian of the smoothed height field."""
    depth = np.asarray(depth, float)
    ok = np.isfinite(depth)
    z = np.where(ok, depth, 0.0) * z_scale
    w = ndi.gaussian_filter(ok.astype(float), sigma)
    zs = ndi.gaussian_filter(z, sigma) / np.maximum(w, 1e-6)
    zy, zx = np.gradient(zs)
    zyy, zyx = np.gradient(zy)
    zxy, zxx = np.gradient(zx)
    zxy = .5 * (zxy + zyx)
    # Shape operator of a graph z(x, y): S = I^-1 II with I = 1 + grad grad^T.
    g = 1 + zx * zx + zy * zy
    e, f, gg = 1 + zx * zx, zx * zy, 1 + zy * zy
    n = 1 / np.sqrt(g)
    L, M, N = zxx * n, zxy * n, zyy * n
    det = e * gg - f * f
    a11 = (gg * L - f * M) / det
    a12 = (gg * M - f * N) / det
    a21 = (e * M - f * L) / det
    a22 = (e * N - f * M) / det
    tr, dt = a11 + a22, a11 * a22 - a12 * a21
    disc = np.sqrt(np.maximum(tr * tr / 4 - dt, 0))
    k1, k2 = tr / 2 + disc, tr / 2 - disc
    kmax = np.where(np.abs(k1) >= np.abs(k2), k1, k2)
    # Eigenvector of the shape operator for kmax.
    # Two algebraic forms of the eigenvector; take the better-conditioned (longer) one.
    v1x, v1y = a12, kmax - a11
    v2x, v2y = kmax - a22, a21
    use1 = np.hypot(v1x, v1y) >= np.hypot(v2x, v2y)
    vx, vy = np.where(use1, v1x, v2x), np.where(use1, v1y, v2y)
    small = np.hypot(vx, vy) < 1e-12
    vx = np.where(small, 1.0, vx)
    vy = np.where(small, 0.0, vy)
    angle = np.arctan2(vy, vx)
    strength = np.abs(k1 - k2) / np.maximum(np.abs(k1) + np.abs(k2), 1e-9)
    strength = np.where(ok, strength, 0)
    return angle.astype(np.float32), strength.astype(np.float32)


def smooth_directions(angle, weight, sigma=8.0, mask=None):
    """Weighted smoothing of an undirected direction field in doubled-angle space.
    Returns (angle, coherence 0..1)."""
    w = np.asarray(weight, float)
    if mask is not None:
        w = w * mask
    c, s = np.cos(2 * angle) * w, np.sin(2 * angle) * w
    c, s = ndi.gaussian_filter(c, sigma), ndi.gaussian_filter(s, sigma)
    norm = ndi.gaussian_filter(w, sigma)
    coh = np.hypot(c, s) / np.maximum(norm, 1e-9)
    return (.5 * np.arctan2(s, c)).astype(np.float32), np.clip(coh, 0, 1).astype(np.float32)


def stroke_directions(depth, *, sigma=3.0, smooth=10.0, z_scale=1.0, mask=None):
    """Hatching angle: along the most curved direction, so strokes wrap around a cylinder
    (cross-contour hatching), smoothed. Returns (angle, coherence)."""
    angle, strength = principal_directions(depth, sigma=sigma, z_scale=z_scale)
    return smooth_directions(angle, strength, smooth, mask=mask)

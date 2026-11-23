"""Tapered bristle-brush stroke rasteriser (numba).

Each stroke is a polyline swept by a brush whose width follows a taper
profile (blunt start, pointed tail, like a loaded filbert lifted off), with
per-stroke bristle stripes across the width, dry-brush breakup as the load
runs out (libmypaint/Krita-style depletion, reimplemented from the idea),
and wet-into-wet pickup of the colour underneath. Writes colour, a
thickness map and a stroke-direction field.
"""
import numpy as np
from numba import njit, prange

@njit(cache=True, inline="always")
def _hash(i, seed):
    x = (i * 374761393 + seed * 668265263) & 0xFFFFFFFF
    x = ((x ^ (x >> 13)) * 1274126177) & 0xFFFFFFFF
    return ((x ^ (x >> 16)) & 0xFFFF) / 65535.0

@njit(cache=True, inline="always")
def _vnoise(u, seed):
    i = int(np.floor(u)); f = u - i
    a = _hash(i, seed); b = _hash(i + 1, seed)
    f = f * f * (3 - 2 * f)
    return a * (1 - f) + b * f

@njit(cache=True)
def render(canvas, height, dirmap, pts, offs, cols, widths, opac, thick, seeds,
           pickup, dry, taper_start, taper_end, nbristle):
    H, W, _ = canvas.shape
    ns = offs.shape[0] - 1
    for k in range(ns):
        a0 = offs[k]; a1 = offs[k + 1]
        P = a1 - a0
        if P < 2:
            continue
        r0 = widths[k] * 0.5
        # cumulative length
        cum = np.zeros(P)
        for i in range(1, P):
            dx = pts[a0 + i, 0] - pts[a0 + i - 1, 0]; dy = pts[a0 + i, 1] - pts[a0 + i - 1, 1]
            cum[i] = cum[i - 1] + np.sqrt(dx * dx + dy * dy)
        total = cum[P - 1] + 1e-6
        xmin = 1e9; xmax = -1e9; ymin = 1e9; ymax = -1e9
        for i in range(P):
            x = pts[a0 + i, 0]; y = pts[a0 + i, 1]
            xmin = min(xmin, x); xmax = max(xmax, x); ymin = min(ymin, y); ymax = max(ymax, y)
        bx0 = max(int(xmin - r0 - 2), 0); bx1 = min(int(xmax + r0 + 3), W)
        by0 = max(int(ymin - r0 - 2), 0); by1 = min(int(ymax + r0 + 3), H)
        ang = np.arctan2(pts[a1 - 1, 1] - pts[a0, 1], pts[a1 - 1, 0] - pts[a0, 0] + 1e-9)
        c2 = np.cos(2 * ang); s2 = np.sin(2 * ang)
        sd = seeds[k]
        cr = cols[k, 0]; cg = cols[k, 1]; cb = cols[k, 2]
        for y in range(by0, by1):
            for x in range(bx0, bx1):
                px = x + 0.5; py = y + 0.5
                best = 1e18; bt = 0.0; bs = 0.0
                for i in range(P - 1):
                    ax = pts[a0 + i, 0]; ay = pts[a0 + i, 1]
                    ex = pts[a0 + i + 1, 0] - ax; ey = pts[a0 + i + 1, 1] - ay
                    L2 = ex * ex + ey * ey + 1e-9
                    t = ((px - ax) * ex + (py - ay) * ey) / L2
                    if t < 0: t = 0.0
                    if t > 1: t = 1.0
                    qx = ax + t * ex - px; qy = ay + t * ey - py
                    d2 = qx * qx + qy * qy
                    if d2 < best:
                        best = d2
                        bt = (cum[i] + t * np.sqrt(L2)) / total
                        # signed side
                        bs = (ex * (py - ay) - ey * (px - ax)) / np.sqrt(L2)
                # taper profile: blunt start, pointed tail
                tp = 1.0
                if bt < taper_start:
                    tp = 0.55 + 0.45 * np.sqrt(bt / taper_start)
                elif bt > 1 - taper_end:
                    q = (1 - bt) / taper_end
                    tp = np.sqrt(max(q, 0.0))
                r = r0 * tp + 0.35
                if abs(bs) > r + 0.7:
                    continue
                u = bs / r  # -1..1 across the brush
                edge = min(max((r + 0.7 - abs(bs)) / 1.4, 0.0), 1.0)
                br = _vnoise((u + 1) * 0.5 * nbristle, sd)          # bristle stripe
                br2 = _vnoise(bt * total * 0.15 + u * 3.0, sd + 7)  # along-stroke irregularity
                load = 1.0 - dry * bt * bt
                # dry brush: bristles that run out skip
                cover = 1.0
                if br * 0.7 + br2 * 0.3 > load + 0.15:
                    cover = 0.25
                al = opac[k] * edge * cover * (0.82 + 0.18 * br)
                if al <= 0.003:
                    continue
                pk = pickup * bt
                vr = 1.0 + 0.05 * (br - 0.5)
                tr = (cr * (1 - pk) + canvas[y, x, 0] * pk) * vr
                tg = (cg * (1 - pk) + canvas[y, x, 1] * pk) * vr
                tb = (cb * (1 - pk) + canvas[y, x, 2] * pk) * vr
                canvas[y, x, 0] = canvas[y, x, 0] * (1 - al) + tr * al
                canvas[y, x, 1] = canvas[y, x, 1] * (1 - al) + tg * al
                canvas[y, x, 2] = canvas[y, x, 2] * (1 - al) + tb * al
                hh = thick[k] * (0.6 + 0.4 * br) * (0.5 + 0.5 * tp) * load
                height[y, x] = height[y, x] * (1 - al * 0.7) + hh * al
                dirmap[y, x, 0] = dirmap[y, x, 0] * (1 - al) + c2 * al
                dirmap[y, x, 1] = dirmap[y, x, 1] * (1 - al) + s2 * al

"""Brush marks laid one at a time: an oriented loaded-brush stroke with bristle streaks."""
import numpy as np


def stroke(surf, y, x, ang, length, width, color, alpha, rng, square=False, bristle=0.35):
    H, W, _ = surf.shape
    r = int(np.ceil(max(length, width) / 2 + 2))
    y0, y1, x0, x1 = int(y) - r, int(y) + r + 1, int(x) - r, int(x) + r + 1
    if y1 <= 0 or x1 <= 0 or y0 >= H or x0 >= W:
        return
    yy, xx = np.mgrid[y0:y1, x0:x1].astype(np.float64)
    dy, dx = yy - y, xx - x
    c, s = np.cos(ang), np.sin(ang)
    u = dx * c + dy * s          # along the stroke
    v = -dx * s + dy * c         # across
    hl, hw = length / 2, width / 2
    if square:
        m = (np.abs(u) <= hl) & (np.abs(v) <= hw)
        a = m.astype(float)
        # paint thins toward the tail
        a *= np.clip(1.0 - 0.45 * (u + hl) / (2 * hl + 1e-9), 0.4, 1)
    else:
        a = np.clip(1 - (u / (hl + 1e-9)) ** 2 - (v / (hw + 1e-9)) ** 2, 0, 1) ** 0.35
        a *= np.clip(1.0 - 0.5 * (u + hl) / (2 * hl + 1e-9), 0.3, 1)
    # bristle streaks across the stroke width
    nb = max(3, int(width / 2.5))
    phase = rng.random(nb) * 0.6 + 0.4
    idx = np.clip(((v + hw) / (2 * hw + 1e-9) * nb).astype(int), 0, nb - 1)
    a *= (1 - bristle) + bristle * phase[idx]
    a *= alpha
    ys, xs = slice(max(0, y0), min(H, y1)), slice(max(0, x0), min(W, x1))
    a = a[ys.start - y0:ys.stop - y0, xs.start - x0:xs.stop - x0, None]
    reg = surf[ys, xs]
    surf[ys, xs] = reg * (1 - a) + np.asarray(color) * a

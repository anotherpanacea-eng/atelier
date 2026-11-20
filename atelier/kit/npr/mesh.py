"""A depth map as a triangle mesh: one vertex per `step` pixels, cut across depth jumps."""
import numpy as np


def grid_mesh(depth, *, step=2, jump=None, z_scale=1.0, cut_depth=None):
    """(vertices (N, 3), faces (M, 3) int) in pixel units: x right, y down, z toward the viewer.

    Vertices sit on pixel centres of a `step` grid; a quad is split into two triangles and a
    triangle is dropped if any vertex is off the surface or any edge spans a depth jump larger
    than `jump` (default: 4 * step), so occluding contours become mesh borders. `cut_depth`
    (default: depth) is the map the jump test reads, so a smoothed surface keeps the cuts of
    the original.
    """
    depth = np.asarray(depth, float)
    if depth.ndim != 2:
        raise ValueError("depth must be a 2-D array")
    step = int(step)
    if step < 1:
        raise ValueError("step must be a positive integer")
    jump = 4.0 * step if jump is None else float(jump)
    sub = depth[::step, ::step]
    cut = sub if cut_depth is None else np.asarray(cut_depth, float)[::step, ::step]
    h, w = sub.shape
    ys, xs = np.mgrid[0:h, 0:w]
    ok = np.isfinite(sub)
    index = -np.ones((h, w), np.int64)
    index[ok] = np.arange(ok.sum())
    verts = np.stack((xs[ok] * step, ys[ok] * step, sub[ok] * z_scale), -1).astype(np.float64)

    def tri(a, b, c):
        (ay, ax), (by, bx), (cy, cx) = a, b, c
        ia, ib, ic = index[ay, ax], index[by, bx], index[cy, cx]
        za, zb, zc = cut[ay, ax], cut[by, bx], cut[cy, cx]
        keep = (ia >= 0) & (ib >= 0) & (ic >= 0)
        with np.errstate(invalid="ignore"):
            spread = np.maximum.reduce([np.abs(za - zb), np.abs(zb - zc), np.abs(za - zc)])
        keep &= spread <= jump
        return np.stack((ia[keep], ib[keep], ic[keep]), -1)

    y0, x0 = np.mgrid[0:h - 1, 0:w - 1]
    p00, p01, p10, p11 = (y0, x0), (y0, x0 + 1), (y0 + 1, x0), (y0 + 1, x0 + 1)
    # Counter-clockwise seen from +z with y down means clockwise in (x, y) image order.
    faces = np.concatenate((tri(p00, p10, p01), tri(p01, p10, p11)))
    return verts, faces.astype(np.int64)


def write_obj(path, vertices, faces):
    """Plain Wavefront OBJ (1-based indices)."""
    with open(path, "w", encoding="ascii") as fh:
        np.savetxt(fh, vertices, fmt="v %.4f %.4f %.4f")
        np.savetxt(fh, np.asarray(faces) + 1, fmt="f %d %d %d")

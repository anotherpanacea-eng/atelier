"""Wrapped surface patches: a label as a face on a turned thing, never a mark laid over it.

`wrapped_label` builds the patch as its own Mesh lying just outside a cylinder: it runs from
h0 to h1 along the axis and from theta0 to theta1 round it, so it is foreshortened by the
camera like the bottle under it and lit by the same light (render_scene shades it per face).
Its ends are cut square: the two edges along the axis are straight lines on the cylinder and
the two edges round it are circle arcs at constant height. Nothing is ever written on it.

`paint_quads` is the same idea for a patch too thin to be worth a shadow (a glass's rim): world
quads painted into the Scene after the depth pass, lit by the same light, hidden by nearer things.
"""
import numpy as np

from atelier.hands.pastel import rgb2lab
from atelier.checks.objects.camera import _linear, _primary, _srgb, _unit, _vector3
from atelier.checks.objects.geometry import Parts, frame, unit


def wrapped_label(name, base, axis, radius, h0, h1, theta0, theta1, color, *, ref=None,
                  lift=.0004, n=None, rows=2, size=3):
    """A label wrapped round a cylinder of `radius` about the axis through `base`.

    theta is measured from `ref` (projected across the axis) toward axis x ref. The label
    stands `lift` metres off the surface so the depth buffer keeps it in front of the bottle.
    Returns the Mesh.
    """
    if not (radius > 0 and h1 > h0 and theta1 > theta0 and lift >= 0):
        raise ValueError("label needs radius > 0, h1 > h0, theta1 > theta0")
    base, a = np.asarray(base, dtype=float), unit(axis)
    e1, e2 = frame(a, ref)
    if n is None:
        n = max(4, int(np.ceil((theta1 - theta0) / np.deg2rad(7.5))))
    th = np.linspace(theta0, theta1, n + 1)
    hs = np.linspace(h0, h1, rows + 1)
    r = radius + lift
    radial = np.cos(th)[:, None] * e1 + np.sin(th)[:, None] * e2
    grid = np.array([[base + a * h + r * radial[j] for j in range(n + 1)] for h in hs])
    parts = Parts()
    for i in range(rows):
        for j in range(n):
            q = [grid[i, j], grid[i, j + 1], grid[i + 1, j + 1], grid[i + 1, j]]
            parts.poly(q, color, a, outward=radial[j] + radial[j + 1])
    return parts.mesh(name, size=size)


def paint_quads(scene, name, quads, color, light, *, tangents=None, size=3, firm=True, tol=.003):
    """Paint thin world-space quads (a glass's rim) straight into a Scene after the depth pass.

    Each quad is lit by `light` like render_scene's faces (ambient .32 plus .68 Lambert, in
    linear RGB), is hidden where the depth buffer holds something nearer, and casts no shadow.
    The painted pixels take one new ID under scene.parts[name]. Returns the pixel mask.
    """
    camera, depth = scene.projection.camera, scene.projection.depth
    H, W = depth.shape
    L = _unit(_vector3(light, "light"), "light")
    base = _linear(np.asarray(color, dtype=float))
    scene.nid += 1
    nid = scene.nid
    painted = np.zeros((H, W), bool)
    quads = np.asarray(quads, dtype=float).reshape(-1, 4, 3)
    triangles = quads[:, ((0, 1, 2), (0, 2, 3)), :].reshape(-1, 3, 3)
    patch_depth, faces = _primary(camera, triangles, camera.rays(W, H), W, H)
    visible = np.isfinite(patch_depth) & (patch_depth <= depth + tol)
    for k, q in enumerate(quads):
        m = visible & (faces // 2 == k)
        if not m.any():
            continue
        n = np.cross(q[1] - q[0], q[2] - q[0])
        n = n / max(np.linalg.norm(n), 1e-12)
        if n @ (camera.eye - q.mean(0)) < 0:
            n = -n
        lighting = getattr(scene, "lighting", None)
        if lighting is None:
            shade = .32 + .68 * max(0.0, float(n @ L))
        else:                         # render_items' ambient, key and lamps (no shadows on a thin patch)
            from atelier.checks.objects.lighting import shade_lamps
            shade = (lighting["ambient"] + lighting["key"] * max(0.0, float(n @ L))
                     + shade_lamps(lighting["lamps"], q.mean(0)[None], n[None], [])[0])
        lab = rgb2lab(_srgb(base * shade))
        tg = (q[1] - q[0]) if tangents is None else np.asarray(tangents[k], dtype=float)
        a, b = camera.project(np.stack([q.mean(0), q.mean(0) + .01 * tg / max(np.linalg.norm(tg), 1e-12)]), W, H)[0]
        ang = float(np.arctan2(b[1] - a[1], b[0] - a[0]))
        scene.want[m] = lab
        scene.ids[m] = nid
        scene.form[m] = ang
        scene.hatch[m] = ang
        scene.size[m] = size
        scene.firm[m] = firm
        painted |= m
    if painted.any() and hasattr(scene, "parts"):
        scene.parts[name] = nid
    return painted

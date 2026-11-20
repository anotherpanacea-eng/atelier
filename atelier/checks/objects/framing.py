"""Framing checks: does every item sit inside the picture, with a margin?

`frame_report(camera, items, width, height)` projects each item's vertices and reports its pixel
bounds and which picture edges (with the margin) cut it. `fit_camera` suggests the narrowest
wider field of view, from the same eye and target, that brings everything inside.
"""
import numpy as np

from atelier.checks.objects.camera import Camera, Mesh


def _points(item):
    """World points that bound an item: its meshes and panes, plus info["outline"] (points a
    painted part such as a value-drawn glass gives for its extent)."""
    meshes = [item] if isinstance(item, Mesh) else list(item.meshes) + list(getattr(item, "panes", []))
    pts = [m.vertices for m in meshes]
    info = {} if isinstance(item, Mesh) else item.info
    if "outline" in info:
        pts.append(np.asarray(info["outline"], dtype=float).reshape(-1, 3))
    name = meshes[0].name if meshes else info.get("name", "")
    return (np.concatenate(pts) if pts else np.empty((0, 3))), name


def frame_report(camera, items, width, height, *, margin=.02):
    """One dict per item (an Item or a Mesh), in order:

    name (its first mesh's name), bounds (x0, y0, x1, y1) in pixels (None if wholly behind the
    eye), behind (some vertex at or behind the camera's near plane), cut (the sides among
    "left", "top", "right", "bottom" that the margin box crosses into the item) and inside
    (True when nothing is cut or behind). margin is a fraction of the picture's shorter side."""
    pad = margin * min(width, height)
    box = (pad - .5, pad - .5, width - .5 - pad, height - .5 - pad)
    out = []
    for item in items:
        pts, name = _points(item)
        if not len(pts):
            out.append({"name": name, "bounds": None, "behind": False, "cut": [], "inside": True})
            continue
        xy, z = camera.project(pts, width, height)
        front = z > camera.near
        behind = bool((~front).any())
        if not front.any():
            out.append({"name": name, "bounds": None, "behind": True, "cut": [], "inside": False})
            continue
        x0, y0 = xy[front].min(0)
        x1, y1 = xy[front].max(0)
        cut = [side for side, bad in (("left", x0 < box[0]), ("top", y0 < box[1]),
                                      ("right", x1 > box[2]), ("bottom", y1 > box[3])) if bad]
        out.append({"name": name, "bounds": tuple(float(v) for v in (x0, y0, x1, y1)), "behind": behind,
                    "cut": cut, "inside": not cut and not behind})
    return out


def out_of_frame(camera, items, width, height, *, margin=.02):
    """The names of the items that frame_report finds cut or behind the eye."""
    return [r["name"] for r in frame_report(camera, items, width, height, margin=margin) if not r["inside"]]


def fit_camera(camera, items, width, height, *, margin=.02, max_vfov=120.0):
    """A Camera with the same eye, target and near and the smallest vertical field of view
    (at least the camera's own) that keeps every item inside the margin. Returns None when no
    field up to max_vfov fits (an item behind the eye, say)."""
    def fits(v):
        cam = Camera(camera.eye, camera.target, vfov=v, near=camera.near)
        return all(r["inside"] for r in frame_report(cam, items, width, height, margin=margin))

    if fits(camera.vfov):
        return camera
    if not fits(max_vfov):
        return None
    lo, hi = camera.vfov, max_vfov
    for _ in range(30):
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if fits(mid) else (mid, hi)
    return Camera(camera.eye, camera.target, vfov=hi, near=camera.near)

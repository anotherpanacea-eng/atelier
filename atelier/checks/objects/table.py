"""A small table: a top, an apron set in under it and four legs, turned about the vertical."""
import numpy as np

from atelier.checks.objects.geometry import Parts, box_corners, color, cuboid, turn_y
from atelier.checks.objects.kit import Item

WOOD = color(30, 16, 305)
TOP = color(44, 36, 36)


def small_table(at=(0.0, 0.0), size=(.42, .62, .36), yaw=0.0, *, col=WOOD, top_col=TOP, top_t=.025,
                leg=.04, apron=.07, inset=.02, taper=0.0, name="small_table"):
    """A table whose plan is centred on at = (x, z); size = (width, height, depth) in metres.
    The legs stand on the floor and the top's upper face is exactly at the height.
    info["top"] = the four corners of the top, info["feet"] = the four leg feet."""
    w, h, d = size
    if not all(np.isfinite(v) and v > 0 for v in (w, h, d, top_t, leg, apron)):
        raise ValueError("table dimensions must be positive")
    x0, z0 = at[0] - w / 2, at[1] - d / 2
    pv = (at[0], 0.0, at[1])
    parts = Parts()
    feet = []
    ya = h - top_t - apron
    for lx, lz in ((x0 + inset, z0 + inset), (x0 + w - inset - leg, z0 + inset),
                   (x0 + inset, z0 + d - inset - leg), (x0 + w - inset - leg, z0 + d - inset - leg)):
        cuboid(parts, box_corners((lx + taper, 0, lz + taper), (leg - 2 * taper, ya, leg - 2 * taper), yaw, pv),
               col, tangent=(0, 1, 0), skip=("bottom",))
        cuboid(parts, box_corners((lx, ya, lz), (leg, apron, leg), yaw, pv), col, tangent=(0, 1, 0))
        feet.append(turn_y(np.array([lx + leg / 2, 0.0, lz + leg / 2]) - pv, yaw) + pv)
    for ax, az, sx, sz in ((x0 + inset + leg, z0 + inset + .008, w - 2 * inset - 2 * leg, .02),
                           (x0 + inset + leg, z0 + d - inset - .028, w - 2 * inset - 2 * leg, .02),
                           (x0 + inset + .008, z0 + inset + leg, .02, d - 2 * inset - 2 * leg),
                           (x0 + w - inset - .028, z0 + inset + leg, .02, d - 2 * inset - 2 * leg)):
        grain = turn_y(np.array([1.0, 0, 0] if sx > sz else [0, 0, 1.0]), yaw)
        cuboid(parts, box_corners((ax, ya, az), (sx, apron, sz), yaw, pv), col, tangent=grain)
    grain = turn_y(np.array([1.0, 0, 0] if w >= d else [0, 0, 1.0]), yaw)
    cuboid(parts, box_corners((x0, h - top_t, z0), (w, top_t, d), yaw, pv), col, tangent=grain,
           cols={"top": top_col})
    top = turn_y(np.array([(x0, h, z0), (x0 + w, h, z0), (x0 + w, h, z0 + d), (x0, h, z0 + d)]) - pv, yaw) + pv
    return Item([parts.mesh(name)], info={"top": top, "height": h, "feet": np.array(feet)})

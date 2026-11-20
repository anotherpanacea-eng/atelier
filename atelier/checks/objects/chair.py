"""A plain kitchen chair: four legs, a seat with a thickness, back posts that carry on up from the
back legs and lean back a little, a top rail, a middle rail and slats."""
import numpy as np

from atelier.checks.objects.geometry import Parts, beam, color, cuboid, place
from atelier.checks.objects.kit import Item

PAINT = color(40, 16, 286)


def _box(parts, c, size, col, skip=()):
    """An upright box from the middle of its bottom c and size (w along x, h, d along z)."""
    w, h, d = size
    x, y, z = c
    corners = np.array([(x - w / 2, y, z - d / 2), (x + w / 2, y, z - d / 2), (x + w / 2, y + h, z - d / 2),
                        (x - w / 2, y + h, z - d / 2), (x - w / 2, y, z + d / 2), (x + w / 2, y, z + d / 2),
                        (x + w / 2, y + h, z + d / 2), (x - w / 2, y + h, z + d / 2)])
    cuboid(parts, corners, col, skip=skip)


def chair(at=(0.0, 0.0, 0.0), yaw=0.0, *, col=PAINT, seat_col=None, w=.42, d=.40, seat_h=.45, back_h=.96,
          leg=.035, slats=3, lean=.07, name="chair"):
    """A chair whose seat is centred over at = (x, y, z); its back is toward +z before yaw
    (yaw in degrees, turning +x toward -z). info["rail"] = the two ends of the top rail,
    info["feet"] = the four feet."""
    if not all(v > 0 for v in (w, d, seat_h, leg)) or back_h <= seat_h:
        raise ValueError("chair needs positive sizes and a back above the seat")
    sc = col if seat_col is None else seat_col
    p = Parts()
    _box(p, (0, seat_h - .03, 0), (w, .03, d), sc)
    _box(p, (0, seat_h - .08, -d / 2 + .03), (w - .06, .05, .02), col, skip=("top",))
    feet = []
    for sx in (-1, 1):
        lx = sx * (w / 2 - leg / 2)
        lz = -(d / 2 - leg / 2)
        _box(p, (lx, 0, lz), (leg, seat_h - .03, leg), col, skip=("top",))
        feet.append((lx, 0, lz))
        lz = d / 2 - leg / 2
        p0 = np.array([lx, 0.0, lz + .02])
        p1 = np.array([lx, seat_h, lz])
        p2 = np.array([lx, back_h, lz + lean])
        beam(p, p0, p1, leg, leg, col)
        beam(p, p1, p2, leg, leg, col)
        feet.append(tuple(p0))
        beam(p, np.array([lx, .14, -d / 2 + leg]), np.array([lx, .14, d / 2 - leg]), .02, .02, col)

    def post_at(yv):
        return d / 2 - leg / 2 + lean * (yv - seat_h) / (back_h - seat_h)

    zt = post_at(back_h - .05)
    beam(p, np.array([-w / 2, back_h - .05, zt]), np.array([w / 2, back_h - .05, zt]), .07, .025, col, up=True)
    zm = post_at(seat_h + .22)
    beam(p, np.array([-w / 2 + leg, seat_h + .22, zm]), np.array([w / 2 - leg, seat_h + .22, zm]), .035, .02, col, up=True)
    for i in range(slats):
        xs = (i - (slats - 1) / 2) * (w - .1) / max(slats, 1) * .9
        beam(p, np.array([xs, seat_h + .24, post_at(seat_h + .24)]), np.array([xs, back_h - .09, post_at(back_h - .09)]),
             .03, .015, col)
    placed = p.placed(yaw=yaw, at=at)
    top = back_h - .05 + .035                    # the upper face of the top rail
    rail = place(np.array([(-w / 2, top, zt), (w / 2, top, zt)]), yaw=yaw, at=at)
    seat = place(np.array([(-w / 2, seat_h, -d / 2), (w / 2, seat_h, -d / 2), (w / 2, seat_h, d / 2),
                           (-w / 2, seat_h, d / 2)]), yaw=yaw, at=at)
    return Item([placed.mesh(name)], info={"rail": rail, "feet": place(np.array(feet), yaw=yaw, at=at),
                                          "seat": seat, "back_dir": place(np.array([(0, 0, 1.0)]), yaw=yaw)[0]})

"""Procedural hand studies with articulated digits and orthographic shading."""

from math import ceil, floor
from numbers import Integral, Real

import numpy as np


PALM_WIDTH = .92
# Base position, phalanx lengths, and taper from the base to the fingertip.
_FINGERS = {
    "index": ((-.30, -.87, -.04), (.40, .25, .19), (.108, .091, .078, .067)),
    "middle": ((-.10, -.93, -.04), (.45, .29, .22), (.110, .092, .080, .067)),
    "ring": ((.10, -.90, -.04), (.41, .27, .20), (.102, .086, .073, .061)),
    "little": ((.29, -.81, -.04), (.31, .21, .17), (.087, .072, .061, .052)),
}
# Each finger has a splay direction and absolute flexion angles for its
# three phalanges. Thumb opposition uses a separate heading for each segment.
_POSES = {
    "open": (((-12, (1, 3, 5)), (-3, (0, 2, 4)), (7, (2, 5, 8)), (20, (4, 9, 13))),
             ((-52, -45, -39), (1, 8, 14))),
    "relaxed": (((-10, (10, 29, 43)), (-1, (14, 38, 56)), (7, (23, 52, 72)), (15, (31, 63, 86))),
                ((-48, -31, -12), (14, 25, 38))),
    "point": (((-7, (4, 7, 11)), (-4, (51, 119, 155)), (2, (54, 125, 161)), (8, (60, 129, 167))),
              ((-49, 12, 76), (26, 47, 33))),
    "grip": (((-9, (49, 115, 151)), (-3, (50, 119, 156)), (3, (53, 125, 162)), (9, (59, 130, 168))),
             ((-48, 23, 76), (29, 47, 34))),
}
_THUMB_LENGTHS = (.31, .26, .22)
_THUMB_RADII = (.152, .119, .101, .085)


def _chain(base, lengths, headings, bends):
    heading, bend = np.deg2rad(headings), np.deg2rad(bends)
    directions = np.stack((np.sin(heading) * np.cos(bend),
                           -np.cos(heading) * np.cos(bend), np.sin(bend)), axis=-1)
    steps = directions * np.asarray(lengths)[:, None]
    return np.vstack((base, base + np.cumsum(steps, axis=0)))


def _transform(side, angle, yaw):
    c, s = np.cos(np.deg2rad(angle % 360)), np.sin(np.deg2rad(angle % 360))
    cy, sy = np.cos(np.deg2rad(yaw)), np.sin(np.deg2rad(yaw))
    roll = np.array(((c, -s, 0), (s, c, 0), (0, 0, 1)))
    turn = np.array(((cy, 0, sy), (0, 1, 0), (-sy, 0, cy)))
    mirror = np.diag((-1 if side == "right" else 1, 1, 1))
    return roll @ turn @ mirror


def _tone(normal_light):
    return .26 + .71 * np.clip(normal_light, 0, 1)


def _ellipsoid(xx, yy, center, metric, light):
    """Front root of the transformed ellipsoid and its Lambertian tone."""
    dx, dy = xx - center[0], yy - center[1]
    a = metric[2, 2]
    b = metric[2, 0] * dx + metric[2, 1] * dy
    c = metric[0, 0]*dx**2 + 2*metric[0, 1]*dx*dy + metric[1, 1]*dy**2 - 1
    disc = b*b - a*c
    z = (-b + np.sqrt(np.maximum(0, disc))) / a
    nx = metric[0, 0]*dx + metric[0, 1]*dy + metric[0, 2]*z
    ny = metric[1, 0]*dx + metric[1, 1]*dy + metric[1, 2]*z
    nz = metric[2, 0]*dx + metric[2, 1]*dy + a*z
    normal_light = (nx*light[0] + ny*light[1] + nz*light[2]) / np.maximum(
        np.sqrt(nx*nx + ny*ny + nz*nz), 1e-15)
    return np.where(disc >= 0, z + center[2], -np.inf), _tone(normal_light)


def _shaft(xx, yy, start, end, radius0, radius1, light):
    """A tapered shaft joins the round joint caps supplied by the caller."""
    axis = end - start
    length = np.linalg.norm(axis)
    axis = axis / length
    taper = (radius1 - radius0) / length
    if abs(taper) >= 1:  # the larger end sphere encloses the smaller one
        return np.full(xx.shape, -np.inf), np.zeros(xx.shape)
    # The cone meets each spherical cap tangentially. Its end planes are
    # offset along the shaft by the axial component of the cap radius.
    u_min, u_max = -radius0 * taper, length - radius1 * taper
    tangent = np.sqrt(1 - taper*taper)
    slope, intercept = taper / tangent, radius0 / tangent
    dx, dy = xx - start[0], yy - start[1]
    u0 = dx*axis[0] + dy*axis[1]
    # For a ray (dx,dy,z), u is its axial coordinate. The side is
    # |(dx,dy,z)|² - u² = (intercept + slope*u)².
    a = 1 - (1 + slope*slope)*axis[2]**2
    b = -2 * axis[2] * (u0 + slope*(intercept + slope*u0))
    c = dx*dx + dy*dy - u0*u0 - (intercept + slope*u0)**2
    if abs(a) < 1e-12:
        have_root = abs(b) > 1e-12
        roots = (-c / np.where(have_root, b, 1),)
    else:
        disc = b*b - 4*a*c
        have_root = disc >= 0
        root = np.sqrt(np.maximum(disc, 0))
        roots = ((-b + root)/(2*a), (-b - root)/(2*a))
    depth = np.full(xx.shape, -np.inf)
    shade = np.zeros(xx.shape)
    for z in roots:
        u = u0 + axis[2]*z
        take = have_root & (u >= u_min) & (u <= u_max) & (z + start[2] > depth)
        normal_u = u + slope*(intercept + slope*u)
        nx, ny, nz = dx - axis[0]*normal_u, dy - axis[1]*normal_u, z - axis[2]*normal_u
        normal_light = (nx*light[0] + ny*light[1] + nz*light[2]) / np.maximum(
            np.sqrt(nx*nx + ny*ny + nz*nz), 1e-15)
        depth[take] = (z + start[2])[take]
        shade[take] = _tone(normal_light[take])
    return depth, shade


def _over(depth, tone, surface):
    front, shade = surface
    nearer = front > depth
    depth[nearer] = front[nearer]
    tone[nearer] = shade[nearer]


def _number(value, name):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be finite and real")
    try:
        value = float(value)
    except OverflowError:
        raise ValueError(f"{name} must be finite and real") from None
    if not np.isfinite(value):
        raise ValueError(f"{name} must be finite and real")
    return value


def _raster(width, height, x, y, scale, transform, chains, ellipsoids, light):
    coverage = np.zeros((height, width), np.float32)
    tone = np.zeros_like(coverage)
    points = np.concatenate(list(chains.values()) + [np.array([c for c, _ in ellipsoids])])
    # A conservative bound includes rounded caps and any palm rotation.
    xy_min, xy_max = points[:, :2].min(0) - .65, points[:, :2].max(0) + .65
    with np.errstate(over="ignore", invalid="ignore"):
        left, top = xy_min * scale + (x, y)
        right, bottom = xy_max * scale + (x, y)
    if not np.isfinite((left, top, right, bottom)).all():
        raise ValueError("hand projection exceeds numeric range")
    x0, x1 = max(0, floor(left)), min(width, ceil(right) + 1)
    y0, y1 = max(0, floor(top)), min(height, ceil(bottom) + 1)
    if x0 >= x1 or y0 >= y1:
        return coverage, tone

    # Pixel coordinates denote centers. The subpixels are ±.25 px from each
    # center, so rendering into a cropped canvas leaves sampling unchanged.
    with np.errstate(over="ignore"):
        cols = np.clip((np.arange(2*x0, 2*x1) * .5 - .25 - x) / scale, xy_min[0], xy_max[0])
        rows = np.clip((np.arange(2*y0, 2*y1) * .5 - .25 - y) / scale, xy_min[1], xy_max[1])
    xx, yy = np.meshgrid(cols, rows)
    depth = np.full(xx.shape, -np.inf)
    shade = np.zeros_like(depth)
    for center, radii in ellipsoids:
        metric = transform @ np.diag(1 / np.square(radii)) @ transform.T
        _over(depth, shade, _ellipsoid(xx, yy, center, metric, light))
    for name, chain in chains.items():
        radii = _FINGERS[name][2] if name in _FINGERS else (
            _THUMB_RADII if name == "thumb" else (.205, .265))
        for center, radius in zip(chain, radii):
            _over(depth, shade, _ellipsoid(xx, yy, center, np.eye(3) / radius**2, light))
        for start, end, r0, r1 in zip(chain[:-1], chain[1:], radii[:-1], radii[1:]):
            _over(depth, shade, _shaft(xx, yy, start, end, r0, r1, light))

    shape = (y1-y0, 2, x1-x0, 2)
    hits = np.isfinite(depth).reshape(shape).sum((1, 3))
    coverage[y0:y1, x0:x1] = hits / 4
    tone[y0:y1, x0:x1] = shade.reshape(shape).sum((1, 3)) / np.maximum(hits, 1)
    return coverage, tone


def build_hand(width, height, x, y, scale, *, pose="open", side="right",
               angle=0, yaw=0, forearm=.8, light=(-.45, -.55, 1.0)):
    """Return coverage, tone, and projected joints of a posed hand.

    (x, y) is the wrist in pixels, scale is pixels per model unit, and angle
    and yaw are in degrees. In the neutral palm view, the right thumb appears
    at screen right. Light uses screen axes with +z toward the viewer.
    Each digit gives its base, two joints, and tip center as (x, y, z) triples.
    """
    if any(not isinstance(d, Integral) or isinstance(d, bool) or d <= 0 for d in (width, height)):
        raise ValueError("width and height must be positive integers")
    if not isinstance(pose, str) or pose not in _POSES:
        raise ValueError(f"pose must be one of {', '.join(_POSES)}")
    if not isinstance(side, str) or side not in ("left", "right"):
        raise ValueError("side must be left or right")
    x, y = _number(x, "x"), _number(y, "y")
    scale, forearm = _number(scale, "scale"), _number(forearm, "forearm")
    angle, yaw = _number(angle, "angle"), _number(yaw, "yaw")
    if scale <= 0 or not 0 <= forearm <= 10 or not -45 <= yaw <= 45:
        raise ValueError("scale must be positive, forearm within 0–10, and yaw within ±45°")
    try:
        light = np.array([_number(v, "light component") for v in light])
    except TypeError:
        raise ValueError("light must be a nonzero 3-component vector") from None
    if light.shape != (3,) or not np.any(light):
        raise ValueError("light must be a nonzero 3-component vector")
    light /= np.max(np.abs(light))
    light /= np.linalg.norm(light)

    transform = _transform(side, angle, yaw)
    fingers, thumb = _POSES[pose]
    chains = {name: _chain(base, lengths, [heading]*3, bends) @ transform.T
              for (name, (base, lengths, _)), (heading, bends) in zip(_FINGERS.items(), fingers)}
    chains["thumb"] = _chain((-.29, -.38, .035), _THUMB_LENGTHS, *thumb) @ transform.T
    with np.errstate(over="ignore", invalid="ignore"):
        projected = {name: chain * scale + (x, y, 0) for name, chain in chains.items()}
    if any(not np.isfinite(chain).all() for chain in projected.values()):
        raise ValueError("hand projection exceeds numeric range")

    ellipsoids = [(transform @ center, radii) for center, radii in (
        ((.01, -.49, -.025), (PALM_WIDTH/2, .58, .177)),
        ((-.23, -.36, .014), (.20, .30, .16)),
        ((0, -.015, -.005), (.202, .18, .147)),
    )]
    if forearm > 0:
        # Extents are measured from the wrist to the end-cap center.
        chains["forearm"] = np.array(((0, -.26, -.04), (0, forearm, -.025))) @ transform.T
    coverage, tone = _raster(int(width), int(height), x, y, scale, transform,
                             chains, ellipsoids, light)
    joints = {"wrist": (x, y, 0.0)}
    joints.update({name: tuple(map(tuple, chain.tolist())) for name, chain in projected.items()})
    return {"coverage": coverage, "tone": tone, "joints": joints}

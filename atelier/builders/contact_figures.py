"""Two clothed sitters with authored contacts in a shared orthographic scene."""

from dataclasses import dataclass, replace
from numbers import Integral

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates

from atelier.builders.articulated_hand import (
    PALM_WIDTH, _FINGERS, _POSES, _THUMB_LENGTHS, _THUMB_RADII, _chain,
    _ellipsoid, _shaft,
)
from atelier.builders.head2 import sitter2
from atelier.builders.posable_figure import Identity, _validate_identity
from atelier.builders.scene_kit import Scene
from atelier.mediums.pastel import rgb2lab


DESIGN = (480, 640)
PRESETS = ("hand_on_hand", "hand_on_shoulder", "seated_rest")
KEY = (-.55, -.3, .78)
CLOTH = {"a": (.68, .42, .36), "b": (.39, .55, .53)}
SKIN = {"a": (.92, .72, .59), "b": (.78, .60, .48)}
HAIR = {"a": (.38, .28, .23), "b": (.31, .29, .27)}


def _unit(v):
    v = np.asarray(v, dtype=float)
    v = v / np.max(np.abs(v))
    return v / np.linalg.norm(v)


def _basis(normal):
    n = _unit(normal)
    seed = (1, 0, 0) if abs(n[0]) < .9 else (0, 1, 0)
    u = _unit(np.cross(seed, n))
    return np.stack((u, np.cross(n, u), n))


@dataclass(frozen=True)
class _Oval:
    center: np.ndarray
    radii: tuple
    axes: np.ndarray

    def front(self, x, y, light, frame=None):
        axes, center = self.axes, self.center
        if frame is not None:
            axes, center = frame @ axes, frame @ center
        metric = (axes / np.square(self.radii)) @ axes.T
        return _ellipsoid(x, y, center, metric, light)

    def bounds(self):
        extent = np.linalg.norm(self.axes[:2] * self.radii, axis=1)
        return self.center[:2] - extent, self.center[:2] + extent

    def support(self, direction):
        """Point with maximal dot product along a unit direction."""
        span = (self.axes * self.radii).T
        p = span @ direction
        return self.center + span.T @ (p / np.linalg.norm(p))


@dataclass(frozen=True)
class _Tube:
    a: np.ndarray
    b: np.ndarray
    r0: float
    r1: float

    def front(self, x, y, light, frame=None):
        a, b = (self.a, self.b) if frame is None else (frame @ self.a, frame @ self.b)
        return _shaft(x, y, a, b, self.r0, self.r1, light)

    def bounds(self):
        return (np.minimum(self.a[:2] - self.r0, self.b[:2] - self.r1),
                np.maximum(self.a[:2] + self.r0, self.b[:2] + self.r1))


def _oval(point, radii, angle=0):
    c, s = np.cos(angle), np.sin(angle)
    return _Oval(np.asarray(point, dtype=float), radii,
                 np.array(((c, -s, 0), (s, c, 0), (0, 0, 1))))


def _limb(a, b, r0, r1):
    return (_Tube(a, b, r0, r1), _oval(a, (r0,) * 3), _oval(b, (r1,) * 3))


@dataclass(frozen=True)
class _Hand:
    palm: _Oval
    shapes: tuple
    wrist: np.ndarray
    radius: float


def _gesture(wrist, direction, side, size, *, normal=(0, 0, 1), bend=.65):
    """Author actual digit geometry, in the plane of the affected surface."""
    normal = _unit(normal)
    direction = np.asarray(direction, dtype=float)
    along = _unit(direction - np.dot(direction, normal) * normal)
    axes = np.column_stack((np.cross(-along, normal), -along, normal))
    if side == "right":
        axes[:, 0] *= -1
    wrist = np.asarray(wrist, dtype=float)

    def world(point):
        return wrist + (np.asarray(point) * size) @ axes.T

    palm = _Oval(world((.01, -.49, -.025)),
                 tuple(size * np.array((PALM_WIDTH / 2, .58, .177))), axes)
    thenar = _Oval(world((-.23, -.36, .014)),
                   tuple(size * np.array((.20, .30, .16))), axes)
    radius = size * .202
    shapes = [palm, thenar, _oval(wrist, (radius,) * 3)]
    fingers, thumb = _POSES["relaxed"]
    for (base, lengths, radii), (heading, curls) in zip(_FINGERS.values(), fingers):
        points = _chain(base, lengths, [heading] * 3, np.asarray(curls) * bend)
        _finger(shapes, world(points), radii, size)
    t_headings, t_bends = thumb
    _finger(shapes, world(_chain((-.29, -.38, .035), _THUMB_LENGTHS, t_headings,
                                 np.asarray(t_bends) * bend)), _THUMB_RADII, size)
    return _Hand(palm, tuple(shapes), wrist, radius)


def _finger(shapes, points, radii, size):
    radii = np.asarray(radii) * size
    shapes.extend(_Tube(a, b, r0, r1) for a, b, r0, r1 in
                  zip(points[:-1], points[1:], radii[:-1], radii[1:]))
    shapes.extend(_oval(p, (r,) * 3) for p, r in zip(points, radii))


def _shift_hand(hand, delta):
    shapes = tuple(replace(s, center=s.center + delta) if isinstance(s, _Oval)
                   else replace(s, a=s.a + delta, b=s.b + delta) for s in hand.shapes)
    return _Hand(shapes[0], shapes, hand.wrist + delta, hand.radius)


@dataclass(frozen=True)
class _Contact:
    receiver: str
    caster: str
    point: np.ndarray
    normal: np.ndarray
    pad_a: _Oval
    pad_b: _Oval


def _dock(pad_a, pad_b, normal, gap):
    n = _unit(normal)
    contact = pad_a.support(n)
    return contact - pad_b.support(-n) + gap*n, contact


def _geometry(preset):
    """Return named solids, head placements, wrist joints and one authored contact."""
    if preset == "seated_rest":
        heads = {"a": (168, 213, 2, .23), "b": (303, 210, -8, -.20)}
    elif preset == "hand_on_shoulder":
        heads = {"a": (140, 206, -8, .075), "b": (333, 205, 2, -.075)}
    else:
        heads = {"a": (140, 205, 0, .10), "b": (334, 200, -3, -.09)}
    solids, wrists = {}, {}
    shoulders = {}
    for who, (x, y, z, _) in heads.items():
        shoulders[who] = {
            "right": np.array((x - 48, y + 119, z - 4)),
            "left": np.array((x + 48, y + 116, z - 3)),
        }

    def shoulder(who, side):
        return _oval(shoulders[who][side], (24, 32, 23))

    def arm(who, side, elbow, hand, cap=None):
        cap = shoulder(who, side) if cap is None else cap
        elbow = np.asarray(elbow, dtype=float)
        hand_dir = hand.palm.center - hand.wrist
        cuff = elbow + .22*(hand.wrist - elbow)
        tag = f"{who}_{side}"
        solids[tag + "_sleeve"] = (cap, *_limb(cap.center, cuff, 19, 14))
        solids[tag + "_forearm"] = _limb(cuff, hand.wrist, 11.5, hand.radius)
        solids[tag + "_hand"] = hand.shapes
        wrists[tag] = (elbow, hand.wrist, hand.radius, hand_dir)

    def loose(who, side, elbow, wrist, bend=.52):
        arm(who, side, elbow, _gesture(wrist, np.subtract(wrist, elbow), side, 29, bend=bend))

    # Let the unused outside hands fall across the lap.
    ax, ay, az, _ = heads["a"]
    bx, by, bz, _ = heads["b"]
    loose("a", "right", (ax - 62, ay + 216, az), (ax - 33, ay + 275, az + 18))
    loose("b", "left", (bx + 59, by + 235, bz), (bx + 28, by + 275, bz + 20), bend=.64)

    if preset == "hand_on_hand":
        ae, aw = (170, 465, 19), (206, 467, 39)
        be, bw = np.array((270, 397, 56)), (266, 445, 54)
        a = _gesture(aw, np.subtract(aw, ae), "left", 34, bend=.33)
        b = _gesture(bw, np.subtract(bw, be), "right", 33, bend=.12)
        normal = np.array((0., 0., 1.))
        delta, point = _dock(a.palm, b.palm, normal, .24)
        b = _shift_hand(b, delta)
        arm("a", "left", ae, a)
        arm("b", "right", be + delta, b)
        contact = _Contact("a_left_hand", "b_right_hand", point, normal, a.palm, b.palm)
    elif preset == "hand_on_shoulder":
        cap = shoulder("b", "right")
        normal = _unit((-.40, -.28, .87))
        ae, aw = np.array((204, 339, 17)), (244, 314, 32)
        a = _gesture(aw, (.93, -.12, .31), "left", 32, normal=normal, bend=.19)
        delta, point = _dock(cap, a.palm, normal, .18)
        a = _shift_hand(a, delta)
        arm("a", "left", ae + delta, a)
        be, bw = (270, 438, 6), (290, 497, 23)
        arm("b", "right", be, _gesture(bw, np.subtract(bw, be), "right", 29, bend=.5), cap)
        contact = _Contact("b_right_sleeve", "a_left_hand", point, normal, cap, a.palm)
    else:
        ap, bp = shoulder("a", "left"), shoulder("b", "right")
        normal = _unit((-.87, -.13, .49))
        delta, point = _dock(bp, ap, normal, .12)
        ap = replace(ap, center=ap.center + delta)
        ae, aw = np.array((208, 437, 21)), np.array((202, 493, 32))
        arm("a", "left", ae + .4*delta, _gesture(aw + .4*delta, aw - ae, "left", 29), ap)
        be, bw = (256, 432, 2), (286, 489, 26)
        arm("b", "right", be, _gesture(bw, np.subtract(bw, be), "right", 29), bp)
        contact = _Contact("b_right_sleeve", "a_left_sleeve", point, normal, bp, ap)
    return solids, heads, wrists, contact


def _front(shapes, x, y, light, frame=None):
    depth, tone = np.full_like(x, -np.inf, dtype=float), np.zeros_like(x, dtype=float)
    for shape in shapes:
        z, t = shape.front(x, y, light, frame)
        near = z > depth
        depth[near], tone[near] = z[near], t[near]
    return depth, tone


def _contact_gaps(contact, span=4, step=2, *, receiver=None, caster=None):
    """Signed gaps between opposing roots sampled around the authored contact.

    A positive gap separates the surfaces. A negative gap means penetration.
    Take both samples along the same normal, at identical transverse points.
    """
    basis = _basis(contact.normal)
    u, v, _ = basis @ contact.point
    steps = np.arange(-span, span + step/2, step)
    x, y = np.meshgrid(u + steps, v + steps)
    a, _ = _front(receiver or (contact.pad_a,), x, y, (0, 0, 1), basis)
    reverse = basis * np.array((1, 1, -1))[:, None]
    b, _ = _front(caster or (contact.pad_b,), x, y, (0, 0, 1), reverse)
    both = np.isfinite(a) & np.isfinite(b)
    return -b[both] - a[both]


def _light_hits(points, caster, light):
    """Cast receiver-to-light rays against the same solids used for visibility."""
    basis = _basis(light)
    u, v, z = (points @ basis.T).T
    blocker, _ = _front(caster, u, v, (0, 0, 1), basis)
    return blocker > z + .025


def _contact_shadow(x, y, depth, receiver, caster, contact, light, scale):
    mask = np.zeros(x.shape, dtype=float)
    # Require nearby opposing surfaces before treating a cast ray as a
    # contact shadow; projected overlap alone does not qualify.
    gaps = _contact_gaps(contact)
    if not np.any(np.abs(gaps) <= 2):
        return mask
    local = receiver & ((x - contact.point[0])**2 + (y - contact.point[1])**2 < 42**2)
    if local.any():
        points = np.column_stack((x[local], y[local], depth[local]))
        mask[local] = _light_hits(points, caster, light)
        mask = gaussian_filter(mask, .85 * scale)
        mask *= local
    return mask


def _offer(depth, regions, mask, front, label):
    """Choose the nearest surface; break equal-depth ties by lower named ID."""
    hit = mask & ((front > depth) | ((front == depth) & (label < regions)))
    depth[hit] = np.broadcast_to(front, depth.shape)[hit]
    regions[hit] = label
    return hit


def _head(x, y, head, identity, light, scale, seed):
    cx, cy, z, roll = head
    c, s = np.cos(roll), np.sin(roll)
    dx, dy = x - cx, y - cy
    u, v = c*dx + s*dy, -s*dx + c*dy
    # Sitter2 is sampled in its own box, then placed in the shared view.
    k = max(scale, 1)
    hh = 132
    center = np.array((153, 108)) * k
    local_light = (c*light[0] + s*light[1], -s*light[0] + c*light[1], light[2])
    raw = sitter2(int(306*k), int(292*k), *center, hh*k, hair=identity.hair,
                  glasses=identity.glasses, collar="open", turn=1.45*roll,
                  gaze=(np.sign(roll)*min(.027, .5*identity.eye_w), .003),
                  eye_open=.029, mouth="smile", crease=.009, seed=seed,
                  face_w=identity.face_w, eye_w=identity.eye_w, eye_tilt=identity.eye_tilt,
                  bridge=identity.bridge, jaw=identity.jaw, light=local_light)
    coords = (v*k + center[1], u*k + center[0])
    def sample(name):
        return map_coordinates(raw[name], coords, order=1, mode="constant")
    face = sample("face") > .52
    hair = sample("hair") > .5
    fringe = (sample("hair_front") > .5) & hair
    features = np.maximum.reduce([sample(name) for name in
                                  ("lid", "white", "iris", "brow", "lips", "mline", "rim")]) > .5
    depth = z + 35 + 12*np.sqrt(np.clip(1 - (u/(hh*identity.face_w))**2 - (v/76)**2, 0, 1))
    tone = sample("tone")
    cuff = np.interp(v, (65, 77, 103, 119), (25, 27, 15, 0))
    neck = (np.maximum(sample("neck"), sample("collar")) > .5) & (abs(u) < cuff) & ~face & ~hair
    return (("hair", hair & ~fringe & ~face, z + 9, tone, sample("hair_ang") + roll),
            ("neck", neck, z + 23, tone, 1.35 + roll),
            ("face", face & ~features & ~fringe, depth, tone, 1.0 + roll),
            ("features", features & face & ~fringe, depth, tone, .12 + roll),
            ("hair", fringe, z + 49, tone, sample("hair_ang") + roll))


def build_contact_scene(width, height, preset, *, identity_a=None, identity_b=None,
                        light=KEY, shadows=True):
    """Build one of three contact studies as a dab-free, named Atelier Scene."""
    if any(isinstance(n, bool) or not isinstance(n, Integral) or n < 128 for n in (width, height)):
        raise ValueError("raster dimensions must be integers of at least 128")
    if not isinstance(preset, str) or preset not in PRESETS:
        raise ValueError(f"unknown contact preset: {preset!r}")
    if not isinstance(shadows, bool):
        raise ValueError("shadows must be boolean")
    try:
        key = np.asarray(light, dtype=float)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("light must be a finite vector with positive z") from None
    if key.shape != (3,) or not np.isfinite(key).all() or key[2] <= 0:
        raise ValueError("light must be a finite vector with positive z")
    key = _unit(key)
    a = Identity(hair="loose", jaw=.28) if identity_a is None else identity_a
    b = Identity(hair="pinned", jaw=.18, face_w=.36, glasses=True) if identity_b is None else identity_b
    _validate_identity(a)
    _validate_identity(b)
    solids, heads, wrists, contact = _geometry(preset)
    scene = Scene(int(width), int(height))
    scale = min(width/DESIGN[0], height/DESIGN[1])
    offset = (np.array((width, height)) - np.array(DESIGN) * scale) / 2
    x, y = (scene.xx - offset[0]) / scale, (scene.yy - offset[1]) / scale
    inside = (x >= 0) & (x < DESIGN[0]) & (y >= 0) & (y < DESIGN[1])
    names = set(solids) | {f"{who}_{part}" for who in heads
                           for part in ("bodice", "lap", "hair", "neck", "face", "features")}
    if preset == "seated_rest":
        names.add("bench")
    scene.parts = {"ground": 11, **{name: i for i, name in enumerate(sorted(names), 12)}}
    scene.nid = max(scene.parts.values())
    scene.ids[:] = scene.parts["ground"]
    depth = np.full(x.shape, -np.inf)
    paper = np.clip(.82 - .08*(y / DESIGN[1]) + .04*np.cos((x-108)/170), .62, .9)
    rgb = paper[..., None] * np.array((1.0, .96, .87))

    def paint(name, mask, front, tone, color, angle, size, window=np.s_[:, :]):
        hit = _offer(depth[window], scene.ids[window], inside[window] & mask,
                     front, scene.parts[name])
        rgb[window][hit] = tone[hit, None] * color
        scene.form[window][hit] = np.broadcast_to(angle, hit.shape)[hit]
        scene.firm[window][hit] = True
        scene.size[window][hit] = size

    seated = preset == "seated_rest"
    if seated:
        bench = (x > 43) & (x < 437) & (y > 540) & (y < 585 + .025*(x - 43))
        paint("bench", bench, -72, np.where(y < 549, .86, .61), (.48, .38, .31), 0, 1)
    for who, (cx, cy, z, roll) in heads.items():
        vertical = y - cy
        center = cx - 39*roll*np.clip((vertical - 85)/200, 0, 1)
        half = np.interp(vertical, (68, 104, 142, 211, 247, 284, 360, 440),
                         (20, 51, 64, 55, 48, 59, 72, 79))
        across = (x - center) / half
        roundness = np.sqrt(np.clip(1 - across*across, 0, 1))
        worn = (abs(across) < 1) & (vertical > 71 + .39*abs(x - center))
        if seated:
            worn &= y < 568 + 3*np.cos(across*4) + .046*(x - cx)
        lightness = .49 + .46*roundness - .075*across
        folds = np.sin(16*across + .02*y + .53*np.sin(y/24))
        waist = vertical > 237 + .075*(x-cx)
        color = np.asarray(CLOTH[who])
        paint(who + "_bodice", worn & ~waist, z - 16 + 27*roundness,
              lightness*(.97 + .03*folds), color, 1.39 + roll, 1)
        paint(who + "_lap", worn & waist, z - 15 + 28*roundness,
              lightness*(.88 + .12*folds), color*(.73, .76, .80), 1.52 + roll, 1)
    for name, shapes in solids.items():
        low, high = np.array([s.bounds() for s in shapes]).transpose((1, 0, 2))
        lo, hi = low.min(axis=0), high.max(axis=0)
        x0, x1 = np.searchsorted(x[0], lo[0]), np.searchsorted(x[0], hi[0], side="right")
        y0, y1 = np.searchsorted(y[:, 0], lo[1]), np.searchsorted(y[:, 0], hi[1], side="right")
        window = np.s_[y0:y1, x0:x1]
        dx, dy = x[window], y[window]
        front, tone = _front(shapes, dx, dy, key)
        who = name[0]
        skin = name.endswith(("_forearm", "_hand"))
        angle, size = 1.18, 2
        if skin:
            elbow, wrist, _, distal = wrists[name.rsplit("_", 1)[0]]
            vx, vy = distal[:2] if name.endswith("_hand") else (wrist-elbow)[:2]
            angle, size = np.arctan2(vy, vx), 3 if name.endswith("_hand") else 2
        paint(name, np.isfinite(front), front, .28 + .72*tone,
              SKIN[who] if skin else CLOTH[who], angle, size, window)

    for who, identity, seed in (("a", a, 8), ("b", b, 12)):
        for name, mask, front, tone, angle in _head(x, y, heads[who], identity, key, scale, seed):
            paint(f"{who}_{name}", mask, front, .18 + .80*tone,
                  HAIR[who] if name == "hair" else SKIN[who], angle,
                  3 if name in ("face", "features") else 2)

    receiver = scene.ids == scene.parts[contact.receiver]
    shadow = (_contact_shadow(x, y, depth, receiver, solids[contact.caster], contact, key, scale)
              if shadows else np.zeros(x.shape))
    rgb *= (1 - .32*shadow[..., None])
    scene.want[:] = rgb2lab(np.clip(rgb, 0, 1))
    scene.hatch[:] = scene.form
    scene.contact = {"receiver": contact.receiver, "caster": contact.caster,
                     "xy": tuple(contact.point[:2] * scale + offset),
                     "gaps": tuple(_contact_gaps(contact)),
                     "shadow_mask": shadow > 0,
                     "wrists": {name: (tuple(wrist[:2] * scale + offset), radius * scale)
                                for name, (_, wrist, radius, _) in wrists.items()}}
    return scene

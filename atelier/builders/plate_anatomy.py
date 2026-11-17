"""A clothed figure study with articulated surface geometry for large plates."""

from numbers import Integral
from types import SimpleNamespace

import numpy as np
from scipy.ndimage import gaussian_filter

from atelier.builders.articulated_hand import (
    _FINGERS, _THUMB_LENGTHS, _THUMB_RADII, _chain, _ellipsoid, _over, _shaft, _transform,
)
from atelier.builders.head2 import sitter2
from atelier.builders.posable_figure import DESIGN, LIGHT, _validate_arm, _validate_identity, FigurePose
from atelier.builders.scene_kit import Scene, sstep
from atelier.mediums.pastel import rgb2lab


SKIN = (.95, .73, .60)
CLOTH = (.42, .44, .41)
SKIRT = (.42, .38, .38)
HAIR = (.66, .53, .43)
WRIST_RADIUS = 7.1
HAND_SCALE = 35.0
ARM_REGIONS = ("sleeve", "forearm", "palm", "digits", "nail")
REGIONS = ("ground", "bodice", "skirt", "neck", "face", "hair", "eyes", "brows", "lips")
REGIONS += tuple(f"{side}_{name}" for side in ("right", "left") for name in ARM_REGIONS)

# Splay and flexion in the hand's local frame. Wrist pitch tilts the
# gesture in depth, while yaw turns the palm about its long axis.
GESTURES = {
    "point": ((-5, (4, 7, 11)), (-1, (42, 103, 146)), (6, (51, 112, 156)),
              (14, (60, 123, 162))),
    "grip": ((-11, (-4, -8, -12)), (-2, (-2, -9, -17)), (6, (-3, -11, -16)),
             (13, (-4, -9, -16))),
    "open": ((-17, (1, 9, 14)), (-3, (4, 11, 18)), (9, (10, 21, 27)), (24, (14, 29, 37))),
    "relaxed": ((-9, (13, 29, 43)), (-1, (16, 35, 53)), (9, (23, 44, 65)),
                (18, (30, 57, 78))),
}
THUMBS = {
    "point": ((-49, -11, 48), (20, 37, 52)),
    "grip": ((-40, -18, 30), (-5, -9, -12)),
    "open": ((-53, -47, -36), (7, 18, 23)),
    "relaxed": ((-50, -38, -16), (11, 25, 32)),
}
PITCH_AND_ROLL = {"point": (12, 4), "grip": (-4, -5), "open": (-12, 5), "relaxed": (8, 2)}


def _sphere(x, y, center, radius):
    return _ellipsoid(x, y, center, np.eye(3) / radius**2, LIGHT)


def _tube(x, y, chain, radii):
    """One tapered surface through the joint centers, including its caps."""
    z, shade = np.full(x.shape, -np.inf), np.zeros(x.shape)
    for point, radius in zip(chain, radii):
        _over(z, shade, _sphere(x, y, point, radius))
    for a, b, r0, r1 in zip(chain[:-1], chain[1:], radii[:-1], radii[1:]):
        _over(z, shade, _shaft(x, y, a, b, r0, r1, LIGHT))
    return z, shade


def _hand_model(side, wrist, elbow, arm):
    direction = wrist - elbow
    pitch, roll = PITCH_AND_ROLL[arm.hand]
    angle = (np.degrees(np.arctan2(direction[1], direction[0])) + 90 + arm.roll % 360 + roll) % 360
    yaw = .44*arm.yaw if arm.hand == "grip" else arm.yaw
    transform = _transform(side, angle, yaw)
    c, s = np.cos(np.deg2rad(pitch)), np.sin(np.deg2rad(pitch))
    transform = transform @ np.array(((1, 0, 0), (0, c, -s), (0, s, c)))

    def world(local):
        return wrist + HAND_SCALE * (np.asarray(local) @ transform.T)

    joints = {name: world(_chain(base, lengths, (heading,) * 3, bends))
              for (name, (base, lengths, _)), (heading, bends)
              in zip(_FINGERS.items(), GESTURES[arm.hand])}
    joints["thumb"] = world(_chain((-.28, -.31, .028), _THUMB_LENGTHS, *THUMBS[arm.hand]))
    # A broad plane, radial pad, ulnar heel and transition to the wrist.
    pads = [(world(center), transform @ np.diag(1 / (HAND_SCALE * np.asarray(radii))**2)
             @ transform.T)
            for center, radii in (((.005, -.53, -.016), (.416, .55, .168)),
                                  ((-.21, -.36, .025), (.212, .29, .138)),
                                  ((.184, -.30, .002), (.180, .267, .124)),
                                  ((.0, -.18, -.014), (.223, .231, .165)))]
    return joints, pads, np.deg2rad(angle - 90)


def _render_hand(x, y, joints, pads, wrist, arm):
    depth, shade = _sphere(x, y, wrist, WRIST_RADIUS)
    for center, metric in pads:
        _over(depth, shade, _ellipsoid(x, y, center, metric, LIGHT))
    digits_depth, digits_shade = np.full(x.shape, -np.inf), np.zeros(x.shape)
    directions = np.zeros(x.shape)
    for name, chain in joints.items():
        radii = _THUMB_RADII if name == "thumb" else _FINGERS[name][2]
        front, tone = _tube(x, y, chain, HAND_SCALE * np.asarray(radii))
        near = front > digits_depth
        digits_depth[near], digits_shade[near] = front[near], tone[near]
        delta = chain[-1, :2] - chain[-2, :2]
        directions[near] = np.arctan2(delta[1], delta[0])
    nail = np.zeros(x.shape, bool)
    if arm.hand in ("point", "grip"):
        # The index nail belongs to the upper, visible distal phalanx.
        # Its rim cannot overpaint a closer finger or a foreshortened tip.
        distal = joints["index"][-2:]
        dx, dy, dz = distal[1] - distal[0]
        length = np.hypot(dx, dy)
        if length > 2.5 and abs(dz) < 1.3 * length:
            cx, cy, _ = distal[0] + .90 * (distal[1] - distal[0])
            u = ((x-cx)*dx + (y-cy)*dy) / length
            v = ((y-cy)*dx - (x-cx)*dy) / length
            cap_z, cap_tone = _sphere(x, y, distal[1], HAND_SCALE * _FINGERS["index"][2][-1])
            nail = ((u / (length*.26))**2 + (v / 1.24)**2 < 1)
            nail &= (cap_z >= digits_depth - .22) & (cap_z > depth) & (cap_tone > .53)
    return depth, shade, digits_depth, digits_shade, directions, nail


def _soft_tone(tone, mask, sigma):
    weight = gaussian_filter(mask.astype(float), sigma)
    return gaussian_filter(np.where(mask, tone, 0), sigma) / np.maximum(weight, 1e-6)


def build_plate_figure(width, height, identity, pose, *, seed=3):
    """Build a dab-free figure with legacy framing, light and major joints."""
    if any(isinstance(n, bool) or not isinstance(n, Integral) or n < 32 for n in (width, height)):
        raise ValueError("raster dimensions must be integers of at least 32")
    if isinstance(seed, bool) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    _validate_identity(identity)
    if not isinstance(pose, FigurePose):
        raise ValueError("pose must be a FigurePose")
    arms = {side: _validate_arm(getattr(pose, side)) for side in ("right", "left")}
    width, height = int(width), int(height)
    scale = min(width/DESIGN[0], height/DESIGN[1])
    offset = (np.asarray((width, height)) - np.asarray(DESIGN)*scale) / 2
    scene = Scene(width, height)
    x, y = (scene.xx-offset[0])/scale, (scene.yy-offset[1])/scale
    scene.parts = {name: 11+i for i, name in enumerate(REGIONS)}
    scene.nid = max(scene.parts.values())
    scene.ids[:] = scene.parts["ground"]
    depth = np.full(x.shape, -np.inf)
    inside = (x >= 0) & (x < DESIGN[0]) & (y >= 0) & (y < DESIGN[1])
    paper = np.clip(1-.11*((x-130)/260)**2-.06*y/480, .70, 1)
    rgb = paper[..., None] * (.79, .76, .68)

    def paint(name, z, tone, color, angle, hatch, size, window=np.s_[:, :]):
        z = np.broadcast_to(z, depth[window].shape)
        hit = (z > depth[window]) & inside[window]
        depth[window][hit] = z[hit]
        rgb[window][hit] = np.broadcast_to(tone, hit.shape)[hit, None] * color
        scene.ids[window][hit] = scene.parts[name]
        scene.form[window][hit] = np.broadcast_to(angle, hit.shape)[hit]
        scene.hatch[window][hit] = np.broadcast_to(hatch, hit.shape)[hit]
        scene.size[window][hit] = size
        scene.firm[window][hit] = True

    # An asymmetric rib cage taper carries into the tilted waist, then a
    # heavier skirt. Cloth tones follow the envelope and a few long folds.
    spine = 178 + np.interp(y, (150, 222, 297, 480), (0, 8, 2, -12))
    half = np.interp(y, (146, 174, 196, 239, 284, 309, 480), (27, 57, 65, 58, 48, 60, 89))
    across = (x-spine)/half
    rounding = np.sqrt(np.clip(1-across*across, 0, 1))
    cloth = (abs(across) < 1) & (y > 149 + .43*abs(x-176) + .055*(x-176))
    waist = 291 + .11*(x-178)
    fold = np.sin(12*across + .017*y + .83*np.sin(y/38))
    flow = 1.48 + .48*across
    rib = 10 + 24*rounding
    paint("bodice", np.where(cloth & (y < waist), rib, -np.inf),
              .52+.33*rounding-.14*across+.044*fold, CLOTH, flow, flow-.37, 1)
    skirt = np.sin(12*across + .69*np.sin(y/80))
    paint("skirt", np.where(cloth & (y >= waist), 10+22*rounding, -np.inf),
          .59+.20*rounding-.12*across+.085*skirt, SKIRT, flow, flow-.42, 1)
    landmarks = {}
    for side, (shoulder, elbow, wrist) in arms.items():
        opts = getattr(pose, side)
        joints, pads, hand_angle = _hand_model(side, wrist, elbow, opts)
        all_points = np.vstack((shoulder, elbow, wrist, *joints.values()))
        lo, hi = all_points[:, :2].min(axis=0)-28, all_points[:, :2].max(axis=0)+28
        x0, x1 = np.searchsorted(x[0], (lo[0], hi[0]))
        y0, y1 = np.searchsorted(y[:, 0], (lo[1], hi[1]))
        window = np.s_[y0:y1, x0:x1]
        ax, ay = x[window], y[window]
        cuff = elbow + .13*(wrist-elbow)
        sleeve_center = shoulder + .44*(cuff-shoulder)
        sleeve_depth, sleeve_tone = _tube(ax, ay, (shoulder, sleeve_center, cuff), (20, 16, 12.5))
        sleeve_flow = np.arctan2(*(cuff-shoulder)[1::-1])
        paint(side+"_sleeve", sleeve_depth, .40+.60*sleeve_tone, CLOTH,
              sleeve_flow, sleeve_flow-.28, 2, window)
        fullness = cuff + .34*(wrist-cuff) + (0, 0, 2.2)
        arm_depth, arm_tone = _tube(ax, ay, (cuff, fullness, wrist), (10.8, 10.1, WRIST_RADIUS))
        arm_flow = np.arctan2(*(wrist-cuff)[1::-1])
        # Assign a single owner at the shared wrist cap, using the hand
        # axis. Blend tone across the join without changing surface depth.
        palm, palm_tone, fingers, finger_tone, finger_flow, nail = _render_hand(
            ax, ay, joints, pads, wrist, opts)
        distal = (ax-wrist[0])*np.cos(hand_angle) + (ay-wrist[1])*np.sin(hand_angle)
        hand_front = (palm > arm_depth) | ((palm == arm_depth) & (distal >= 0))
        arm_depth = np.where(hand_front, -np.inf, arm_depth)
        palm = np.where(hand_front, palm, -np.inf)
        skin_tone = _soft_tone(np.where(hand_front, palm_tone, arm_tone),
                               np.isfinite(np.maximum(palm, arm_depth)), max(.45, 1.25*scale))
        paint(side+"_forearm", arm_depth, .42+.58*skin_tone, SKIN,
              arm_flow, arm_flow-.43, 2, window)
        paint(side+"_palm", palm, .42+.58*skin_tone, SKIN, hand_angle, hand_angle-.35, 3, window)
        paint(side+"_digits", np.where(nail, -np.inf, fingers), .44+.56*finger_tone,
              SKIN, finger_flow, finger_flow-.28, 3, window)
        paint(side+"_nail", np.where(nail, fingers, -np.inf), .72+.18*finger_tone,
              (.96, .79, .69), finger_flow, finger_flow, 3, window)

        coords = {name: (*map(float, point[:2]*scale+offset), float(point[2]*scale))
                  for name, point in zip(("shoulder", "elbow", "wrist"), (shoulder, elbow, wrist))}
        coords["digits"] = {name: tuple(map(tuple, points*scale+(*offset, 0.)))
                            for name, points in joints.items()}
        landmarks[side] = coords

    center = np.array((179, 104))*scale+offset
    head = sitter2(width, height, *center, 106*scale, hair=identity.hair,
                   glasses=identity.glasses, collar="open", light=tuple(LIGHT), seed=int(seed),
                   face_w=identity.face_w, jaw=identity.jaw, eye_w=identity.eye_w,
                   eye_tilt=identity.eye_tilt, bridge=identity.bridge,
                   crease=.009, brow_ridge=.042)
    u, v = (x-179)/106, (y-104)/106
    # Cheekbone light and the turn below it are broader than a lid or lip.
    cheek = .068 * np.exp(-((u+.227)/.106)**2 - ((v-.075)/.068)**2)
    cheek -= .072 * np.exp(-((u-.20)/.095)**2 - ((v-.19-.37*(u-.2))/.099)**2)
    jaw = .061*sstep(v, .27, .49)*sstep(abs(u), .035, .29)
    face_z = 44 + 13*np.sqrt(np.clip(1-(u/identity.face_w)**2-(v/.55)**2, 0, 1))
    rim = head["rim"] > .5
    hair = (head["hair"] > .5) & ~rim
    fringe = hair & (head["hair_front"] > .5)
    face = (head["face"] > .5) & ~hair
    eyes = np.maximum.reduce([head[k] for k in ("white", "iris", "pupil", "lid")]) > .45
    features = {"eyes": (eyes & face) | rim,
                "brows": (head["brow"] > .44) & face & ~rim,
                "lips": (np.maximum(head["mline"], head["lips"]) > .45) & face & ~rim}
    neck = (np.maximum(head["neck"], head["collar"]) > .5) & ~face & ~hair
    neck &= abs(u+.016) < np.interp(v, (.40, .58, .72, .98), (.25, .21, .19, 0))
    tone = head["tone"]
    throat = .065*np.exp(-((u+.070)/.065)**2)*sstep(v, .48, .85)
    paint("hair", np.where(hair & ~fringe, 2., -np.inf), tone, HAIR,
          head["hair_ang"], head["hair_ang"]-.14, 2)
    paint("neck", np.where(neck, 37., -np.inf), .40+.61*tone+throat, SKIN,
          1.34+.9*u, 1.01+.9*u, 2)
    base_face = face & ~np.logical_or.reduce(tuple(features.values()))
    face_tone = _soft_tone(tone, base_face, max(.45, 1.4*scale))
    paint("face", np.where(base_face, face_z, -np.inf), np.clip(.28+.72*face_tone+cheek-jaw, 0, 1),
          SKIN, 1.23-1.9*u, .92-1.9*u, 3)
    for name, mask in features.items():
        multiplier = .94 if name == "lips" else 1.
        paint(name, np.where(mask, face_z, -np.inf), .12+.87*tone,
              (SKIN[0], multiplier*SKIN[1], multiplier*SKIN[2]), .14+u, .05+u, 3)
    paint("hair", np.where(fringe, 59., -np.inf), tone, HAIR,
          head["hair_ang"], head["hair_ang"]-.16, 2)
    landmarks["face"] = {key: head["lm"][key] for key in ("eyes", "nose", "mouth", "chin")}
    scene.want[:] = rgb2lab(np.clip(rgb, 0, 1))
    scene.figure_landmarks = landmarks
    scene.figure_depth = depth
    return scene


def ink_scene(scene, *, split=False):
    """Adapt native IDs to one figure or equivalent anatomical groups."""
    groups = ("torso", "arms", "hair", "face_and_hands") if split else ("figure",)
    parts = {name: i for i, name in enumerate(groups, 1)}
    lookup = np.zeros(max(scene.parts.values())+1, dtype=np.int32)
    for name, native in scene.parts.items():
        if name == "ground":
            continue
        if not split:
            group = "figure"
        elif name == "hair":
            group = "hair"
        elif name in ("bodice", "skirt"):
            group = "torso"
        elif name.endswith(("_arm", "_sleeve", "_forearm")):
            # The control's arm IDs already combine sleeve and forearm.
            group = "arms"
        else:
            group = "face_and_hands"
        lookup[native] = parts[group]
    view = SimpleNamespace(W=scene.W, H=scene.H, ids=lookup[scene.ids], parts=parts,
                           dabs=scene.dabs, want=scene.want, form=scene.form, hatch=scene.hatch)
    return view, groups

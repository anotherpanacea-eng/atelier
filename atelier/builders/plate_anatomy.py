"""A clothed figure study with articulated surface geometry for large plates."""

from numbers import Integral
from types import SimpleNamespace

import numpy as np
from scipy.ndimage import gaussian_filter

from atelier.builders.articulated_hand import (
    _FINGERS, _chain, _ellipsoid, _over, _shaft, _transform,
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
    "point": ((-5, (4, 7, 11)), (-1, (48, 108, 150)), (5, (54, 116, 158)),
              (11, (60, 124, 164))),
    # A hand laid against the body: the digits stay together and follow
    # the surface with a gentle, increasing curl rather than splaying.
    "grip": ((-4, (3, 9, 14)), (-1, (4, 10, 15)), (3, (5, 12, 17)),
             (6, (6, 13, 19))),
    "open": ((-10, (2, 6, 9)), (-2, (2, 6, 9)), (6, (4, 9, 12)), (15, (6, 12, 15))),
    "relaxed": ((-8, (13, 29, 43)), (-1, (16, 35, 53)), (7, (23, 44, 65)),
                (14, (30, 57, 78))),
}
# The thumb chain starts at the carpometacarpal joint. Its first segment
# (the metacarpal) lies inside the thenar mass, so the visible thumb grows
# out of the palm with a web instead of leaving its side like a fifth finger.
THUMB_BASE = (-.25, -.13, .03)
THUMB_LENGTHS = (.36, .27, .23)
THUMB_RADII = (.165, .140, .122, .100)
THUMBS = {
    "point": ((-16, 8, 34), (34, 52, 44)),
    "grip": ((-24, -15, -7), (-16, -9, -3)),
    "open": ((-40, -34, -28), (8, 15, 19)),
    "relaxed": ((-32, -20, -8), (14, 25, 32)),
}
FINGER_GIRTH = 1.16
BACK_VIEW = ("grip",)
BACK_LIFT = 1.0
# Palm volumes in the hand frame: slab, knuckle row (which closes the gaps
# between the finger roots), thenar and hypothenar eminences, and the heel.
PALM = (((.0, -.47, -.03), (.47, .50, .15)),
        ((.0, -.80, -.05), (.48, .15, .125)),
        ((-.23, -.27, .035), (.22, .31, .15)),
        ((.22, -.33, .005), (.18, .33, .12)),
        ((.0, -.10, -.01), (.24, .20, .15)))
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
    if arm.hand in BACK_VIEW:
        # A hand laid on the body shows its back; its digits curl into the body.
        transform = transform @ np.diag((-1., 1., -1.))

    # The back-view hand lies on the body: its palm side faces the cloth,
    # so the hand is carried forward by the palm pads' depth.
    lift = np.array((0, 0, BACK_LIFT if arm.hand in BACK_VIEW else 0.))

    def world(local):
        return wrist + lift + HAND_SCALE * (np.asarray(local) @ transform.T)

    joints = {name: world(_chain(base, lengths, (heading,) * 3, bends))
              for (name, (base, lengths, _)), (heading, bends)
              in zip(_FINGERS.items(), GESTURES[arm.hand])}
    joints["thumb"] = world(_chain(THUMB_BASE, THUMB_LENGTHS, *THUMBS[arm.hand]))
    pads = [(world(center), transform @ np.diag(1 / (HAND_SCALE * np.asarray(radii))**2)
             @ transform.T)
            for center, radii in PALM]
    # The index's distal dorsal normal: a nail is only drawn when it faces us.
    heading, bends = GESTURES[arm.hand][0]
    h, b = np.deg2rad((heading, bends[-1]))
    dorsal = transform @ np.array((np.sin(h)*np.sin(b), -np.cos(h)*np.sin(b), -np.cos(b)))
    return joints, pads, np.deg2rad(angle - 90), float(dorsal[2])


def _radii(name):
    base = THUMB_RADII if name == "thumb" else _FINGERS[name][2]
    return HAND_SCALE * FINGER_GIRTH * np.asarray(base)


def _webs(joints):
    """Skin webs between neighbouring proximal phalanges and at the thumb."""
    webs = []
    order = ("index", "middle", "ring", "little")
    for a, b in zip(order[:-1], order[1:]):
        pa = joints[a][0] + .34*(joints[a][1] - joints[a][0])
        pb = joints[b][0] + .34*(joints[b][1] - joints[b][0])
        r = .62 * min(_radii(a)[0], _radii(b)[0])
        webs.append((joints[a][0], pb, r, r))
        webs.append((pa, joints[b][0], r, r))
    thumb = joints["thumb"]
    web_root = thumb[1] + .42*(thumb[2] - thumb[1])
    r = .55 * _radii("thumb")[1]
    index = joints["index"]
    webs.append((web_root, index[0] + .1*(index[1] - index[0]), r, .8*r))
    return webs



def _render_hand(x, y, joints, pads, wrist, arm, nail_facing=1.):
    depth, shade = _sphere(x, y, wrist, WRIST_RADIUS)
    for center, metric in pads:
        _over(depth, shade, _ellipsoid(x, y, center, metric, LIGHT))
    digits_depth, digits_shade = np.full(x.shape, -np.inf), np.zeros(x.shape)
    directions = np.zeros(x.shape)
    for a, b, r0, r1 in _webs(joints):
        _over(depth, shade, _shaft(x, y, a, b, r0, r1, LIGHT))
    for name, chain in joints.items():
        front, tone = _tube(x, y, chain, _radii(name))
        near = front > digits_depth
        digits_depth[near], digits_shade[near] = front[near], tone[near]
        delta = chain[-1, :2] - chain[-2, :2]
        directions[near] = np.arctan2(delta[1], delta[0])
    nail = np.zeros(x.shape, bool)
    if arm.hand in ("point", "grip") and nail_facing > .15:
        # The index nail belongs to the upper, visible distal phalanx.
        # Its rim cannot overpaint a closer finger or a foreshortened tip.
        distal = joints["index"][-2:]
        dx, dy, dz = distal[1] - distal[0]
        length = np.hypot(dx, dy)
        if length > 2.5 and abs(dz) < 1.3 * length:
            cx, cy, _ = distal[0] + .90 * (distal[1] - distal[0])
            u = ((x-cx)*dx + (y-cy)*dy) / length
            v = ((y-cy)*dx - (x-cx)*dy) / length
            cap_z, cap_tone = _sphere(x, y, distal[1], _radii("index")[-1])
            nail = ((u / (length*.26))**2 + (v / 1.24)**2 < 1)
            nail &= (cap_z >= digits_depth - .22) & (cap_z > depth) & (cap_tone > .53)
    return depth, shade, digits_depth, digits_shade, directions, nail


def _soft_tone(tone, mask, sigma):
    weight = gaussian_filter(mask.astype(float), sigma)
    return gaussian_filter(np.where(mask, tone, 0), sigma) / np.maximum(weight, 1e-6)


SKIN_PARTS = ("neck", "face", "right_forearm", "right_palm", "right_digits",
              "left_forearm", "left_palm", "left_digits")


def _occlude(rgb, depth, scene, scale):
    """Darken skin that sits below its neighbourhood: finger roots, the gaps
    between curled digits, the far side of an overlap and the eye sockets.
    It is a local depth comparison, so the shading follows the geometry and
    survives coarse chalk or ink marks as a structural accent."""
    finite = np.isfinite(depth)
    floor = depth[finite].min() if finite.any() else 0.
    d = np.where(finite, depth, floor)
    occlusion = np.zeros(d.shape)
    for sigma, reach, weight in ((1.6, 2.6, .55), (4.5, 6.0, .45)):
        around = gaussian_filter(d, sigma*scale)
        occlusion += weight*np.clip((around - d) / reach, 0, 1)
    skin = np.isin(scene.ids, [scene.parts[name] for name in SKIN_PARTS])
    rgb[skin] *= 1 - .42*np.clip(occlusion[skin], 0, 1)[:, None]


def _blob(x, y, center, rx, ry):
    return np.exp(-((x-center[0])/rx)**2 - ((y-center[1])/ry)**2)


def _face_planes(lm, x, y, hh):
    """Planes a draughtsman states on a face lit from the upper left: the
    eye sockets under the brow, the shadow side and underside of the nose,
    the hollow under the lower lip and the shade along the hairline."""
    (lx, ly), (rx, ry) = lm["eyes"]
    nose, bridge, mouth = lm["nose"], lm["bridge"], lm["mouth"]
    dark = np.zeros(x.shape)
    for ex, ey, side in ((lx, ly, .8), (rx, ry, 1.1)):
        # The socket is darkest at its inner upper corner, under the brow ridge.
        inner = 1 if ex < bridge[0] else -1
        dark += side*.11*_blob(x, y, (ex + inner*.035*hh, ey - .025*hh), .12*hh, .065*hh)
    t = np.clip((y - bridge[1]) / max(nose[1] - bridge[1], 1), 0, 1)
    ridge_x = bridge[0] + (nose[0] - bridge[0])*t
    side_plane = sstep(x - ridge_x, .008*hh, .03*hh) * (1 - sstep(x - ridge_x, .075*hh, .11*hh))
    dark += .13*side_plane*sstep(y, bridge[1], bridge[1] + .05*hh)*(1 - sstep(y, nose[1], nose[1] + .02*hh))
    dark -= .05*_blob(x, y, (ridge_x - .012*hh, (bridge[1] + nose[1])/2), .012*hh, .16*hh)
    dark += .20*_blob(x, y, (nose[0] + .012*hh, nose[1] + .032*hh), .062*hh, .018*hh)
    dark += .12*_blob(x, y, (mouth[0] + .01*hh, mouth[1] + .055*hh), .075*hh, .022*hh)
    dark += .07*_blob(x, y, (mouth[0], mouth[1] - .035*hh), .025*hh, .03*hh)
    dark += .10*np.exp(-((y - (lm["crown"][1] + .30*hh))/(.05*hh))**2)
    return dark


def _hand_frame(side, wrist, elbow, arm, gesture_name):
    """The local-to-design transform the legacy hand uses, for one gesture."""
    direction = wrist - elbow
    pitch, roll = PITCH_AND_ROLL[gesture_name]
    angle = (np.degrees(np.arctan2(direction[1], direction[0])) + 90 + arm.roll % 360 + roll) % 360
    yaw = .44*arm.yaw if gesture_name == "grip" else arm.yaw
    transform = _transform(side, angle, yaw)
    c, s = np.cos(np.deg2rad(pitch)), np.sin(np.deg2rad(pitch))
    transform = transform @ np.array(((1, 0, 0), (0, c, -s), (0, s, c)))
    if gesture_name in BACK_VIEW:
        transform = transform @ np.diag((-1., 1., -1.))
    return transform, np.deg2rad(angle - 90)


def _anatomical_arm(side, shoulder, elbow, wrist, arm, style, x, y, depth, scale, offset):
    """Pose and trace one anatomical hand with its forearm (design space)."""
    from scipy.ndimage import map_coordinates

    from atelier.builders import anatomical_hand as ah

    g = style.gesture_for(side, arm.hand)
    # The legacy frame sets wrist orientation; new gestures borrow the
    # nearest legacy view: a cup or a pinch is a turned, raised hand.
    frame_name = arm.hand
    transform, hand_angle = _hand_frame(side, wrist, elbow, arm, frame_name)
    lift = np.array((0, 0, BACK_LIFT if frame_name in BACK_VIEW else 0.))
    placement = ah.Placement(wrist + lift, transform, HAND_SCALE)
    skeleton = ah.pose_hand(style.proportions(side), g)
    cuff = elbow + .13*(wrist - elbow)
    shape = ah.HandShape(skeleton, forearm=placement.to_local(cuff))
    contact = None
    if frame_name in BACK_VIEW:
        # The laid hand presses into the cloth under it: sample the depth
        # already drawn there, before the hand.
        finite = np.where(np.isfinite(depth), depth, -1e3)

        def contact(px, py):
            rows = np.asarray(py)*scale + offset[1] - .0
            cols = np.asarray(px)*scale + offset[0] - .0
            return map_coordinates(finite, (rows, cols), order=1, mode="nearest")
    render = ah.render_hand(x, y, shape, placement, LIGHT, contact=contact, press=.6)
    joints = {name: placement.to_world(skeleton.digits[name].joints) for name in ah.DIGITS}
    return render, joints, hand_angle, contact


def _paint_anatomical(side, shoulder, elbow, wrist, arm, style, x, y, depth, scale, offset,
                      paint, scene, rgb, hints):
    from atelier.builders import anatomical_hand as ah

    reach = 2.6*HAND_SCALE
    points = np.vstack((shoulder, elbow, wrist))
    lo = np.minimum(points[:, :2].min(axis=0) - 28, wrist[:2] - reach)
    hi = np.maximum(points[:, :2].max(axis=0) + 28, wrist[:2] + reach)
    x0, x1 = np.searchsorted(x[0], (lo[0], hi[0]))
    y0, y1 = np.searchsorted(y[:, 0], (lo[1], hi[1]))
    window = np.s_[y0:y1, x0:x1]
    ax, ay = x[window], y[window]
    cuff = elbow + .13*(wrist - elbow)
    sleeve_center = shoulder + .44*(cuff - shoulder)
    sleeve_depth, sleeve_tone = _tube(ax, ay, (shoulder, sleeve_center, cuff), (20, 16, 12.5))
    sleeve_flow = np.arctan2(*(cuff - shoulder)[1::-1])
    paint(side+"_sleeve", sleeve_depth, .40+.60*sleeve_tone, CLOTH,
          sleeve_flow, sleeve_flow-.28, 2, window)
    under = depth[window].copy()
    render, joints, hand_angle, contact = _anatomical_arm(
        side, shoulder, elbow, wrist, arm, style, ax, ay, depth, scale, offset)
    arm_flow = np.arctan2(*(wrist - cuff)[1::-1])
    labels, z, tone = render.labels, render.depth, render.tone
    for label, name, value, color, angle, hatch in (
            (0, "forearm", .42 + .58*tone, SKIN, arm_flow, arm_flow - .43),
            (1, "palm", .42 + .58*tone, SKIN, hand_angle, hand_angle - .35),
            (2, "digits", .44 + .56*tone, SKIN, render.flow, render.flow - .28),
            (3, "nail", .46 + .56*tone, (.97, .80, .71), render.flow, render.flow)):
        paint(f"{side}_{name}", np.where(labels == label, z, -np.inf), value, color,
              angle, hatch, 3 if label else 2, window)
    if contact is not None:
        # The pressed cloth: a dent raked by the light, the hand's shadow.
        cloth = np.isin(scene.ids[window], (scene.parts["bodice"], scene.parts["skirt"]))
        response = ah.surface_response(render.marks["contact"], LIGHT[:2], scale,
                                       depth=1.2, sigma=2.2)
        shadow = ah.cast_shadow(z, np.where(np.isfinite(under), under, np.nan), LIGHT, scale)
        factor = response*(1 - .38*shadow)
        rgb[window][cloth] *= factor[cloth][:, None]
    for name in ah.MARKS:
        hints[name][window] = np.maximum(hints[name][window], render.marks[name])
    coords = {name: (*map(float, point[:2]*scale + offset), float(point[2]*scale))
              for name, point in zip(("shoulder", "elbow", "wrist"), (shoulder, elbow, wrist))}
    coords["digits"] = {name: tuple(map(tuple, points*scale + (*offset, 0.)))
                        for name, points in joints.items()}
    return coords


def build_plate_figure(width, height, identity, pose, *, seed=3, hands=None):
    """Build a dab-free figure with legacy framing, light and major joints.

    ``hands`` opts into anatomical hands: pass an
    ``anatomical_hand.HandStyle``. The default keeps the original hands."""
    if hands is not None:
        from atelier.builders.anatomical_hand import HandStyle
        if not isinstance(hands, HandStyle):
            raise ValueError("hands must be None or an anatomical_hand.HandStyle")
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
    hints = None
    if hands is not None:
        from atelier.builders.anatomical_hand import MARKS
        hints = {name: np.zeros(x.shape, np.float32) for name in MARKS}
    for side, (shoulder, elbow, wrist) in arms.items():
        opts = getattr(pose, side)
        if hands is not None:
            landmarks[side] = _paint_anatomical(side, shoulder, elbow, wrist, opts, hands, x, y,
                                                depth, scale, offset, paint, scene, rgb, hints)
            continue
        joints, pads, hand_angle, nail_facing = _hand_model(side, wrist, elbow, opts)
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
            ax, ay, joints, pads, wrist, opts, nail_facing)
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
    under_chin = .30*np.exp(-((v-.60)/.10)**2)*sstep(v, .50, .56)
    paint("neck", np.where(neck, 37., -np.inf), .40+.61*tone+throat-under_chin, SKIN,
          1.34+.9*u, 1.01+.9*u, 2)
    base_face = face & ~np.logical_or.reduce(tuple(features.values()))
    face_tone = _soft_tone(tone, base_face, max(.45, 1.4*scale))
    planes = _face_planes(head["lm"], scene.xx, scene.yy, 106*scale)
    paint("face", np.where(base_face, face_z, -np.inf),
          np.clip(.28+.72*face_tone+cheek-jaw-planes, 0, 1),
          SKIN, 1.23-1.9*u, .92-1.9*u, 3)
    for name, mask in features.items():
        multiplier = .94 if name == "lips" else 1.
        # Brows are hair over skin, so they read as a soft tone, not a stroke.
        floor = .36 if name == "brows" else .12
        paint(name, np.where(mask, face_z, -np.inf), floor+(1-floor)*tone-planes,
              (SKIN[0], multiplier*SKIN[1], multiplier*SKIN[2]), .14+u, .05+u, 3)
    paint("hair", np.where(fringe, 59., -np.inf), tone, HAIR,
          head["hair_ang"], head["hair_ang"]-.16, 2)
    landmarks["face"] = {key: head["lm"][key] for key in ("eyes", "nose", "mouth", "chin")}
    _occlude(rgb, depth, scene, scale)
    scene.want[:] = rgb2lab(np.clip(rgb, 0, 1))
    scene.figure_landmarks = landmarks
    scene.figure_depth = depth
    if hints is not None:
        # Weighted masks where a draughtsman spends marks: joint creases,
        # the palm hollow, gaps between fingers and contact.
        scene.mark_hints = hints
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

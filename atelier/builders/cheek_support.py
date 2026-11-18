"""A bust with a lightly touching or load-bearing hand against its cheek."""

from numbers import Integral

import numpy as np
from scipy.ndimage import gaussian_filter, map_coordinates, shift

from atelier.builders.articulated_hand import _ellipsoid, _over, _shaft
from atelier.builders.head2 import sitter2
from atelier.builders.posable_figure import _validate_identity
from atelier.builders.scene_kit import Scene
from atelier.mediums.pastel import rgb2lab


DESIGN = (360, 492)
LIGHT = np.array((-.58, -.27, .77))
LIGHT /= np.linalg.norm(LIGHT)
PARTS = ("ground", "jacket", "neck", "face", "hair", "features", "right_forearm", "right_hand")
# The three values are screen x/y and depth on the drawn template surface.
ANCHORS = {"touch": ((168, 222, 28.6), (181, 250, 26.1)),
           "rest": ((157.5, 244, 28.7), (177.5, 273, 21.5))}
SLEEVE = .6  # the cuff's fraction of the way from elbow to wrist
DIGITS = ("index", "middle", "ring", "little", "thumb")
FINGERS = {
    "touch": (
        (((156, 267, 14), (145, 249, 20), (156, 231, 25), (175, 220, 26)), (8.8, 7.4, 6, 5.2)),
        (((147, 272, 12), (135, 251, 16), (149, 233, 22), (172, 225, 25)), (8.7, 7.4, 6.2, 5.5)),
        (((139, 273, 8), (127, 253, 12), (141, 237, 16), (168, 229, 24)), (8.3, 7, 5.9, 4.9)),
        (((131, 275, 4), (122, 257, 6), (132, 243, 8), (153, 233, 12)), (7.5, 6.4, 5, 4.4)),
        (((166, 297, 7), (173, 280, 6), (177, 262, 2), (183, 246, -1)), (11, 9.2, 7.4, 6)),
    ),
    "rest": (
        (((151, 277, 19), (134, 255, 22), (138, 241, 26), (151, 234, 28)), (8.8, 7.5, 6.2, 5)),
        (((145, 280, 17), (131, 259, 20), (140, 246, 26), (155, 241, 28)), (8.6, 7.3, 6.3, 5)),
        (((139, 283, 13), (129, 265, 16), (140, 252, 24), (160, 247, 27)), (8.1, 6.9, 5.8, 4.9)),
        (((134, 285, 8), (126, 274, 13), (137, 262, 18), (154, 257, 23)), (7.8, 6.4, 5.4, 4.4)),
        (((164, 297, 13), (178, 283, 14), (190, 273, 14), (197, 263, 6)), (10.2, 8.2, 6.8, 5.3)),
    ),
}
ARMS = {
    "touch": ((127, 520, -18), (177, 316, 14), (171, 302, 13)),
    "rest": ((149, 522, -17), (160, 319, 14), (154, 300, 15)),
}
PALMS = {
    "touch": (((154, 283, 11), (35, 17, 13), .91), ((169, 287, 7), (14, 20, 12), -.41)),
    "rest": (((152, 282, 17), (36, 19, 14), 1.05), ((167, 287, 15), (31, 13, 14), -.69)),
}


def _soft_spot(x, y, cx, cy, sx, sy):
    return np.exp(-.5 * (((x - cx) / sx)**2 + ((y - cy) / sy)**2))


def _head_coordinates(x, y, support, pressure=None, press=1.):
    if support == "rest":
        theta = np.deg2rad(-11)
        cs, sn = np.cos(theta), np.sin(theta)
        vx, vy = x - 184, y - 279
        ease = np.clip((339 - y) / 70, 0, 1)
        ease = ease**2 * (3 - 2*ease)
        sx = x + ease * (192 + cs*vx + sn*vy - x)
        sy = y + ease * (255 - sn*vx + cs*vy - y)
    else:
        sx, sy = x, y
    if pressure is not None and support != "hover":
        cx, cy = pressure[0][:2]
        jx, jy = pressure[1][:2]
        pad = _soft_spot(x, y, cx, cy, 13, 15)
        base = _soft_spot(x, y, jx, jy + 4, 18, 10)
        if support == "rest":
            above = _soft_spot(x, y, cx, cy - 22, 11, 12)
            sx = sx - 8.2*pad - 3.7*base + 2.5*above
            sy = sy + 4.4*pad + 4.8*base
        else:
            sx = sx - 1.9*press*pad
            sy = sy + .9*press*pad

    dx, dy = sx - 194, sy - 151
    turn = np.exp(-(dy/147)**4 - (dx/144)**6)
    u = sx + (np.where(dx < 0, .41, -.045)*dx + 9)*turn
    v = sy + .055*dx*turn
    return u, v


def _face_depth(u, v, identity):
    depth_width = 87 * identity.face_w / .362
    roundness = np.sqrt(np.clip(1 - ((u - 208) / depth_width)**2 - ((v - 151) / 142)**2, 0, 1))
    return -5 + 46*roundness


def _find_anchor(raw, identity, support, row, pressure, press=1.):
    """Find the uppermost nearest valid row, then its widest exposed face span."""
    rows = sorted(range(row - 12, row + 13), key=lambda y: (abs(y - row), y))
    x, y = np.meshgrid(np.arange(0, DESIGN[0], .5), rows)
    u, v = _head_coordinates(x, y, support, pressure, press)
    source = (2*v, 2*u)
    skin = map_coordinates(raw["face"], source, order=1, mode="nearest") > .53
    hair = map_coordinates(raw["hair_front"], source, order=1, mode="nearest") > .5
    for i, span in enumerate(skin & ~hair):
        edges = np.flatnonzero(np.diff(np.r_[False, span, False])).reshape(-1, 2)
        if edges.size:
            start, stop = max(edges, key=lambda pair: pair[1] - pair[0])
            if stop - start >= 6:
                # Sample depth two design pixels inside the face, or the middle of a short span.
                j = min(start + 4, (start + stop - 1)//2)
                z = _face_depth(u[i, j], v[i, j], identity)
                return np.array((x[i, start], y[i, start], z))
    raise ValueError("no visible face edge for cheek support")


def _head(x, y, identity, support, seed, gaze=None, eye_open=.025, rows=None, press=1.):
    # One half-pixel source grid makes both contact registration and the soft head
    # masks consistent across the raster sizes used for composition.
    raw = sitter2(2*DESIGN[0], 2*DESIGN[1], 416, 302, 456,
                  hair=identity.hair, glasses=identity.glasses, collar="jacket",
                  turn=-.76, gaze=((-min(.041, .53*identity.eye_w), min(.006, .5*identity.eye_w))
                                   if gaze is None else gaze),
                  eye_open=eye_open, crease=.010, brow=-.004, socket=.27, brow_ridge=.019,
                  mouth="smile", face_w=identity.face_w, jaw=identity.jaw, eye_w=identity.eye_w,
                  eye_tilt=identity.eye_tilt, bridge=identity.bridge, seed=seed, light=LIGHT)
    if rows is None:
        rows = [int(p[1]) for p in ANCHORS.get(support, ANCHORS["touch"])]
    pressure = tuple(_find_anchor(raw, identity, support, row, None) for row in rows)
    anchors = np.array([_find_anchor(raw, identity, support, row, pressure, press) for row in rows])
    u, v = _head_coordinates(x, y, support, pressure, press)
    source = (2*v, 2*u)
    keys = ("fig", "tone", "hair", "hair_front", "hair_ang", "face", "neck", "collar",
            "lid", "iris", "brow", "lips", "mline", "white", "rim")
    head = {key: map_coordinates(raw[key], source, order=1, mode="nearest") for key in keys}
    face = (head["face"] > .53) & (head["hair_front"] <= .5)
    z = _face_depth(u, v, identity)
    if support == "rest":
        z -= 5*_soft_spot(x, y, pressure[1][0], pressure[1][1] + 4, 18, 10)
    # Apply the same jaw-plane correction to the registration depth.
    if support == "rest":
        anchors[:, 2] -= 5*_soft_spot(anchors[:, 0]+2, anchors[:, 1],
                                    pressure[1][0], pressure[1][1]+4, 18, 10)
        anchors[1, 2] += 4
    head["depth"] = np.where(face, z, np.where(head["hair_front"] > .5, 2, -np.inf))   # nothing behind the head hides the arm
    head["face_mask"] = face
    return head, anchors


def _arm(x, y, support, anchors):
    depth = np.full_like(x, -np.inf)
    tone = np.zeros_like(x)
    template = np.asarray(ANCHORS[support])
    displacement = anchors - template

    def fit(points):
        points = np.asarray(points)
        t = np.clip((points[..., 1] - template[0, 1]) / (template[1, 1] - template[0, 1]), 0, 1)
        return points + displacement[0] + t[..., None]*(displacement[1] - displacement[0])

    def ellipsoid(center, radii, tilt=0):
        cs, sn = np.cos(tilt), np.sin(tilt)
        rotation = np.array(((cs, -sn, 0), (sn, cs, 0), (0, 0, 1)))
        metric = rotation @ np.diag(1 / np.square(radii)) @ rotation.T
        _over(depth, tone, _ellipsoid(x, y, center, metric, LIGHT))

    def shaft(a, b, ra, rb):
        _over(depth, tone, _shaft(x, y, a, b, ra, rb, LIGHT))

    elbow, wrist, heel = fit(ARMS[support])
    shaft(elbow, wrist, 31, 15)
    shaft(wrist, heel, 15, 17)
    ellipsoid(wrist, (15, 15, 15))
    ellipsoid(heel, (17, 17, 15))
    for point, radii, tilt in PALMS[support]:
        ellipsoid(fit(point), radii, tilt)
    digits = {}
    for name, (points, radii) in zip(DIGITS, FINGERS[support]):
        joints = fit(points)
        digits[name] = joints
        for a, b, ra, rb in zip(joints[:-1], joints[1:], radii[:-1], radii[1:]):
            shaft(a, b, ra, rb)
        for point, radius in zip(joints, radii):
            ellipsoid(point, (radius, radius, radius))
    return depth, tone, wrist, elbow, digits


def _smooth_field(values, mask, sigma):
    return gaussian_filter(values*mask, sigma) / np.maximum(gaussian_filter(mask.astype(float), sigma), 1e-6)


def build_cheek_pose(width, height, identity, *, support="rest", seed=3, hands=None,
                     gaze_target=None):
    """Build a named bust Scene. See docs/cheek_support_pose.md for accepted identities.

    ``hands`` opts into the anatomical hand (an ``anatomical_hand.HandStyle``),
    which also enables ``support="hover"`` and an optional ``gaze_target``,
    a design-space (x, y) point the eyes turn toward."""
    if any(isinstance(n, bool) or not isinstance(n, Integral) or n < 64 for n in (width, height)):
        raise ValueError("raster dimensions must be integers of at least 64")
    if isinstance(seed, bool) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if not isinstance(support, str) or support not in (ANCHORS if hands is None else HAND_PRESETS):
        raise ValueError("support must be 'touch' or 'rest'" if hands is None
                         else "support must be 'hover', 'touch' or 'rest'")
    if hands is not None:
        from atelier.builders.anatomical_hand import HandStyle
        if not isinstance(hands, HandStyle):
            raise ValueError("hands must be None or an anatomical_hand.HandStyle")
    if gaze_target is not None:
        if hands is None:
            raise ValueError("gaze_target requires anatomical hands")
        gaze_target = np.asarray(gaze_target, float)
        if gaze_target.shape != (2,) or not np.isfinite(gaze_target).all():
            raise ValueError("gaze_target must be a finite (x, y) pair")
    _validate_identity(identity)
    if not (.29 <= identity.face_w <= .45 and .12 <= identity.jaw <= .45):
        raise ValueError("cheek support requires face_w in [.29,.45] and jaw in [.12,.45]")

    scene = Scene(int(width), int(height))
    scale = min(width / DESIGN[0], height / DESIGN[1])
    offset = (np.array((width, height)) - np.array(DESIGN)*scale) / 2
    x, y = (scene.xx - offset[0])/scale, (scene.yy - offset[1])/scale
    inside = (x >= 0) & (x < DESIGN[0]) & (y >= 0) & (y < DESIGN[1])
    if hands is not None:
        return _build_anatomical(scene, x, y, inside, identity, support, int(seed), hands,
                                 scale, offset, gaze_target)
    head, anchors = _head(x, y, identity, support, int(seed))
    depth, arm_tone, wrist, elbow, digits = _arm(x, y, support, anchors)

    scene.parts = {name: i for i, name in enumerate(PARTS, 11)}
    scene.nid = max(scene.parts.values())
    scene.ids[:] = scene.parts["ground"]
    light = .54 + .085*_soft_spot(x, y, 181, 184, 141, 170) - .059*np.clip(y / DESIGN[1], 0, 1)
    rgb = light[..., None] + np.array((24, 16, 8))/255

    def paint(name, mask, tone, low, high, angle, size):
        mask = inside & mask
        low, high = np.asarray(low)/255, np.asarray(high)/255
        rgb[mask] = low + np.clip(tone[mask], 0, 1)[:, None]*(high - low)
        scene.ids[mask] = scene.parts[name]
        scene.form[mask] = np.broadcast_to(angle, x.shape)[mask]
        scene.size[mask] = size
        scene.firm[mask] = True

    tone = head["tone"]
    skin_low, skin_high = (69, 53, 47), (229, 201, 173)
    face = head["face_mask"]
    rim = head["rim"] > .5  # drawn over the hair, so visible rim is always a feature
    features = (np.maximum.reduce([head[key] for key in
                                    ("lid", "iris", "brow", "lips", "mline", "white", "rim")]) > .5) & face | rim
    hair = (head["hair"] > .5) & ~face & ~rim
    neck = (head["neck"] > .5) & ~face & ~hair
    face_tone = tone + .55*(~features)*(_smooth_field(tone, face, 2.5*scale) - tone)
    visible = (depth > head["depth"]) & inside
    shadow = gaussian_filter(shift(visible.astype(float), (3*scale, 2.5*scale), order=1), 2*scale)
    cheek, jaw = anchors
    shade = .32*shadow*_soft_spot(x, y, *cheek[:2], 22, 27)
    if support == "rest":
        shade += .28*shadow*_soft_spot(x, y, *jaw[:2], 23, 14)
    face_tone *= 1 - shade
    paint("jacket", head["fig"] > .5, tone + .08, (40, 43, 42), (147, 151, 136), 1.42, 1)
    paint("neck", neck, tone*(1 - shade), skin_low, skin_high, 1.35, 2)
    paint("face", face & ~features, face_tone, skin_low, skin_high, 1.17, 2)
    paint("features", features, face_tone, skin_low, skin_high, .05, 3)
    hair_tone = .72*tone + .28*_smooth_field(tone, hair, 3*scale)
    paint("hair", hair, hair_tone, (29, 27, 27), (128, 111, 93), head["hair_ang"], 2)

    axis = wrist[:2] - elbow[:2]
    before_wrist = (x - wrist[0])*axis[0] + (y - wrist[1])*axis[1] <= 0
    blend = .78*_soft_spot(x, y, *wrist[:2], 29, 32)
    smoothed_arm = _smooth_field(arm_tone, np.isfinite(depth), 2.5*scale)
    arm_tone = .85*(arm_tone*(1 - blend) + smoothed_arm*blend)
    paint("right_forearm", visible & before_wrist, arm_tone, skin_low, skin_high,
          np.arctan2(axis[1], axis[0]), 2)
    paint("right_hand", visible & ~before_wrist, arm_tone, skin_low, skin_high, 1.02, 3)
    # The jacket sleeve covers the forearm from the elbow to a cuff below the wrist.
    sleeve_depth, sleeve_tone = _shaft(x, y, elbow, elbow + SLEEVE*(wrist - elbow), 36, 26, LIGHT)
    paint("jacket", sleeve_depth > head["depth"], .1 + .3*sleeve_tone, (40, 43, 42), (147, 151, 136),
          np.arctan2(axis[1], axis[0]), 1)
    scene.hatch[:] = scene.form
    scene.want[:] = rgb2lab(rgb)

    def point(p):
        return tuple(map(float, p[:2]*scale + offset))

    scene.cheek_landmarks = {"cheek": point(cheek), "jaw": point(jaw),
                             "wrist": point(wrist), "elbow": point(elbow),
                             "digits": {name: tuple(map(point, joints)) for name, joints in digits.items()}}
    return scene


# Anatomical hand presets. Directions are in design space (+z toward the
# viewer): ``along`` runs from the wrist to the knuckles, ``palm`` out of
# the palm, ``forearm`` from the wrist toward the elbow. ``contact`` names
# the part of the hand placed at an anchor ("pads" of the index and
# middle fingertips at the cheek, "heel" of the palm at the jaw), moved by
# ``shift``; ``gap`` is its height above the skin (negative: pressed in).
HAND_UNIT = 74.  # design units per hand unit; the hand spans chin to brow
HAND_PRESETS = {
    # Hover and touch put the pads on the cheek mass below the eye. The
    # hovering pads stop short of the face's contour, with air (hair)
    # between them and the skin; the touching pads sit on the cheek and
    # push its contour in.
    "hover": dict(gesture=dict(spread=.3, curl=.30, cascade=.55, opposition=.3, thumb_curl=.25),
                  along=(.05, -1, .10), palm=(.80, .10, -.60), forearm=(-.24, 1, .25),
                  contact="lead", anchor=0, shift=(-7., 0.), gap=10., press=0., dent=0.,
                  rows=(185, 250), warp=1., pressed=()),
    "touch": dict(gesture=dict(spread=.3, curl=.30, cascade=.55, opposition=.3, thumb_curl=.25),
                  along=(.05, -1, .05), palm=(.80, .10, -.60), forearm=(-.22, 1, .22),
                  contact="lead", anchor=0, shift=(7., 0.), gap=-.8, press=1.2, dent=3.2,
                  rows=(185, 250), warp=3.2, pressed=("index", "middle", "ring")),
    "rest": dict(gesture=dict(spread=.2, curl=.72, cascade=.35, opposition=.55, thumb_curl=.45),
                 along=(.10, -1, .15), palm=(.85, .05, -.50), forearm=(.0, 1, .12),
                 contact="knuckle", anchor=1, shift=(-2., 4.), gap=-6.0, press=6.0, dent=2.4,
                 rows=None, warp=1., pressed=("index",)),
}


def _contact_point(skeleton, name):
    from atelier.builders.anatomical_hand import FINGERS
    if name == "heel":
        return np.array((.02, -.17, .15))
    if name == "knuckle":
        # The back of the curled index's middle joint, which takes the jaw.
        digit = skeleton.digits["index"]
        return digit.joints[2] + .08*digit.dorsal[1]
    pads = []
    for finger in FINGERS[:2]:
        digit = skeleton.digits[finger]
        pads.append(digit.joints[-1] - .06*digit.dorsal[-1] - .05*(digit.joints[-1] - digit.joints[-2]))
    return np.mean(pads, axis=0)


def _sample(field, x, y, scale, offset, fill):
    values = np.where(np.isfinite(field), field, fill)
    return map_coordinates(values, (np.asarray(y)*scale + offset[1], np.asarray(x)*scale + offset[0]),
                           order=1, mode="nearest")


def _skin_depth(face_depth, target, scale, offset):
    """Face depth at the nearest visible skin pixel to a design-space point
    (a contact under the jaw lies just outside the face mask)."""
    rows, cols = np.nonzero(np.isfinite(face_depth) & (face_depth > 3))
    if rows.size == 0:
        raise ValueError("no visible face for the hand to touch")
    px, py = target[0]*scale + offset[0], target[1]*scale + offset[1]
    nearest = np.argmin((cols - px)**2 + (rows - py)**2)
    return float(face_depth[rows[nearest], cols[nearest]])


def _build_anatomical(scene, x, y, inside, identity, support, seed, style, scale, offset,
                      gaze_target):
    from atelier.builders import anatomical_hand as ah

    preset = HAND_PRESETS[support]
    gaze, eye_open = None, .025
    if gaze_target is not None:
        # Turn the irises toward the target; a lowered gaze drops the upper
        # lid over the iris, which is what makes the direction readable.
        eye = np.array((200., 150.))
        direction = gaze_target - eye
        direction /= max(np.linalg.norm(direction), 1e-6)
        # Narrow eyes get a smaller offset so the iris stays in the aperture.
        reach = min(.040, .53*identity.eye_w)
        gaze = (reach*direction[0], .4*reach*direction[1])
        eye_open = .025 - .006*max(direction[1], 0)
    # A hovering hand carries no weight: the head stays upright and the
    # cheek undisturbed (the hover warp is the identity).
    head, anchors = _head(x, y, identity, support, seed, gaze=gaze, eye_open=eye_open,
                          rows=preset["rows"], press=preset["warp"])
    face_depth = head["depth"]

    g = style.gesture_for("right", "relaxed")
    if not any(side == "right" for side, _ in style.gestures):
        g = ah.Gesture(**preset["gesture"])
    skeleton = ah.pose_hand(style.proportions("right"), g)
    frame = ah.frame_placement((0, 0, 0), preset["along"], preset["palm"], HAND_UNIT, side="right")
    if preset["contact"] == "lead":
        # The fingertip pad that reaches farthest toward the face.
        pads = [skeleton.digits[f].joints[-1] - .06*skeleton.digits[f].dorsal[-1]
                for f in ah.FINGERS]
        local = max(pads, key=lambda pad: (frame.transform @ pad)[0])
    else:
        local = _contact_point(skeleton, preset["contact"])
    target = anchors[preset["anchor"]][:2] + np.asarray(preset["shift"])
    reach = frame.scale*(frame.transform @ local)
    skin = _skin_depth(face_depth, target, scale, offset)
    origin = np.array((*(target - reach[:2]), skin + preset["gap"] - reach[2]))
    placement = ah.Placement(origin, frame.transform, HAND_UNIT)
    forearm = np.asarray(preset["forearm"], float)
    elbow = origin + forearm/np.linalg.norm(forearm)*HAND_UNIT*3.4
    shape = ah.HandShape(skeleton, forearm=placement.to_local(elbow), pressed=preset["pressed"])

    def surface(px, py):
        return _sample(face_depth, px, py, scale, offset, -200.)

    render = ah.render_hand(x, y, shape, placement, LIGHT, contact=surface, press=preset["press"])
    depth = render.depth
    visible = (depth > face_depth) & inside

    scene.parts = {name: i for i, name in enumerate(PARTS, 11)}
    scene.nid = max(scene.parts.values())
    scene.ids[:] = scene.parts["ground"]
    light = .54 + .085*_soft_spot(x, y, 181, 184, 141, 170) - .059*np.clip(y / DESIGN[1], 0, 1)
    rgb = light[..., None] + np.array((24, 16, 8))/255

    def paint(name, mask, tone, low, high, angle, size):
        mask = inside & mask
        low, high = np.asarray(low)/255, np.asarray(high)/255
        rgb[mask] = low + np.clip(tone[mask], 0, 1)[:, None]*(high - low)
        scene.ids[mask] = scene.parts[name]
        scene.form[mask] = np.broadcast_to(angle, x.shape)[mask]
        scene.size[mask] = size
        scene.firm[mask] = True

    tone = head["tone"]
    skin_low, skin_high = (69, 53, 47), (229, 201, 173)
    face = head["face_mask"]
    rim = head["rim"] > .5
    features = (np.maximum.reduce([head[key] for key in
                                    ("lid", "iris", "brow", "lips", "mline", "white", "rim")]) > .5) & face | rim
    hair = (head["hair"] > .5) & ~face & ~rim
    neck = (head["neck"] > .5) & ~face & ~hair
    face_tone = tone + .55*(~features)*(_smooth_field(tone, face, 2.5*scale) - tone)
    if gaze_target is not None:
        # The upper lid shades the top of the iris.
        lid_shadow = gaussian_filter(shift(head["lid"], (1.6*scale, 0), order=1), .8*scale)
        face_tone *= 1 - .35*np.clip(lid_shadow*head["iris"], 0, 1)
    # The hand's own cast shadow, and the cheek yielding where it presses.
    surface_px = np.where(face | neck, np.where(np.isfinite(face_depth), face_depth, 0.), np.nan)
    shadow = ah.cast_shadow(np.where(visible, depth, -np.inf), surface_px, LIGHT, scale, softness=.3)
    response = (ah.surface_response(render.marks["contact"], LIGHT[:2], scale,
                                    depth=preset["dent"], sigma=2.4)
                if preset["dent"] > 0 else np.ones(x.shape))
    shade = np.clip(.55*shadow, 0, .55)
    face_tone = face_tone*(1 - shade)*response
    paint("jacket", head["fig"] > .5, tone + .08, (40, 43, 42), (147, 151, 136), 1.42, 1)
    paint("neck", neck, tone*(1 - shade), skin_low, skin_high, 1.35, 2)
    paint("face", face & ~features, face_tone, skin_low, skin_high, 1.17, 2)
    paint("features", features, face_tone, skin_low, skin_high, .05, 3)
    hair_tone = .72*tone + .28*_smooth_field(tone, hair, 3*scale)
    # Hair under the hand is shaded too, so the shadow carries across.
    paint("hair", hair, hair_tone*(1 - .6*shade), (29, 27, 27), (128, 111, 93), head["hair_ang"], 2)

    wrist = origin
    axis = wrist[:2] - elbow[:2]
    hand_tone = .06 + .98*render.tone
    paint("right_forearm", visible & (render.labels == 0), hand_tone, skin_low, skin_high,
          np.arctan2(axis[1], axis[0]), 2)
    paint("right_hand", visible & (render.labels > 0), hand_tone, skin_low, skin_high,
          render.flow, 3)
    sleeve_depth, sleeve_tone = _shaft(x, y, elbow, elbow + SLEEVE*(wrist - elbow), 36, 26, LIGHT)
    paint("jacket", sleeve_depth > head["depth"],
          .1 + .3*sleeve_tone, (40, 43, 42), (147, 151, 136), np.arctan2(axis[1], axis[0]), 1)
    scene.hatch[:] = scene.form
    scene.want[:] = rgb2lab(rgb)
    hints = {name: np.where(inside, render.marks[name], 0).astype(np.float32) for name in ah.MARKS}
    hints["contact"] = np.where(face | neck | visible, hints["contact"], 0).astype(np.float32)
    scene.mark_hints = hints

    def point(p):
        return tuple(map(float, p[:2]*scale + offset))

    cheek, jaw = anchors
    digits = {name: placement.to_world(skeleton.digits[name].joints) for name in ah.DIGITS}
    scene.cheek_landmarks = {"cheek": point(cheek), "jaw": point(jaw),
                             "wrist": point(wrist), "elbow": point(elbow),
                             "digits": {name: tuple(map(point, joints)) for name, joints in digits.items()}}
    return scene

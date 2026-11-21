"""An anatomical hand built from blended rounded-box volumes.

The hand is a signed distance field in its own local frame and is drawn by
orthographic sphere tracing, so every part blends into its neighbour
without a seam: phalanges necked at the joints, a palm of three masses
around a hollow, a thumb rooted in the thenar mound and a flattened wrist
box that flows into the forearm.

Local frame, in hand units (the middle finger is about one unit long):
x runs across the palm from the index side (-x) to the little-finger side
(+x), the fingers point along -y from a wrist at the origin, and +z is the
palm side. ``Placement`` maps it into a scene's design coordinates, where
+z points toward the viewer.

The module is self-contained. Builders opt in by posing a hand with
``pose_hand`` and drawing it with ``render_hand``. The render returns
depth, tone, region labels and weighted mark-hint masks (joints, palm
hollow, gaps between fingers and contact) for the mediums.
"""

from dataclasses import dataclass, field, replace
from numbers import Integral, Real

import numpy as np


FINGERS = ("index", "middle", "ring", "little")
DIGITS = FINGERS + ("thumb",)
AGES = ("young", "adult", "old")
GESTURES = ("open", "relaxed", "point", "grip", "cup", "pinch")
LABELS = ("forearm", "palm", "digits", "nail")
MARKS = ("joints", "hollow", "gaps", "contact")

# Age presets change the surface as well as the size: joint knobs,
# subcutaneous fat, tendons and veins on the back, nail plates and slack
# skin folding at the joints.
_AGE = {
    "young": dict(girth=1.10, knob=.25, fat=1.0, tendon=.15, vein=.0, nail=.35, slack=.0,
                  pad=.22),
    "adult": dict(girth=1.0, knob=.6, fat=.45, tendon=.55, vein=.35, nail=.6, slack=.35,
                  pad=.16),
    "old": dict(girth=.92, knob=1.0, fat=.0, tendon=1.0, vein=1.0, nail=1.0, slack=1.0,
                pad=.09),
}


def _unit_light(light):
    light = np.asarray(light, float)
    if light.shape != (3,) or not np.isfinite(light).all() or not light.any():
        raise ValueError("light must be a finite, nonzero 3-vector")
    light = light/np.max(np.abs(light))
    return light/np.linalg.norm(light)


def _check_real(value, name, lo=-np.inf, hi=np.inf):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError(f"{name} must be a finite real number")
    value = float(value)
    if not np.isfinite(value) or not lo <= value <= hi:
        raise ValueError(f"{name} must be finite and within [{lo}, {hi}]")
    return value


@dataclass(frozen=True)
class Proportions:
    """Per-identity proportions in hand units.

    ``finger_lengths`` are index, middle, ring and little, root to tip;
    ``phalanges`` splits each into proximal, middle and distal parts.
    ``arc`` sets how far the outer knuckles fall back from the middle
    knuckle, ``lean`` how many degrees each finger leans toward the
    middle finger, and ``girth`` scales every digit's width.
    """
    palm_length: float = .90
    palm_width: float = .83
    finger_lengths: tuple = (.90, 1.0, .94, .75)
    phalanges: tuple = (1., .65, .5)
    thumb_lengths: tuple = (.42, .34, .28)
    girth: float = 1.0
    arc: float = .085
    lean: float = 3.5
    age: str = "adult"
    knob: float = .6
    fat: float = .45
    tendon: float = .55
    vein: float = .35
    nail: float = .6
    slack: float = .35
    pad: float = .16
    jitter: tuple = (0., 0., 0., 0.)

    def __post_init__(self):
        if self.age not in AGES:
            raise ValueError(f"age must be one of {', '.join(AGES)}")
        for name in ("palm_length", "palm_width", "girth"):
            _check_real(getattr(self, name), name, .3, 3)
        if len(self.finger_lengths) != 4 or len(self.phalanges) != 3 or len(self.thumb_lengths) != 3:
            raise ValueError("finger_lengths needs four values, phalanges and thumb_lengths three")
        for value in (*self.finger_lengths, *self.phalanges, *self.thumb_lengths):
            _check_real(value, "length", .05, 3)
        if len(self.jitter) != 4:
            raise ValueError("jitter needs four values")
        for value in self.jitter:
            _check_real(value, "jitter", -10, 10)
        _check_real(self.arc, "arc", 0, .3)
        _check_real(self.lean, "lean", -15, 15)
        for name in ("knob", "fat", "tendon", "vein", "nail", "slack", "pad"):
            _check_real(getattr(self, name), name, 0, 2)


def proportions(*, age="adult", seed=0, build=1.0):
    """Seeded proportions for one identity.

    The same seed always gives the same hand. Variation is small: a few
    per cent in each finger and in the palm, two degrees of lean and a
    per-finger splay jitter, so two identities differ the way two people do.
    """
    if age not in AGES:
        raise ValueError(f"age must be one of {', '.join(AGES)}")
    if isinstance(seed, bool) or not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    build = _check_real(build, "build", .8, 1.25)
    rng = np.random.default_rng(int(seed))
    base = Proportions()
    fingers = np.asarray(base.finger_lengths) * (1 + rng.normal(0, .025, 4))
    # The index and ring stay nearly equal; the little finger's tip reaches
    # about the ring finger's last crease.
    ring_dip = fingers[2] * (1 - .5 / 2.15)
    fingers[3] = np.clip(fingers[3], .93*ring_dip, 1.04*ring_dip)
    ratio = np.array((1., .65 + rng.normal(0, .02), .5 + rng.normal(0, .02)))
    preset = _AGE[age]
    return replace(
        base,
        palm_length=base.palm_length * (1 + rng.normal(0, .02)),
        palm_width=base.palm_width * build * (1 + rng.normal(0, .025)),
        finger_lengths=tuple(map(float, fingers)),
        phalanges=tuple(map(float, ratio)),
        thumb_lengths=tuple(float(v) for v in np.asarray(base.thumb_lengths) * (1 + rng.normal(0, .025, 3))),
        girth=preset["girth"] * build**.5,
        lean=base.lean + float(rng.normal(0, 1.)),
        jitter=tuple(float(v) for v in rng.normal(0, 1.6, 4)),
        age=age,
        **{k: v for k, v in preset.items() if k != "girth"},
    )


@dataclass(frozen=True)
class Gesture:
    """A hand pose from a few controls rather than a fixed table.

    ``spread`` fans the fingers (0 together, 1 relaxed fan, 1.5 wide);
    ``curl`` is the base flexion (0 straight, 1 a loose fist); ``cascade``
    adds curl finger by finger from index to little; ``working`` names a
    finger whose own ``working_curl`` breaks the pattern. ``opposition``
    swings the thumb across the palm (0 alongside, 1 toward the little
    finger) and ``thumb_curl`` flexes it. ``cup`` arches the palm, and
    ``pinch`` closes the thumb tip onto the index tip.
    """
    spread: float = .6
    curl: float = .15
    cascade: float = .3
    working: str | None = None
    working_curl: float = 0.
    opposition: float = .2
    thumb_curl: float = .2
    cup: float = 0.
    pinch: bool = False

    def __post_init__(self):
        _check_real(self.spread, "spread", 0, 1.6)
        _check_real(self.curl, "curl", -.15, 1.2)
        _check_real(self.cascade, "cascade", -1, 1.5)
        _check_real(self.working_curl, "working_curl", -.15, 1.2)
        _check_real(self.opposition, "opposition", 0, 1.2)
        _check_real(self.thumb_curl, "thumb_curl", -.2, 1.2)
        _check_real(self.cup, "cup", 0, 1)
        if self.working is not None and self.working not in FINGERS:
            raise ValueError(f"working must be None or one of {', '.join(FINGERS)}")
        if not isinstance(self.pinch, bool):
            raise ValueError("pinch must be a bool")


def gesture(name, **changes):
    """A named gesture, optionally adjusted: ``gesture("relaxed", curl=.3)``."""
    presets = {
        "open": Gesture(spread=1.0, curl=.02, cascade=.12, opposition=.0, thumb_curl=.05),
        "relaxed": Gesture(spread=.55, curl=.22, cascade=.55, opposition=.25, thumb_curl=.3),
        "point": Gesture(spread=.25, curl=.9, cascade=.18, working="index", working_curl=.02,
                         opposition=.3, thumb_curl=.1),
        "grip": Gesture(spread=.15, curl=.12, cascade=.35, opposition=.05, thumb_curl=.15),
        "cup": Gesture(spread=.3, curl=.24, cascade=.2, opposition=.5, thumb_curl=.2, cup=1.),
        "pinch": Gesture(spread=.4, curl=.55, cascade=.5, working="index", working_curl=.42,
                         opposition=.8, thumb_curl=.35, pinch=True),
    }
    if name not in presets:
        raise ValueError(f"gesture must be one of {', '.join(GESTURES)}")
    return replace(presets[name], **changes)


# --------------------------------------------------------------------------
# skeleton

@dataclass
class Digit:
    joints: np.ndarray      # (4, 3) root, two joints and tip, local
    dorsal: np.ndarray      # (3, 3) dorsal unit normal of each segment
    widths: np.ndarray      # (4,) half-widths at root, joints and tip
    depths: np.ndarray      # (4,) dorsal half-thickness at the same points


@dataclass
class Skeleton:
    """The posed local skeleton of one hand."""
    props: Proportions
    gesture: Gesture
    digits: dict = field(default_factory=dict)
    cup: float = 0.


def _rotate(v, axis, angle):
    axis = axis / np.linalg.norm(axis)
    c, s = np.cos(angle), np.sin(angle)
    return v*c + np.cross(axis, v)*s + axis*np.dot(axis, v)*(1 - c)


def _chain(root, direction, dorsal, lengths, flexions):
    """Joint positions and per-segment dorsal normals for a flexing digit.

    Flexion rotates each segment toward its palm side (minus dorsal)."""
    t, n = np.asarray(direction, float), np.asarray(dorsal, float)
    t /= np.linalg.norm(t)
    n = n - np.dot(n, t)*t
    n /= np.linalg.norm(n)
    lateral = np.cross(t, n)
    points, normals = [np.asarray(root, float)], []
    for length, flex in zip(lengths, flexions):
        a = -np.deg2rad(flex)
        t, n = _rotate(t, lateral, a), _rotate(n, lateral, a)
        points.append(points[-1] + length*t)
        normals.append(n)
    return np.array(points), np.array(normals)


_FINGER_X = (-.335, -.112, .108, .31)
_FINGER_FAN = (-9., -1.5, 6., 14.)
_FINGER_WIDTH = ((.104, .090, .081, .075), (.108, .093, .083, .076),
                 (.099, .086, .077, .071), (.086, .075, .067, .062))


def _knuckles(props, cup):
    """The knuckle row: an arc, the middle knuckle farthest from the wrist."""
    scale = props.palm_width / .86
    roots = []
    for i, x in enumerate(_FINGER_X):
        x *= scale
        y = -props.palm_length + props.arc*(abs(x + .02)/.33)**1.6*(1.25 if i == 3 else 1)
        z = cup * .16 * (abs(x + .02)/.33)**2
        roots.append(np.array((x, y, z)))
    return roots


def _thumb(props, g, knuckle_scale):
    root = np.array((-.235*knuckle_scale, -.15, .075))
    # Radial abduction in the palm plane, swung toward the little finger by
    # opposition, and palmar abduction lifting the thumb out of that plane.
    heading = np.deg2rad(-(42 + 12*g.spread) + 62*g.opposition)
    lift = np.deg2rad(18 + 40*g.opposition)
    t = np.array((np.sin(heading)*np.cos(lift), -np.cos(heading)*np.cos(lift), np.sin(lift)))
    # The thumb's nail faces sideways: its frame is rolled about 80 degrees
    # from the fingers' frame, more as it opposes.
    n0 = np.array((0., 0., -1.))
    n0 = n0 - np.dot(n0, t)*t
    roll = np.deg2rad(-(78 + 18*g.opposition))
    n = _rotate(n0/np.linalg.norm(n0), t, roll)
    flex = (6 + 18*g.thumb_curl, 10 + 45*g.thumb_curl, 8 + 55*g.thumb_curl)
    return root, t, n, flex


def pose_hand(props=None, g=None):
    """Pose a hand: proportions plus gesture give the local skeleton."""
    props = Proportions() if props is None else props
    g = gesture("relaxed") if g is None else g
    if not isinstance(props, Proportions) or not isinstance(g, Gesture):
        raise ValueError("pose_hand needs Proportions and a Gesture")
    skeleton = Skeleton(props, g, cup=g.cup)
    roots = _knuckles(props, g.cup)
    girth = props.girth * (1 + .05*props.fat)
    for i, name in enumerate(FINGERS):
        heading = np.deg2rad(g.spread*_FINGER_FAN[i] + props.lean*(1, 0, -.8, -1.2)[i]
                             + .5*props.jitter[i])
        curl = g.curl + g.cascade*(i/3)*.4 + .015*props.jitter[i]
        if g.working == name:
            curl = g.working_curl
        curl = float(np.clip(curl, -.15, 1.2))
        # Proximal, middle and distal joints share the curl unevenly; the
        # metacarpophalangeal joint leads in a cupped hand.
        mcp = 8 + 70*curl + 18*g.cup
        flex = (mcp, 4 + 92*curl, 3 + 58*curl)
        direction = np.array((np.sin(heading), -np.cos(heading), .12*g.cup*(1 if i else 0)))
        ratio = np.asarray(props.phalanges) / np.sum(props.phalanges)
        lengths = props.finger_lengths[i]*ratio
        joints, dorsal = _chain(roots[i], direction, (0, 0, -1), lengths, flex)
        widths = np.asarray(_FINGER_WIDTH[i]) * girth
        skeleton.digits[name] = Digit(joints, dorsal, widths, .80*widths)
    scale = props.palm_width / .86
    root, t, n, flex = _thumb(props, g, scale)
    if g.pinch:
        target = skeleton.digits["index"].joints[-1] + .07*skeleton.digits["index"].dorsal[-1]*-1
        root, t, n, flex = _pinch(props, g, scale, target)
    joints, dorsal = _chain(root, t, n, props.thumb_lengths, flex)
    widths = np.array((.13, .116, .106, .093)) * girth
    skeleton.digits["thumb"] = Digit(joints, dorsal, widths, .82*widths)
    return skeleton


def _pinch(props, g, scale, target):
    """Close the thumb tip onto a target by a small deterministic search."""
    best = None
    for opposition in np.linspace(.3, 1.2, 28):
        for curl in np.linspace(-.2, 1.2, 36):
            trial = replace(g, opposition=float(opposition), thumb_curl=float(curl), pinch=False)
            root, t, n, flex = _thumb(props, trial, scale)
            joints, dorsal = _chain(root, t, n, props.thumb_lengths, flex)
            # The thumb's pad, not its nail, meets the index pad.
            pad = joints[-1] - .06*dorsal[-1]
            miss = np.linalg.norm(pad - target)
            if best is None or miss < best[0]:
                best = (miss, (root, t, n, flex))
    return best[1]


# --------------------------------------------------------------------------
# distance field

def _eased(f, knots, values):
    """Piecewise interpolation with a smoothstep in each interval, so the
    profile has no kinks (and no Mach bands) at its knots."""
    knots, values = np.asarray(knots, float), np.asarray(values, float)
    i = np.clip(np.searchsorted(knots, f, side="right") - 1, 0, len(knots) - 2)
    t = np.clip((f - knots[i])/(knots[i + 1] - knots[i]), 0, 1)
    t = t*t*(3 - 2*t)
    return values[i] + (values[i + 1] - values[i])*t


def _smin(a, b, k):
    if k <= 0:
        return np.minimum(a, b)
    h = np.maximum(k - abs(a - b), 0) / k
    return np.minimum(a, b) - h*h*k*.25


def _smax(a, b, k):
    return -_smin(-a, -b, k)


@dataclass(frozen=True)
class _Segment:
    """A rounded box swept between two points with a superelliptic section.

    The section is flatter on the dorsal side (higher exponent), fuller on
    the palmar pad and narrows by ``neck`` toward both ends."""
    a: np.ndarray
    b: np.ndarray
    dorsal: np.ndarray
    w0: float
    w1: float
    d0: float
    d1: float
    neck: float = .15
    pad: float = .15
    exp_dorsal: float = 3.6
    exp_palm: float = 2.3
    # Optional profile along the segment: knots in [0, 1] and multipliers
    # for width and depth, plus the dorsal exponent at each knot. It lets
    # one primitive run from a flattened wrist box to a rounder forearm.
    knots: tuple = ()
    widths: tuple = ()
    depths: tuple = ()
    exps: tuple = ()

    def frame(self):
        t = self.b - self.a
        length = np.linalg.norm(t)
        t = t/length
        n = self.dorsal - np.dot(self.dorsal, t)*t
        n /= np.linalg.norm(n)
        return t, n, np.cross(t, n), length

    def bound(self):
        profile = max((*self.widths, *self.depths), default=1.)
        r = max(self.w0, self.w1, self.d0, self.d1)*profile*(1 + self.pad) + .02
        return (self.a + self.b)/2, np.linalg.norm(self.b - self.a)/2 + r

    def __call__(self, q):
        t, n, s, length = self.frame()
        v = q - self.a
        u = v @ t
        uc = np.clip(u, 0, length)
        f = uc/length
        bell = np.sin(np.pi*f)
        narrow = 1 - self.neck*(1 - bell)**2
        w = (self.w0 + (self.w1 - self.w0)*f)*narrow
        depth = (self.d0 + (self.d1 - self.d0)*f)
        exp_dorsal, exp_palm = self.exp_dorsal, self.exp_palm
        if self.knots:
            w = w*_eased(f, self.knots, self.widths)
            depth = depth*_eased(f, self.knots, self.depths)
            exp_dorsal = _eased(f, self.knots, self.exps)
            exp_palm = np.minimum(exp_dorsal, exp_palm)
        a, b = v @ s, v @ n
        dorsal = b > 0
        h_dorsal = depth*(1 - .5*self.neck*(1 - bell)**2)
        h_palm = depth*(1 + self.pad*bell)*narrow
        h = np.where(dorsal, h_dorsal, h_palm)
        e = np.where(dorsal, exp_dorsal, exp_palm)
        r = (np.abs(a/w)**e + np.abs(b/h)**e)**(1/e)
        # One scale for both halves keeps the field's gradient continuous
        # across the side line where the dorsal and palmar halves meet.
        dc = (r - 1)*np.minimum(w, .5*(h_dorsal + h_palm))
        de = u - uc
        return np.sqrt(np.maximum(dc, 0)**2 + de*de) + np.minimum(dc, 0)


@dataclass(frozen=True)
class _Blob:
    """An ellipsoid with separate radii on each side of each local axis."""
    center: np.ndarray
    axes: np.ndarray        # (3, 3) rows are unit axes
    plus: tuple
    minus: tuple

    def bound(self):
        return self.center, max(*self.plus, *self.minus) + .02

    def __call__(self, q):
        v = (q - self.center) @ self.axes.T
        radii = np.where(v >= 0, np.asarray(self.plus), np.asarray(self.minus))
        k = np.sqrt(np.sum((v/radii)**2, axis=-1))
        # A single scale on every side keeps the field continuous.
        return (k - 1)*min(*self.plus, *self.minus)


def _blob(center, radii, axes=np.eye(3), minus=None):
    return _Blob(np.asarray(center, float), np.asarray(axes, float), tuple(radii),
                 tuple(radii if minus is None else minus))


def _axes_from(t, n):
    t = t/np.linalg.norm(t)
    n = n - np.dot(n, t)*t
    n /= np.linalg.norm(n)
    return np.array((np.cross(t, n), t, n))  # lateral, along, dorsal


@dataclass
class Placement:
    """Map the local hand into design space.

    ``world = origin + scale * transform @ local``. The transform must be
    orthogonal; a mirror (determinant -1) gives the other hand."""
    origin: np.ndarray
    transform: np.ndarray
    scale: float

    def __post_init__(self):
        self.origin = np.asarray(self.origin, float)
        self.transform = np.asarray(self.transform, float)
        if not (np.isfinite(self.origin).all() and np.isfinite(self.transform).all()):
            raise ValueError("placement origin and transform must be finite")
        if self.origin.shape != (3,) or self.transform.shape != (3, 3):
            raise ValueError("placement needs a 3-vector origin and a 3x3 transform")
        if not np.allclose(self.transform @ self.transform.T, np.eye(3), atol=1e-6):
            raise ValueError("placement transform must be orthogonal")
        self.scale = _check_real(self.scale, "scale", 1e-3, 1e4)

    def to_world(self, local):
        return self.origin + self.scale*(np.asarray(local) @ self.transform.T)

    def to_local(self, world):
        return ((np.asarray(world) - self.origin)/self.scale) @ self.transform


def frame_placement(origin, along, palm, scale, *, side="right"):
    """A placement from the wrist, the hand's long axis and its palm normal.

    ``along`` points from the wrist toward the knuckles and ``palm`` out of
    the palm, both in design space. A right hand has its thumb on the
    radial side, which is the mirror of the local frame."""
    y = -np.asarray(along, float)
    y /= np.linalg.norm(y)
    z = np.asarray(palm, float)
    z = z - np.dot(z, y)*y
    z /= np.linalg.norm(z)
    x = np.cross(y, z)
    if side == "right":
        x = -x
    return Placement(origin, np.column_stack((x, y, z)), scale)


class HandShape:
    """The posed hand (and optionally its forearm) as a distance field."""

    def __init__(self, skeleton, *, forearm=None, pressed=()):
        pressed = (pressed,) if isinstance(pressed, str) else tuple(pressed)
        if any(name not in DIGITS for name in pressed):
            raise ValueError(f"pressed digits must be among {', '.join(DIGITS)}")
        self.pressed = tuple(pressed)
        self.skeleton = skeleton
        p = skeleton.props
        self.groups = {"forearm": [], "palm": [], "digits": {name: [] for name in DIGITS},
                       "carve": []}
        self.joint_points = []      # (point, axis, width, palm-side normal) for creases
        self._build_palm(p, skeleton)
        for name in DIGITS:
            self._build_digit(name, skeleton.digits[name], p, name in self.pressed)
        self._build_web(skeleton, p)
        if forearm is not None:
            forearm = np.asarray(forearm, float)
            if forearm.shape != (3,) or not np.isfinite(forearm).all():
                raise ValueError("forearm must be a finite 3-vector")
            self._build_forearm(forearm, p, skeleton.gesture)
        self._bounds()

    # -- construction --------------------------------------------------
    def _build_palm(self, p, sk):
        roots = [sk.digits[name].joints[0] for name in FINGERS]
        scale = p.palm_width/.86
        cup = sk.cup
        palm = self.groups["palm"]
        # The metacarpal plate: broad, slightly arched on the back, flatter
        # toward the wrist. It ends under the knuckle arc.
        knuckle_mid = (roots[1] + roots[2])/2
        palm.append(_Segment(np.array((0, -.17, -.005)), knuckle_mid + (0, .07, 0),
                             np.array((0, 0, -1.)), .27*scale, .40*scale, .105, .095,
                             neck=0, pad=0, exp_dorsal=3.0, exp_palm=3.2,
                             knots=(0., .3, 1.), widths=(.85, 1., 1.), depths=(.9, 1., 1.),
                             exps=(3.0, 3.0, 3.0)))
        # Metacarpal heads make the knuckle row; their bumps carry the arc.
        for i, (root, name) in enumerate(zip(roots, FINGERS)):
            w = sk.digits[name].widths[0]
            palm.append(_blob(root + (0, .03, -.022 - .012*p.knob), (.95*w, .85*w, .9*w)))
            # Tendons fan from the wrist toward each knuckle on the back.
            start = np.array((.35*root[0], -.16, -.075))
            end = root + (0, .06, -.072)
            if p.tendon > 0:
                palm.append(_Segment(start, end, np.array((0, 0, -1.)), .018 + .006*p.tendon,
                                     .020 + .006*p.tendon, .004 + .010*p.tendon,
                                     .004 + .010*p.tendon, neck=0, pad=0,
                                     exp_dorsal=2, exp_palm=2))
        # Thenar mound: about a third of the palm, its long axis running
        # from the wrist toward the index knuckle. Hypothenar opposite.
        along = np.array((-.22, -1., .0))
        thenar_axes = _axes_from(along, np.array((0, 0, -1.)))
        palm.append(_blob((-.215*scale, -.30, .065 + .05*cup), (.18*scale, .30, .10),
                          thenar_axes, minus=(.18*scale, .27, .155 + .02*p.fat)))
        hypo_axes = _axes_from(np.array((.12, -1., 0)), np.array((0, 0, -1.)))
        palm.append(_blob((.235*scale, -.38, .035 + .07*cup), (.13*scale, .33, .08),
                          hypo_axes, minus=(.12*scale, .31, .115 + .02*p.fat)))
        # The pad row under the fingers, cut into pads by the finger roots.
        for i in range(4):
            r = roots[i]
            palm.append(_blob((r[0]*.95, r[1] + .10, .055 + r[2]*.6),
                              (.105*scale, .085, .06), minus=(.105*scale, .085, .085 + .015*p.fat)))
        # The heel of the hand, a bump over the wrist on the palm side.
        palm.append(_blob((.03, -.15, .04), (.19*scale, .11, .06), minus=(.19*scale, .11, .10)))
        # The hollow: carved from the palm's centre, deeper in a cupped hand.
        self.hollow = np.array((.02*scale, -.52, .19 + .07*cup))
        self.groups["carve"].append(_blob(self.hollow, (.19*scale, .21, .08 + .05*cup)))

    def _build_digit(self, name, digit, p, pressed=False):
        out = self.groups["digits"][name]
        joints, dorsal, widths, depths = digit.joints, digit.dorsal, digit.widths, digit.depths
        thumb = name == "thumb"
        pad = p.pad*(1.2 if thumb else 1)
        for k in range(3):
            if thumb and k == 0:
                # The thumb's metacarpal lies inside the thenar mound.
                out.append(_Segment(joints[0], joints[1], dorsal[0], .8*widths[0], widths[1],
                                    .8*depths[0], depths[1], neck=.05, pad=.1))
                continue
            neck = .16 if k else .12
            w_end = widths[k + 1]*(1.04 if k == 2 else 1)  # spatulate distal phalanx
            out.append(_Segment(joints[k], joints[k + 1], dorsal[k], widths[k], w_end,
                                depths[k], depths[k + 1], neck=neck, pad=pad))
        for k in range(1, 3):
            # Joint: a necked ellipsoid, with a dorsal knob for the condyles.
            t = joints[k + 1] - joints[k - 1]
            axes = _axes_from(t, dorsal[k - 1] + dorsal[k])
            w = widths[k]*.93
            out.append(_blob(joints[k], (w, .7*w, .78*depths[k]), axes))
            knob = .18 + .45*p.knob
            out.append(_blob(joints[k] + axes[2]*depths[k]*.42, (w*.78, w*.6, depths[k]*knob*1.3),
                             axes))
            self.joint_points.append((joints[k], axes[1], w, -axes[2], k))
        # Spatulate tip: a pad that bulges on the palm side, a flat nail plate.
        t = joints[3] - joints[2]
        axes = _axes_from(t, dorsal[2])
        w = widths[3]*1.06
        tip = joints[3] - axes[1]*.2*w
        # A pad pressed against a surface spreads sideways and flattens.
        spread, flat = (1.13, .68) if pressed else (1., 1.)
        out.append(_Blob(tip, axes, (spread*w, .95*w, .62*depths[3]),
                         (spread*w, .55*w, flat*1.18*depths[3]*(1 + pad))))
        self.joint_points.append((joints[0], _axes_from(joints[1] - joints[0], dorsal[0])[1],
                                  widths[0], -dorsal[0], 0))

    def _build_web(self, sk, p):
        thumb, index = sk.digits["thumb"].joints, sk.digits["index"].joints
        a = thumb[1] + .25*(thumb[2] - thumb[1])
        b = index[0] + (.02, .03, .02)
        self.groups["palm"].append(_Segment(a, b, np.array((0, 0, -1.)), .055, .07, .045, .05,
                                            neck=0, pad=0, exp_dorsal=2.2, exp_palm=2.2))
        # Webs between neighbouring finger roots hide a third of each
        # proximal phalanx on the palm side.
        for left, right in zip(FINGERS[:-1], FINGERS[1:]):
            ja, jb = sk.digits[left].joints, sk.digits[right].joints
            pa, pb = ja[0] + .30*(ja[1] - ja[0]), jb[0] + .30*(jb[1] - jb[0])
            mid = (pa + pb)/2 + (0, .02, .025)
            self.groups["palm"].append(_blob(mid, (.55*np.linalg.norm(pa - pb), .07, .05)))

    def _build_forearm(self, elbow, p, g):
        # A flattened wrist box: narrower than the palm face-on, thicker
        # edge-on. It flows into a rounder forearm toward the elbow.
        direction = elbow - np.array((0, 0, 0.))
        length = np.linalg.norm(direction)
        if length < .3:
            raise ValueError("forearm end must lie at least .3 hand units from the wrist")
        t = direction/length
        dorsal = np.array((0, 0, -1.)) - np.dot((0, 0, -1.), t)*t
        if np.linalg.norm(dorsal) < 1e-6:
            dorsal = np.array((1., 0, 0))
        start = np.array((0, -.24, 0))
        span = np.linalg.norm(elbow - start)
        f_wrist = min(.58/span, .5)
        f_belly = min(max(.75, f_wrist + .1), .95)
        self.groups["forearm"].append(_Segment(
            start, elbow, dorsal, 1., 1., 1., 1., neck=0, pad=.08,
            exp_dorsal=3.0, exp_palm=2.4,
            knots=(0., f_wrist, f_belly, 1.),
            widths=(.23, .265, .39, .40), depths=(.095, .135, .26, .28),
            exps=(3.2, 3.0, 2.3, 2.2)))

    def _bounds(self):
        prims = list(self.groups["forearm"]) + list(self.groups["palm"])
        for name in DIGITS:
            prims += self.groups["digits"][name]
        centers, radii = zip(*(prim.bound() for prim in prims))
        self.bound_centers, self.bound_radii = np.array(centers), np.array(radii)

    # -- evaluation ----------------------------------------------------
    @staticmethod
    def _union(prims, q, k):
        d = None
        for prim in prims:
            value = prim(q)
            d = value if d is None else _smin(d, value, k)
        return d

    def parts(self, q):
        """Distances of the forearm, palm and each digit, before blending."""
        palm = self._union(self.groups["palm"], q, .075)
        for carve in self.groups["carve"]:
            palm = _smax(palm, -carve(q), .12)
        out = {"palm": palm}
        for name in DIGITS:
            out[name] = self._union(self.groups["digits"][name], q, .025)
        if self.groups["forearm"]:
            out["forearm"] = self._union(self.groups["forearm"], q, .15)
        return out

    def distance(self, q, parts=None):
        parts = self.parts(q) if parts is None else parts
        palm = parts["palm"]
        # Each digit blends into the palm; neighbouring digits do not
        # blend into each other, so the gaps between fingers stay open.
        d = None
        for name in DIGITS:
            k = .085 if name == "thumb" else .035
            joined = _smin(palm, parts[name], k)
            d = joined if d is None else np.minimum(d, joined)
        if "forearm" in parts:
            d = _smin(d, parts["forearm"], .12)
        return d


# --------------------------------------------------------------------------
# rendering

@dataclass
class HandRender:
    """Per-pixel results of ``render_hand``. Depth is -inf off the hand."""
    depth: np.ndarray
    tone: np.ndarray
    labels: np.ndarray       # index into LABELS, -1 off the hand
    digit: np.ndarray        # index into DIGITS (-1 elsewhere)
    normal: np.ndarray       # (H, W, 3) world normals
    marks: dict
    flow: np.ndarray         # local long-axis direction in screen radians


def _tone(normal_light):
    return .26 + .71*np.clip(normal_light, 0, 1)


def render_hand(x, y, shape, placement, light, *, contact=None, press=0., steps=96):
    """Sphere-trace the hand over design-space pixel centres ``x``, ``y``.

    ``contact``, if given, is a function ``(x, y) -> depth`` of the surface
    the hand presses into. Where the hand would pass behind it, the hand
    is flattened onto it, and the ``contact`` mark records where they
    meet. ``press`` lets the pads sink that far (design units) before
    flattening, which the caller should match with a dent in the surface.
    """
    x, y = np.asarray(x, float), np.asarray(y, float)
    press = _check_real(press, "press", 0, 1e3)
    if x.shape != y.shape or x.ndim != 2:
        raise ValueError("x and y must be matching 2-D arrays")
    light = np.asarray(light, float)
    light = _unit_light(light)
    S, T = placement.scale, placement.transform
    world_centers = placement.to_world(shape.bound_centers)
    radii = shape.bound_radii*S
    z_top = float(np.max(world_centers[:, 2] + radii)) + 1
    z_bottom = float(np.min(world_centers[:, 2] - radii)) - 1
    out_depth = np.full(x.shape, -np.inf)
    shape_hw = x.shape
    # Only pixels inside some primitive's projected bound are traced.
    near = np.zeros(x.shape, bool)
    for (cx, cy, _), r in zip(world_centers, radii):
        near |= (x - cx)**2 + (y - cy)**2 <= r*r
    idx = np.flatnonzero(near)
    blank = HandRender(out_depth, np.zeros(shape_hw), np.full(shape_hw, -1, np.int8),
                       np.full(shape_hw, -1, np.int8), np.zeros(shape_hw + (3,)),
                       {name: np.zeros(shape_hw, np.float32) for name in MARKS},
                       np.zeros(shape_hw))
    if idx.size == 0:
        return blank
    px, py = x.flat[idx], y.flat[idx]

    def contact_cut(world, d):
        if contact is None:
            return d
        surface = contact(world[:, 0], world[:, 1])
        behind = (surface - press - world[:, 2])/S
        return _smax(d, behind, .02)

    def field(world):
        q = placement.to_local(world)
        return contact_cut(world, shape.distance(q))

    z = np.full(idx.size, z_top)
    hit = np.zeros(idx.size, bool)
    active = np.arange(idx.size)
    eps = .004
    for _ in range(steps):
        if active.size == 0:
            break
        world = np.column_stack((px[active], py[active], z[active]))
        d = field(world)
        done = d < eps
        hit[active[done]] = True
        step = np.maximum(d, eps*.5)*S*.8
        z[active] -= np.where(done, 0, step)
        keep = ~done & (z[active] > z_bottom)
        active = active[keep]
    # Refine each hit by a few bisection steps between z and z + step.
    hits = np.flatnonzero(hit)
    if hits.size == 0:
        return blank
    hz = z[hits]
    lo, hi = hz - .02*S, hz + eps*S
    for _ in range(8):
        mid = (lo + hi)/2
        d = field(np.column_stack((px[hits], py[hits], mid)))
        inside = d < 0
        hi = np.where(inside, hi, mid)
        lo = np.where(inside, mid, lo)
    hz = (lo + hi)/2
    world = np.column_stack((px[hits], py[hits], hz))
    # Normals by central differences in world units.
    h = .25*max(S, 1)*.02
    grad = np.zeros_like(world)
    for axis in range(3):
        offset = np.zeros(3)
        offset[axis] = h
        grad[:, axis] = field(world + offset) - field(world - offset)
    normal = grad/np.maximum(np.linalg.norm(grad, axis=1, keepdims=True), 1e-12)
    # Ambient occlusion along the normal darkens finger roots, the gaps
    # between digits, the palm hollow and the turn under each joint.
    ao = np.zeros(hits.size)
    base = field(world)
    for i, dist in enumerate((.03, .07, .13, .2)):
        sample = field(world + normal*dist*S)
        ao += (dist - (sample - base))/dist * (.5**i)
    ao = np.clip(ao/1.6, 0, 1)
    q = placement.to_local(world)
    parts = shape.parts(q)
    names = list(parts)
    stacked = np.stack([parts[n] for n in names])
    owner = np.argmin(stacked, axis=0)
    owner_names = np.array(names)[owner]
    label = np.where(owner_names == "forearm", 0, np.where(owner_names == "palm", 1, 2))
    digit = np.array([DIGITS.index(n) if n in DIGITS else -1 for n in names])[owner]
    lit = _tone(normal @ light)
    tone = lit*(1 - .42*ao)

    marks = {name: np.zeros(hits.size) for name in MARKS}
    # Creases and wrinkle rings at the joints, nails on the distal dorsum.
    nail = np.zeros(hits.size, bool)
    nail_rim, nail_free = np.zeros(hits.size), np.zeros(hits.size)
    flow = np.zeros(hits.size)
    p = shape.skeleton.props
    for name in DIGITS:
        dg = shape.skeleton.digits[name]
        sel = digit == DIGITS.index(name)
        if not sel.any():
            continue
        qs = q[sel]
        axis_world = (dg.joints[-1] - dg.joints[-2]) @ T.T
        flow[sel] = np.arctan2(axis_world[1], axis_world[0])
        crease = np.zeros(qs.shape[0])
        for k in range(3):
            j0 = dg.joints[k]
            t = dg.joints[k + 1] - dg.joints[k]
            length = np.linalg.norm(t)
            t /= length
            n = dg.dorsal[k]
            v = qs - j0
            u = v @ t
            b = v @ n
            a_side = np.abs(v @ np.cross(t, n))/dg.widths[k]
            palmar = np.clip(-b/(dg.depths[k]*.6), 0, 1)*np.clip(1.15 - a_side, 0, 1)
            dorsal_side = np.clip(b/(dg.depths[k]*.6), 0, 1)*np.clip(1 - a_side, 0, 1)
            width = .010 + .005*p.slack
            ring = np.exp(-((u - .01)/width)**2)
            crease = np.maximum(crease, ring*palmar*(.8 if k else .55))
            if k:
                # Slack skin folds over the back of a joint.
                folds = sum(np.exp(-((u - off)/(.006 + .004*p.slack))**2)
                            for off in (-.03, .0, .03))
                crease = np.maximum(crease, folds*dorsal_side*(.08 + .4*p.slack)
                                    * (.6 if name == "thumb" else 1))
            if k == 2:
                # The nail plate: on the distal dorsum, toward the tip.
                a = v @ np.cross(t, n)
                lateral = np.abs(a)/(dg.widths[3]*.86)
                along = (u - .30*length)/(.70*length + dg.widths[3]*.25)
                in_plate = (lateral < 1) & (along > 0) & (along < 1) & (b > .25*dg.depths[3])
                shape_e = lateral**2.5 + (2*along - 1)**4
                plate = in_plate & (shape_e < 1)
                where = np.flatnonzero(sel)[plate]
                nail[where] = True
                # The cuticle and side folds are a thin darker rim; the free
                # edge at the tip is a pale band.
                proximal = along[plate] < .55
                nail_rim[where] = np.clip((shape_e[plate] - .45)/.5, 0, 1)*np.where(proximal, 1, .55)
                nail_free[where] = np.clip((along[plate] - .82)/.14, 0, 1)
        marks["joints"][sel] = crease
    facing = normal[:, 2] > .2
    nail &= facing
    # A nail is a flatter, paler plate than the skin around it.
    plate_tone = .50*lit + .40 + .05*nail_free - .30*nail_rim*(.6 + .4*p.nail)
    tone = np.where(nail, np.minimum(plate_tone, 1), tone)
    tone *= 1 - .30*marks["joints"]
    marks["joints"] = np.maximum(marks["joints"], np.where(nail, .5*nail_rim, 0))
    # Veins: soft branching tone on the back of an older hand.
    dorsal_side = (q[:, 2] < -.03) & (label == 1)
    if p.vein > 0 and dorsal_side.any():
        vq = q[dorsal_side]
        wave = (np.sin(15*vq[:, 0] + 4*np.sin(6*vq[:, 1])) * np.sin(5*vq[:, 1] + 2.1*vq[:, 0]))
        vein = np.clip((wave - .55)/.45, 0, 1)*np.clip((vq[:, 1] + .82)/.4, 0, 1)
        tone[dorsal_side] *= 1 - .16*p.vein*vein
    # Palm hollow, weighted by depth under the masses around it.
    hollow = np.exp(-np.sum(((q - shape.hollow)/(.26, .26, .3))**2, axis=1))
    marks["hollow"] = np.clip(hollow*ao*2.2, 0, 1)*(label == 1)*(normal @ (T @ np.array((0, 0, 1.))) > -.2)
    # Gaps between fingers: occluded digit and web pixels.
    marks["gaps"] = np.clip((ao - .25)/.5, 0, 1)*((label == 2) | (label == 1))
    out_tone = np.zeros(shape_hw)
    out_label = np.full(shape_hw, -1, np.int8)
    out_digit = np.full(shape_hw, -1, np.int8)
    out_normal = np.zeros(shape_hw + (3,))
    out_flow = np.zeros(shape_hw)
    flat = idx[hits]
    out_depth.flat[flat] = hz
    out_tone.flat[flat] = np.clip(tone, 0, 1)
    label = np.where(nail, 3, label)
    out_label.flat[flat] = label
    out_digit.flat[flat] = np.where(label >= 2, digit, -1)
    out_normal.reshape(-1, 3)[flat] = normal
    palm_axis = (np.array((0, -1., 0)) @ T.T)
    out_flow.flat[flat] = np.where(label >= 2, flow, np.arctan2(palm_axis[1], palm_axis[0]))
    out_marks = {}
    for name in MARKS:
        m = np.zeros(shape_hw, np.float32)
        m.flat[flat] = marks[name]
        out_marks[name] = m
    if contact is not None:
        out_marks["contact"] = _contact_mark(x, y, shape, placement, contact, press)
    return HandRender(out_depth, out_tone, out_label, out_digit, out_normal, out_marks, out_flow)


def _contact_mark(x, y, shape, placement, contact, press, reach=.05):
    """Where the hand meets the pressed surface, in surface pixels."""
    surface = contact(x.ravel(), y.ravel())
    world = np.column_stack((x.ravel(), y.ravel(), surface))
    finite = np.isfinite(surface)
    out = np.zeros(x.size, np.float32)
    if finite.any():
        d = shape.distance(placement.to_local(world[finite]))
        out[finite] = np.clip(1 - (d - press/placement.scale)/reach, 0, 1)
    return out.reshape(x.shape)


def dent(contact_mark, depth_scale, sigma):
    """A smooth displacement of the pressed surface from a contact mark.

    Returns (sink, rim): the surface sinks under the contact and a softer
    rim rises around it, as cloth or a cheek yields and bunches."""
    from scipy.ndimage import gaussian_filter
    m = np.asarray(contact_mark, float)
    core = gaussian_filter(m, sigma)
    wide = gaussian_filter(m, 2.6*sigma)
    sink = depth_scale*np.clip(core*1.6, 0, 1)
    rim = depth_scale*.5*np.clip(wide*1.4 - core*1.6, 0, 1)
    return sink, rim


def cast_shadow(hand_depth, surface_depth, light, scale, *, softness=.35, reach=40.):
    """A shadow the hand casts on a surface behind it, in pixel space.

    Every hand pixel is moved along the light by its height above the
    surface (hand depth minus surface depth, in design units; ``scale`` is
    pixels per design unit), then blurred in proportion to that height.
    A hovering hand's shadow therefore lands apart from it and soft; a
    touching hand's shadow meets its fingertips with a hard edge."""
    from scipy.ndimage import gaussian_filter
    hand_depth = np.asarray(hand_depth, float)
    surface_depth = np.asarray(surface_depth, float)
    light = np.asarray(light, float)
    light = _unit_light(light)
    receiver = np.isfinite(surface_depth)
    shadow = np.zeros(hand_depth.shape)
    if not (np.isfinite(hand_depth).any() and receiver.any()):
        return shadow
    rows, cols = np.nonzero(np.isfinite(hand_depth))
    z = hand_depth[rows, cols]
    h, w = shadow.shape
    # Walk each hand pixel's ray to the receiver: start from the receiver
    # under it (or the median receiver depth), then re-read the receiver
    # where the ray lands, so a hand beside a surface still shades it.
    under = surface_depth[rows, cols]
    floor = float(np.median(surface_depth[receiver]))
    gap = np.clip(z - np.where(np.isfinite(under), under, floor), 0, reach)
    for _ in range(2):
        shift = gap/max(light[2], .2)*scale
        tx = np.clip(np.rint(cols - light[0]*shift).astype(int), 0, w - 1)
        ty = np.clip(np.rint(rows - light[1]*shift).astype(int), 0, h - 1)
        landed = surface_depth[ty, tx]
        gap = np.where(np.isfinite(landed), np.clip(z - landed, 0, reach), gap)
    shift = gap/max(light[2], .2)*scale
    tx = np.rint(cols - light[0]*shift).astype(int)
    ty = np.rint(rows - light[1]*shift).astype(int)
    keep = (tx >= 0) & (tx < w) & (ty >= 0) & (ty < h)
    keep[keep] &= receiver[ty[keep], tx[keep]]
    # Two layers: a sharp one from pixels close to the surface and a soft
    # one from the rest, so contact reads as a crisp, dark meeting.
    # Three layers by height: a crisp one where the hand meets the surface,
    # a soft one a little above it (fingertips near the skin) and a faint,
    # very soft one for the bulk of the hand, so the nearest parts read.
    out = np.zeros_like(shadow)
    g = gap[keep]
    for lo, hi, strength in ((0, 2.5, 1.8), (2.5, 16, 2.6), (16, np.inf, .9)):
        band = (g >= lo) & (g < hi)
        if not band.any():
            continue
        layer = np.zeros_like(shadow)
        np.add.at(layer, (ty[keep][band], tx[keep][band]), 1.)
        sigma = .6 if hi <= 2.5 else max(.6, softness*float(np.mean(g[band])))
        out = np.maximum(out, strength*gaussian_filter(np.minimum(layer, 1), sigma*scale))
    return np.clip(out, 0, 1)


def surface_response(contact_mark, light_xy, scale, *, depth=1., sigma=2.):
    """Tone change of a pressed surface from a contact mark (pixel space).

    The surface sinks under the contact and bunches into a rim around it;
    the light rakes that relief, darkening the sides that face away. The
    result multiplies the surface's tone."""
    from scipy.ndimage import sobel
    sink, rim = dent(contact_mark, depth, sigma*scale)
    relief = rim - sink
    gy, gx = sobel(relief, axis=0)/8, sobel(relief, axis=1)/8
    raking = -(gx*light_xy[0] + gy*light_xy[1])*scale
    return np.clip(1 + .9*raking - .10*np.clip(sink/max(depth, 1e-6), 0, 1), .55, 1.25)


@dataclass(frozen=True)
class HandStyle:
    """Opt-in anatomical hands for a figure builder.

    ``gestures`` holds (side, gesture) pairs, side "right" or "left" and
    gesture a ``Gesture`` or a gesture name, overriding the pose's own."""
    age: str = "adult"
    seed: int = 0
    build: float = 1.0
    gestures: tuple = ()

    def __post_init__(self):
        if self.age not in AGES:
            raise ValueError(f"age must be one of {', '.join(AGES)}")
        if isinstance(self.seed, bool) or not isinstance(self.seed, Integral) or self.seed < 0:
            raise ValueError("seed must be a nonnegative integer")
        _check_real(self.build, "build", .8, 1.25)
        for item in self.gestures:
            if len(item) != 2 or item[0] not in ("right", "left"):
                raise ValueError("gestures must be (side, gesture) pairs")
            if not isinstance(item[1], Gesture) and item[1] not in GESTURES:
                raise ValueError(f"gesture must be a Gesture or one of {', '.join(GESTURES)}")

    def proportions(self, side):
        # The two hands of one person share proportions but differ a little.
        return proportions(age=self.age, seed=2*self.seed + (side == "left"), build=self.build)

    def gesture_for(self, side, default):
        for name, value in self.gestures:
            if name == side:
                return value if isinstance(value, Gesture) else gesture(value)
        return gesture(default)

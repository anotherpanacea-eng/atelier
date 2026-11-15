"""A projected clothed figure with reusable identity and authored arm poses."""

from dataclasses import dataclass
from math import isfinite
from numbers import Integral, Real

import numpy as np

from atelier.builders.articulated_hand import build_hand
from atelier.builders.head2 import sitter2
from atelier.builders.scene_kit import Scene
from atelier.mediums.pastel import rgb2lab


DESIGN = (360, 480)
FACE_Z, FRONT_HAIR_Z = 45, 46
NECK_Z, BACK_HAIR_Z = 39, 1
SKIN = np.array((.89, .62, .47))
LIGHT = np.array((-.49, -.40, .77))
LIGHT /= np.linalg.norm(LIGHT)
PARTS = ("ground", "bodice", "skirt", "neck", "right_arm", "right_hand",
         "left_arm", "left_hand", "face", "hair", "features")


@dataclass(frozen=True)
class Identity:
    face_w: float = .365
    jaw: float = .26
    eye_w: float = .078
    eye_tilt: float = .08
    bridge: float = .07
    hair: str = "pinned"
    glasses: bool = False


@dataclass(frozen=True)
class Arm:
    shoulder: tuple[float, float, float]
    elbow: tuple[float, float, float]
    wrist: tuple[float, float, float]
    hand: str = "relaxed"
    yaw: float = 0
    roll: float = 0


@dataclass(frozen=True)
class FigurePose:
    right: Arm
    left: Arm


def raised_palm_pose():
    """An open raised right palm, with the other hand hanging relaxed."""
    return FigurePose(
        right=Arm((120,179,12), (86,237,23), (72,179,29), "open", yaw=8),
        left=Arm((237,181,14), (249,243,20), (255,294,22), "relaxed", yaw=-13),
    )


def pointing_pose():
    """A grip at the waist and a left pointing hand."""
    return FigurePose(
        right=Arm((120,179,12),(106,245,28),(145,276,38), "grip", yaw=-17),
        left=Arm((237,181,12),(252,241,22),(279,218,26), "point", yaw=21),
    )


def _validate_arm(arm):
    if not isinstance(arm, Arm):
        raise ValueError("each arm must be an Arm")
    points = np.asarray([arm.shoulder, arm.elbow, arm.wrist], dtype=object)
    if points.shape != (3, 3) or any(
        isinstance(v, bool) or not isinstance(v, Real) or not -10000 <= v <= 10000
        for v in points.flat
    ):
        raise ValueError("joint triples must be finite and within 10,000 design units")
    points = points.astype(float)
    if (np.linalg.norm(np.diff(points[:, :2], axis=0), axis=1) < 1e-6).any():
        raise ValueError("projected arm segments require distinct endpoints")
    if arm.hand not in ("open","relaxed","point","grip"):
        raise ValueError("unknown hand gesture")
    if isinstance(arm.yaw, bool) or not isinstance(arm.yaw, Real) or not -45 <= arm.yaw <= 45:
        raise ValueError("hand yaw must be in [-45,45]")
    try:
        roll_is_finite = (isinstance(arm.roll, Real) and not isinstance(arm.roll, bool)
                          and isfinite(arm.roll))
    except OverflowError:
        roll_is_finite = False
    if not roll_is_finite:
        raise ValueError("hand roll must be finite")
    return points


def _validate_identity(identity):
    if not isinstance(identity, Identity):
        raise ValueError("identity must be an Identity")
    limits = {"face_w":(.10,.8), "eye_w":(.01,.2), "eye_tilt":(-.5,.5),
              "bridge":(0,.4), "jaw":(0,1)}
    for key,(lo,hi) in limits.items():
        value = getattr(identity,key)
        if isinstance(value,bool) or not isinstance(value,Real) or not lo <= value <= hi:
            raise ValueError(f"{key} must be in [{lo},{hi}]")
    if identity.hair not in ("pinned","loose") or not isinstance(identity.glasses,bool):
        raise ValueError("hair must be pinned or loose, and glasses boolean")


def _color(base, light):
    return np.clip(np.asarray(base) * light[...,None], 0, 1)


def _segment(x, y, a, b, r0, r1):
    """A tapered capsule and its approximate shaded front surface in design units."""
    dx,dy = b[:2] - a[:2]
    t = np.clip(((x-a[0])*dx + (y-a[1])*dy) / (dx*dx + dy*dy), 0, 1)
    ox,oy = x-(a[0]+t*dx), y-(a[1]+t*dy)
    radius = r0+(r1-r0)*t
    r2 = ox*ox+oy*oy
    z = np.sqrt(np.maximum(radius*radius-r2,0))
    shade = np.clip((LIGHT[0]*ox+LIGHT[1]*oy+LIGHT[2]*z)/radius, 0, 1)
    return r2 < radius*radius, a[2]+t*(b[2]-a[2])+z, .50+.50*shade


def build_figure(width, height, identity, pose, *, seed=3):
    """Build a named, region-only Scene in a uniformly fitted design frame."""
    if any(isinstance(n,bool) or not isinstance(n,Integral) or n < 32 for n in (width,height)):
        raise ValueError("raster dimensions must be integers of at least 32")
    if isinstance(seed,bool) or not isinstance(seed,Integral) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    _validate_identity(identity)
    if not isinstance(pose, FigurePose):
        raise ValueError("pose must be a FigurePose")
    arms = {side: _validate_arm(getattr(pose,side)) for side in ("right","left")}
    width,height = int(width),int(height)
    scale = min(width/DESIGN[0], height/DESIGN[1])
    offset = (np.asarray((width,height)) - np.asarray(DESIGN)*scale)/2
    scene = Scene(width,height)
    x,y = (scene.xx-offset[0])/scale, (scene.yy-offset[1])/scale
    scene.parts = {name: 11+i for i,name in enumerate(PARTS)}
    scene.nid = max(scene.parts.values())
    scene.ids[:] = scene.parts["ground"]
    rgb = _color((.79,.76,.68), np.clip(1-.11*((x-130)/260)**2-.06*y/480,.70,1))
    depth = np.full((height,width), -np.inf)

    def paint(name, mask, z, color, angle, size):
        hit = mask & (z > depth)
        if not hit.any():
            return
        depth[hit] = np.broadcast_to(z,mask.shape)[hit]
        rgb[hit] = color[hit]
        scene.ids[hit] = scene.parts[name]
        scene.form[hit] = np.broadcast_to(angle,mask.shape)[hit]
        scene.size[hit] = size
        scene.firm[hit] = True

    # One cloth shape defines the shoulder, waist and skirt profile.
    spine = 178 + 6*np.sin((y-190)/135)
    half = np.interp(y,(150,171,190,231,289,325,488),(22,57,69,63,48,63,82))
    across = (x-spine)/half
    covered = (np.abs(across) < 1) & (y >= 148 + .27*np.abs(x-178)) & (y < 490)
    roundness = np.sqrt(np.clip(1-across*across,0,1))
    cloth_shade = np.clip(.58+.32*roundness-.16*across,0,1)
    fold = np.sin(13*across+1.1*np.sin(y/24))
    bodice = covered & (y < 300 + .03*(x-178))
    paint("bodice",bodice,3+16*roundness,_color((.31,.56,.48),cloth_shade*(.97+.03*fold)),1.36,2)
    paint("skirt",covered & ~bodice,3+14*roundness,
          _color((.34,.34,.46),cloth_shade*(.88+.12*fold)),np.pi/2,1)

    landmarks = {}
    for side,pts in arms.items():
        a,b,c = pts
        for p,q,r0,r1,color in ((a,b,19,14,(.31,.56,.48)),(b,c,12,7.2,SKIN)):
            mask,z,shade = _segment(x,y,p,q,r0,r1)
            direction = np.arctan2(q[1]-p[1],q[0]-p[0])
            paint(side+"_arm", mask,z,_color(color,shade), direction,2)
        wrist = c[:2]*scale+offset
        opts = getattr(pose,side)
        angle = np.degrees(np.arctan2(c[1]-b[1],c[0]-b[0])) + 90 + opts.roll
        hand = build_hand(width,height,*wrist,scale*7.2/.202,pose=opts.hand,side=side,
                          angle=angle,yaw=opts.yaw,forearm=0,light=LIGHT)
        paint(side+"_hand",hand["coverage"] > .5,c[2]+8.2,
              _color(SKIN,.42+.58*hand["tone"]),np.deg2rad(angle-90),3)
        coords = {}
        for name, p in zip(("shoulder","elbow","wrist"),pts):
            coords[name] = (*map(float,p[:2]*scale+offset),float(p[2]*scale))
        coords["digits"] = {
            name: tuple((dx, dy, dz + coords["wrist"][2]) for dx, dy, dz in joints)
            for name, joints in hand["joints"].items() if name != "wrist"
        }
        landmarks[side] = coords

    center = np.asarray((179,104))*scale+offset
    head = sitter2(width,height,*center,106*scale,hair=identity.hair,glasses=identity.glasses,
                   collar="open",light=tuple(LIGHT),seed=int(seed),
                   face_w=identity.face_w, jaw=identity.jaw, eye_w=identity.eye_w,
                   eye_tilt=identity.eye_tilt,bridge=identity.bridge)
    rim = head["rim"] > .5  # drawn over the hair, so visible rim is always a feature
    hair = (head["hair"] > .5) & ~rim
    front_hair = hair & (head["hair_front"] > .5)
    face = (head["face"] > .5) & ~hair
    neckline = np.abs(x-179) < np.interp(y,(139,163,193),(24,26,0))
    neck = (np.maximum(head["neck"],head["collar"]) > .5) & neckline & ~hair & ~face
    features = (np.maximum.reduce([head[key] for key in
                                    ("white","iris","pupil","lid","brow","lips","mline","rim")]) > .5)
    features = (features & face) | rim
    tone = head["tone"]
    paint("neck", neck, NECK_Z, _color(SKIN, .36 + .64*tone), 1.3, 2)
    paint("face", face & ~features, FACE_Z, _color(SKIN, .34 + .66*tone), 1.15, 3)
    paint("features", features, FACE_Z, _color(SKIN, .10 + .88*tone), 0, 3)
    hair_color = _color((1, .86, .75), tone)
    paint("hair", hair & ~front_hair, BACK_HAIR_Z, hair_color, head["hair_ang"], 2)
    paint("hair", front_hair, FRONT_HAIR_Z, hair_color, head["hair_ang"], 2)
    landmarks["face"] = {key: head["lm"][key] for key in ("eyes","nose","mouth","chin")}
    scene.hatch[:] = scene.form
    scene.want[:] = rgb2lab(rgb)
    scene.figure_landmarks = landmarks
    return scene

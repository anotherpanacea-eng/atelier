"""
scenes.py -- the neutral test scenes of the regression harness, built from imagination as
scene_kit.Scene objects (Lab colour wanted, ids, stroke directions, stroke sizes, single marks).

  lamp_room     a table lamp on a small table against a plain wall, a skirting board, a floor
  bowl_cloth    a bowl and a pear on a folded cloth on a table top
  figure_room   a standing clothed figure in a plain room (builders.figure, covered=True)
  head_study    a clothed head-and-shoulders study on a plain ground (builders.heads.sitter)

Every scene is deterministic for a given (W, H, seed). A scene's flat picture
(scene_kit.layout_image) is what the picture-reading mediums (photopaint, pastel.paint, linework)
are given; the scene itself is what scene_kit.render and drytools.render draw.
"""
import numpy as np
from scipy import ndimage as ndi

from atelier.builders.scene_kit import Scene, lch, sstep, aniso
from atelier.builders.figure import figure
from atelier.builders.heads import sitter
from atelier.mediums.pastel import rgb2lab


def _room(S, rng, wall=(62, 10, 75), floor=(44, 18, 60), horizon=0.72):
    """A plain wall, a skirting board and a floor seen straight on."""
    W, H = S.W, S.H
    hy = horizon * H
    wl = S.yy / H
    wall_c = np.stack([wall[0] - 10 * wl + 2 * aniso(rng, (H, W), 40, 40), 0 * wl + wall[1] * np.cos(np.deg2rad(wall[2])),
                       0 * wl + wall[1] * np.sin(np.deg2rad(wall[2]))], -1)
    S.parts["wall"] = S.mask(S.yy < hy, wall_c, ang=90, size=0, hatch=70)
    S.parts["skirting"] = S.poly([(0, hy), (W, hy), (W, hy + 0.025 * H), (0, hy + 0.025 * H)], lch(78, 4, 80), ang=0, size=3, firm=True)
    fl = (S.yy - hy) / max(H - hy, 1)
    floor_c = np.stack([floor[0] - 8 * fl + 3 * aniso(rng, (H, W), 6, 80), 0 * fl + floor[1] * np.cos(np.deg2rad(floor[2])),
                        0 * fl + floor[1] * np.sin(np.deg2rad(floor[2]))], -1)
    S.parts["floor"] = S.mask(S.yy >= hy + 0.025 * H, floor_c, ang=0, size=1, hatch=10)
    return hy


def lamp_room(W=600, H=800, seed=1):
    rng = np.random.default_rng(seed)
    S = Scene(W, H)
    S.parts = {}
    hy = _room(S, rng)
    # the table: a top seen a little from above, two legs
    tx0, tx1, ty = 0.22 * W, 0.78 * W, 0.58 * H
    S.parts["table_top"] = S.poly([(tx0, ty), (tx1, ty), (tx1 + 0.03 * W, ty + 0.05 * H), (tx0 - 0.03 * W, ty + 0.05 * H)], lch(40, 26, 55), ang=0, size=2, firm=True)
    S.parts["table_edge"] = S.poly([(tx0 - 0.03 * W, ty + 0.05 * H), (tx1 + 0.03 * W, ty + 0.05 * H), (tx1 + 0.03 * W, ty + 0.07 * H), (tx0 - 0.03 * W, ty + 0.07 * H)],
           lch(28, 20, 50), ang=0, size=3, firm=True)
    for lx in (tx0 + 0.01 * W, tx1 - 0.035 * W):
        S.parts.setdefault("leg", []).append(S.poly([(lx, ty + 0.07 * H), (lx + 0.025 * W, ty + 0.07 * H), (lx + 0.022 * W, 0.95 * H), (lx + 0.004 * W, 0.95 * H)],
               lch(26, 18, 50), ang=90, size=3, firm=True))
    # the lamp: a round base, a stem, a drum shade lit from inside
    cx = 0.5 * W
    S.parts["lamp_base"] = S.ellipse(cx, ty + 0.005 * H, 0.07 * W, 0.014 * H, lch(30, 6, 250), size=3, firm=True)
    S.parts["lamp_stem"] = S.poly([(cx - 0.008 * W, ty), (cx + 0.008 * W, ty), (cx + 0.008 * W, 0.40 * H), (cx - 0.008 * W, 0.40 * H)], lch(55, 5, 250), ang=90, size=3, firm=True)
    S.parts["lamp_shade"] = S.poly([(cx - 0.10 * W, 0.40 * H), (cx + 0.10 * W, 0.40 * H), (cx + 0.07 * W, 0.29 * H), (cx - 0.07 * W, 0.29 * H)],
           lch(88, 30, 85), ang=90, size=3, firm=True)
    S.glow(cx, 0.36 * H, 0.22 * W, 0.9, add=(12.0, 3.0, 14.0), where=(S.yy < ty).astype(float))
    S.glow(cx, ty + 0.01 * H, 0.18 * W, 0.6, add=(10.0, 2.0, 10.0), ry=0.03 * H)
    # a small box and a cup beside it, a dark frame on the wall
    S.parts["box"] = S.poly([(0.27 * W, ty - 0.03 * H), (0.38 * W, ty - 0.03 * H), (0.38 * W, ty), (0.27 * W, ty)], lch(35, 30, 20), ang=0, size=3, firm=True)
    S.parts["cup"] = S.ellipse(0.68 * W, ty - 0.02 * H, 0.025 * W, 0.022 * H, lch(82, 6, 200), size=3, firm=True)
    S.parts["frame"] = S.poly([(0.14 * W, 0.12 * H), (0.36 * W, 0.12 * H), (0.36 * W, 0.30 * H), (0.14 * W, 0.30 * H)], lch(24, 6, 60), ang=0, size=3, firm=True)
    S.parts["picture"] = S.poly([(0.16 * W, 0.135 * H), (0.34 * W, 0.135 * H), (0.34 * W, 0.285 * H), (0.16 * W, 0.285 * H)], lch(58, 14, 140), ang=60, size=2, firm=True)
    S.dab(cx, 0.405 * H, 0, 0.18 * W, 3.0, lch(96, 20, 90), order=8)
    S.line(cx - 0.01 * W, ty + 0.02 * H, 0.92 * W, 0.96 * H, 2.0, lch(15, 4, 250), order=4)
    S.hints = {}
    return S


def bowl_cloth(W=600, H=800, seed=2):
    rng = np.random.default_rng(seed)
    S = Scene(W, H)
    S.parts = {}
    S.parts["wall"] = S.mask(S.yy < 0.42 * H, np.stack([30 + 6 * sstep(S.xx / W, 0, 1) + 0 * S.yy, 0 * S.yy + 4, 0 * S.yy + 12], -1), ang=90, size=0, hatch=65)
    S.parts["table"] = S.mask(S.yy >= 0.42 * H, lch(38, 22, 55), ang=0, size=1, hatch=15)
    # the cloth: a pale shape over the table edge with long folds
    fold = aniso(rng, (H, W), 4, 30)
    cloth = (S.yy > 0.50 * H + 0.06 * H * np.sin(S.xx / W * 3.1)) & (S.xx > 0.08 * W) & (S.xx < 0.90 * W + 0.04 * W * np.sin(S.yy / 90))
    cl = np.stack([80 + 6 * fold - 10 * sstep(S.yy / H, 0.6, 1.0), 0 * fold + 2, 0 * fold + 8], -1)
    S.parts["cloth"] = S.mask(cloth, cl, ang=80, size=1, hatch=75)
    # the bowl: a body, its opening, its foot, a shadow on the cloth
    bx, by, rx, ry = 0.46 * W, 0.56 * H, 0.21 * W, 0.12 * H
    S.parts["bowl_shadow"] = S.ellipse(bx + 0.04 * W, by + 0.95 * ry, rx * 0.95, 0.025 * H, lch(56, 6, 260), size=2)
    yb = by + ry * np.sin(np.linspace(0, np.pi, 30))
    xb = bx + rx * np.cos(np.linspace(0, np.pi, 30))
    S.parts["bowl"] = S.poly(np.stack([xb, yb], -1), lch(52, 30, 240), ang=0, size=2, firm=True)
    S.parts["bowl_mouth"] = S.ellipse(bx, by, rx, 0.035 * H, lch(30, 26, 245), size=3, firm=True)
    S.glow(bx - 0.10 * W, by + 0.05 * H, 0.06 * W, 1.0, add=(18.0, -2.0, -4.0), where=(S.ids == S.nid - 1).astype(float))
    # a pear beside it
    px, py = 0.76 * W, 0.62 * H
    S.parts["pear"] = S.ellipse(px, py, 0.055 * W, 0.050 * H, lch(66, 50, 100), size=3, firm=True)
    S.ellipse(px - 0.008 * W, py - 0.055 * H, 0.032 * W, 0.04 * H, lch(70, 48, 105), size=3, firm=True, new=False)
    S.line(px - 0.01 * W, py - 0.09 * H, px, py - 0.12 * H, 2.5, lch(28, 18, 60), order=6)
    S.dab(bx - 0.12 * W, by + 0.04 * H, 20, 0.05 * W, 4.0, lch(90, 4, 240), order=8)
    S.hints = {}
    return S


def _from_masks(S, rgb, ids, ang, size_of):
    """Fill a scene from a lit RGB picture and an id map (one scene id per id value)."""
    lab = rgb2lab(np.clip(rgb, 0, 1))
    S.src_ids = ids
    S.src_to_scene_ids = {}
    for i in np.unique(ids):
        m = ids == i
        S.src_to_scene_ids[int(i)] = S.mask(m, lab, ang=0, size=size_of.get(int(i), 2), hatch=60)
        S.form[m] = ang[m]
        S.hatch[m] = np.where(size_of.get(int(i), 2) >= 3, ang[m], np.deg2rad(60))
    return S


def figure_room(W=600, H=800, seed=3):
    rng = np.random.default_rng(seed)
    s = 0.78 * H / 1600.0
    F = figure(W, H, seed=seed, s=s, ox=0.5 * W - 600 * s, oy=0.16 * H, covered=True)
    yy = np.mgrid[0:H, 0:W][0].astype(np.float32)
    lit = F["lit"]
    cols = {0: None, 1: (0.20, 0.22, 0.30), 2: (0.70, 0.52, 0.42), 3: (0.86, 0.66, 0.54), 4: (0.86, 0.66, 0.54), 5: (0.86, 0.66, 0.54), 6: (0.30, 0.20, 0.14)}
    rgb = np.zeros((H, W, 3), np.float32)
    wall = np.array([0.72, 0.70, 0.64], np.float32) * (0.75 + 0.25 * (1 - yy / H))[..., None]
    floor = np.array([0.46, 0.38, 0.30], np.float32)
    rgb[:] = np.where((yy > 0.80 * H)[..., None], floor, wall)
    for i, c in cols.items():
        if c is None:
            continue
        m = F["ids"] == i
        rgb[m] = (np.asarray(c, np.float32)[None, :] * (0.35 + 0.75 * lit[m])[:, None])
    ids = np.where(F["ids"] > 0, F["ids"].astype(np.int32), np.where(yy > 0.80 * H, 20, 21))
    ang = np.where(F["ids"] > 0, F["ang"], np.where(yy > 0.80 * H, 0.0, np.pi / 2)).astype(np.float32)
    S = Scene(W, H)
    _from_masks(S, rgb, ids, ang, {21: 0, 20: 1, 1: 2, 2: 2, 3: 3, 4: 3, 5: 3, 6: 3})
    S.parts = {"skirt": 1, "blouse": 2, "skin": 3, "hands": 4, "face": 5, "hair": 6, "floor": 20, "wall": 21}
    S.dab(0.12 * W, 0.80 * H, 0, 0.5 * W, 3.0, lch(80, 4, 80), order=4)
    S.hints = {}
    S.F = F
    return S


def head_study(W=600, H=800, seed=4):
    M = sitter(W, H, 0.5 * W, 0.40 * H, 0.42 * H, hair="pinned", collar="knit", mouth="level", turn=0.3, seed=seed)
    tone = M["tone"]
    fig = M["fig"] > 0.5
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    bg = np.array([0.55, 0.58, 0.56], np.float32) * (0.85 + 0.15 * (xx / W))[..., None]
    rgb = bg.copy()
    skin = M["skin"] > 0.5
    warm = np.stack([0.30 + 0.62 * tone, 0.22 + 0.52 * tone, 0.18 + 0.42 * tone], -1)
    grey = np.stack([tone * 0.9, tone * 0.92, tone], -1)
    rgb = np.where(fig[..., None], grey, rgb)
    rgb = np.where((skin | (M["face"] > 0.5))[..., None], warm, rgb)
    ids = np.zeros((H, W), np.int32)
    for k, i in (("torso", 1), ("collar", 2), ("neck", 3), ("hair", 4), ("face", 5)):
        ids[M[k] > 0.5] = i
    for k in ("white", "iris", "lid", "brow", "lips"):
        ids[M[k] > 0.5] = 6
    gy, gx = np.gradient(ndi.gaussian_filter(tone, 3))
    ang = np.where(ids == 4, M["hair_ang"], np.arctan2(gx, -gy)).astype(np.float32)
    ang = np.where(ids == 0, np.pi / 2, ang)
    S = Scene(W, H)
    _from_masks(S, rgb, ids, ang, {0: 0, 1: 2, 2: 2, 3: 3, 4: 3, 5: 3, 6: 3})
    S.parts = {"ground": 0, "torso": 1, "collar": 2, "neck": 3, "hair": 4, "face": 5, "features": 6}
    S.hints = {}
    S.M = M
    return S


def part(S, name):
    """The mask (bool, H x W) of a named part of a scene: S.parts maps a name to a scene id (or a list
    of ids) for built scenes, and to a value of S.src_ids for scenes filled from a lit picture."""
    v = S.parts[name]
    ids = getattr(S, "src_ids", S.ids)
    return np.isin(ids, v if isinstance(v, list) else [v])


def outlines(mask, step=4, min_len=12, smooth=1.5):
    """The outline(s) of a mask as polylines [(x, y), ...], smoothed and thinned to every `step` px."""
    from atelier.mediums.linework import crack_contours
    out = []
    for c in crack_contours(np.asarray(mask, bool)):
        if len(c) < min_len:
            continue
        c = np.stack([ndi.gaussian_filter1d(c[:, k], smooth, mode="wrap") for k in (0, 1)], -1)
        c = np.vstack([c[::step], c[:1]])
        out.append([(float(x), float(y)) for x, y in c])
    return out


def maps(S):
    """What a medium usually wants from a scene: rgb (0..1), tone (L/100), ids, form angle (radians)."""
    from atelier.mediums.pastel import lab2rgb
    rgb = np.clip(lab2rgb(S.want), 0, 1).astype(np.float32)
    return dict(rgb=rgb, tone=np.clip(S.want[..., 0] / 100.0, 0, 1).astype(np.float32), ids=S.ids, ang=S.form, hatch=S.hatch)


SCENES = {"lamp_room": lamp_room, "bowl_cloth": bowl_cloth, "figure_room": figure_room, "head_study": head_study}

"""
figure.py -- the standing figure builder. numpy / scipy only.

figure() builds one standing, clothed body (blouse and skirt) from mid-thigh up as a height field
(trunk, arms as rounded forms, cloth folds), lights it from the side, and returns masks, light, fold
and line data, so that different mediums can draw the SAME figure and differ by brief and medium.
The head and the plain hands come from heads.py (sitter, hand).
"""
import numpy as np
from scipy import ndimage as ndi

from atelier.builders.heads import sitter, hand

W, H = 1200, 1600
LIGHT = np.array([-0.80, -0.16, 0.58])
LIGHT = LIGHT / np.linalg.norm(LIGHT)


def sstep(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ramp(t, cols):
    t = np.clip(t, 0, 1) * (len(cols) - 1)
    i = np.clip(t.astype(int), 0, len(cols) - 2)
    f = (t - i)[..., None]
    c = np.asarray(cols, np.float32)
    return c[i] * (1 - f) + c[i + 1] * f


def folds(shape, rng, ang_deg, long, short):
    n = ndi.gaussian_filter(rng.standard_normal(shape).astype(np.float32), (short, long))
    n = ndi.rotate(n, ang_deg, reshape=False, mode="reflect")
    return n / n.std()


# ----------------------------------------------------------------------------- the figure
def figure(Wc=W, Hc=H, seed=7, s=1.0, ox=0.0, oy=0.0, variant="palm", turn=0.4, gaze=(0.0, 0.0), mouth="parted", tilt=1.0,
           covered=False):
    """The body, designed on a 1200 x 1600 sheet and placed at canvas = (ox, oy) + s * design.
    variant "palm": near hand at the open collar, far hand held out palm up. "post": near hand resting
    down on a post or rail, far hand at the collar. tilt exaggerates ribcage against pelvis.
    ids: 0 ground, 1 skirt, 2 blouse, 3 skin of the body, 4 hands, 5 face, 6 hair."""
    rng = np.random.default_rng(seed)
    YY, XX = np.mgrid[0:Hc, 0:Wc].astype(np.float32)
    x, y = (XX - ox) / s, (YY - oy) / s
    yr = (np.arange(Hc, dtype=np.float32) - oy) / s

    def C(px, py):
        return ox + s * px, oy + s * py

    def cap(p0, p1, r0, r1):
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        t = np.clip(((x - p0[0]) * dx + (y - p0[1]) * dy) / (dx * dx + dy * dy), 0, 1)
        d = np.hypot(x - p0[0] - t * dx, y - p0[1] - t * dy)
        r = r0 + (r1 - r0) * t
        return np.sqrt(np.clip(r * r - d * d, 0, None)), d < r

    def bump(cx, cy, rx, ryu, ryd, h, p=1.5):
        d2 = ((x - cx) / rx) ** 2 + ((y - cy) / np.where(y < cy, ryu, ryd)) ** 2
        return h * np.clip(1 - d2, 0, 1) ** p

    # the trunk as a column: ribcage carried to the lamp side, pelvis pushed out over the standing leg
    ys = [470, 560, 700, 905, 1010, 1150, 1330, 1640]
    k = tilt

    def prof(vals):
        return ndi.gaussian_filter1d(np.interp(yr, ys, vals).astype(np.float32), 22 * s)[:, None]

    hw = prof([150, 208, 198, 162, 198, 282, 274, 248])
    cxb = prof([585, 583 - 6 * k, 578 - 12 * k, 592, 602 + 8 * k, 614 + 16 * k, 608 + 12 * k, 600 + 8 * k])
    dp = prof([80, 120, 132, 104, 120, 150, 144, 130])
    nxb = (x - cxb) / hw
    ytop = 452 + 0.10 * k * (x - 585) + 82 * np.sqrt(np.abs(x - 585) / 205.0)       # the slope of the trapezius
    torso = (np.abs(nxb) < 1) & (y > ytop)
    z = dp * np.sqrt(np.clip(1 - nxb ** 2, 0, 1)) * sstep(y, ytop - 5, ytop + 60)
    br_l, br_r = (492 - 10 * k, 738), (668 - 8 * k, 750)
    z = z + bump(br_l[0], br_l[1], 98, 150, 92, 62) + bump(br_r[0], br_r[1], 94, 150, 92, 58)       # the chest forms under the blouse
    z = z + bump(604 + 8 * k, 1035, 165, 120, 130, 26)                                               # the belly
    z = z + bump(430, 512, 150, 14, 22, 9, 1.0) + bump(735, 532, 140, 14, 22, 8, 1.0)                # collarbones
    z = z - 14 * np.exp(-(((x - 585) / 26.0) ** 2 + ((y - 522) / 30.0) ** 2))                        # the pit of the neck
    z = z + bump(cxb - 112, 1500, 120, 300, 300, 16) + bump(cxb + 118, 1500, 120, 300, 300, 16)      # thighs under the skirt
    zb = np.where(torso, z, -1.0)
    label = np.where(torso, 1, 0).astype(np.int8)

    def put(zz, m, lab, base):
        nonlocal zb, label
        win = m & (zz + base > zb)
        zb = np.where(win, zz + base, zb)
        label = np.where(win, lab, label)

    sh_l, sh_r = (405 - 4 * k, 572 - 8 * k), (765, 600 + 8 * k)
    if variant == "post":
        el_l, wr_l, el_r, wr_r = (332, 850), (262, 1075), (858, 845), (668, 652)
        fl_base, fr_base = 30, 150
    else:
        el_l, wr_l, el_r, wr_r = (352, 850), (520, 602), (842, 870), (985, 1000)
        fl_base, fr_base = 150, 40
    put(*cap((590, 392), (586, 520), 62, 74), 6, 50)
    put(*cap(sh_r, el_r, 60, 50), 4, 15)
    put(*cap(sh_l, el_l, 64, 52), 2, 62)
    put(*cap(el_r, wr_r, 47, 33), 5, fr_base)
    put(*cap(el_l, wr_l, 50, 33), 3, fl_base)
    body = label > 0

    # cloth: the blouse open at the throat and slipped off the lamp-side shoulder; the skirt from a tilted waist
    # (covered=True keeps the blouse up on both shoulders: only the throat is bare)
    nl = np.interp(x, [330, 420, 520, 578, 640, 705], [735, 690, 705, 780, 615, 528])
    waist = 932 - 0.08 * k * (x - 600) + 9 * np.sin(x / 55.0)
    skin_b = ((label == 1) & (y < nl)) | (label == 6) | ((label == 2) & (y < 712 + 0.25 * (x - 330)))
    if covered:                     # the blouse up on both shoulders: a small open collar at the throat only
        skin_b = (label == 6) | ((label == 1) & (y < 600 - 1.6 * np.abs(x - 585)))
    skirt = (label == 1) & (y > waist)
    blouse = body & ~skin_b & ~skirt
    f1 = folds((Hc, Wc), rng, -58, 70 * s, 7 * s)                    # drag lines from the slipped shoulder to the standing hip
    f2 = folds((Hc, Wc), rng, 20, 50 * s, 8 * s)
    f3 = folds((Hc, Wc), rng, 80, 130 * s, 11 * s)
    taut = np.clip(bump(br_l[0], br_l[1], 98, 150, 92, 1.0) + bump(br_r[0], br_r[1], 94, 150, 92, 1.0), 0, 1)
    fold = np.where(skirt, f3, (0.7 * f1 + 0.5 * f2) * (1 - 0.75 * taut))
    fold = np.where(blouse & (y > 850), fold + 0.9 * np.sin((y - 850) / 9.0 + 2 * f2) * sstep(y, 850, 930), fold)   # wrinkled at the waist
    zc = zb + np.where(blouse, 8.0, 0) * fold + np.where(skirt, 5.0, 0) * fold
    # light
    zs = ndi.gaussian_filter(zc * s, 2.2 * s)
    gy, gx = np.gradient(zs)
    nrm = np.stack([-gx, -gy, np.ones_like(gx)], -1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    lam = np.clip(nrm @ LIGHT, 0, 1)
    hv = LIGHT + np.array([0, 0, 1.0])
    spec = np.clip(nrm @ (hv / np.linalg.norm(hv)), 0, 1) ** 30
    fa_m = (label == (5 if variant == "post" else 3)).astype(np.float32)
    cast = ndi.shift(ndi.gaussian_filter(fa_m, 10 * s), (14 * s, 46 * s), order=1)                  # the forearm's shadow on the chest
    lam = lam * (1 - 0.35 * cast * (label == 1))
    ao = np.clip((ndi.gaussian_filter(zb, 12 * s) - zb) / 40.0, 0, 1) * body        # a form in front darkens what lies behind it
    lam = lam * (1 - 0.6 * ao)
    lam = lam * (1 - 0.45 * np.exp(-(((x - 580) / 34.0) ** 2 + ((y - 760) / 60.0) ** 2)) * (label == 1))   # the shadow in the open collar
    fall = np.clip(1.22 - np.hypot((x + 160) / 1300.0, (y - 1000) / 1600.0), 0.3, 1)
    ang_form = np.arctan2(gx, -gy).astype(np.float32)                 # along the contour of the form
    ang_form = np.where(np.hypot(gx, gy) < 0.03, 1.35, ang_form)

    # head and hands
    hh = 270.0 * s
    hcx, hcy = C(592, 285)
    S = sitter(Wc, Hc, hcx, hcy, hh, hair="pinned", collar="open", mouth=mouth, turn=turn, light=(-0.76, -0.12, 0.64), eye_open=0.027, gaze=gaze)
    face = S["face"] > 0.5
    hair = (S["hair"] > 0.5) & ~face
    ear = ((((x - 592 + 0.365 * 270) / 15.0) ** 2 + ((y - 285 + 6) / 31.0) ** 2) < 1) & ~face
    under_jaw = 0.8 * np.exp(-((y - 440) / 40.0) ** 2) * sstep(x, 540, 620) * (label == 6) + 0.55 * np.exp(-((y - 428) / 20.0) ** 2) * (label == 6)
    lam = lam * (1 - 0.7 * np.clip(under_jaw, 0, 1))
    if variant == "post":
        h1 = hand(Wc, Hc, *C(246, 1132), 60 * s, 196, curl=1.3, spread=0.5, arm=1.0)
        h2 = hand(Wc, Hc, *C(630, 612), 58 * s, -42, curl=0.9, spread=0.7, arm=1.0)
    else:
        h1 = hand(Wc, Hc, *C(552, 555), 60 * s, 34, curl=0.75, spread=0.8, arm=1.0)
        h2 = hand(Wc, Hc, *C(1034, 1033), 62 * s, 124, curl=1.0, spread=0.8, arm=1.0)
    hands = (h1[1] > 0.5) | (h2[1] > 0.5)
    t_h = np.zeros((Hc, Wc), np.float32)
    for parts, off in ((h1[0], 0.10), (h2[0], -0.06)):
        for m, t in parts:
            t_h = np.where(m > 0.5, t + off, t_h)

    ids = np.zeros((Hc, Wc), np.int8)
    ids[skirt] = 1
    ids[blouse] = 2
    ids[skin_b | ear] = 3
    ids[hands] = 4
    ids[hair] = 6
    ids[face] = 5
    lit = np.clip(lam * 1.45, 0, 1) * fall
    lit = np.where(hands, sstep(t_h, 0.35, 0.95) * fall, lit)
    lit = np.where(face, sstep(S["tone"], 0.18, 0.90) * 0.95, lit)
    lit = np.where(ear, 0.75, lit)
    lit = np.where(hair, np.clip(S["tone"] * 1.3, 0, 1) * sstep(-(XX - hcx) / hh, -0.35, 0.4), lit)
    figure = ids > 0
    # where the blood shows: cheeks, throat and upper chest, the ear
    lm = S["lm"]
    fxc = hcx + lm["sh"] * hh
    flush = np.exp(-(((XX - fxc + 0.19 * hh) / (0.10 * hh)) ** 2 + ((YY - hcy - 0.13 * hh) / (0.085 * hh)) ** 2)) * face
    flush = flush + 0.8 * np.exp(-(((XX - fxc - 0.20 * hh) / (0.09 * hh)) ** 2 + ((YY - hcy - 0.13 * hh) / (0.085 * hh)) ** 2)) * face
    flush = flush + 0.85 * np.exp(-(((x - 575) / 120.0) ** 2 + ((y - 590) / 95.0) ** 2)) * (ids == 3) + 1.0 * ear
    hollow = np.exp(-(((x - 585) / 30.0) ** 2 + ((y - 524) / 26.0) ** 2)) + 0.7 * np.exp(-(((x - 470) / 70.0) ** 2 + ((y - 536) / 14.0) ** 2))
    hollow = hollow * (ids == 3)
    # loose hair and the lines of age, as polylines for whoever wants them
    P = lm["P"]
    strands = [[P(-0.33, -0.22), P(-0.39, 0.02), P(-0.41, 0.26), P(-0.37, 0.50)], [P(-0.30, -0.30), P(-0.44, -0.08), P(-0.47, 0.18)],
               [P(0.36, -0.20), P(0.43, 0.10), P(0.40, 0.42), P(0.46, 0.70)], [P(0.30, 0.05), P(0.36, 0.38), P(0.33, 0.66), P(0.40, 0.92)],
               [P(0.10, -0.66), P(0.26, -0.52), P(0.36, -0.30)], [P(-0.12, -0.64), P(-0.26, -0.55), P(-0.36, -0.40)],
               [P(0.24, 0.30), P(0.28, 0.62), P(0.22, 0.86)]]
    age = []
    for sd in (-1, 1):
        ex, ey = lm["eyes"][0 if sd < 0 else 1]
        for a_ in (-0.5, -0.05, 0.4):
            age.append([(ex + sd * 0.085 * hh, ey + 0.01 * hh), (ex + sd * (0.085 + 0.045 * np.cos(a_)) * hh, ey + (0.01 + 0.045 * np.sin(a_)) * hh)])
        age.append([(ex - 0.06 * hh, ey + 0.055 * hh), (ex, ey + 0.068 * hh), (ex + 0.06 * hh, ey + 0.055 * hh)])           # under the eye
        age.append([(fxc + sd * 0.075 * hh, hcy + 0.17 * hh), (fxc + sd * 0.125 * hh, hcy + 0.27 * hh), (fxc + sd * 0.13 * hh, hcy + 0.33 * hh)])
    for yv in (455, 490):
        age.append([C(545, yv - 4), C(585, yv + 5), C(628, yv - 2)])                                                        # the lines of the throat
    return dict(ids=ids, label=label, lit=np.clip(lit, 0, 1).astype(np.float32), lam=lam, fall=fall, spec=spec * (label > 0), z=zc, fold=fold,
                ang=ang_form, figure=figure, S=S, face=face, hair=hair, hands=hands, ear=ear, flush=np.clip(flush, 0, 1), hollow=np.clip(hollow, 0, 1),
                strands=strands, age=age, x=x, y=y, XX=XX, YY=YY, C=C, s=s, hh=hh, hcx=hcx, hcy=hcy, fxc=fxc, lm=lm, taut=taut,
                under_jaw=np.clip(under_jaw, 0, 1), nl=nl, waist=waist, cxb=cxb + 0 * x, hw=hw + 0 * x, br=(br_l, br_r),
                joints=dict(sh_l=sh_l, sh_r=sh_r, el_l=el_l, wr_l=wr_l, el_r=el_r, wr_r=wr_r))

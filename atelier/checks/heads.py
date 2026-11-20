"""
heads.py -- head and hand builders. numpy / scipy only.

sitter() builds one imagined bust (head, hair, neck, collar, shoulders) as soft masks and a tone map, so
that different mediums can draw the SAME head and differ only by brief and medium. hand() builds a plain
hand (forearm, palm, four fingers, thumb) as capsules. Both are stylised planes, not likenesses.
See head2.sitter2() for a version whose face proportions are parameters.
"""
import numpy as np
from scipy import ndimage as ndi


def sstep(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


# ----------------------------------------------------------------------------- the head
def sitter(W, H, cx, cy, hh, hair="pinned", glasses=False, mouth="level", collar="jacket", turn=0.0,
           light=(-0.62, -0.28, 0.73), eye_open=0.034, brow=0.0, gaze=(0.0, 0.0), seed=3):
    """One imagined bust. hh = chin to crown in pixels; (cx, cy) the middle of the head.
    Returns masks (float 0..1), 'tone' (the lightness wanted, 0..1), 'fig' (the whole bust) and landmarks."""
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = (xx - cx) / hh, (yy - cy) / hh
    e = 1.2 / hh

    def soft(d):
        return np.clip(d / e * 0.5 + 0.5, 0, 1)

    def bell(a, b, ra, rb):
        return np.exp(-(a / ra) ** 2 - (b / rb) ** 2)

    sg, ta = (1.0 if turn >= 0 else -1.0), abs(turn)
    sh = 0.035 * turn
    vc = np.clip(v, -0.5, 0.5)
    w = np.where(vc < 0, 0.365 * (1 - np.abs(2 * vc) ** 2.6) ** (1 / 2.6),
                 0.365 * (1 - np.abs(2 * vc) ** 2.3) ** (1 / 2.3) * (1 - 0.26 * sstep(vc, 0.02, 0.5)))
    du = u - 0.5 * sh
    ww = np.where(du * sg > 0, w * (1 - 0.10 * ta), w * (1 + 0.03 * ta))
    face = soft(ww - np.abs(du)) * (np.abs(v) < 0.5)
    nx = np.clip(du / np.maximum(ww, 1e-3), -1, 1)
    lx, ly, lz = light
    lamb = nx * lx + np.clip(v * 1.1, -0.6, 0.6) * ly + np.sqrt(1 - 0.85 * nx * nx) * lz
    skin = 0.50 + 0.42 * lamb
    skin = 0.55 * skin + 0.45 * (np.floor(skin * 7) / 7 + 1 / 14)      # stylised planes
    s = -np.sign(lx) if lx != 0 else 1.0                               # the shadow side
    uf = u - sh
    ev, ex = -0.035, 0.165
    M = {}
    white = np.zeros_like(u)
    lid = np.zeros_like(u)
    browm = np.zeros_like(u)
    pupil = np.zeros_like(u)
    catch = np.zeros_like(u)
    rim = np.zeros_like(u)
    lens = np.zeros_like(u)
    irises = []
    gy_ = ev + 0.004
    for side in (-1, 1):
        dxe = uf - side * ex
        dye = v - (ev - 0.08 * side * dxe)
        arc = eye_open * (1 - (dxe / 0.078) ** 2)
        alm = soft(arc - np.abs(dye)) * (np.abs(dxe) < 0.078)
        white = np.maximum(white, alm)
        r = np.hypot(dxe - gaze[0], v - ev - gaze[1])
        irises.append(soft(0.031 - r) * alm)
        pupil = np.maximum(pupil, soft(0.013 - r) * alm)
        catch = np.maximum(catch, soft(0.0065 - np.hypot(dxe - gaze[0] + 0.011, v - ev - gaze[1] + 0.011)) * alm)
        lid = np.maximum(lid, soft(0.008 - np.abs(dye + arc)) * (np.abs(dxe) < 0.086))
        bv = ev - 0.098 - brow - 0.020 * (1 - (dxe / 0.11) ** 2)
        browm = np.maximum(browm, soft(0.013 * (1 - 0.35 * side * dxe / 0.11) - np.abs(v - bv)) * soft(0.11 - np.abs(dxe - side * 0.012)))
        skin = skin * (1 - 0.20 * bell(dxe, v - ev + 0.045, 0.10, 0.05))
        if glasses:
            ro = (np.abs(dxe) / 0.120) ** 6 + (np.abs(v - gy_) / 0.080) ** 6
            ri = (np.abs(dxe) / 0.100) ** 6 + (np.abs(v - gy_) / 0.060) ** 6
            o_, i_ = soft((1 - ro ** (1 / 6)) * 0.08), soft((1 - ri ** (1 / 6)) * 0.06)
            rim = np.maximum(rim, o_ * (1 - i_))
            lens = np.maximum(lens, i_)
    if glasses:
        rim = np.maximum(rim, soft(0.011 - np.abs(v - (gy_ - 0.02))) * soft(0.05 - np.abs(uf)))
        rim = np.maximum(rim, soft(0.011 - np.abs(v - (gy_ - 0.03))) * (np.abs(uf) > 0.27) * soft(ww + 0.02 - np.abs(du)))
    iris = np.maximum(irises[0], irises[1])
    # nose, mouth
    nshade = soft(0.012 + 0.05 * sstep(v, -0.10, 0.17) - s * uf) * soft(s * uf - 0.004) * sstep(v, -0.12, -0.06) * (1 - sstep(v, 0.165, 0.185))
    skin = skin * (1 - 0.26 * nshade) * (1 - 0.30 * bell(uf - 0.01 * s, v - 0.195, 0.055, 0.016))
    skin = skin * (1 - 0.35 * bell(np.abs(uf) - 0.04, v - 0.178, 0.013, 0.010))
    skin = skin + 0.07 * bell(uf + 0.012 * s, 0, 0.010, 1e9) * sstep(v, -0.06, 0.0) * (1 - sstep(v, 0.12, 0.17))
    skin = skin * (1 - 0.18 * bell(uf, v - 0.378, 0.06, 0.014))
    inm = soft(0.105 - np.abs(uf))
    vtop = 0.268 + 0.032 * (uf / 0.105) ** 2 + 0.006 * np.exp(-(uf / 0.018) ** 2)
    vmid = 0.302 - (0.016 * sstep(uf, 0.0, 0.105) if mouth == "smile" else 0.0)
    gap = 0.017 * np.clip(1 - (uf / 0.075) ** 2, 0, 1) if mouth == "parted" else 0.0
    vbot = 0.345 - 0.040 * (uf / 0.105) ** 2 + gap
    lip_u = soft(v - vtop) * soft(vmid - v) * inm
    lip_l = soft(v - vmid - gap) * soft(vbot - v) * inm
    mline = soft(0.0055 - np.abs(v - vmid)) * soft(0.112 - np.abs(uf))
    mgap = soft(v - vmid) * soft(vmid + gap - v) * inm if mouth == "parted" else np.zeros_like(u)
    # neck and cloth
    neck = soft(0.165 + 0.03 * sstep(v, 0.5, 0.85) - np.abs(u)) * soft(v - 0.30) * (v < (1.05 if collar == "open" else 0.74))
    t_neck = (0.54 - 0.20 * np.clip(u / 0.17, -1, 1) * (1 if lx < 0 else -1)) * (0.58 + 0.42 * sstep(v, 0.50, 0.68))
    vsh = 0.72 + 0.17 * np.clip(np.abs(u) / 0.92, 0, 1) ** 1.6
    torso = soft(v - vsh) * soft(0.93 + 0.06 * (v - 0.8) - np.abs(u))
    lit = np.clip(-u if lx < 0 else u, -1, 1)
    if collar == "knit":
        t_cloth = (0.72 + 0.14 * lit) * (1 - 0.07 * (0.5 + 0.5 * np.sin(u * hh / 2.2)))
        col = soft(0.245 - np.abs(u)) * soft(v - 0.50) * soft(0.76 + 0.02 * np.cos(u * 9) - v)
        t_col = (0.80 + 0.12 * np.clip(lit / 0.25, -1, 1)) * (1 - 0.06 * (0.5 + 0.5 * np.sin(u * hh / 2.2))) - 0.14 * sstep(v, 0.70, 0.76)
        lapel = np.zeros_like(u)
    else:
        t_cloth = 0.13 + 0.08 * np.clip(lit, 0, 1) + 0.10 * np.exp(-((v - vsh) / 0.04) ** 2) * sstep(lit, 0, 0.5)
        if collar == "jacket":
            col = soft(0.205 - np.abs(u)) * soft(v - (0.60 - 0.05 * (np.abs(u) / 0.2) ** 2)) * soft(0.76 - v)
            t_col = 0.20 + 0.10 * np.clip(lit / 0.2, -1, 1)
            lx_ = 0.2 * (1.12 - v) / 0.50
            lapel = soft(0.007 - np.abs(np.abs(u) - lx_)) * (v > 0.64) * (v < 1.12) + soft(0.005 - np.abs(u)) * (v > 1.12)
            t_cloth = t_cloth + 0.07 * soft(lx_ - np.abs(u)) * (v > 0.64) * (v < 1.12) * (lit > 0)
            for bv_ in (1.24, 1.47):
                t_cloth = t_cloth + 0.2 * soft(0.022 - np.hypot(u - 0.03, v - bv_))
        else:                                   # an open collar: a V of skin, a soft band either side
            vee = soft(0.13 * (1.02 - v) / 0.4 - np.abs(u)) * (v > 0.5) * (v < 1.02)
            col = vee
            t_col = t_neck * 0.95
            lapel = soft(0.008 - np.abs(np.abs(u) - 0.13 * (1.02 - v) / 0.4)) * (v > 0.6) * (v < 1.02)
    lapel = lapel * torso
    # hair
    if hair == "loose":
        ell = soft((1 - np.sqrt((du / 0.46) ** 2 + ((v + 0.05) / 0.54) ** 2)) * 0.45)
        back = ell * (v < 0.35)
        vhl = -0.33 + 0.24 * np.abs((du - 0.05) / 0.365) ** 1.7
        front = ell * soft(vhl - v)
        outer = 0.455 + 0.07 * v + 0.022 * np.sin(v * 13 + 1.0 + 2 * np.sign(du))
        inner = np.where(v < 0.48, ww - 0.05, 0.16 + 0.12 * (v - 0.48))
        falls = soft(outer - np.abs(du)) * soft(np.abs(du) - inner) * soft(v + 0.15) * soft(1.02 + 0.04 * np.sin(u * 21) - v)
        front = np.maximum(front, falls)
        st = np.sin(du * 75 + 2.5 * np.sin(v * 8 + du * 5))
        t_hair = 0.24 + 0.09 * st + 0.14 * np.exp(-((v + 0.40) / 0.07) ** 2) * sstep(lit, -0.3, 0.3)
        hang = np.pi / 2 + 0.25 * np.cos(v * 8 + du * 5)
    else:
        ell = soft((1 - np.sqrt((du / 0.405) ** 2 + ((v + 0.06) / 0.50) ** 2)) * 0.4)
        bun = soft((1 - np.sqrt(((u - 0.02) / 0.16) ** 2 + ((v + 0.60) / 0.105) ** 2)) * 0.1)
        back = np.maximum(ell * (v < 0.10), bun)
        vhl = -0.31 + 0.30 * np.abs(du / 0.365) ** 2.4
        front = ell * soft(vhl - v)
        hang = np.arctan2(v + 0.58, du - 0.02)
        st = np.sin(hang * 46 + 3 * ndi.gaussian_filter(rng.standard_normal(u.shape).astype(np.float32), 30) * 30)
        t_hair = 0.17 + 0.07 * st + 0.16 * np.exp(-((v + 0.42) / 0.05) ** 2) * sstep(lit, -0.2, 0.3)
    # compose, back to front
    tone = np.zeros_like(u)
    fig = np.zeros_like(u)
    for m, t in ((torso, t_cloth), (back, t_hair), (neck, t_neck), (col, t_col), (face, skin), (white, 0.80 - 0.25 * sstep(-(v - ev), 0.0, 0.03)),
                 (iris, 0.36), (pupil, 0.05), (catch, 0.98), (lid, 0.14), (browm, 0.22), (lip_u, 0.42 * skin / 0.7 + 0.1), (lip_l, 0.55 * skin / 0.7 + 0.1),
                 (mline, 0.20), (mgap, 0.10), (front, t_hair), (rim, 0.04)):
        tone = tone * (1 - m) + t * m
        fig = np.maximum(fig, m)
    hairm = np.maximum(back * (1 - face) * (1 - neck) * (1 - col), front)
    feat = np.maximum.reduce([white, lid, browm, lip_u, lip_l, mline, rim, front])
    M.update(face=face * (1 - front), neck=neck * (1 - col) * (1 - face) * (1 - front), hair=hairm, hair_front=front,
             torso=torso * (1 - col) * (1 - neck) * (1 - front) * (1 - face),
             collar=col * (1 - face) * (1 - front), white=white, iris=iris, iris_l=irises[0], iris_r=irises[1], pupil=pupil, catch=catch, lid=lid,
             brow=browm, lip_u=lip_u, lip_l=lip_l, lips=np.maximum(lip_u, lip_l), mline=np.maximum(mline, mgap), rim=rim, lens=lens * (1 - rim),
             nshade=nshade * face, lapel=lapel, skin=np.clip(face + neck * (1 - col), 0, 1) * (1 - feat), tone=np.clip(tone, 0, 1), fig=fig,
             hair_ang=np.asarray(hang, np.float32), lamb=lamb)

    def P(a, b):
        return (cx + a * hh, cy + b * hh)

    M["lm"] = dict(P=P, hh=hh, cx=cx, cy=cy, sh=sh, eyes=[P(sh - ex, ev), P(sh + ex, ev)], iris_r=0.031 * hh,
                   frames=[(P(sh + sd * ex - 0.120, gy_ - 0.080), P(sh + sd * ex + 0.120, gy_ + 0.080)) for sd in (-1, 1)],
                   ear_y=cy + (gy_ - 0.03) * hh, nose=P(sh, 0.17), bridge=P(sh, -0.05), mouth=P(sh, 0.302), chin=P(0.5 * sh, 0.5),
                   crown=P(0.5 * sh, -0.5))
    return M


def capsule(xx, yy, x0, y0, x1, y1, r):
    dx, dy = x1 - x0, y1 - y0
    t = np.clip(((xx - x0) * dx + (yy - y0) * dy) / max(dx * dx + dy * dy, 1e-6), 0, 1)
    return np.clip(r - np.hypot(xx - x0 - t * dx, yy - y0 - t * dy) + 0.5, 0, 1)


def hand(W, H, x, y, s, ang, curl=0.25, spread=1.0, arm=3.0):
    """A plain hand: forearm, palm, four fingers, thumb. Fingers point up before turning by ang (degrees,
    clockwise). Returns [(mask, tone)] back to front and the union."""
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    a = np.deg2rad(ang)

    def R(px, py):
        return (x + s * (px * np.cos(a) - py * np.sin(a)), y + s * (px * np.sin(a) + py * np.cos(a)))

    parts = [(capsule(xx, yy, *R(0.05, arm), *R(0, 0.95), 0.34 * s), 0.62),
             (capsule(xx, yy, *R(0, 0.72), *R(0, 0.12), 0.43 * s), 0.70)]
    parts.append((capsule(xx, yy, *R(-0.36, 0.5), *R(-0.78, -0.02), 0.125 * s), 0.66))
    for bx, fan, ln, tn in ((-0.32, -13, 0.78, 0.72), (-0.11, -4, 0.98, 0.76), (0.11, 4, 0.94, 0.72), (0.31, 12, 0.76, 0.66)):
        f = np.deg2rad(fan * spread)
        mx, my = bx + 0.55 * ln * np.sin(f), -0.12 - 0.55 * ln * np.cos(f)
        f2 = f - np.deg2rad(55 * curl)
        tx, ty = mx + 0.45 * ln * np.sin(f2), my - 0.45 * ln * np.cos(f2)
        parts.append((capsule(xx, yy, *R(bx, -0.05), *R(mx, my), 0.108 * s), tn))
        parts.append((capsule(xx, yy, *R(mx, my), *R(tx, ty), 0.100 * s), tn + 0.06))
    return parts, np.maximum.reduce([p[0] for p in parts])

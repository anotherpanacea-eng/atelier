"""
pastel.py -- a soft-pastel medium (pure numpy / scipy / Pillow).

Usage: py -3.12 -m atelier.hands.pastel <source> <profile> <out.png> [seed]

What it does, in the order the hand works (profile: atelier/kit/profiles/pastel_photo.json):

  read      the source is cut into regions: its colours are smoothed, binned, the bins'
            connected patches merged in a fixed order (smallest first into the most alike
            neighbour, then the most alike neighbours while they are alike enough). No
            seeds, no k-means: the same picture always gives the same regions.
  direct    every region gets ONE stroke direction: along its own grain if it has one
            (structure tensor summed over the region), else along its length if it is
            long, else the one of her habit angles least like its neighbours'.
  colour    the source's colours are moved into her box: values lifted off black, cool
            blue/violet in the darks, peach/pink/yellow in the lights, part of the
            source's own hue kept; every stroke is then drawn with one STICK of a small
            fixed box, picked from the few sticks nearest the colour wanted there.
  lay in    broad strokes with the side of the stick, darks first.
  strokes   short strokes with the end of the stick, each stopped where it leaves its
            region (edges are made of stroke ends; nothing is outlined).
  broken    a sparser set in neighbouring sticks, lighter pressure.
  dabs      last: single dabs / short lines on small features that are lighter or darker
            than BOTH their sides (a step edge is not a feature). Where such features
            crowd (print, pattern) she puts one dab for many.
  tooth     the paper has a tooth; a stroke marks only the tooth higher than its
            pressure reaches, so the paper shows in the valleys through everything.

Colour model "wide":

  colour    a thing with a colour keeps it (wine stays wine, an orange chair orange); a grey
            thing takes the key of its value: indigo in the dark, blue in the middle, coral and
            peach in the light. Every stroke is one of eight habits: the place's colour, its own
            hue alone, the key alone, the hue to either side, the temperature partner (turquoise
            for a peach), an accent. The partner and the accents belong to the light; the darks
            stay in one family. Habits change in slow passages across the sheet. The box is every
            hue at every value, strong and soft; a stroke takes the nearest stick.
  paper     a toned (mid-value) card, and the lay-in rubbed well into its tooth, so almost no
            card is left bare; the strokes over the lay-in reach only the higher tooth, so the
            tooth shows as the lay-in's colour inside them.
  darks     small differences among dark values are stated a small step more strongly; small
            things are looked for in the values she paints in, and a dab states only the
            difference she saw.

Colour model "vivid" (the default profile):

  colour    the key is strong in the half-tones (deep blue, violet, rose, coral, peach) and pale and
            clean in the top lights; a black mass is a coloured dark that swings between violet and
            blue-green in slow passages; a thing's own colour is stated more strongly and is mixed
            with the key round the wheel, never through grey; where a light meets a dark the light
            ends in coral and the dark begins in a lighter turquoise-blue.
  strokes   one colour to a place: a stroke differs from it by a small turn of hue (the same over
            a whole passage) and a small step of value; no partner or accent strokes.
  dabs      a light that stands out in the dark is a warm spark (yellow, or the thing's own hue);
            a small dark thing on a light is a half-tone in the key, not a dark.
  paper     a coral card, the lay-in rubbed in in the place's own colour.

All sizes in the profile are pixels on a sheet of 1500x1500 worth of pixels and scale
with the sheet. Randomness is one seeded generator; output is reproducible.
"""
import os
import sys
import json
import time
import heapq
import numpy as np
from scipy import ndimage as ndi
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
PROFILES = os.path.join(os.path.dirname(HERE), "kit", "profiles")


# ----------------------------------------------------------------------------- small tools
def load_profile(p):
    if isinstance(p, dict):
        return p
    if not os.path.exists(p):
        p = os.path.join(PROFILES, p + ".json")
    with open(p, encoding="utf-8") as f:
        return json.loads("".join(l for l in f if not l.lstrip().startswith("//")))


def rgb2lab(rgb):
    c = np.where(rgb > 0.04045, ((rgb + 0.055) / 1.055) ** 2.4, rgb / 12.92)
    M = np.array([[0.4124564, 0.3575761, 0.1804375], [0.2126729, 0.7151522, 0.0721750],
                  [0.0193339, 0.1191920, 0.9503041]])
    xyz = c @ M.T / np.array([0.95047, 1.0, 1.08883])
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab2rgb(lab):
    fy = (lab[..., 0] + 16) / 116
    fx = fy + lab[..., 1] / 500
    fz = fy - lab[..., 2] / 200
    f = np.stack([fx, fy, fz], -1)
    xyz = np.where(f > 0.206893, f ** 3, (f - 16 / 116) / 7.787) * np.array([0.95047, 1.0, 1.08883])
    M = np.array([[3.2404542, -1.5371385, -0.4985314], [-0.9692660, 1.8760108, 0.0415560],
                  [0.0556434, -0.2040259, 1.0572252]])
    c = np.clip(xyz @ M.T, 0, 1)
    return np.clip(np.where(c > 0.0031308, 1.055 * c ** (1 / 2.4) - 0.055, 12.92 * c), 0, 1)


def luma(rgb):
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


def load_source(path, area=2.4e6, max_side=2400):
    """The source at its own aspect, scaled to `area` pixels (long side at most max_side)."""
    im = Image.open(path).convert("RGB")
    w, h = im.size
    k = min((area / (w * h)) ** 0.5, max_side / max(w, h))
    W, H = int(round(w * k / 4)) * 4, int(round(h * k / 4)) * 4
    return np.asarray(im.resize((W, H), Image.LANCZOS), np.float64) / 255.0


def uniform_rank(a):
    """Map a field to its rank in 0..1, so a threshold t leaves exactly the fraction t below it."""
    o = np.argsort(a, axis=None, kind="stable")
    r = np.empty(a.size)
    r[o] = (np.arange(a.size) + 0.5) / a.size
    return r.reshape(a.shape)


def tooth(H, W, P, u, rng):
    """Paper tooth: a height field in 0..1 (uniform), fine grit plus a slower unevenness."""
    fine = ndi.gaussian_filter(rng.standard_normal((H, W)), P["grit"] * u)
    slow = ndi.gaussian_filter(rng.standard_normal((H, W)), P["slow"] * u)
    return uniform_rank(fine / fine.std() + P["slow_part"] * slow / slow.std())


# ----------------------------------------------------------------------------- regions
def segment(src, S, u):
    """Fixed region merge. Returns (labels at full size, q, labels at reading size, lab means, areas)."""
    H, W = src.shape[:2]
    q = max(1, int(round((W * H / S["read_pixels"]) ** 0.5)))
    h, w = H // q, W // q
    small = np.asarray(Image.fromarray((src * 255 + 0.5).astype(np.uint8)).resize((w, h), Image.BOX), np.float64) / 255
    lab = rgb2lab(small)
    for _ in range(S["smooth_passes"]):
        lab = np.stack([ndi.median_filter(lab[..., i], size=S["smooth_size"], mode="nearest") for i in range(3)], -1)
    key = (np.floor(lab[..., 0] / S["bin_L"]).astype(np.int64) * 10000
           + (np.floor(lab[..., 1] / S["bin_ab"]).astype(np.int64) + 50) * 100
           + (np.floor(lab[..., 2] / S["bin_ab"]).astype(np.int64) + 50))
    L = np.zeros((h, w), np.int64)
    n = 0
    for k_ in np.unique(key):
        l_, m = ndi.label(key == k_)
        L[l_ > 0] = l_[l_ > 0] + n
        n += m
    L -= 1
    area = np.bincount(L.ravel(), minlength=n).astype(np.float64)
    sums = np.stack([np.bincount(L.ravel(), weights=lab[..., i].ravel(), minlength=n) for i in range(3)], -1)
    adj = [set() for _ in range(n)]
    for a_, b_ in ((L[:, :-1], L[:, 1:]), (L[:-1, :], L[1:, :])):
        d = a_ != b_
        pr = np.unique(np.stack([a_[d], b_[d]], -1), axis=0)
        for i, j in pr.tolist():
            adj[i].add(j)
            adj[j].add(i)
    alive = np.ones(n, bool)
    parent = np.arange(n)
    ver = np.zeros(n, np.int64)

    def dist(i, j):
        d = sums[i] / area[i] - sums[j] / area[j]
        return float((d * d).sum() ** 0.5)

    def merge(i, j):  # i into j
        parent[i] = j
        alive[i] = False
        area[j] += area[i]
        sums[j] += sums[i]
        ver[j] += 1
        for k_ in adj[i]:
            adj[k_].discard(i)
            if k_ != j:
                adj[k_].add(j)
                adj[j].add(k_)
        adj[i] = set()

    # 1: the smallest patch goes into its most alike neighbour, until none is small
    min_area = S["min_area"] * u * u / (q * q)
    hp = [(area[i], i) for i in range(n)]
    heapq.heapify(hp)
    while hp:
        a_, i = heapq.heappop(hp)
        if not alive[i] or area[i] != a_:
            continue
        if a_ >= min_area:
            break
        if not adj[i]:
            continue
        j = min(sorted(adj[i]), key=lambda k_: dist(i, k_))
        merge(i, j)
        heapq.heappush(hp, (area[j], j))
    # 2: the most alike neighbours join while they are alike enough
    hp = [(dist(i, j), i, j, 0, 0) for i in range(n) if alive[i] for j in sorted(adj[i]) if j > i]
    for i in range(n):
        ver[i] = 0
    heapq.heapify(hp)
    while hp:
        d, i, j, vi, vj = heapq.heappop(hp)
        if d >= S["merge"]:
            break
        if not (alive[i] and alive[j]) or ver[i] != vi or ver[j] != vj:
            continue
        merge(j, i)
        for k_ in sorted(adj[i]):
            heapq.heappush(hp, (dist(i, k_), min(i, k_), max(i, k_), ver[min(i, k_)], ver[max(i, k_)]))
    root = np.arange(n)
    for i in range(n):
        r = i
        while parent[r] != r:
            r = parent[r]
        root[i] = r
    ids = np.unique(root)
    remap = np.zeros(n, np.int64)
    remap[ids] = np.arange(len(ids))
    Ls = remap[root[L]]
    full = np.asarray(Image.fromarray(Ls.astype(np.int32)).resize((W, H), Image.NEAREST)).astype(np.int64)
    return full, q, Ls, sums[ids] / area[ids][:, None], area[ids] * q * q


def directions(src, Ls, q, means, D, u):
    """One stroke angle (radians, y down) per region, and why: 'grain', 'length' or 'habit'."""
    H, W = src.shape[:2]
    h, w = Ls.shape
    n = int(Ls.max()) + 1
    lum = np.asarray(Image.fromarray((luma(src) * 255 + 0.5).astype(np.uint8)).resize((w, h), Image.BOX), np.float64) / 255
    g = ndi.gaussian_filter(lum, D["grain_sigma"])
    gy, gx = np.gradient(g)
    # the region's own grain: gradients inside it, away from its edge
    edge = np.zeros((h, w), bool)
    edge[:, :-1] |= Ls[:, :-1] != Ls[:, 1:]
    edge[:-1, :] |= Ls[:-1, :] != Ls[1:, :]
    inner = ~ndi.binary_dilation(edge, iterations=D["edge_margin"])
    wgt = inner.ravel().astype(np.float64)
    lr = Ls.ravel()
    cnt = np.bincount(lr, weights=wgt, minlength=n)
    jxx = np.bincount(lr, weights=(gx * gx).ravel() * wgt, minlength=n)
    jyy = np.bincount(lr, weights=(gy * gy).ravel() * wgt, minlength=n)
    jxy = np.bincount(lr, weights=(gx * gy).ravel() * wgt, minlength=n)
    energy = (jxx + jyy) / np.maximum(cnt, 1)
    coh = np.sqrt((jxx - jyy) ** 2 + 4 * jxy ** 2) / np.maximum(jxx + jyy, 1e-12)
    ang_grain = 0.5 * np.arctan2(2 * jxy, jxx - jyy) + np.pi / 2
    # the region's shape
    yy, xx = np.mgrid[0:h, 0:w]
    a_ = np.bincount(lr, minlength=n).astype(np.float64)
    mx = np.bincount(lr, weights=xx.ravel(), minlength=n) / a_
    my = np.bincount(lr, weights=yy.ravel(), minlength=n) / a_
    sxx = np.bincount(lr, weights=(xx.ravel() - mx[lr]) ** 2, minlength=n) / a_
    syy = np.bincount(lr, weights=(yy.ravel() - my[lr]) ** 2, minlength=n) / a_
    sxy = np.bincount(lr, weights=(xx.ravel() - mx[lr]) * (yy.ravel() - my[lr]), minlength=n) / a_
    t_ = np.sqrt((sxx - syy) ** 2 + 4 * sxy ** 2)
    elong = np.sqrt((sxx + syy + t_ + 1e-9) / np.maximum(sxx + syy - t_, 1e-9))
    ang_len = 0.5 * np.arctan2(2 * sxy, sxx - syy)
    adj = [set() for _ in range(n)]
    for p_, q_ in ((Ls[:, :-1], Ls[:, 1:]), (Ls[:-1, :], Ls[1:, :])):
        d = p_ != q_
        for i, j in np.unique(np.stack([p_[d], q_[d]], -1), axis=0).tolist():
            adj[i].add(j)
            adj[j].add(i)
    ang = np.full(n, np.nan)
    why = [""] * n
    for r in range(n):
        if cnt[r] >= D["grain_min_px"] and coh[r] >= D["grain_coherence"] and energy[r] >= D["grain_energy"]:
            ang[r], why[r] = ang_grain[r], "grain"
        elif elong[r] >= D["long"]:
            ang[r], why[r] = ang_len[r], "length"
    habit = [np.deg2rad(v) for v in D["habit"]]

    def apart(a, b):
        d = abs(a - b) % np.pi
        return min(d, np.pi - d)

    for r in np.argsort(-a_, kind="stable").tolist():  # biggest first
        if why[r]:
            continue
        nb = [ang[k_] for k_ in sorted(adj[r]) if not np.isnan(ang[k_])]
        best = max(range(len(habit)), key=lambda i: (min([apart(habit[i], b) for b in nb]) if nb else 0, -i))
        ang[r], why[r] = habit[best], "habit"
    ang = (ang + np.pi / 2) % np.pi - np.pi / 2
    return ang, why, adj


# ----------------------------------------------------------------------------- colour
def tone_range(lab, C):
    """The source's black and white points (percentiles of L), so every source uses her whole range."""
    lo, hi = np.percentile(lab[..., 0], [C["black_pct"], C["white_pct"]])
    return float(lo), float(max(hi, lo + 20.0))


def harmonise(lab, C, tr, u=None):
    """Move source Lab into her key: values lifted, darks cool, lights warm, some own hue kept.
    With u (an image, not a list of colours) local value differences are stated more strongly."""
    t = np.clip((lab[..., 0] - tr[0]) / (tr[1] - tr[0]), 0, 1)
    if u is not None:
        t = np.clip(t + C["local_contrast"] * (t - ndi.gaussian_filter(t, C["local_contrast_sigma"] * u)), 0, 1)
    L = C["L_lo"] + (C["L_hi"] - C["L_lo"]) * t ** C["gamma"]
    ramp = np.array(C["ramp"], np.float64)  # rows: L, a, b
    ra = np.interp(L, ramp[:, 0], ramp[:, 1])
    rb = np.interp(L, ramp[:, 0], ramp[:, 2])
    k = C["keep_dark"] + (C["keep"] - C["keep_dark"]) * (L - C["L_lo"]) / (C["L_hi"] - C["L_lo"])
    return np.stack([L, k * C["sat"] * lab[..., 1] + (1 - k) * ra, k * C["sat"] * lab[..., 2] + (1 - k) * rb], -1)


NEUTRAL = -1  # the family of a grey stick in box_fam


def neutral_sticks(C):
    """The grey sticks (a = b = 0), one per value of the ladder `neutral_L` (default: `stick_L`),
    if the colour block asks for them with "neutral_sticks": true. Lab, n x 3 (n = 0 when off).
    They go at the end of the box, so a box without them is the box as it always was."""
    on = C.get("neutral_sticks", False)
    if not isinstance(on, (bool, np.bool_)):
        raise ValueError("colour.neutral_sticks must be true or false")
    if not on:
        return np.zeros((0, 3), np.float64)
    ladder = C.get("neutral_L", C["stick_L"])
    if (not isinstance(ladder, (list, tuple)) or not ladder
            or any(isinstance(v, (bool, np.bool_)) or not isinstance(v, (int, float, np.integer, np.floating)) for v in ladder)):
        raise ValueError("colour.neutral_L must be a non-empty list of values in 0..100")
    ladder = np.array(ladder, np.float64)
    if not np.isfinite(ladder).all() or (ladder < 0).any() or (ladder > 100).any():
        raise ValueError("colour.neutral_L must be a non-empty list of values in 0..100")
    ladder = np.unique(ladder)
    return np.stack([ladder, np.zeros_like(ladder), np.zeros_like(ladder)], -1)


def stick_box(C):
    """Her box: the ramp at fixed values in three temperatures, plus a few accents. Lab, n x 3."""
    ramp = np.array(C["ramp"], np.float64)
    box = []
    for L in C["stick_L"]:
        a, b = np.interp(L, ramp[:, 0], ramp[:, 1]), np.interp(L, ramp[:, 0], ramp[:, 2])
        box.append([L, a, b])
        box.append([L, a + C["cooler"][0], b + C["cooler"][1]])
        box.append([L, a + C["warmer"][0], b + C["warmer"][1]])
    box += C["accents"]
    return np.concatenate([np.array(box, np.float64).reshape(-1, 3), neutral_sticks(C)])


# ----------------------------------------------------------------------------- colour, round 2
def lab2lin(lab):
    """Lab to linear sRGB, not clipped (to ask whether a colour can be made at all)."""
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f > 0.206893, f ** 3, (f - 16 / 116) / 7.787) * np.array([0.95047, 1.0, 1.08883])
    M = np.array([[3.2404542, -1.5371385, -0.4985314], [-0.9692660, 1.8760108, 0.0415560],
                  [0.0556434, -0.2040259, 1.0572252]])
    return xyz @ M.T


def chroma_max(L, h):
    """The strongest chroma a pigment of value L and hue h (radians) can have (sRGB gamut)."""
    L, h = np.broadcast_arrays(np.asarray(L, np.float64), np.asarray(h, np.float64))
    lo, hi = np.zeros(L.shape), np.full(L.shape, 150.0)
    for _ in range(18):
        c = 0.5 * (lo + hi)
        rgb = lab2lin(np.stack([L, c * np.cos(h), c * np.sin(h)], -1))
        ok = ((rgb >= -1e-4) & (rgb <= 1 + 1e-4)).all(-1)
        lo, hi = np.where(ok, c, lo), np.where(ok, hi, c)
    return lo


def stick_box2(C):
    """The wide box: every hue family at every value, strong and soft. Lab, n x 3, and each stick's family."""
    box, fam = [], []
    for L in C["stick_L"]:
        for i, hd in enumerate(C["stick_hues"]):
            h = np.deg2rad(hd)
            top = min(C["stick_chroma"], C["stick_gamut"] * float(chroma_max(L, h)))
            for k in C["stick_strength"]:
                if k * top >= C["stick_min_chroma"]:
                    box.append([L, k * top * np.cos(h), k * top * np.sin(h)])
                    fam.append(i)
    grey = neutral_sticks(C)
    return (np.concatenate([np.array(box, np.float64).reshape(-1, 3), grey]),
            np.array(fam + [NEUTRAL] * len(grey), np.int64))


def colour2(lab, C, tr, u=None):
    """Round 2: what she wants at each place, in parts. Value as in round 1 (plus, with u, a little
    more said about small differences in the darks). Returns L, own (the thing's own hue at that
    value, a and b), key (the temperature of that value: cool dark, warm light), and w, how much
    of `own` the place keeps: a thing with a colour keeps it, a grey thing takes the key."""
    t = np.clip((lab[..., 0] - tr[0]) / (tr[1] - tr[0]), 0, 1)
    if u is not None:
        t = np.clip(t + C["local_contrast"] * (t - ndi.gaussian_filter(t, C["local_contrast_sigma"] * u)), 0, 1)
        if C.get("dark_detail", 0) > 0:
            near = t - ndi.gaussian_filter(t, C["dark_detail_sigma"] * u)
            step = C["dark_detail"] * np.clip(1 - t / C["dark_detail_below"], 0, 1) * near
            t = np.clip(t + np.clip(step, -C["dark_detail_most"], C["dark_detail_most"]), 0, 1)
    L = C["L_lo"] + (C["L_hi"] - C["L_lo"]) * t ** C["gamma"]
    ramp = np.array(C["ramp"], np.float64)
    key = np.stack([np.interp(L, ramp[:, 0], ramp[:, 1]), np.interp(L, ramp[:, 0], ramp[:, 2])], -1)
    cs = np.hypot(lab[..., 1], lab[..., 2])
    hs = np.arctan2(lab[..., 2], lab[..., 1])
    s = cs / (np.maximum(lab[..., 0], 0) + C["sat_floor"])  # colourfulness for its value
    k = C["keep_dark"] + (C["keep"] - C["keep_dark"]) * (L - C["L_lo"]) / (C["L_hi"] - C["L_lo"])
    w = k * np.clip((s - C["grey_below"]) / (C["coloured_above"] - C["grey_below"]), 0, 1)
    c_own = np.minimum(C["sat"] * s * (L + C["sat_floor"]), C["own_chroma_max"])
    own = np.stack([c_own * np.cos(hs), c_own * np.sin(hs)], -1)
    return L, own, key, w


def base2(L, own, key, w):
    """The place's colour: its own hue and the key, mixed by how much colour the thing has."""
    return np.concatenate([L[..., None], w[..., None] * own + (1 - w[..., None]) * key], -1)


def variant_colours(L, own, key, w, var, C, chance):
    """The colour of each stroke, by which of her habits it is: 0 the place's colour, 1 the thing's
    own hue (if it has one), 2 the key, 3 / 4 the hues either side, 5 the temperature partner (the
    hue `partner` degrees round the wheel, quieter), 6 / 7 an accent (a hue further round the wheel, stronger). One value for all.
    The wide habits (5, 6, 7) belong to the light: below wide_full they are taken less and less
    often, below wide_from never (the place's colour is used instead), and the side hues close in
    from `analogous` to `analogous_dark`. Her darks stay in one family; her lights range."""
    q = np.clip((L - C["wide_from"]) / (C["wide_full"] - C["wide_from"]), 0, 1)
    var = np.where((var >= 5) & (chance >= q), 0, var)
    base = w[:, None] * own + (1 - w[:, None]) * key
    hb = np.arctan2(base[:, 1], base[:, 0])
    c = np.hypot(base[:, 0], base[:, 1])
    cb = np.maximum(c, C["min_chroma"])
    h = hb.copy()
    ana = np.deg2rad(C["analogous_dark"] + (C["analogous"] - C["analogous_dark"]) * q)
    acc = np.deg2rad(C["accent"])
    for v, dh, ck, cmin in ((3, ana, C["analogous_chroma"], 0), (4, -ana, C["analogous_chroma"], 0),
                            (5, np.deg2rad(C["partner"]), C["partner_chroma"], 0), (6, acc, C["accent_chroma"], C["accent_min"]),
                            (7, -acc, C["accent_chroma"], C["accent_min"])):
        m = var == v
        h[m] = hb[m] + (dh[m] if isinstance(dh, np.ndarray) else dh)
        c[m] = np.maximum(cb[m] * ck, cmin)
    out = np.stack([L, c * np.cos(h), c * np.sin(h)], -1)
    m = var == 2
    out[m, 1:] = key[m]
    m = (var == 1) & (np.hypot(own[:, 0], own[:, 1]) >= C["min_chroma"]) & (w >= C["own_from"])
    out[m, 1:] = own[m]
    return out, var



# ----------------------------------------------------------------------------- colour, round 3
def stick_box3(C):
    """Round 3's box: as round 2's, with the hues closer together and up to three strengths."""
    box, fam = [], []
    for L in C["stick_L"]:
        for i, hd in enumerate(C["stick_hues"]):
            h = np.deg2rad(hd)
            top = min(C["stick_chroma"], C["stick_gamut"] * float(chroma_max(L, h)))
            for k in C["stick_strength"]:
                if k * top >= C["stick_min_chroma"]:
                    box.append([L, k * top * np.cos(h), k * top * np.sin(h)])
                    fam.append(int(hd % 360 // 30))
    grey = neutral_sticks(C)
    return (np.concatenate([np.array(box, np.float64).reshape(-1, 3), grey]),
            np.array(fam + [NEUTRAL] * len(grey), np.int64))


def wrap(d):
    """An angle difference in radians, taken the short way round."""
    return (d + np.pi) % (2 * np.pi) - np.pi


def colour3(lab, C, tr, u, fields):
    """Round 3 ("vivid"): what she wants at each place of an image, as Lab.
    value   the source's values between its own black and white points, lifted into L_lo..L_hi:
            the lightest lights stay light, a black mass becomes a coloured dark.
    key     the colour a grey thing takes at its value (ramp rows [L, hue, chroma]): deep blue in
            the dark, violet, then rose and coral through the half-tones, peach, and a pale clean
            yellow in the top lights. The strong sticks are in the half-tones, between a quiet
            pale light and a deep dark.
    cool    in slow passages (fields["cool"]) a grey half-tone is turquoise and not coral.
    darks   the dark key swings between violet and blue-green in slow passages (fields["swing"]).
    own     a thing with a colour keeps it, stronger than it is (sat), and it is mixed with the
            key round the colour wheel, not through grey: a brown dark goes to plum, a green one
            to blue-green.
    edge    where a light meets a dark, the last of the light is coral and the first of the dark
            is a lighter turquoise-blue (the fields are made from the values wanted)."""
    t = np.clip((lab[..., 0] - tr[0]) / (tr[1] - tr[0]), 0, 1)
    t = np.clip(t + C["local_contrast"] * (t - ndi.gaussian_filter(t, C["local_contrast_sigma"] * u)), 0, 1)
    if C.get("dark_detail", 0) > 0:
        near = t - ndi.gaussian_filter(t, C["dark_detail_sigma"] * u)
        step = C["dark_detail"] * np.clip(1 - t / C["dark_detail_below"], 0, 1) * near
        t = np.clip(t + np.clip(step, -C["dark_detail_most"], C["dark_detail_most"]), 0, 1)
    L = C["L_lo"] + (C["L_hi"] - C["L_lo"]) * t ** C["gamma"]
    ramp = np.array(C["ramp"], np.float64)  # rows: L, hue (degrees, rising), chroma
    hk = np.deg2rad(np.interp(L, ramp[:, 0], ramp[:, 1]))
    ck = np.interp(L, ramp[:, 0], ramp[:, 2])
    # the darks swing between violet and blue-green, passage by passage
    dk = np.clip((C["swing_below"] - L) / C["swing_fade"], 0, 1)
    hk = hk + np.deg2rad(C["swing"]) * dk * (2 * fields["swing"] - 1)
    # the thing's own colour
    cs = np.hypot(lab[..., 1], lab[..., 2])
    hs = np.arctan2(lab[..., 2], lab[..., 1])
    s = cs / (np.maximum(lab[..., 0], 0) + C["sat_floor"])
    k = C["keep_dark"] + (C["keep"] - C["keep_dark"]) * (L - C["L_lo"]) / (C["L_hi"] - C["L_lo"])
    w = k * np.clip((s - C["grey_below"]) / (C["coloured_above"] - C["grey_below"]), 0, 1)
    c_own = np.minimum(C["sat"] * s * (L + C["sat_floor"]), C["own_chroma_max"])
    # the cool half-tone: turquoise in some passages, on grey things only
    bell = np.clip((L - C["cool_from"]) / C["cool_fade"], 0, 1) * np.clip((C["cool_to"] - L) / C["cool_fade"], 0, 1)
    cool = bell * np.clip((fields["cool"] - (1 - C["cool_share"])) / C["cool_soft"], 0, 1)
    cool = np.clip((cool - 0.5) / C["cool_edge"] + 0.5, 0, 1) * np.clip(1 - w / C["cool_grey"], 0, 1)  # a passage is one or the other
    turn = wrap(np.deg2rad(C["cool_hue"]) - hk)
    hk = hk + cool * np.where(turn > 0, turn - 2 * np.pi, turn)  # round by rose and violet, never by green
    ck = ck + cool * (C["cool_chroma"] - ck)
    h = hk + w * wrap(hs - hk)
    c = (1 - w) * ck + w * c_own
    # where light meets dark
    if "edge_light" in fields:
        bl = fields["edge_light"] * C["edge_warm"] * (1 - C["edge_own"] * w)
        h = h + bl * wrap(np.deg2rad(C["edge_warm_hue"]) - h)
        c = np.maximum(c, bl * C["edge_warm_chroma"])
        L = L - bl * np.clip(L - C["edge_warm_L"], 0, None)
        bd = fields["edge_dark"] * C["edge_cool"]
        h = h + bd * wrap(np.deg2rad(C["edge_cool_hue"]) - h)
        c = np.maximum(c, bd * C["edge_cool_chroma"])
        L = L + bd * C["edge_cool_lift"]
    return np.stack([L, c * np.cos(h), c * np.sin(h)], -1), w


def edge_fields(L, C, u):
    """How near a light place is to a dark one, and a dark place to a light one (0..1 each)."""
    Ls = ndi.gaussian_filter(L, C["edge_blur"] * u)
    light, dark = Ls >= C["edge_light_L"], Ls <= C["edge_dark_L"]
    if not light.any() or not dark.any():
        z = np.zeros(L.shape)
        return z, z
    dl = ndi.distance_transform_edt(~dark)   # from any place to the nearest dark
    dd = ndi.distance_transform_edt(~light)  # ... to the nearest light
    span = C["edge_light_L"] - C["edge_dark_L"]
    el = np.exp(-dl / (C["edge_warm_width"] * u)) * np.clip((Ls - C["edge_dark_L"]) / span, 0, 1)
    ed = np.exp(-dd / (C["edge_cool_width"] * u)) * np.clip((C["edge_light_L"] - Ls) / span, 0, 1)
    return el, ed


def slow_field(rng, H, W, size):
    """A slow field in 0..1 (uniform), for passages."""
    f = uniform_rank(ndi.gaussian_filter(rng.standard_normal((H // 4 + 1, W // 4 + 1)), size / 4))
    return np.asarray(Image.fromarray(f.astype(np.float32)).resize((W, H), Image.BILINEAR), np.float64)


# ----------------------------------------------------------------------------- the sheet
class Sheet:
    def __init__(self, H, W, P, u, rng):
        self.H, self.W, self.u = H, W, u
        self.g = tooth(H, W, P["paper"], u, rng)
        self.rgb = np.empty((H, W, 3))
        self.rgb[:] = np.array(P["paper"]["color"])
        self.bare = np.ones((H, W))  # how much paper is still bare
        self.soft = P["paper"]["soft"]
        self.streak = ndi.gaussian_filter1d(rng.standard_normal(4096), 1.2, mode="wrap")
        self.streak /= np.abs(self.streak).max()
        self.n = 0

    def stroke(self, cx, cy, ang, ha, hb, w, col, press, curv, phase, opacity, lift=0.25, streak=0.18, blunt=4):
        """One stroke of the stick: from -ha to +hb along `ang` through (cx, cy), w wide."""
        c, s = np.cos(ang), np.sin(ang)
        r = max(ha, hb) + w + 2
        x0, x1 = max(int(cx - r), 0), min(int(cx + r) + 1, self.W)
        y0, y1 = max(int(cy - r), 0), min(int(cy + r) + 1, self.H)
        if x1 <= x0 or y1 <= y0:
            return
        dx = np.arange(x0, x1)[None, :] - cx
        dy = np.arange(y0, y1)[:, None] - cy
        uu = dx * c + dy * s
        vv = -dx * s + dy * c - curv * uu * uu
        t = (uu + ha) / max(ha + hb, 1e-6)
        hw = 0.5 * w * np.sqrt(np.clip(1 - np.abs(2 * t - 1) ** blunt, 0, 1))
        edge = np.clip(hw - np.abs(vv) + 0.5, 0, 1)
        if not edge.any():
            return
        st = self.streak[((vv + phase) * 1.7).astype(np.int64) % 4096]
        p = press * (1 - lift * np.clip(t, 0, 1)) * (1 + streak * st)
        cov = np.clip((self.g[y0:y1, x0:x1] - (1 - p)) / self.soft + 0.5, 0, 1)
        a = (edge * cov * opacity)[..., None]
        self.rgb[y0:y1, x0:x1] += a * (col - self.rgb[y0:y1, x0:x1])
        self.bare[y0:y1, x0:x1] *= 1 - a[..., 0]
        self.n += 1


def lattice(lab_full, bbox, r, ang, along, across, jit, rng):
    """Stroke centres for region r: a lattice turned to the region's direction, jittered."""
    ys, xs = bbox
    cx, cy = 0.5 * (xs.start + xs.stop), 0.5 * (ys.start + ys.stop)
    R = 0.5 * np.hypot(xs.stop - xs.start, ys.stop - ys.start) + along
    i = np.arange(-R, R + along, along)
    j = np.arange(-R, R + across, across)
    I, J = np.meshgrid(i, j)
    I = I + (np.arange(len(j))[:, None] % 2) * 0.5 * along
    I = I + rng.uniform(-jit, jit, I.shape) * along
    J = J + rng.uniform(-jit, jit, J.shape) * across
    c, s = np.cos(ang), np.sin(ang)
    X = cx + I * c - J * s
    Y = cy + I * s + J * c
    xi, yi = np.round(X).astype(np.int64).ravel(), np.round(Y).astype(np.int64).ravel()
    H, W = lab_full.shape
    ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
    ok[ok] = lab_full[yi[ok], xi[ok]] == r
    return X.ravel()[ok], Y.ravel()[ok]


def reach(lab_full, r, x, y, ang, half, step=2.0):
    """How far each stroke can run either way from (x, y) along ang before leaving region r."""
    H, W = lab_full.shape
    k = np.arange(1, int(half.max() / step) + 2) * step
    out = []
    for sgn in (-1, 1):
        X = np.round(x[:, None] + sgn * k[None, :] * np.cos(ang)[:, None]).astype(np.int64)
        Y = np.round(y[:, None] + sgn * k[None, :] * np.sin(ang)[:, None]).astype(np.int64)
        inside = (X >= 0) & (X < W) & (Y >= 0) & (Y < H)
        same = np.zeros(X.shape, bool)
        same[inside] = lab_full[Y[inside], X[inside]] == r
        same |= ~inside  # a stroke may run off the sheet
        first = np.where(same.all(1), len(k), np.argmin(same, 1))
        out.append(np.minimum(first * step, half))
    return out


# ----------------------------------------------------------------------------- details
def small_features(lum, d, n_or=8):
    """How much each pixel is lighter (>0) or darker (<0) than BOTH its sides at distance d,
    across the direction where that is most so; and that direction's tangent angle."""
    best_b = np.full(lum.shape, -1.0)
    best_d = np.full(lum.shape, -1.0)
    ang_b = np.zeros(lum.shape)
    ang_d = np.zeros(lum.shape)
    for i in range(n_or):
        th = np.pi * i / n_or  # normal direction
        ox, oy = d * np.cos(th), d * np.sin(th)
        p = ndi.shift(lum, (oy, ox), order=1, mode="nearest")
        m = ndi.shift(lum, (-oy, -ox), order=1, mode="nearest")
        b = np.minimum(lum - p, lum - m)
        dk = np.minimum(p - lum, m - lum)
        ub, ud = b > best_b, dk > best_d
        best_b[ub], ang_b[ub] = b[ub], th + np.pi / 2
        best_d[ud], ang_d[ud] = dk[ud], th + np.pi / 2
    bright = best_b >= best_d
    return np.where(bright, best_b, -best_d), np.where(bright, ang_b, ang_d)


def dab_sites(src, Dt, u, seen=None):
    """Sites for the last dabs: one per cell, thinned where small features crowd.
    seen = the picture in the values she paints in (0..1), if she looks for small things there
    and not in the source's own values (round 2: a faint thing in the dark is then found)."""
    lum = ndi.gaussian_filter(luma(src) if seen is None else seen, Dt["blur"] * u)
    H, W = lum.shape
    score = np.zeros((H, W))
    angle = np.zeros((H, W))
    for d in Dt["half_widths"]:
        s_, a_ = small_features(lum, d * u)
        up = np.abs(s_) > np.abs(score)
        score[up], angle[up] = s_[up], a_[up]
    cell = max(2, int(round(Dt["cell"] * u)))
    gh, gw = H // cell, W // cell
    sc = np.abs(score[:gh * cell, :gw * cell]).reshape(gh, cell, gw, cell).transpose(0, 2, 1, 3).reshape(gh, gw, -1)
    k = sc.argmax(-1)
    best = sc.max(-1)
    occ = best > Dt["contrast"]
    # crowding: where most cells around hold a feature, keep the strongest of each block
    dens = ndi.uniform_filter(occ.astype(np.float64), size=Dt["crowd_window"], mode="constant")
    crowded = occ & (dens > Dt["crowd"])
    b = Dt["crowd_block"]
    keep = occ.copy()
    for by in range(0, gh, b):
        for bx in range(0, gw, b):
            blk = crowded[by:by + b, bx:bx + b]
            if blk.any():
                v = np.where(blk, best[by:by + b, bx:bx + b], -1)
                top = np.unravel_index(v.argmax(), v.shape)
                kb = keep[by:by + b, bx:bx + b]
                kb[blk] = False
                kb[top] = True
    gy, gx = np.nonzero(keep)
    kk = k[gy, gx]
    y = gy * cell + kk // cell
    x = gx * cell + kk % cell
    order = np.argsort(-best[gy, gx], kind="stable")[:Dt["max"]]
    y, x = y[order], x[order]
    return x, y, score[y, x], angle[y, x], int(crowded.sum())


# ----------------------------------------------------------------------------- painting
def paint(src_path, profile, out_path=None, seed=1, area=None, keep=False):
    """Paint one source. Returns stats (and, with keep=True, the arrays the checks need)."""
    t0 = time.time()
    P = load_profile(profile)
    rng = np.random.default_rng(seed)
    src = load_source(src_path, area or P["sheet"]["area"], P["sheet"]["max_side"])
    return _paint_source(src, P, out_path, seed, rng, t0, os.path.basename(src_path), keep)


def _axis(angle):
    return (angle + np.pi / 2) % np.pi - np.pi / 2


def _authored_passages(src, labels, form):
    """Measurements for already-labeled visible Scene passages."""
    lr = labels.ravel()
    a = form.ravel()
    areas = np.bincount(lr)
    lab = rgb2lab(src)
    means = np.stack([np.bincount(lr, weights=lab[..., c].ravel()) / areas for c in range(3)], -1)
    x = np.bincount(lr, weights=np.cos(2*a))
    y = np.bincount(lr, weights=np.sin(2*a))
    angle = _axis(0.5 * np.arctan2(y, x))
    empty = np.hypot(x, y) < 1e-6 * areas
    if empty.any():
        first = np.full(len(areas), lr.size, dtype=np.intp)
        np.minimum.at(first, lr, np.arange(lr.size))
        angle[empty] = a[first[empty]]
    neighbors = [set() for _ in areas]
    for left, right in ((labels[:, :-1], labels[:, 1:]), (labels[:-1], labels[1:])):
        different = left != right
        pairs = np.stack((left[different], right[different]), axis=-1)
        for i, j in np.unique(pairs, axis=0):
            neighbors[i].add(int(j))
            neighbors[j].add(int(i))
    return means, areas, angle, neighbors


def _paint_source(src, P, out_path, seed, rng, t0, source, keep, *, authored=None):
    H, W = src.shape[:2]
    u = (W * H) ** 0.5 / 1500.0
    form = None
    if authored is None:
        labels, q, Ls, means, areas = segment(src, P["read"], u)
        ang, why, adj = directions(src, Ls, q, means, P["direction"], u)
    else:
        labels, form = authored
        means, areas, ang, adj = _authored_passages(src, labels, form)
        why = ["authored"] * len(areas)
    n = len(ang)
    C = P["colour"]
    wide = C.get("model") == "wide"  # round 2: the wide box, a thing's own hue, partners and accents
    vivid = C.get("model") == "vivid"  # round 3: strong half-tones, coloured darks, coral against turquoise
    box_lab, box_fam = stick_box3(C) if vivid else stick_box2(C) if wide else (stick_box(C), None)
    box_rgb = lab2rgb(box_lab)
    src_lab = rgb2lab(src)
    tr = tone_range(src_lab, C)
    blurred = rgb2lab(np.stack([ndi.gaussian_filter(src[..., i], C["local"] * u) for i in range(3)], -1))
    if vivid:
        want = region_want = None  # made below, once the passages are drawn
    elif wide:
        wL, wown, wkey, ww_ = colour2(blurred, C, tr, u)
        want = base2(wL, wown, wkey, ww_)
        rL, rown, rkey, rw = colour2(means, C, tr)
        region_want = base2(rL, rown, rkey, rw)
    else:
        want = harmonise(blurred, C, tr, u)
        region_want = harmonise(means, C, tr)
    sheet = Sheet(H, W, P, u, rng)
    if wide:  # where one habit of colour gives way to another: slow passages across the sheet
        passage = uniform_rank(ndi.gaussian_filter(rng.standard_normal((H // 4 + 1, W // 4 + 1)), C["passage"] * u / 4))
    if vivid:
        fields = {"swing": slow_field(rng, H, W, C["swing_passage"] * u), "cool": slow_field(rng, H, W, C["cool_passage"] * u)}
        hue_pass = slow_field(rng, H, W, C["passage"] * u)
        first, _ = colour3(blurred, C, tr, u, fields)
        fields["edge_light"], fields["edge_dark"] = edge_fields(first[..., 0], C, u)
        want, want_w = colour3(blurred, C, tr, u, fields)
        lr_ = labels.ravel()
        cnt_ = np.maximum(np.bincount(lr_, minlength=n), 1)
        region_want = np.stack([np.bincount(lr_, weights=want[..., i].ravel(), minlength=n) / cnt_ for i in range(3)], -1)
    bboxes = ndi.find_objects(labels + 1)
    order = np.argsort(region_want[:, 0], kind="stable").tolist()  # darks first
    used = np.zeros(len(box_lab), np.int64)
    used_by_region = [set() for _ in range(n)]
    t_read = time.time() - t0

    def pick(target, ranks, weights):
        """A stick for each target colour: one of the nearest few, by fixed odds."""
        d = ((target[:, None, :] - box_lab[None, :, :]) ** 2 * np.array(C["match_weight"])).sum(-1)
        near = np.argsort(d, 1, kind="stable")[:, :max(ranks) + 1]
        ch = rng.choice(len(ranks), size=len(target), p=np.array(weights) / np.sum(weights))
        return near[np.arange(len(target)), np.array(ranks)[ch]]

    def nearest(target):
        return (((target[:, None, :] - box_lab[None, :, :]) ** 2 * np.array(C["match_weight"])).sum(-1)).argmin(1)

    counts = {}
    habit_n = np.zeros(8, np.int64)
    under = None
    for li, layer in enumerate(P["layers"]):
        cnt = 0
        for r in order:
            if bboxes[r] is None:
                continue
            size = areas[r] ** 0.5
            ln = min(layer["length"] * u, max(layer["min_length"] * u, size * layer["fit"]))
            wd = min(layer["width"] * u, max(layer["min_width"] * u, size * layer["fit_width"]))
            x, y = lattice(labels, bboxes[r], r, ang[r], ln * layer["step"], wd * layer["pitch"], layer["jitter"], rng)
            if layer.get("density", 1.0) < 1.0 and len(x):
                kp = rng.random(len(x)) < layer["density"]
                x, y = x[kp], y[kp]
            if len(x) == 0:
                if not layer.get("always", False):
                    continue
                yy, xx = np.nonzero(labels[bboxes[r]] == r)
                m = len(yy) // 2
                x = np.array([xx[m] + bboxes[r][1].start], np.float64)
                y = np.array([yy[m] + bboxes[r][0].start], np.float64)
            m = len(x)
            yi, xi = np.round(y).astype(np.int64).clip(0, H - 1), np.round(x).astype(np.int64).clip(0, W - 1)
            base_angle = ang[r] if form is None else ang[r] + _axis(form[yi, xi] - ang[r])
            a_ = base_angle + np.deg2rad(layer["angle_jitter"]) * rng.standard_normal(m)
            half = 0.5 * ln * rng.uniform(layer["length_lo"], layer["length_hi"], m)
            ha, hb = reach(labels, r, x, y, a_, half)
            over = layer["overrun"] * u
            if vivid:
                # one colour to a place; a stroke differs from it by a small turn of hue (the same
                # turn over a whole passage) and by a small step of value (stroke by stroke)
                fl = layer.get("flat", 0.0)
                tgt = fl * region_want[r][None, :] + (1 - fl) * want[yi, xi]
                z = (hue_pass[yi, xi] + layer["mingle"] * (rng.random(m) - 0.5)) % 1.0
                turn = np.deg2rad(layer["turn"]) * (np.searchsorted(np.cumsum(layer["turns"]) / np.sum(layer["turns"]), z).clip(0, 2) - 1)
                stepv = layer["value_step"] * (rng.choice(3, size=m, p=np.array(layer["steps"]) / np.sum(layer["steps"])) - 1)
                hh_ = np.arctan2(tgt[:, 2], tgt[:, 1]) + turn
                cc_ = np.hypot(tgt[:, 1], tgt[:, 2]) * layer["chroma"]
                tgt = np.stack([tgt[:, 0] + stepv, cc_ * np.cos(hh_), cc_ * np.sin(hh_)], -1)
                sticks = nearest(tgt)
            elif wide:
                fl = layer.get("flat", 0.0)
                z = (passage[yi // 4, xi // 4] + li * 0.37 + layer["mingle"] * rng.random(m)) % 1.0
                var = np.searchsorted(np.cumsum(layer["habits"]) / np.sum(layer["habits"]), z).clip(0, 7)
                tgt, var = variant_colours(fl * rL[r] + (1 - fl) * wL[yi, xi], fl * rown[r] + (1 - fl) * wown[yi, xi],
                                           fl * rkey[r] + (1 - fl) * wkey[yi, xi], fl * rw[r] + (1 - fl) * ww_[yi, xi],
                                           var, C, rng.random(m))
                sticks = nearest(tgt)
                np.add.at(habit_n, var, 1)
            else:
                tgt = want[yi, xi]
                if layer.get("flat", 0.0) > 0:
                    tgt = layer["flat"] * region_want[r][None, :] + (1 - layer["flat"]) * tgt
                sticks = pick(tgt, layer["sticks"], layer["odds"])
            pr = rng.uniform(layer["press_lo"], layer["press_hi"], m)
            cv = rng.standard_normal(m) * layer["curve"] / max(ln, 1.0)
            ph = rng.uniform(0, 4096, m)
            ww = wd * rng.uniform(0.8, 1.15, m)
            for i in rng.permutation(m).tolist():
                sheet.stroke(x[i], y[i], a_[i], ha[i] + over, hb[i] + over, ww[i], box_rgb[sticks[i]], pr[i], cv[i],
                             ph[i], layer["opacity"], lift=layer.get("lift", 0.25), streak=layer.get("streak", 0.18),
                             blunt=layer["blunt"])
            np.add.at(used, sticks, 1)
            used_by_region[r].update(sticks.tolist())
            cnt += m
        counts[layer["name"]] = cnt
        if li == 0:
            under = sheet.bare.copy()  # what the lay-in left bare
    t_strokes = time.time() - t0 - t_read

    # the dabs, last
    Dt = P["dabs"]
    if vivid:
        dparts = None
        dwant, dw_ = colour3(src_lab, dict(C, keep=Dt["keep"], keep_dark=Dt["keep_dark"]), tr, u, fields)
        seen = dwant[..., 0] / 100.0
        dx, dy, ds, da, crowded = dab_sites(src, Dt, u, seen=seen)
    elif wide and Dt.get("see") == "her values":
        dparts = colour2(src_lab, dict(C, keep=Dt["keep"], keep_dark=Dt["keep_dark"]), tr, u)
        seen = colour2(src_lab, C, tr)[0] / 100.0
        dx, dy, ds, da, crowded = dab_sites(src, Dt, u, seen=seen)
    else:
        dparts = None
        dx, dy, ds, da, crowded = dab_sites(src, Dt, u)
    # a dark line along the edge of a region would be an outline: she leaves it out
    edge = np.zeros((H, W), bool)
    edge[:, :-1] |= labels[:, :-1] != labels[:, 1:]
    edge[:-1, :] |= labels[:-1, :] != labels[1:, :]
    near = ndi.distance_transform_edt(~edge) < Dt["edge_margin"] * u
    ok = ~((ds < 0) & near[dy, dx])
    dropped = int((~ok).sum())
    dx, dy, ds, da = dx[ok], dy[ok], ds[ok], da[ok]
    if len(dx):
        if vivid:
            tgt = dwant[dy, dx].copy()
            around = ndi.gaussian_filter(seen, max(Dt["half_widths"]) * u)[dy, dx] * 100.0
            tgt[:, 0] = np.where(ds > 0, np.minimum(tgt[:, 0], around + ds * 100.0), np.maximum(tgt[:, 0], around + ds * 100.0))
            # a light that stands out in the dark is a warm spark: its own hue if it has one, else yellow
            spark = (ds * 100.0 >= Dt["spark_from"]) & (around <= Dt["spark_below"])
            hh_ = np.arctan2(tgt[:, 2], tgt[:, 1])
            hh_ = np.where(spark & (dw_[dy, dx] < Dt["spark_own"]), np.deg2rad(Dt["spark_hue"]), hh_)
            cc_ = np.hypot(tgt[:, 1], tgt[:, 2])
            cc_ = np.where(spark, np.maximum(cc_, Dt["spark_chroma"]), cc_)
            tgt[:, 0] += np.where(spark, Dt["spark_lift"], 0.0)
            # a small dark thing on a light is a half-tone, not a dark: a few steps down, in the key
            # of that value (rose, coral) unless the thing has a colour of its own
            shade = (ds < 0) & (around >= Dt["shade_above"])
            tgt[:, 0] = np.where(shade, np.maximum(tgt[:, 0], around - Dt["shade_most"]), tgt[:, 0])
            ramp = np.array(C["ramp"], np.float64)
            grey = shade & (dw_[dy, dx] < Dt["spark_own"])
            hh_ = np.where(grey, np.deg2rad(np.interp(tgt[:, 0], ramp[:, 0], ramp[:, 1])), hh_)
            cc_ = np.where(grey, np.interp(tgt[:, 0], ramp[:, 0], ramp[:, 2]), cc_)
            tgt[:, 1], tgt[:, 2] = cc_ * np.cos(hh_), cc_ * np.sin(hh_)
        elif wide:
            if dparts is None:
                dparts = colour2(src_lab, dict(C, keep=Dt["keep"], keep_dark=Dt["keep_dark"]), tr, u)
            tgt = base2(*dparts)[dy, dx]
            if Dt.get("see") == "her values":
                # a dab states the difference she saw from its two sides (and the little more below),
                # no more: a faint thing in the dark is one small step up, a highlight a big one
                around = ndi.gaussian_filter(seen, max(Dt["half_widths"]) * u)[dy, dx] * 100.0
                tgt[:, 0] = np.where(ds > 0, np.minimum(tgt[:, 0], around + ds * 100.0), np.maximum(tgt[:, 0], around + ds * 100.0))
        else:
            tgt = harmonise(src_lab, dict(C, keep=Dt["keep"], keep_dark=Dt["keep_dark"]), tr, u)[dy, dx]
        tgt[:, 0] += np.where(ds > 0, Dt["lighter"], -Dt["darker"])
        tgt[:, 1:] *= Dt["sat"]
        d = ((tgt[:, None, :] - box_lab[None, :, :]) ** 2 * np.array(C["match_weight"])).sum(-1)
        sticks = d.argmin(1)
        ln = Dt["length"] * u * rng.uniform(0.8, 1.2, len(dx))
        for i in range(len(dx) - 1, -1, -1):  # strongest last
            sheet.stroke(float(dx[i]), float(dy[i]), da[i] + np.deg2rad(Dt["angle_jitter"]) * rng.standard_normal(),
                         0.5 * ln[i], 0.5 * ln[i], Dt["width"] * u, box_rgb[sticks[i]], Dt["press"], 0.0,
                         rng.uniform(0, 4096), Dt["opacity"], lift=0.1, blunt=8)
        np.add.at(used, sticks, 1)
    counts["dabs"] = int(len(dx))
    # the tooth catches the light a little
    img = np.clip(sheet.rgb * (1 + P["paper"]["relief"] * (sheet.g - 0.5))[..., None], 0, 1)
    if out_path:
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save(out_path, format="PNG" if authored is not None else None)
    st = {"artist": P["name"], "source": source, "out": out_path, "size": [W, H], "seed": seed,
          "regions": n, "direction_by": {k: why.count(k) for k in ("grain", "length", "habit")},
          "marks": counts, "sticks_in_box": len(box_lab), "sticks_used": int((used > 0).sum()),
          "bare_paper_pct": round(float(sheet.bare.mean()) * 100, 1), "crowded_cells": crowded, "edge_dabs_left_out": dropped,
          "stage_seconds": {"read": round(t_read, 1), "strokes": round(t_strokes, 1),
                            "dabs+save": round(time.time() - t0 - t_read - t_strokes, 1)},
          "seconds": round(time.time() - t0, 1)}
    if authored is not None:
        st["direction_by"]["authored"] = n
    if keep:
        st["_"] = {"img": img, "src": src, "labels": labels, "ang": ang, "why": why, "adj": adj, "areas": areas,
                   "tooth": sheet.g, "bare": sheet.bare, "box_lab": box_lab, "used_by_region": used_by_region,
                   "dabs": (dx, dy, ds, da), "u": u, "region_want": region_want,
                   "want_rgb": lab2rgb(want), "under": under, "box_fam": box_fam, "habits": habit_n.tolist()}
    return st


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3:
        sys.exit(__doc__)
    print(json.dumps(paint(a[0], a[1], a[2], seed=int(a[3]) if len(a) > 3 else 1), indent=1))

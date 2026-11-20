"""
photopaint.py -- picture-to-paint mode (uses engine.py). The picture can be anything Pillow
opens; the atelier harness feeds it the flat layouts of its own test scenes.

    paint_from_image(src_path, profile, out_path, size=(W, H), seed=1, masks=None)

The source image is used for drawing, values and colour, but the painter interprets it:

1. INTERPRETATION (`interpret`). The source is turned into the painter's own study:
   shapes smaller than the smallest brush are simplified away, areas whose values are
   close are merged (edge loss, more readily in the darks, but held back inside the
   subject), the values are pushed part of the way toward the painter's habitual value
   budget, the slow turn of a lit mass is kept and cut into a few value bands, and the
   colour is pulled part of the way into her key (profile: colour.pull) and mapped onto
   piles mixed from her tubes. An importance map (where the subject is) and a density map
   ("finish": how many strokes a place gets) are made, and a light source, if one is
   found, is bloomed into the study.
2. PAINTING (`paint`). The study is painted in the painter's order: toned ground, darks
   laid in thin, the masses wet into wet from the biggest brush to the smallest (Hertzmann
   1998), lost edges, lights, a residual-max pass and a half-offset pass of the smallest
   brush, one glaze, accents, the rigger, and the light source last. Each stroke is
   walked along the study's edge tangent flow and stops at the edge of the form it is on
   (Im2Oil); its colour is the mean over its footprint (primitive). Later refinements: the
   surround keeps its own key, darks get relative contrast and are opened; a discordant
   surround is not opened; a vivid passage keeps its own values and gets the small sable,
   an extra tube, its contours and its highlights; the light ground under it is given a
   turn and cut edges. These do nothing in a picture that has no such surround or passage.

Every mark is a `Canvas.stroke()`. The study is only ever read to decide where a stroke
goes and which pile is on the brush; no source or study pixel is copied to the canvas.

Everything about the painter comes from a profile (a dict, a .json path, or a name in
atelier/kit/profiles/).

Command line:  py -3.12 -m atelier.kit.mediums.photopaint SRC PROFILE OUT [W H] [--seed N] [--study PATH]
"""
import os
import re
import sys
import json
import time
import numpy as np
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from PIL import Image
from atelier.hands.engine import Canvas, lin_to_srgb, srgb_to_lin, mix, smooth_field

HERE = os.path.dirname(os.path.abspath(__file__))
PROFILES = os.path.join(os.path.dirname(HERE), "profiles")
REF_AREA = 800.0 * 1200.0          # profile sizes are in px on a canvas of this area
LUMA = np.array([0.30, 0.59, 0.11], np.float32)


# ----------------------------------------------------------------------------- profile
def load_profile(profile):
    """A profile is a dict, a path to a .json file, or a name in profiles/.
    Whole-line // comments are allowed in the file."""
    if isinstance(profile, dict):
        return profile
    path = profile
    if not os.path.exists(path):
        path = os.path.join(PROFILES, profile + ".json")
    with open(path, encoding="utf-8") as f:
        text = "".join(ln for ln in f if not ln.lstrip().startswith("//"))
    return json.loads(text)


# ----------------------------------------------------------------------------- helpers
def _ss(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def _luma(rgb):
    return np.asarray(rgb, np.float32) @ LUMA


def _blur(a, sigma):
    if sigma <= 0.05:
        return a
    if a.ndim == 3:
        return ndi.gaussian_filter(a, (sigma, sigma, 0), mode="nearest")
    return ndi.gaussian_filter(a, sigma, mode="nearest")


def _lab(rgb):
    """sRGB 0..1 -> CIELAB / 100 (L in 0..1, a and b on the same scale)."""
    lin = srgb_to_lin(np.asarray(rgb, np.float64))
    M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
    xyz = lin @ M.T / np.array([0.9505, 1.0, 1.089])
    f = np.where(xyz > 0.008856, np.cbrt(np.clip(xyz, 1e-9, None)), 7.787 * xyz + 16 / 116.0)
    return np.stack([1.16 * f[..., 1] - 0.16, 5.0 * (f[..., 0] - f[..., 1]), 2.0 * (f[..., 1] - f[..., 2])], -1)


def _resize(a, w, h):
    """Resize a float array (H,W) or (H,W,3) with Pillow (bilinear)."""
    if a.ndim == 2:
        return np.asarray(Image.fromarray(a.astype(np.float32)).resize((w, h), Image.BILINEAR))
    return np.stack([_resize(a[..., k], w, h) for k in range(a.shape[-1])], -1)


def _hsv(rgb):
    """sRGB (..., 3) -> hue in degrees, saturation, value (the HSV hexcone)."""
    rgb = np.asarray(rgb, np.float32)
    mx, mn = rgb.max(-1), rgb.min(-1)
    d = mx - mn
    dd = np.where(d > 1e-6, d, 1.0)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h = np.where(mx == r, ((g - b) / dd) % 6.0, np.where(mx == g, (b - r) / dd + 2.0, (r - g) / dd + 4.0))
    return (60.0 * h * (d > 1e-6)).astype(np.float32), (d / (mx + 1e-6)).astype(np.float32), mx


# ----------------------------------------------------------------------------- spectral mix
# Weighted geometric mean over a few spectral bands (the idea of libmypaint's WGM mixer in
# helpers.c, reimplemented: our own smooth three-lobe basis, not their tables). Linear RGB
# is spread over ten bands, the bands are mixed by a weighted geometric mean, and the
# result is brought back with the basis's pseudo-inverse (so an unmixed colour returns
# unchanged). Unlike an RGB lerp, a mix of two hues does not go grey on the way.
def _wgm_basis(n=10, soft=0.09):
    x = np.linspace(0.0, 1.0, n)
    b = 1.0 / (1.0 + np.exp((x - 0.34) / soft))
    r = 1.0 / (1.0 + np.exp((0.64 - x) / soft))
    return np.stack([r, 1.0 - r - b, b], 1)                # (n, 3): every band sums to 1


_WGM_B = _wgm_basis()
_WGM_T = np.linalg.pinv(_WGM_B)                            # (3, n)
_WGM_EPS = 2e-3


def wgm_mix(a, b, t):
    """Pigment-like mix of sRGB colours a and b (..., 3); t (...) is the share of b."""
    a, b = np.asarray(a, np.float64), np.asarray(b, np.float64)
    t = np.asarray(t, np.float64)[..., None]
    sa = np.clip(srgb_to_lin(np.clip(a, 0, 1)) @ _WGM_B.T, _WGM_EPS, None)
    sb = np.clip(srgb_to_lin(np.clip(b, 0, 1)) @ _WGM_B.T, _WGM_EPS, None)
    mixed = np.exp((1.0 - t) * np.log(sa) + t * np.log(sb))
    return lin_to_srgb(np.clip(mixed @ _WGM_T.T, 0.0, 1.0)).astype(np.float32)


# ----------------------------------------------------------------------------- flow
def edge_tangent_flow(lum, radius=4, iters=3):
    """Edge tangent flow (Kang et al. 2007, as used by Im2Oil): start from the tangent of
    the value gradient and smooth it so that strong edges lend their direction to weak
    neighbours and opposed tangents do not cancel. Returns (tx, ty, magnitude 0..1)."""
    gy, gx = np.gradient(_blur(lum.astype(np.float32), 1.0))
    mag = np.hypot(gx, gy)
    mag = mag / max(float(mag.max()), 1e-9)
    n = np.hypot(gx, gy) + 1e-9
    tx, ty = -gy / n, gx / n
    live = mag > 1e-4
    tx, ty = tx * live, ty * live
    H, W = lum.shape
    r = int(radius)
    offs = [(dy, dx) for dy in range(-r, r + 1) for dx in range(-r, r + 1) if dy * dy + dx * dx <= r * r]
    mp = np.pad(mag, r, mode="edge")
    for _ in range(iters):
        xp, yp = np.pad(tx, r, mode="edge"), np.pad(ty, r, mode="edge")
        ax, ay = np.zeros_like(tx), np.zeros_like(ty)
        for dy, dx in offs:
            sx_ = xp[r + dy:r + dy + H, r + dx:r + dx + W]
            sy_ = yp[r + dy:r + dy + H, r + dx:r + dx + W]
            wgt = 0.5 * (1.0 + np.tanh(mp[r + dy:r + dy + H, r + dx:r + dx + W] - mag)) * (tx * sx_ + ty * sy_)
            ax += sx_ * wgt
            ay += sy_ * wgt
        n = np.hypot(ax, ay)
        ok = n > 1e-9
        tx, ty = np.where(ok, ax / (n + 1e-12), tx), np.where(ok, ay / (n + 1e-12), ty)
    return tx, ty, mag


# ----------------------------------------------------------------------------- light sources
def detect_lights(img, fl, P):
    """Emitting cores (a flame, a lamp): small, nearly white, and much lighter than what is
    round them. Returns a list of (mask, radius_px, colour) at the size of `img`."""
    v = _luma(img)
    thr = max(P["min_value"], float(np.percentile(v, P["percentile"])))
    lab, n = ndi.label(v >= thr)
    out = []
    if n == 0:
        return out
    for i, sl in enumerate(ndi.find_objects(lab)):
        m = lab[sl] == i + 1
        area = int(m.sum())
        if area < P["min_area"] * fl * fl or area > P["max_area"] * v.size:
            continue
        rad = np.sqrt(area / np.pi)
        pad = int(np.ceil(3.5 * rad)) + 1
        y0, y1 = max(sl[0].start - pad, 0), min(sl[0].stop + pad, v.shape[0])
        x0, x1 = max(sl[1].start - pad, 0), min(sl[1].stop + pad, v.shape[1])
        mm = lab[y0:y1, x0:x1] == i + 1
        d = ndi.distance_transform_edt(~mm)
        ring = (d > 1.5 * rad) & (d < 3.5 * rad)
        if not ring.any() or float(np.median(v[y0:y1, x0:x1][ring])) > P["surround"] * float(v[sl][m].mean()):
            continue
        full = np.zeros(v.shape, bool)
        full[sl] = m
        out.append((full, float(rad), img[sl][m].mean(0)))
        if len(out) >= P["max_lights"]:
            break
    return out


# ----------------------------------------------------------------------------- palette
class Palette:
    """The painter's piles: every mix of white plus one or two tubes that the profile
    allows. `snap` gives the pile nearest to a wanted colour (value first, then hue)."""

    def __init__(self, prof, extra=None):
        # (`extra`: tubes she takes out for one passage only, see profile "vivid")
        pig = dict(prof["pigments"])
        pig.update(extra or {})
        white = prof["white"]
        cap = prof.get("max_share", {})
        rel = prof.get("reluctance", {})
        names = [n for n in pig if n != white]
        recipes = []
        for i, a in enumerate(names):
            if cap.get(a, 1.0) >= 1.0:
                recipes.append(((a, 1.0),))
            for b in names[i + 1:]:
                for r in (0.34, 0.5, 0.67):
                    if r <= cap.get(a, 1.0) + 1e-6 and (1 - r) <= cap.get(b, 1.0) + 1e-6:
                        recipes.append(((a, r), (b, 1.0 - r)))
        cols, pen, recs = [], [], []
        for rec in recipes:
            base = [pig[n] for n, _ in rec]
            bw = [s for _, s in rec]
            p = sum(rel.get(n, 0.0) * s for n, s in rec)
            for ws in prof["white_steps"]:
                c = mix(base + [pig[white]], [s * (1 - ws) for s in bw] + [ws]) if ws > 0 else mix(base, bw)
                cols.append(c)
                pen.append(p * (1 - 0.5 * ws))
                recs.append((rec, ws))
        self.rgb = np.clip(np.array(cols, np.float64), 0, 1)
        self.recipes = recs
        self.vw = float(prof.get("value_weight", 2.0))
        self.value = _luma(self.rgb)
        self._tree = cKDTree(self._feat(self.rgb, np.array(pen)))
        self.used = np.zeros(len(cols), int)
        self._lut = None

    def _feat(self, rgb, pen=None):
        lab = _lab(rgb)
        f = np.concatenate([lab * np.array([self.vw, 1.0, 1.0]),
                            np.zeros(lab.shape[:-1] + (1,)) if pen is None else pen[..., None]], -1)
        return f

    def snap(self, rgb, k=1, rng=None):
        """Index of the pile nearest each colour in `rgb` (n,3). With k > 1 and an rng,
        one of the k nearest, chosen with a strong preference for the nearest."""
        rgb = np.clip(np.atleast_2d(rgb), 0, 1)
        d, idx = self._tree.query(self._feat(rgb), k=k)
        if k == 1:
            return idx
        pick = np.minimum((rng.random(len(rgb)) ** 2.5 * k).astype(int), k - 1)
        return idx[np.arange(len(rgb)), pick]

    def neighbour(self, i, rng, k=6):
        """Another pile close to pile i (for a double-loaded brush)."""
        d, idx = self._tree.query(self._tree.data[i], k=k)
        return int(idx[1 + int(rng.random() * (k - 1))])

    def map_image(self, img, n=33):
        """Every pixel of `img` to the colour of its nearest pile (via a colour cube)."""
        if self._lut is None:
            g = np.linspace(0, 1, n)
            cube = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 3)
            self._lut = self.rgb[self.snap(cube)].reshape(n, n, n, 3)
        co = np.clip(img, 0, 1).reshape(-1, 3).T * (n - 1)
        out = np.stack([ndi.map_coordinates(self._lut[..., c], co, order=1, mode="nearest") for c in range(3)], -1)
        return out.reshape(img.shape).astype(np.float32)

    def describe(self, i):
        rec, ws = self.recipes[i]
        s = " + ".join(f"{n} {sh:.0%}" for n, sh in rec)
        return s + (f", white {ws:.0%}" if ws > 0 else "")


# ----------------------------------------------------------------------------- source
def load_source(src_path, size=None, max_side=1800):
    """Open the source and fit it to the canvas. size=(W,H): centre-crop to that aspect
    and resize. size=None: keep the source's aspect at the reference canvas area."""
    im = Image.open(src_path).convert("RGB")
    sw, sh = im.size
    if size is None:
        k = np.sqrt(REF_AREA / (sw * sh))
        W, H = sw * k, sh * k
        if max(W, H) > max_side:
            k = max_side / max(W, H)
            W, H = W * k, H * k
        W, H = int(round(W)), int(round(H))
    else:
        W, H = int(size[0]), int(size[1])
        if sw * H > sh * W:                     # source too wide: crop the sides
            cw = int(round(sh * W / H))
            im = im.crop(((sw - cw) // 2, 0, (sw - cw) // 2 + cw, sh))
        else:
            ch = int(round(sw * H / W))
            im = im.crop((0, (sh - ch) // 2, sw, (sh - ch) // 2 + ch))
    im = im.resize((W, H), Image.LANCZOS)
    return np.asarray(im, np.float32) / 255.0


def build_mask(masks, W, H):
    """Per-region masks -> (quiet, darken) float maps in 0..1.

    Each mask is a dict:
      rect     [x0, y0, x1, y1] as fractions of the canvas, or
      image    path to a greyscale image (white = the region)
      feather  soft border as a fraction of the canvas size (default 0.04)
      quiet    0..1 how much attention is withheld there (default 1: biggest brushes only,
               no lights, no accents)
      darken   0..1 how far the values there are pulled down (default 0.6), so the area
               can carry type
    """
    quiet = np.zeros((H, W), np.float32)
    dark = np.zeros((H, W), np.float32)
    for m in masks or []:
        if "image" in m:
            a = np.asarray(Image.open(m["image"]).convert("L").resize((W, H), Image.BILINEAR), np.float32) / 255.0
        else:
            x0, y0, x1, y1 = m["rect"]
            a = np.zeros((H, W), np.float32)
            a[int(round(y0 * H)):int(round(y1 * H)), int(round(x0 * W)):int(round(x1 * W))] = 1.0
        f = m.get("feather", 0.04) * np.sqrt(W * H)
        if f > 0:
            a = np.clip(_blur(a, f), 0, 1)      # (edge-replicating, so it stays full at the canvas edge)
        quiet = np.maximum(quiet, a * m.get("quiet", 1.0))
        dark = np.maximum(dark, a * m.get("darken", 0.6))
    return quiet, dark


# ----------------------------------------------------------------------------- interpretation
def _bilateral(guide, img, sigma_s, sigma_r):
    """Edge-keeping smoothing: average `img` over neighbours whose `guide` value is within
    about sigma_r. Areas whose guide values are close merge; bigger steps stay edges."""
    lo, hi = float(guide.min()), float(guide.max())
    nb = int(np.clip(np.ceil((hi - lo) / sigma_r) + 1, 2, 24))
    bins = np.linspace(lo, hi, nb)
    res = []
    for b in bins:
        w = np.exp(-0.5 * ((guide - b) / sigma_r) ** 2).astype(np.float32)
        den = _blur(w, sigma_s) + 1e-6
        res.append(_blur(w[..., None] * img, sigma_s) / den[..., None])
    res = np.stack(res, 0)
    t = (guide - lo) / max(hi - lo, 1e-6) * (nb - 1)
    i0 = np.clip(t.astype(int), 0, nb - 2)
    fr = (t - i0)[..., None]
    yy, xx = np.indices(guide.shape)
    return res[i0, yy, xx] * (1 - fr) + res[i0 + 1, yy, xx] * fr


def _pool_focus(mask, width, height):
    """Each occupied paint pixel contributes to its reduced study bin."""
    ys, xs = np.nonzero(mask)
    H, W = mask.shape
    pooled = np.zeros((height, width), bool)
    pooled[(2*ys + 1)*height // (2*H), (2*xs + 1)*width // (2*W)] = True
    return pooled


def interpret(src, prof, palette, quiet=None, darken=None, *, focus_mask=None):
    """Turn the source (H,W,3 sRGB) into the painter's study.

    Returns a dict with
      study    (H,W,3) what she means to paint: simplified, value-pushed, in her piles,
               with any light source bloomed into it
      body     (H,W,3) the same without the light sources' cores (what is painted before
               the lights go on)
      value    (H,W)   value of `body`
      finish   (H,W)   0..1 how much attention each place gets (stroke density)
      importance (H,W) 0..1 where the subject is (objects that must stay drawn)
      pool     (H,W)   0..1 the pool of light
      core     (H,W)   bool, the emitting cores of light sources
      halo     (H,W)   0..1 the light in the air round them
      halo_colour      its colour
    """
    H, W = src.shape[:2]
    unit = np.sqrt(W * H / REF_AREA)
    floor = prof["brush_floor"] * unit
    V, E, C, F = prof["values"], prof["edges"], prof["colour"], prof["finish"]
    S, LS, FM = prof["subject"], prof["light_sources"], prof["form"]
    BG = prof.get("background", {})
    own = float(BG.get("own_key", 0.0))        # how far the surround keeps the source's own key

    # work at reduced size: nothing much below the smallest brush survives anyway
    k = float(np.clip(6.0 / floor, 0.25, 1.0))
    w, h = max(int(round(W * k)), 8), max(int(round(H * k)), 8)
    raw = _resize(src, w, h)
    fl = floor * k
    dim = np.sqrt(w * h)

    # 0. light sources are found in the source as it is, before anything is simplified
    #    (a region reserved and darkened by a mask holds no light source)
    seen = raw if darken is None else raw * (1.0 - _resize(darken, w, h))[..., None]
    lights = detect_lights(seen, fl, LS) if LS.get("max_lights", 0) > 0 else []
    core = np.zeros((h, w), bool)
    for m, _, _ in lights:
        core |= m

    # 1. shapes smaller than the smallest brush are simplified away
    img = raw
    r = int(round(E["shape_floor"] * fl / 2.0))
    if r >= 1:
        fp = np.hypot(*np.mgrid[-r:r + 1, -r:r + 1]) <= r + 0.3
        img = np.stack([ndi.median_filter(img[..., c], footprint=fp, mode="nearest") for c in range(3)], -1)
    v = _luma(img)

    # 1a. a vivid passage (round 12): colour more saturated than anything else she paints (a
    #     backlit coloured glass, an amber bottle). Found by its chroma alone; the map covers
    #     the thing itself and a little round it (its rim, its highlight, its contact shadow).
    #     There the small shapes are kept, nothing is merged or pulled toward her key, and it
    #     gets the small sable, the extra tube and its highlights (Painter.vivid_pass).
    VV = prof.get("vivid")
    viv = np.zeros((h, w), np.float32)
    if VV:
        lab_ = _lab(img)
        cv = _ss((np.hypot(lab_[..., 1], lab_[..., 2]) - VV["from"]) / (VV["to"] - VV["from"])).astype(np.float32)
        cv = _ss(_blur(cv, 0.5 * fl) * 2.0)                       # a speck is not a passage
        if float(cv.max()) > 0:
            rch = VV["reach"] * fl
            viv = np.clip(_blur(ndi.maximum_filter(cv, size=2 * int(rch) + 1, mode="nearest"), 0.3 * rch), 0, 1)
            viv = viv.astype(np.float32)
            img = (img + viv[..., None] * (_blur(raw, VV.get("shape_floor", 0.25) * fl) - img)).astype(np.float32)
            v = _luma(img)
    has_viv = float(viv.max()) > 0
    v_own = v                                      # the values as the source gives them

    # 1b. discord (round 12): is the surround a different colour from the subject? Where it is
    #     the subject's own hue it reads as the subject's light and may be opened and kept
    #     rich; where it is another hue, lightening it makes a second colour that competes, so
    #     it is held at the value (and so the chroma) the source gives it.
    rs = S["scale"] * fl
    vr = _luma(raw)
    loc = np.abs(vr - _blur(vr, rs)) + S["colour_weight"] * np.abs(raw - _blur(raw, rs)).mean(-1)
    if S.get("dark_contrast"):
        loc = loc / (_blur(vr, rs) + S["dark_contrast"])
    disc, imp0, hues = 0.0, None, {}
    DC = BG.get("discord")
    if DC:
        imp0 = _blur(loc, 0.6 * rs)
        imp0 = _ss(imp0 / max(float(np.percentile(imp0, S["percentile"])), 1e-4))
        lab_ = _lab(img)

        def hue_of(wt):
            a_, b_ = float((lab_[..., 1] * wt).sum() / max(wt.sum(), 1e-6)), float((lab_[..., 2] * wt).sum() / max(wt.sum(), 1e-6))
            return np.degrees(np.arctan2(b_, a_)), np.hypot(a_, b_)
        hs_, cs_ = hue_of(imp0 * (imp0 > 0.6))
        hr_, cr_ = hue_of((1.0 - imp0) * (imp0 < 0.15))
        dh_ = abs((hs_ - hr_ + 180.0) % 360.0 - 180.0)
        disc = float(_ss((dh_ - DC["from"]) / (DC["to"] - DC["from"])) * _ss(min(cs_, cr_) / DC["min_chroma"]))
        hues = dict(subject_hue=round(float(hs_), 1), surround_hue=round(float(hr_), 1),
                    subject_chroma=round(float(cs_), 3), surround_chroma=round(float(cr_), 3))
    #    the darks are opened: a photograph keeps its shadow detail between 0.01 and 0.08,
    #    where no paint can hold it (her darkest pile is about 0.04). Values below
    #    open_darks.below are raised by a gamma that fades out toward it, so two darks that
    #    differ in the source still differ on the ladder of piles.
    OD = V.get("open_darks")
    if OD:
        vo = np.clip(v, 1e-4, 1) ** (OD["gamma"] + (1.0 - OD["gamma"]) * _ss(v / OD["below"]))
        if disc > 0:                                # under a discordant surround nothing is opened
            vo = v + (1.0 - disc) * (vo - v)
        img = img * (vo / np.maximum(v, 1e-4))[..., None]
        img = img / np.maximum(img.max(-1, keepdims=True), 1.0)
        v = _luma(img)

    # 2. the pool of light: where the subject is. Away from it the picture goes down.
    sal = np.abs(v - _blur(v, 0.05 * dim)) + 0.5 * np.abs(img - _blur(img, 0.05 * dim)).mean(-1)
    pool = _blur(sal, V["pool_radius"] * dim)
    # (it saturates: the whole subject is inside the light, and only what is away from it
    # goes down, so the subject keeps its own value relations)
    pool = _ss((pool - pool.min()) / (pool.max() - pool.min() + 1e-9) / V.get("pool_full", 0.45))
    v1 = v * (1.0 - V["light_pool"] * (1.0 - own) * (1.0 - pool))
    if darken is not None:
        v1 = v1 * (1.0 - _resize(darken, w, h))

    # 2b. importance: the things that must stay drawn. Local contrast of value and of
    #     colour at about object scale (a thing that stands out from what is round it),
    #     counted more where the light is, less in the unlit background.
    #     (contrast is relative: a step of 0.08 between two darks is as much a thing as a
    #     step of 0.3 between two lights, so a dark cup on a dark desk counts; `loc` is made
    #     in step 1b)
    lit = _ss((_blur(v, rs) - np.percentile(v, 20)) / max(np.percentile(v, 95) - np.percentile(v, 20), 1e-3))
    imp = _blur(loc, 0.6 * rs) * (S["unlit"] + (1 - S["unlit"]) * np.maximum(lit, pool))
    imp = _ss(imp / max(float(np.percentile(imp, S["percentile"])), 1e-4))

    # 3. tenebrism: push the values toward her habitual budget (how much of a picture is
    #    dark, how little is light), without steepening the subject's contrast too far
    hab = np.asarray(V["habit"], np.float64)
    grid = np.linspace(0, 1, 257)
    # rank of each value = share of the picture that is darker; a big flat area, all one
    # value, spans a range of ranks and is placed in it by the profile (flat_light_rank)
    srt = np.sort(v1.ravel())
    fl_ = V.get("flat_light_rank", 1.0)
    rank = ((1 - fl_) * np.searchsorted(srt, grid, side="left") + fl_ * np.searchsorted(srt, grid, side="right")) \
        / float(v1.size)
    m = np.interp(rank, hab[:, 0], hab[:, 1])
    dm = np.minimum(np.diff(m), V["max_slope"] / 256.0)
    mb = m[0] + np.concatenate([[0.0], np.cumsum(dm)])                 # anchored at the darks
    # what the cap took away is given back gradually toward the lights, so the darks stay
    # dark and the lightest light still reaches her top value
    m = mb + (m[-1] - mb[-1]) * grid ** 1.5
    #    (the surround keeps its own value key as far as background.own_key says; the
    #    importance map is not made yet at this point in round 10's order, so it is made above)
    ten = V["tenebrism"] * (1.0 - own * (1.0 - imp))
    v2 = ((1 - ten) * v1 + ten * np.interp(v1, grid, m)).astype(np.float32)

    # 4. edge loss: areas whose values are close become one (the darks more readily)
    col = img * (v2 / np.maximum(v, 1e-3))[..., None]
    guide = np.clip(v2, 0, 1) ** E["dark_merge"]
    sr = E["loss_threshold"]
    both = np.concatenate([col, v2[..., None]], -1)
    for _ in range(2):
        both = _bilateral(guide, both, E["merge_reach"] * fl, sr)
        guide = np.clip(both[..., 3], 0, 1) ** E["dark_merge"]
    #    ... but not the edges of the subject: where importance is high the merging is
    #    held back, so a dark thing against a dark ground keeps its shape
    priority = imp
    if focus_mask is not None:
        priority = np.where(_pool_focus(focus_mask, w, h), 1, imp)
    hold = (S["keep_edges"] * priority)[..., None]
    if has_viv:
        hold = np.maximum(hold, viv[..., None])
    both = both + (np.concatenate([col, v2[..., None]], -1) - both) * hold
    col, v3 = both[..., :3], both[..., 3]

    # 4b. form inside the masses: the merging above flattens a lit mass to one value. Its
    #     slow turn from light to dark is given back (not its texture), in the lights only,
    #     so the value masses below cut it into a few bands instead of one flat shape.
    turn = _bilateral(np.clip(v2, 0, 1), v2[..., None], FM["scale"] * fl, FM["edge"])[..., 0]
    lw = FM["keep"] * _ss((v3 - FM["from"]) / max(FM["to"] - FM["from"], 1e-3))
    #     (form.gain > 1 spreads the turn about the mass's own mean, so the bands it is cut
    #     into are further apart than the strokes can blend)
    if FM.get("gain", 1.0) != 1.0:
        mean_ = _bilateral(np.clip(v2, 0, 1), turn[..., None], FM.get("gain_scale", 12.0) * fl, FM["edge"])[..., 0]
        turn = mean_ + FM["gain"] * (turn - mean_)
    v3 = np.clip(v3 + lw * (turn - v3), 0, 1)

    # 5. a few value masses (more of them in the lights than in the darks)
    lv = np.asarray(V["masses"], np.float64)
    j = np.clip(np.searchsorted(lv, v3) - 1, 0, len(lv) - 2)
    a, b = lv[j], lv[j + 1]
    t = np.clip((v3 - a) / (b - a), -0.5, 1.5)
    #    (the bands are firmer in the lights, where a form turns, than in the darks and the
    #    half-tones, where a slow gradient should stay a gradient: mass_softness_light)
    soft = V["mass_softness"] + (V.get("mass_softness_light", V["mass_softness"]) - V["mass_softness"]) \
        * _ss((v3 - FM["from"]) / max(FM["to"] - FM["from"], 1e-3))
    kk = np.maximum(4.0 / np.maximum(soft, 0.05) - 4.0, 1e-3)
    ts = 0.5 + 0.5 * np.tanh((t - 0.5) * kk) / np.tanh(0.5 * kk)
    ts = np.where((t < 0) | (t > 1), t, ts)
    v4 = np.clip(a + (b - a) * ts, 0, 1).astype(np.float32)

    # 5b. the surround's own surface: the broad mottle of the source (a concrete floor, a
    #     frosted glass, a worn desk), which the simplifying above removed, is put back as
    #     value shapes a brush can state -- away from the subject only
    tex_e = np.zeros_like(v4)
    if BG.get("texture", 0.0) > 0:
        ta = BG.get("texture_scale", 1.5) * fl
        bp = _blur(vr, ta) - _blur(vr, 4.0 * ta)
        bp = bp * (1.0 - imp)
        if darken is not None:
            bp = bp * (1.0 - _resize(darken, w, h))
        v4 = np.clip(v4 + BG["texture"] * bp * (v4 / np.maximum(_blur(vr, 4.0 * ta), 0.02)).clip(0, 1.2), 0, 1).astype(np.float32)
        tex_e = np.sqrt(_blur(bp * bp, 4.0 * ta)) / (_blur(vr, 4.0 * ta) + 0.10)

    # 5a'. a vivid thing keeps its own values (round 12): a lit coloured bottle is a dark body, a
    #      bright glow and a brighter highlight, and opening its darks or pushing it toward
    #      her value habit makes all three one orange
    if has_viv:
        v4 = (v4 + VV.get("own_values", 1.0) * viv * (v_own - v4)).astype(np.float32)

    # 5a". the ground a vivid passage lies on (round 12): a light surface under or beside
    #      it (a sheet of paper under scattered coloured beads). It is the passage's setting, so it
    #      is drawn as a surface: its slow turn from light to shade is spread about its mean,
    #      and where it ends against the dark the edge is lit on the inside and cut darker on
    #      the outside (Painter.cut_edges then states that edge in long strokes).
    sheet, sheet_ang = None, 0.0
    GR = VV.get("ground") if (VV and has_viv) else None
    if GR:
        lm_ = _blur(v_own, fl) > GR["light"]
        lb_, n_ = ndi.label(lm_)
        near_ = ndi.maximum_filter(viv, size=2 * int(2 * fl) + 1, mode="nearest") > 0.3
        ids_ = np.unique(lb_[near_ & lm_])
        cand_ = ndi.binary_fill_holes(np.isin(lb_, ids_[ids_ > 0]))
        if float(cand_.mean()) >= GR["min_share"]:
            sheet = cand_
            ws_ = sheet.astype(np.float32)
            q_ = 1.0 - viv
            # the turn
            sc_ = GR["turn_scale"] * fl
            slow_ = _blur(v4 * ws_, sc_) / (_blur(ws_, sc_) + 1e-3)
            v4 = v4 + (GR["turn"] - 1.0) * (slow_ - float(v4[sheet].mean())) * ws_ * q_
            # the edge: only where the surface ends against something clearly darker
            gy_, gx_ = np.gradient(_blur(v_own, 0.5 * fl))
            sharp_ = _ss((ndi.maximum_filter(np.hypot(gx_, gy_) * fl, size=2 * int(1.5 * fl) + 1) - 0.06) / 0.08)
            ew_ = GR["edge_width"] * fl
            d_in, d_out = ndi.distance_transform_edt(sheet), ndi.distance_transform_edt(~sheet)
            v4 = v4 + GR["edge_lift"] * np.exp(-(d_in / ew_) ** 2) * ws_ * sharp_ * q_
            v4 = v4 * (1.0 - GR["edge_cut"] * np.exp(-(d_out / ew_) ** 2) * (1.0 - ws_) * sharp_ * q_)
            v4 = np.clip(v4, 0, 1).astype(np.float32)
            # its long edges give the direction it is brushed in
            my_, mx_ = np.gradient(_blur(ws_, fl))
            bd_ = (sheet ^ ndi.binary_erosion(sheet)) & (sharp_ > 0.5)
            if bd_.any():
                ta_ = (np.degrees(np.arctan2(mx_[bd_], -my_[bd_])) % 180.0)
                hist_ = np.bincount((ta_ / 5.0).astype(int) % 36, minlength=36).astype(float)
                hist_ = hist_ + 0.5 * (np.roll(hist_, 1) + np.roll(hist_, -1))
                sheet_ang = float(np.deg2rad(5.0 * int(np.argmax(hist_)) + 2.5))

    # 5c. near-white is kept for the brightest cores: only the lightest `share` of the
    #     picture may come within `headroom` of her top value
    WR = V.get("white_reserve")
    if WR:
        top_, capw = float(lv[-1]), float(lv[-1]) - WR["headroom"]
        thr_ = float(np.percentile(v, 100.0 * (1.0 - WR["share"])))
        over_ = v4 > capw
        rk_ = np.clip((v - thr_) / max(float(v.max()) - thr_, 1e-3), 0, 1)
        v4r_ = np.where(over_, capw + (np.minimum(v4, top_) - capw) * _ss(rk_), v4).astype(np.float32)
        #   (a vivid thing keeps its own highlights)
        v4 = (v4r_ + viv * (v4 - v4r_)).astype(np.float32) if has_viv else v4r_

    # 6. colour: her saturation policy, warm shadows, lamplight -- applied only as far as
    #    `pull` says, so each subject keeps its own key. The shifts toward lamplight and
    #    toward umber are pigment mixes (spectral, wgm_mix), not RGB lerps.
    #    Away from the subject the pull is weaker still (background.own_key): the surround
    #    keeps the source's own temperature, so a cool grey floor stays cool.
    pull = C["pull"] * (1.0 - own * (1.0 - imp))
    if has_viv:                                    # a vivid thing keeps its own colour entire
        pull = pull * (1.0 - viv)
    dark = 1.0 - _ss((v4 - 0.08) / 0.30)
    lum = np.maximum(_luma(col), 1e-3)
    sat = 1.0 - pull * (1.0 - C["saturation"] * (1.0 - (1.0 - C["shadow_saturation"]) * dark))
    c0 = np.clip(lum[..., None] * (1.0 + (col / lum[..., None] - 1.0) * sat[..., None]), 0, 1)
    c0 = c0 * (0.5 / np.maximum(_luma(c0), 1e-3))[..., None]          # hue at a middle value
    c0 = c0 / np.maximum(c0.max(-1, keepdims=True), 1.0)
    c1 = wgm_mix(c0, np.asarray(C["lamp"], np.float64), pull * C["warmth"])
    um = np.asarray(prof["pigments"].get("burnt umber", [0.2, 0.12, 0.075]), np.float64)
    c2 = wgm_mix(c1, um / um.max() * 0.8, pull * C["shadow_to_umber"] * dark)
    rel = c2 / np.maximum(_luma(c2), 1e-3)[..., None]
    study = np.clip(v4[..., None] * rel, 0, 1)
    # a colour that clips cannot keep its value: let it go toward white instead
    over = np.clip(_luma(study) - v4, None, 0)
    study = np.clip(study - over[..., None], 0, 1)

    # 6b. light sources: bloom the cores into the study in linear light, tint the halo in
    #     pigment space, and keep near-white for the cores alone
    top = float(lv[-1])
    cap = top - LS["headroom"]
    halo = np.zeros((h, w), np.float32)
    halo_col = np.asarray(C["lamp"], np.float32)
    body = study
    if lights:
        vs0 = _luma(study)
        study = study * np.minimum(1.0, cap / np.maximum(vs0, 1e-3))[..., None]   # reserve the whites
        lin = srgb_to_lin(study)
        cc = np.mean([c for _, _, c in lights], 0)
        halo_col = wgm_mix(cc / max(cc.max(), 1e-3), np.asarray(LS["tint"], np.float64), LS["tint_share"])
        hl = srgb_to_lin(halo_col)
        for m_, rad, _ in lights:
            mf = m_.astype(np.float32)
            for mult, wgt in zip(LS["radii"], LS["weights"]):
                g = _blur(mf, mult * rad)
                halo += wgt * g / max(float(g.max()), 1e-6)
        halo = np.clip(halo / max(sum(LS["weights"]), 1e-6), 0, 1)
        lin = lin + LS["bloom"] * halo[..., None] * hl
        study = lin_to_srgb(np.clip(lin, 0, 1)).astype(np.float32)
        vs1 = _luma(study)
        study = study * np.minimum(1.0, cap / np.maximum(vs1, 1e-3))[..., None]
        body = study.copy()
        # the core itself: lifted so that its lightest part is her top value (what is in
        # it keeps its own shapes: a lamp's slit, a flame's base)
        vc = _luma(raw)
        lift_ = top / max(float(vc[core].max()), 1e-3)
        study = np.where(core[..., None], np.clip(raw * lift_, 0, 1), study).astype(np.float32)
    # the study is brought into the gamut of her piles, but only part of the way onto the
    # piles themselves (colour.study_piles): each stroke takes a pile when it is laid, and a
    # study already cut into piles turns every slow gradient into steps that the strokes
    # then stop at (round 11: the patchy surrounds)
    sp = float(C.get("study_piles", 1.0))
    snap_ = lambda a_: (a_ + sp * (palette.map_image(a_) - a_)).astype(np.float32)
    study, body = snap_(study), (snap_(body) if lights else None)
    if body is None:
        body = study

    # 7. finish = stroke density (Im2Oil): gradient magnitude of the study, blurred and
    #    normalised to [density_min, 1], raised where the subject is; the lights add a
    #    little. Quiet darks get none.
    #    (the gradient is taken before the values were cut into masses, so the steps
    #    between the bands of a soft glow do not count as drawing)
    vs = _luma(body)
    sob = np.hypot(ndi.sobel(_blur(v3, 0.35 * fl), 0), ndi.sobel(_blur(v3, 0.35 * fl), 1))
    near = F.get("edge_reach", 2.5) * fl
    #    (relative contrast, as for importance: an edge between two darks draws as well)
    if F.get("dark_contrast"):
        sob = sob / (_blur(v3, 0.5 * near) + F["dark_contrast"])
    dens = _blur(ndi.uniform_filter(sob, size=max(int(near), 1), mode="nearest"), 0.4 * near)
    dens = np.clip(dens / max(float(np.percentile(dens, F["density_percentile"])), 1e-4), 0, 1)
    light = _ss((vs - F["light_from"]) / (F["light_to"] - F["light_from"]))
    dens = np.maximum(dens, F["light_share"] * light)
    dens = F["density_min"] * light + (1 - F["density_min"] * light) * dens
    #    a textured surround gets enough attention for the middle brushes to state it
    if BG.get("texture", 0.0) > 0:
        dens = np.maximum(dens, BG.get("texture_finish", 0.25) * np.clip(tex_e / BG.get("texture_full", 0.06), 0, 1))
    finish = np.clip(dens * (1.0 + S["boost"] * priority), 0, 1) * (F["outside_pool"] + (1 - F["outside_pool"]) * pool)

    if has_viv:
        finish, priority = np.maximum(finish, viv), np.maximum(priority, viv)

    # 8. the highlights of a vivid thing (round 12): small, much lighter than the body they sit
    #    on and bleached of its colour (a specular is the colour of the light). Each is
    #    handed to the painter as a path, a width and a colour, to be stated last in one touch.
    specs = []
    if has_viv and VV.get("speculars", 0) > 0:
        r_ = max(int(round(VV["spec_scale"] * fl)), 1)
        fp_ = np.hypot(*np.mgrid[-r_:r_ + 1, -r_:r_ + 1]) <= r_ + 0.3
        th_ = vr - ndi.grey_opening(vr, footprint=fp_, mode="nearest")
        sat_ = _hsv(raw)[1]
        body_ = ndi.grey_closing(sat_, footprint=fp_, mode="nearest")
        sp_ = (th_ > VV["spec_contrast"]) & (body_ - sat_ > VV["spec_bleach"]) & (viv > 0.3) & (vr > VV["spec_value"])
        lb_, n_ = ndi.label(sp_, structure=np.ones((3, 3)))
        for i_, sl_ in enumerate(ndi.find_objects(lb_)):
            ys_, xs_ = np.nonzero(lb_[sl_] == i_ + 1)
            if len(ys_) < VV.get("spec_area", 0.0) * fl * fl or len(ys_) < 3:
                continue
            ys_, xs_ = ys_ + sl_[0].start, xs_ + sl_[1].start
            q_ = np.stack([xs_, ys_], 1).astype(np.float64)
            c_ = q_.mean(0)
            ev_, evec_ = np.linalg.eigh(np.cov((q_ - c_).T) + 1e-6 * np.eye(2))
            ax_ = evec_[:, 1]
            t_ = (q_ - c_) @ ax_
            ln_ = float(t_.max() - t_.min()) + 1.0
            nb_ = max(int(np.ceil(ln_ / max(0.5 * fl, 1.0))), 1)
            bi_ = np.minimum(((t_ - t_.min()) / ln_ * nb_).astype(int), nb_ - 1)
            path_ = np.array([q_[bi_ == b_].mean(0) for b_ in range(nb_) if (bi_ == b_).any()])
            if len(path_) < 2:
                path_ = np.array([c_ - 0.5 * ln_ * ax_, c_ + 0.5 * ln_ * ax_])
            else:                                   # run to the ends of the highlight, not its last centroid
                path_ = np.vstack([path_[0] - 0.25 * fl * ax_, path_, path_[-1] + 0.25 * fl * ax_])
            specs.append(dict(path=(path_ + 0.5) / k, width=float(len(ys_) / ln_) / k, colour=raw[ys_, xs_].mean(0),
                              strength=float(th_[ys_, xs_].mean() * np.sqrt(len(ys_)))))
        specs = sorted(specs, key=lambda d_: -d_["strength"])[:int(VV["speculars"])]

    up = lambda a_: np.clip(_resize(a_.astype(np.float32), W, H), 0, 1)
    # the picture's key: the colour of its darks (what the ground, the lay-in and the glaze
    # are tuned to when the surround keeps its own key)
    vb_ = _luma(body)
    dk_ = vb_ <= np.percentile(vb_, 45)
    key = body[dk_].mean(0)
    study, body, finish, pool, imp, halo = up(study), up(body), up(finish), up(pool), up(priority), up(halo)
    viv = up(viv) if has_viv else None
    sheet = up(_blur(sheet.astype(np.float32), 0.5 * fl)) if sheet is not None else None
    core = _resize(core.astype(np.float32), W, H) > 0.5
    if focus_mask is not None:
        finish[focus_mask] = imp[focus_mask] = 1
    if quiet is not None:
        finish = finish * (1.0 - quiet)
        imp = imp * (1.0 - quiet)
        # in a reserved area the study itself is flattened to its big shapes
        for im_ in (study, body):
            im_ += (_blur(im_, 3.0 * floor) - im_) * quiet[..., None]
    return dict(study=study, body=body, value=_luma(body), finish=finish, importance=imp, pool=pool,
                core=core, halo=halo, halo_colour=tuple(float(x) for x in halo_col), n_lights=len(lights),
                unit=unit, floor=floor, key=key, vivid=viv, speculars=specs, discord=disc, hues=hues,
                sheet=sheet, sheet_angle=sheet_ang)


# ----------------------------------------------------------------------------- direction
def direction_field(lum, sigma, habit, follow, rng, wander=0.0, cell=4.0, hold=0.012):
    """Stroke direction (radians) at every pixel: the edge tangent flow of the study
    (along its isophotes, smoothed so that a form's contour and the bands inside it agree),
    spreading out from the contours into the flat areas, and the painter's habitual
    direction where the study has no structure at all."""
    H, W = lum.shape
    k = min(1.0, 1.0 / max(cell, 1.0))
    w, h = max(int(W * k), 8), max(int(H * k), 8)
    tx, ty, mag = edge_tangent_flow(_resize(_blur(lum, 0.5 / k), w, h), radius=4, iters=3)
    c2, s2 = tx * tx - ty * ty, 2 * tx * ty                 # double-angle form of the tangent
    sg = max(sigma * k, 0.5)
    wt = _blur(mag, sg)
    ex, ey = _blur(mag * c2, sg) / (wt + 1e-9), _blur(mag * s2, sg) / (wt + 1e-9)
    s = _ss(wt / max(float(np.percentile(wt, 97)), 1e-6) * 2.5) * np.hypot(ex, ey) * follow
    n = np.hypot(ex, ey) + 1e-9
    ex, ey = ex / n, ey / n
    hb = habit + (wander * smooth_field(h, w, 0.25 * np.sqrt(w * h), rng) if wander > 0 else 0.0)
    far = 3.0 * sg
    # (`hold`: how strongly her habit holds against a weak, far-off contour. Low, and every
    # slow gradient steers the brush: a vignette is painted as rings round its centre.)
    num_x = _blur(s * ex, far) + hold * np.cos(2 * hb)
    num_y = _blur(s * ey, far) + hold * np.sin(2 * hb)
    vx = s * ex + (1 - s) * num_x / (np.hypot(num_x, num_y) + 1e-9)
    vy = s * ey + (1 - s) * num_y / (np.hypot(num_x, num_y) + 1e-9)
    # (resized as a double-angle vector, so directions 0 and pi do not average to pi/2)
    return (0.5 * np.arctan2(_resize(vy.astype(np.float32), W, H), _resize(vx.astype(np.float32), W, H))).astype(np.float32)


# ----------------------------------------------------------------------------- painting
class Painter:
    def __init__(self, st, prof, palette, seed, src=None, trace_dir=None):
        self.st, self.prof, self.pal, self.src = st, prof, palette, src
        self.trace_dir = trace_dir     # if set, the flat colour of the canvas is saved after every stage
        # `study` is what is painted before the lights go on (no emitting cores in it)
        self.study, self.finish, self.value = st["body"], st["finish"], st["value"]
        self.imp, self.core = st["importance"], st["core"]
        self.unit, self.floor = st["unit"], st["floor"]
        self.H, self.W = self.study.shape[:2]
        self.rng = np.random.default_rng(seed + 7)
        # inside the subject the smallest brush may be a little smaller (profile: subject.floor)
        self.sub_floor = float(prof["subject"]["floor"])
        self.c = Canvas(self.W, self.H, ground=tuple(prof["ground"]), seed=seed,
                        weave=prof["weave"] * self.unit, min_brush=self.floor * self.sub_floor)
        self.c.press_smooth = float(prof["surface"].get("press_smooth", 0.0)) * self.unit
        self.c.press_gate = float(prof["surface"].get("press_gate", 30.0))
        self.budget = int(prof["stroke_budget"])
        self.habit = np.deg2rad(prof["habit_angle"])
        self.log = []
        self._fields = {}
        # what the edge-stopped walks read: hue, saturation and value of the study
        self.hue, self.sat, self.val = _hsv(_blur(self.study, 0.2 * self.floor))
        self.n_stopped = self.n_walked = 0
        F = prof["finish"]
        # how lit a place is (0 in the darks): lost edges and slack tolerance are for the darks
        self.lit = _ss((_blur(self.value, self.floor) - F["light_from"]) / (F["light_to"] - F["light_from"])) \
            if F.get("lit_strict", True) else np.zeros_like(self.value)
        # colour error counts for more in the darks (a dark thing on a dark ground is a small
        # error in numbers and a whole object to the eye)
        de = float(F.get("dark_error", 1.0))
        # a vivid passage (round 12): its own map, the extra tubes, and the small sable
        self.viv = st.get("vivid")
        self.has_viv = self.viv is not None
        VV = prof.get("vivid") or {}
        self.pal_viv = Palette(prof, VV.get("tubes")) if self.has_viv and VV.get("tubes") else palette
        self.fs = 1.0                  # the smallest brush, as a share of the subject's (the sable: < 1)
        self.clean = 1.0               # share of the usual pickup and of the usual double loading
        self.sable = None              # handling overrides while the sable is in her hand
        self.err_w = (1.0 + (de - 1.0) * (1.0 - _ss(_blur(self.value, self.floor) / F.get("dark_error_below", 0.35)))).astype(np.float32)

    # -- bookkeeping
    def stage(self, name, t0, n0, **extra):
        self.log.append(dict(stage=name, strokes=self.c.n_strokes - n0, seconds=round(time.time() - t0, 2), **extra))
        if self.trace_dir:
            os.makedirs(self.trace_dir, exist_ok=True)
            Image.fromarray((lin_to_srgb(self.c.rgb) * 255 + 0.5).astype(np.uint8)).save(
                os.path.join(self.trace_dir, f"{len(self.log):02d}_{name.replace(' ', '_')}.png"))

    def field(self, w):
        key = int(round(w))
        if key not in self._fields:
            self._fields[key] = direction_field(
                self.value, max(0.6 * w, 2.0), self.habit, self.prof["follow"], self.rng,
                np.deg2rad(self.prof["habit_wander"]), cell=max(0.5 * self.floor, 1.0),
                hold=float(self.prof.get("habit_hold", 0.012)))
            sh = self.st.get("sheet")
            if sh is not None:                         # the ground under a vivid passage is brushed
                GR = self.prof["vivid"]["ground"]      # along its own long edges, away from things on it
                wg = GR["follow"] * sh * (1.0 - self.imp) * (1.0 - self.viv)
                th, a = self._fields[key], self.st["sheet_angle"]
                self._fields[key] = (0.5 * np.arctan2((1 - wg) * np.sin(2 * th) + wg * np.sin(2 * a),
                                                      (1 - wg) * np.cos(2 * th) + wg * np.cos(2 * a))).astype(np.float32)
            authored = self.st.get("authored_flow")
            if authored is not None:
                selected, form = authored
                self._fields[key][selected] = form[selected]
        return self._fields[key]

    def handling(self, v):
        """Stroke keyword arguments for paint of value v."""
        hd = self.prof["handling"]
        t = float(_ss((v - hd["dark_at"]) / (hd["light_at"] - hd["dark_at"])))
        kw = {k: (1 - t) * hd["dark"][k] + t * hd["light"][k] for k in hd["dark"]}
        kw["load"] *= 1.0 + hd["load_jitter"] * float(self.rng.normal())
        return kw

    def brush_colour(self, rgb, kw):
        """Choose the pile for a wanted colour and, often, a second pile beside it."""
        i = int(self.pal.snap(rgb, k=2, rng=self.rng)[0])
        self.pal.used[i] += 1
        if self.rng.random() < self.prof["colour"]["broken"] * self.clean:
            j = self.pal.neighbour(i, self.rng)
            kw["color2"] = tuple(self.pal.rgb[j])
            kw["mix2"] = float(self.rng.uniform(0.2, 0.5))
        return tuple(self.pal.rgb[i])

    def fill_density(self, mask, width, length, n_max):
        """Density for Canvas.fill so that a mask is covered in about n_max strokes at most."""
        lmean = 0.5 * (length[0] + length[1]) * width
        n1 = mask.sum() / (0.6 * width * 0.75 * lmean)
        return float(np.clip(n_max / max(n1, 1.0), 0.05, 2.0))

    # -- one stroke: where it runs, how wide it is, what is on the brush
    def plan_stroke(self, x0, y0, w, theta, tgt, cur, allowed, length, min_frac=0.0, with_core=False):
        """Plan one stroke from the anchor (x0, y0).

        Edge-stopped walk (Im2Oil): from the anchor the stroke is walked both ways along
        the flow, and across it, and each walk stops where the study's hue or value has
        moved further from the anchor's than the profile allows. So a stroke ends at the
        edge of the form it is on, and is no wider than that form (down to the smallest
        brush). In unattended places the thresholds are slacker and edges are run across.

        Footprint colour (primitive): the paint on the brush is the mean, over the pixels
        the stroke will cover, of the colour that would bring the canvas to the study at
        the paint's opacity, c = mean(canvas + (study - canvas) / alpha). Pixels of a
        light source are left out of the mean.
        Returns (points, colour, width)."""
        rng, E = self.rng, self.prof["edges"]
        H, W = self.H, self.W
        hue, sat, val = self.hue, self.sat, self.val
        xi, yi = int(np.clip(x0, 0, W - 1)), int(np.clip(y0, 0, H - 1))
        h0, s0, v0 = float(hue[yi, xi]), float(sat[yi, xi]), float(val[yi, xi])
        # (edges are lost in the unattended DARKS; in a lit mass the bands of a turning form
        # are kept apart whatever the attention)
        slack = 1.0 + E["lost_slack"] * (1.0 - float(self.finish[yi, xi])) * (1.0 - float(self.lit[yi, xi]))
        sv, sh = E["stop_value"] * slack * (1.0 + E["stop_value_rel"] * v0), E["stop_hue"] * slack

        def same(xj, yj):
            vj = float(val[yj, xj])
            if abs(vj - v0) > sv:
                return False
            if s0 > 0.15 and float(sat[yj, xj]) > 0.15 and min(v0, vj) > 0.10:
                dh = abs(float(hue[yj, xj]) - h0)
                if min(dh, 360.0 - dh) > sh:
                    return False
            return True

        th = float(theta[yi, xi])
        # across the flow: how wide is the form here?
        px, py = -np.sin(th), np.cos(th)
        da = max(w / 10.0, 1.0)
        ext = []
        for sgn in (1.0, -1.0):
            kx = 0
            while (kx + 1) * da <= 0.5 * w:
                xj, yj = int(round(x0 + sgn * px * (kx + 1) * da)), int(round(y0 + sgn * py * (kx + 1) * da))
                if xj < 0 or xj >= W or yj < 0 or yj >= H:
                    kx = int(0.5 * w / da)                 # the canvas edge is not a form edge
                    break
                if not same(xj, yj):
                    break
                kx += 1
            ext.append(kx * da)
        # the smallest brush here: the profile's floor, a little lower inside the subject
        w_floor = self.floor * (1.0 - (1.0 - self.sub_floor) * float(self.imp[yi, xi])) * self.fs
        w_eff = float(np.clip((ext[0] + ext[1] + da) * E["width_fit"], max(w_floor, min_frac * w), max(w, w_floor)))
        if w_eff < w:                                      # sit the mark in the middle of the form
            sh_ = 0.5 * (ext[0] - ext[1])
            x0, y0 = x0 + px * sh_, y0 + py * sh_
        step = 0.75 * w_eff
        nmin = max(int(np.ceil(length[0] / 0.75)), 1)
        nmax = max(int(np.ceil(length[1] / 0.75)), nmin + 1)
        n_len = int(rng.integers(nmin, nmax + 1))
        n_fwd = int(round(n_len * rng.uniform(0.35, 0.65)))
        col0 = tgt[yi, xi]
        halves, done = [], 0
        for sgn, n_half in ((1.0, n_fwd), (-1.0, n_len - n_fwd)):
            x, y = float(x0), float(y0)
            dx, dy = np.cos(th) * sgn, np.sin(th) * sgn
            pts = []
            for i in range(1, n_half + 1):
                x, y = x + dx * step, y + dy * step
                xj, yj = int(round(x)), int(round(y))
                if xj < 0 or xj >= W or yj < 0 or yj >= H:
                    pts.append((x, y))
                    break
                self.n_walked += 1
                if not same(xj, yj):                       # a found edge: stop at it
                    self.n_stopped += 1
                    break
                r_ = tgt[yj, xj]
                if done + i >= nmin and (float(np.abs(r_ - cur[yj, xj]).sum()) < float(np.abs(r_ - col0).sum())
                                         or not allowed[yj, xj]):
                    break
                pts.append((x, y))
                t2 = float(theta[yj, xj])
                ex, ey = np.cos(t2), np.sin(t2)
                if ex * dx + ey * dy < 0:
                    ex, ey = -ex, -ey
                fc = self.prof["turn"]
                dx, dy = fc * ex + (1 - fc) * dx, fc * ey + (1 - fc) * dy
                n_ = np.hypot(dx, dy) + 1e-9
                dx, dy = dx / n_, dy / n_
            done += len(pts)
            halves.append(pts)
        P = halves[1][::-1] + [(float(x0), float(y0))] + halves[0]
        if len(P) < 3:                                     # a touch: one brush-width of travel
            d = 0.55 * w_eff
            P = [(x0 - np.cos(th) * d, y0 - np.sin(th) * d)] + P + [(x0 + np.cos(th) * d, y0 + np.sin(th) * d)] \
                if len(P) == 1 else P
        P = np.array(P, np.float64)
        # footprint colour
        tx_, ty_ = np.gradient(P[:, 0]), np.gradient(P[:, 1])
        n_ = np.hypot(tx_, ty_) + 1e-9
        o = np.array([-0.4, -0.2, 0.0, 0.2, 0.4]) * w_eff
        fx = np.clip(np.rint(P[:, 0, None] - ty_[:, None] / n_[:, None] * o).astype(int), 0, W - 1).ravel()
        fy = np.clip(np.rint(P[:, 1, None] + tx_[:, None] / n_[:, None] * o).astype(int), 0, H - 1).ravel()
        if not with_core:
            ok = ~self.core[fy, fx]
            if ok.any():
                fx, fy = fx[ok], fy[ok]
        al = self.prof["colour"]["footprint_alpha"]
        cu = cur[fy, fx].astype(np.float64)
        col = np.clip((cu + (tgt[fy, fx] - cu) / al).mean(0), 0, 1)
        return P, col, w_eff

    def lay(self, plans, shape):
        """Lay planned strokes, darks before lights (with some disorder: she does not work
        by numbers). Stroke ends: the load runs out along the mark (ink depletion: it fades,
        and the tooth breaks it) while the taper is kept short, so it does not thin to a
        scratch."""
        c, rng, prof = self.c, self.rng, self.prof
        if not plans:
            return
        SE = prof["stroke_ends"]
        vals = np.array([float(p[1] @ LUMA) for p in plans])
        order = np.argsort(vals + 0.12 * rng.random(len(vals)))
        wj = prof["handling"]["width_jitter"]
        for j in order:
            P_, col, w_eff = plans[j]
            kw = self.handling(vals[j])
            kw["reach"] *= SE["reach"]
            kw["pickup"] *= self.clean
            if self.sable:
                kw.update(self.sable)
            colour = self.brush_colour(col, kw)
            c.stroke(P_, max(w_eff * (1 + wj * (rng.random() * 2 - 1)), self.floor * self.sub_floor * self.fs), colour,
                     shape=shape, taper=tuple(SE["taper"]), **kw)

    # -- one Hertzmann layer
    def layer(self, name, width, n_max, threshold, min_finish=0.0, length=(2, 7), shape="flat",
              target=None, mask=None, force=None, f_sigma=0.35, f_grid=1.0, offset=0.0, min_frac=None,
              with_core=False):
        """Blur the study to this brush's scale, find the brush-sized cells where the canvas
        is still further from it than the painter tolerates, and lay one stroke from the
        worst point of each (the maximum of the blurred error in the cell), most-wrong and
        most-attended cells first. `offset` shifts the grid by that fraction of a cell
        (the final half-offset pass: what fell on the seams of the earlier grids)."""
        c, rng, prof = self.c, self.rng, self.prof
        H, W = self.H, self.W
        t0, n0 = time.time(), c.n_strokes
        w = max(width * self.unit, self.floor)
        tgt = self.study if target is None else target
        ref = _blur(tgt, f_sigma * w)
        cur = lin_to_srgb(c.rgb).astype(np.float32)
        D = np.sqrt(((cur - ref) ** 2).sum(-1)) * self.err_w
        allowed = self.finish >= min_finish
        if mask is not None:
            allowed = allowed & mask
        if not with_core:
            allowed = allowed & ~self.core
        tol = threshold * (1.0 + prof["finish"]["tolerance"] * (1.0 - self.finish) * (1.0 - self.lit))
        g = max(int(round(f_grid * w)), 2)
        o_ = int(round(offset * g))
        ny, nx = (H - o_) // g, (W - o_) // g
        if ny < 1 or nx < 1 or n_max < 1:
            self.stage(name, t0, n0, width=round(w, 1))
            return 0

        def cells(a):
            return a[o_:o_ + ny * g, o_:o_ + nx * g].reshape(ny, g, nx, g).transpose(0, 2, 1, 3).reshape(ny, nx, g * g)

        Dc, Ac, Tc = cells(D * allowed), cells(allowed.astype(np.float32)), cells(tol)
        Sc = cells(_blur(D * allowed, 0.3 * w))        # seed in the middle of what is wrong, not on its edge
        err = Dc.sum(-1) / np.maximum(Ac.sum(-1), 1.0)
        want = (err > Tc.mean(-1)) & (Ac.mean(-1) > 0.35)
        if force is not None:
            want = want | (cells(force.astype(np.float32)).mean(-1) > 0.5) & (Ac.mean(-1) > 0.35)
        cy, cx = np.nonzero(want)
        if len(cy) == 0:
            self.stage(name, t0, n0, width=round(w, 1), cells=0)
            return 0
        # density: where the study is busy and the subject is, the budget goes first
        dens = cells(self.finish).mean(-1)[cy, cx]
        pri = err[cy, cx] / Tc.mean(-1)[cy, cx] * (0.5 + dens) * (1 + 0.3 * rng.random(len(cy)))
        keep = np.argsort(-pri)[:int(n_max)]
        cy, cx = cy[keep], cx[keep]
        am = Sc[cy, cx].argmax(-1)
        sy, sx = o_ + cy * g + am // g, o_ + cx * g + am % g
        theta = self.field(w)
        if min_frac is None:                               # a big brush stays big; the small ones fit the form
            min_frac = 0.6 if w > 2.2 * self.floor else 0.0
        plans = [self.plan_stroke(float(sx[j]), float(sy[j]), w, theta, tgt, cur, allowed, length,
                                  min_frac=min_frac, with_core=with_core) for j in range(len(sx))]
        self.lay(plans, shape)
        self.stage(name, t0, n0, width=round(w, 1), cells=int(want.sum()))
        return len(plans)

    # -- residual-max placement
    def detail(self, name, width, n_max, threshold, min_finish=0.0, length=(1.5, 5), shape="filbert",
               mask=None, rounds=2):
        """Fine pass placed by the residual (Stylized Neural Painting's rule without the
        network): each stroke starts at the current maximum of a blurred error map,
        weighted by attention; the map is cleared under the planned stroke and the next
        maximum is taken. The error is measured afresh for each round."""
        c, prof = self.c, self.prof
        H, W = self.H, self.W
        t0, n0 = time.time(), c.n_strokes
        w = max(width * self.unit, self.floor * (1.0 if self.fs == 1.0 else self.sub_floor * self.fs))
        theta = self.field(w)
        allowed = (self.finish >= min_finish) & ~self.core
        if mask is not None:
            allowed = allowed & mask
        yy, xx = np.mgrid[0:H, 0:W]
        placed = 0
        for r in range(rounds):
            n_r = int(n_max) // rounds
            cur = lin_to_srgb(c.rgb).astype(np.float32)
            D = np.sqrt(((cur - _blur(self.study, 0.3 * w)) ** 2).sum(-1)) * self.err_w
            Eb = _blur(D * allowed, 0.45 * w) * (0.4 + 0.6 * self.finish) * (0.6 + 0.4 * self.imp)
            plans = []
            while len(plans) < n_r:
                i = int(np.argmax(Eb))
                y, x = divmod(i, W)
                if Eb[y, x] < threshold * 0.5:
                    break
                P_, col, w_eff = self.plan_stroke(float(x), float(y), w, theta, self.study, cur, allowed, length)
                plans.append((P_, col, w_eff))
                rad = 0.9 * w_eff
                for qx, qy in np.vstack([P_, [[x, y]]]):
                    x0_, x1_ = int(max(qx - rad, 0)), int(min(qx + rad + 1, W))
                    y0_, y1_ = int(max(qy - rad, 0)), int(min(qy + rad + 1, H))
                    if x1_ > x0_ and y1_ > y0_:
                        Eb[y0_:y1_, x0_:x1_] = 0.0
            self.lay(plans, shape)
            placed += len(plans)
        self.stage(name, t0, n0, width=round(w, 1), placed=placed)
        return placed

    # -- the light sources, last
    def light_sources(self):
        """The light in the air is rubbed on last as a thin scumble that only lifts what is
        under it toward the light's colour (emitted light is added, so no mud where a warm
        halo meets a dark underpainting); then the core itself, loaded, the only near-white
        in the picture."""
        st, c, prof = self.st, self.c, self.prof
        LS = prof["light_sources"]
        t0, n0 = time.time(), c.n_strokes
        if st["n_lights"] and self.core.any():
            halo = st["halo"]
            w = LS["scumble_width"] * self.unit
            m = halo > LS["scumble_from"]
            n_pass = int(LS["scumble_passes"])
            if m.any() and n_pass > 0:
                per = LS["scumble_share"] * self.budget / n_pass
                # log-domain accumulation (p5.brush): n passes of a add up to the wanted lift
                a_tot = np.clip(LS["scumble"] * halo, 0, 0.9)
                a_one = (1.0 - (1.0 - a_tot) ** (1.0 / n_pass)).astype(np.float32)
                for k in range(n_pass):
                    with c.marks(f"halo_{k}", int(per)):
                        c.glow(m, st["halo_colour"], w, self.field(w) + (k * 0.9), strength=a_one * 1.4,
                               density=self.fill_density(m, w, (2, 5), per), angle_jitter=0.8)
            self.stage("halo scumble", t0, n0, width=round(w, 1))
            t0, n0 = time.time(), c.n_strokes
            near = ndi.binary_dilation(self.core, iterations=max(int(0.6 * self.floor), 1))
            keep_study, keep_hsv = self.study, (self.hue, self.sat, self.val)
            self.study = st["study"]
            self.hue, self.sat, self.val = _hsv(_blur(self.study, 0.2 * self.floor))
            self.layer("light cores", prof["brush_floor"], int(LS["core_strokes"]), 0.03, length=tuple(LS.get("core_length", (0.8, 2.5))),
                       shape="filbert", mask=near, force=self.core, with_core=True, f_sigma=0.15, f_grid=0.7)
            self.study, (self.hue, self.sat, self.val) = keep_study, keep_hsv
            self.stage("light cores (all)", t0, n0)

    # -- a vivid passage: the small sable, clean colour, and its highlights (round 12)
    def vivid_pass(self):
        """Where the study has a vivid passage, the drawing is restated once more with a
        brush smaller than any she uses elsewhere, each mark placed where the picture is
        still most wrong; the paint is taken clean from the pile (little pickup, seldom
        double-loaded) and the extra tubes of profile "vivid" are on the table."""
        VV = self.prof.get("vivid")
        if not VV or not self.has_viv:
            return
        c = self.c
        c.dry(VV["dry"])
        keep = (self.pal, self.fs, self.clean, c.min_brush, self.sable)
        self.pal, self.fs, self.clean, self.sable = self.pal_viv, VV["brush"], VV["clean"], VV.get("handling")
        c.min_brush = self.floor * self.sub_floor * self.fs
        if VV.get("blend", 0) > 0:                     # first the passage is married: glass and gel are smooth
            t0, n0 = time.time(), c.n_strokes
            m = self.viv > 0.5
            w = VV["blend_width"] * self.unit
            pal, rng, study = self.pal, self.rng, self.study

            def col(x, y):
                xi = np.clip(np.rint(x).astype(int), 0, self.W - 1)
                yi = np.clip(np.rint(y).astype(int), 0, self.H - 1)
                return pal.rgb[pal.snap(study[yi, xi])]
            with c.marks("vivid_blend", int(VV["blend"] * self.budget)):
                c.soften(m, col, w, self.field(w), length=(1.5, 3.5),
                         density=self.fill_density(m, w, (1.5, 3.5), VV["blend"] * self.budget), angle_jitter=0.2, curl=0.2)
            self.stage("vivid blend", t0, n0, width=round(w, 1))
        self.detail("vivid passage", VV["width"], int(VV["share"] * self.budget), VV["threshold"],
                    length=tuple(VV["length"]), shape="filbert", mask=self.viv > 0.3, rounds=int(VV["rounds"]))
        if VV.get("rigger"):                           # its rims and contours, drawn freely
            self.rigger(dict(self.prof["rigger"], **VV["rigger"]), mask=self.viv > 0.3, name="vivid lines")
        self.pal, self.fs, self.clean, c.min_brush, self.sable = keep

    def cut_edges(self):
        """The ground under a vivid passage ends in a clean edge: each straight run of its
        boundary against the dark is stated in two long strokes laid side by side, the dark
        outside first and then the lit edge inside it."""
        GR = (self.prof.get("vivid") or {}).get("ground")
        sh = self.st.get("sheet")
        if not GR or sh is None:
            return
        c, rng = self.c, self.rng
        t0, n0 = time.time(), c.n_strokes
        H, W, fl = self.H, self.W, self.floor
        m = _blur(sh, 0.5 * fl)
        gy, gx = np.gradient(m)
        gn = np.hypot(gx, gy) + 1e-9
        w = GR["edge_brush"] * self.unit
        step = 4.0

        def at(a, x, y):
            return float(a[int(np.clip(round(y), 0, H - 1)), int(np.clip(round(x), 0, W - 1))])

        def normal(x, y):                              # pointing out of the sheet
            return -at(gx, x, y) / at(gn, x, y), -at(gy, x, y) / at(gn, x, y)

        def valid(x, y):
            if x < 3 or y < 3 or x > W - 4 or y > H - 4 or at(self.viv, x, y) > 0.3:
                return False
            nx, ny = normal(x, y)
            return at(self.value, x - nx * fl, y - ny * fl) - at(self.value, x + nx * fl, y + ny * fl) > GR["contrast"]

        bd = (m > 0.5) ^ ndi.binary_erosion(m > 0.5)
        ys, xs = np.nonzero(bd)
        seen = np.zeros((H, W), bool)
        paths = []
        for j in rng.permutation(len(ys)):
            x0, y0 = float(xs[j]), float(ys[j])
            if seen[int(y0), int(x0)] or not valid(x0, y0):
                continue
            nx, ny = normal(x0, y0)
            tx0, ty0 = -ny, nx
            halves = []
            for sgn in (1.0, -1.0):
                x, y, tx, ty = x0, y0, tx0 * sgn, ty0 * sgn
                pts = []
                while len(pts) * step < 0.5 * GR["length"][1] * fl:
                    x, y = x + tx * step, y + ty * step
                    nx, ny = normal(x, y)
                    d = (at(m, x, y) - 0.5) / at(gn, x, y)         # back onto the contour
                    x, y = x + nx * np.clip(d, -step, step), y + ny * np.clip(d, -step, step)
                    if not valid(x, y) or seen[int(np.clip(round(y), 0, H - 1)), int(np.clip(round(x), 0, W - 1))]:
                        break
                    ex, ey = -ny, nx
                    if ex * tx + ey * ty < 0:
                        ex, ey = -ex, -ey
                    if ex * tx0 * sgn + ey * ty0 * sgn < np.cos(np.deg2rad(GR["corner"])):   # a corner: stop
                        break
                    tx, ty = ex, ey
                    pts.append((x, y))
                halves.append(pts)
            P = np.array(halves[1][::-1] + [(x0, y0)] + halves[0])
            xi, yi = np.clip(np.rint(P[:, 0]).astype(int), 0, W - 1), np.clip(np.rint(P[:, 1]).astype(int), 0, H - 1)
            blot = np.zeros((H, W), bool)
            blot[yi, xi] = True
            seen |= ndi.binary_dilation(blot, iterations=int(max(fl, 3)))
            if (len(P) - 1) * step >= GR["length"][0] * fl:
                paths.append(P)
        for side in (1.0, -1.0):                       # the dark outside first, then the lit edge
            for P in paths:
                N = np.array([normal(x, y) for x, y in P])
                Q = ndi.gaussian_filter1d(P + side * 0.5 * w * N, 2.0, axis=0, mode="nearest")
                xi, yi = np.clip(np.rint(Q[:, 0]).astype(int), 0, W - 1), np.clip(np.rint(Q[:, 1]).astype(int), 0, H - 1)
                col = self.study[yi, xi].mean(0)
                kw = self.handling(float(col @ LUMA))
                kw["reach"] = 60
                colour = self.brush_colour(col, kw)
                c.stroke(Q[::3] if len(Q) > 8 else Q, w, colour, shape="flat", taper=(0.3, 0.5), **kw)
        self.stage("cut edges", t0, n0, width=round(w, 1), edges=len(paths))

    def speculars(self):
        """The highlights of a vivid thing, last of all: one loaded touch each, of the light's
        colour, along the highlight and no wider than it."""
        VV = self.prof.get("vivid")
        specs = self.st.get("speculars") or []
        if not VV or not specs:
            return
        c = self.c
        t0, n0 = time.time(), c.n_strokes
        white = np.asarray(self.prof["pigments"][self.prof["white"]], np.float64)
        for sp in specs:
            col = np.clip(np.asarray(sp["colour"], np.float64), 0, 1)
            col = np.clip(wgm_mix(col, white, VV["spec_white"]).astype(np.float64), 0, 1)
            i = int(self.pal_viv.snap(col)[0])
            wd = max(sp["width"], VV["spec_min"] * self.floor)
            P = np.asarray(sp["path"], np.float64)
            c.stroke(P, wd, tuple(self.pal_viv.rgb[i]), load=1.3, pressure=1.0, pickup=0.05, thin=0.0, shape="round",
                     fine=True, splay=0.0, ridge=0.6, reach=40, dryness=-0.6, tooth=0.2, taper=(0.8, 1.0),
                     smooth=1.0 * wd)
        self.stage("speculars", t0, n0, n=len(specs))

    # -- the rigger: the few lines she allows herself
    def rigger(self, R=None, mask=None, name="rigger"):
        """Things thinner than the smallest brush (a wire rim, a page edge) cannot be
        painted with it. The few most important of them are stated as single lines with
        the rigger: long, smooth, broken once or twice, and no more than the profile allows.
        The source is read here only to find where such a line runs."""
        R = R or self.prof.get("rigger")
        if not R or R["lines"] < 1 or self.src is None:
            return
        c, rng = self.c, self.rng
        t0, n0 = time.time(), c.n_strokes
        H, W = self.H, self.W
        s = max(self.floor * R["scale"], 1.0)
        L = _luma(self.src)
        Lxx = ndi.gaussian_filter(L, s, order=(0, 2), mode="nearest")
        Lyy = ndi.gaussian_filter(L, s, order=(2, 0), mode="nearest")
        Lxy = ndi.gaussian_filter(L, s, order=(1, 1), mode="nearest")
        mean, dev = 0.5 * (Lxx + Lyy), np.sqrt((0.5 * (Lxx - Lyy)) ** 2 + Lxy ** 2)
        l1, l2 = mean + dev, mean - dev
        darkline = l1 > -l2                                    # a dark line on light, or the reverse
        phi = 0.5 * np.arctan2(2 * Lxy, Lxx - Lyy)             # across a dark line
        along = np.where(darkline, phi + np.pi / 2, phi)
        attn = (0.25 + 0.75 * self.st["pool"]) * (self.finish > 0.15)
        if self.st.get("quiet") is not None:
            attn = attn * (1.0 - self.st["quiet"])
        if mask is not None:
            attn = attn * mask
        score = np.maximum(l1, -l2) * s * s * attn
        if R.get("dark_contrast"):                             # relative contrast: thin things in the dark count
            score = score * (0.5 + R["dark_contrast"]) / (_blur(L, 2.0 * s) + R["dark_contrast"])
        score[:2], score[-2:], score[:, :2], score[:, -2:] = 0, 0, 0, 0
        w = max(R["width"] * self.unit, 1.5)
        lmin, lmax = R["length"][0] * self.floor, R["length"][1] * self.floor
        step = 2.0
        n_done = 0
        cur = _luma(lin_to_srgb(c.rgb).astype(np.float32))
        for _ in range(int(R["lines"]) * 6):
            if n_done >= R["lines"]:
                break
            y0, x0 = np.unravel_index(int(np.argmax(score)), score.shape)
            top = float(score[y0, x0])
            if top < R["min_strength"]:
                break
            dl = bool(darkline[y0, x0])
            halves = []
            for sgn in (1.0, -1.0):
                x, y = float(x0), float(y0)
                th = float(along[y0, x0])
                dx, dy = np.cos(th) * sgn, np.sin(th) * sgn
                pts = []
                while len(pts) * step < lmax / 2:
                    x, y = x + dx * step, y + dy * step
                    xi, yi = int(round(x)), int(round(y))
                    if xi < 1 or xi >= W - 1 or yi < 1 or yi >= H - 1:
                        break
                    if score[yi, xi] < 0.35 * top or bool(darkline[yi, xi]) != dl:
                        break
                    pts.append((x, y))
                    th = float(along[yi, xi])
                    ex, ey = np.cos(th), np.sin(th)
                    if ex * dx + ey * dy < 0:
                        ex, ey = -ex, -ey
                    dx, dy = 0.5 * ex + 0.5 * dx, 0.5 * ey + 0.5 * dy
                    n_ = np.hypot(dx, dy) + 1e-9
                    dx, dy = dx / n_, dy / n_
                halves.append(pts)
            path = np.array(halves[1][::-1] + [(float(x0), float(y0))] + halves[0])
            # whatever happens, this place is not looked at again
            xi = np.clip(np.rint(path[:, 0]).astype(int), 0, W - 1)
            yi = np.clip(np.rint(path[:, 1]).astype(int), 0, H - 1)
            blot = np.zeros((H, W), bool)
            blot[yi, xi] = True
            score[ndi.binary_dilation(blot, iterations=int(max(1.2 * self.floor, 3)))] = 0
            if (len(path) - 1) * step < lmin:
                continue
            base = self.study[yi, xi].mean(0)
            want = base * R["dark"] if dl else np.clip(base * R["light"] + 0.03, 0, 1)
            # a line the paint already states is not drawn again
            if abs(float(cur[yi, xi].mean()) - float(want @ LUMA)) < R["min_contrast"]:
                continue
            kw = dict(load=1.2, pressure=1.0, pickup=0.15 if not dl else 0.3, thin=0.2 if dl else 0.05,
                      shape="round", fine=True, splay=0.0, ridge=0.4, reach=40, dryness=-0.6, tooth=0.25,
                      taper=(1.5, 3.0), smooth=1.5 * w)
            col = self.brush_colour(want, kw)
            kw.pop("color2", None)
            kw.pop("mix2", None)
            c.found(path[::3] if len(path) > 8 else path, w, col, pieces=int(rng.integers(1, 3)), gap=0.05,
                    jitter=0.25 * w, **kw)
            n_done += 1
        self.stage(name, t0, n0, width=round(w, 1), lines=n_done)

    # -- the whole picture, in her order
    def paint(self):
        c, prof, rng = self.c, self.prof, self.rng
        u, B = self.unit, self.budget
        study, value, finish = self.study, self.value, self.finish
        pal = self.pal

        def piles(img_or_fn):
            """Colour source for Canvas.fill: the study's colour at a stroke, as a pile."""
            def f(x, y):
                xi = np.clip(np.rint(x).astype(int), 0, self.W - 1)
                yi = np.clip(np.rint(y).astype(int), 0, self.H - 1)
                idx = pal.snap(img_or_fn[yi, xi], k=2, rng=rng)
                np.add.at(pal.used, idx, 1)
                return pal.rgb[idx]
            return f

        # 1. toned ground, scrubbed thin
        t0, n0 = time.time(), c.n_strokes
        # (the tone is hers, turned toward the picture's own key as far as background.own_key says)
        BG = prof.get("background", {})
        own = float(BG.get("own_key", 0.0)) * float(BG.get("ground_share", 1.0))
        key = np.asarray(self.st["key"], np.float64)
        imp_c = np.asarray(prof["imprimatura"], np.float64)
        key_c = np.clip(key * (float(imp_c @ LUMA) / max(float(key @ LUMA), 1e-3)), 0, 1)
        tone = wgm_mix(imp_c, key_c, own)
        c.tone_ground(tuple(float(x) for x in tone), passes=int(prof["ground_passes"]))
        self.stage("ground", t0, n0)
        n_ground = c.n_strokes

        # 2. the darks laid in transparently, as large joined shapes
        L = prof["lay_in"]
        t0, n0 = time.time(), c.n_strokes
        w = L["width"] * u
        big = _blur(study, L.get("blur", 0.6) * w)
        m_dark = _blur((value < L["below"]).astype(np.float32), 0.4 * w) > 0.4
        if m_dark.any():
            with c.marks("lay_in", int(L["share"] * B)):
                c.fill(m_dark, piles(big), w, self.field(w), length=tuple(L["length"]),
                       density=self.fill_density(m_dark, w, L["length"], L["share"] * B),
                       thin=L["thin"], load=(0.7, 0.95), pickup=0.6, color_jitter=0.03, angle_jitter=0.25,
                       curl=0.4, ridge=0.2, dryness=-0.25, reach=10, overshoot=0.8, order="dark_first")
        self.stage("dark lay-in", t0, n0, width=round(w, 1))

        # 3. the big masses, wet into wet, each stroke put down and left: big brush to small
        for ly in prof["layers"]:
            if ly.get("dry", 0) > 0:                       # the paint under the small brushes has set a little
                c.dry(ly["dry"])
            self.layer(ly["name"], ly["width"], int(ly["share"] * B), ly["threshold"],
                       min_finish=ly["min_finish"], length=ly["length"], shape=ly.get("shape", "flat"))

        # 4. edges are lost wherever two darks meet: a nearly empty brush dragged across
        E = prof["lost_edges"]
        t0, n0 = time.time(), c.n_strokes
        w = E["width"] * u
        cur = _luma(lin_to_srgb(c.rgb).astype(np.float32))
        gy, gx = np.gradient(_blur(cur, 0.3 * w))
        gm = np.hypot(gx, gy) * w
        m_lost = (finish < E["max_finish"]) & (gm > 0.03) & (_blur(value, 0.5 * w) < prof["lay_in"]["below"] * 1.3)
        m_lost = ndi.binary_dilation(m_lost, iterations=max(int(0.3 * w), 1))
        if m_lost.any():
            with c.marks("lost_edges", int(E["share"] * B)):
                c.soften(m_lost, piles(study), w, np.arctan2(gy, gx), length=(1.5, 3.5),
                         density=self.fill_density(m_lost, w, (1.5, 3.5), E["share"] * B),
                         angle_jitter=0.3, curl=0.4)
        self.stage("lost edges", t0, n0, width=round(w, 1))

        # 5. the lights last, thicker than everything under them
        Lg = prof["lights"]
        m_light = _blur((value > Lg["above"]).astype(np.float32), 0.5 * self.floor) > 0.5
        if self.has_viv:                               # a vivid passage gets its lights from the sable
            m_light = m_light & ~(self.viv > 0.3)
        if m_light.any():
            widths = sorted(Lg["widths"], reverse=True)
            # mixed a little lighter than seen: toward white as a pigment mix (not an RGB
            # multiply), and never into the near-white kept for a light source
            lifted = wgm_mix(study, np.asarray(prof["pigments"][prof["white"]], np.float64),
                             np.full(value.shape, Lg["lift"] - 1.0))
            WR = prof["values"].get("white_reserve")
            if self.st["n_lights"] or WR:
                # near-white stays where the study put it: the lift may not take a light past
                # the cap unless the study itself is past it
                capv = prof["values"]["masses"][-1] - (WR["headroom"] if WR else prof["light_sources"]["headroom"])
                capv = np.maximum(capv, value)
                lifted = lifted * np.minimum(1.0, capv / np.maximum(_luma(lifted), 1e-3))[..., None]
            for k, wl in enumerate(widths):
                self.layer(f"lights {k + 1}", wl, int(Lg["share"] * B / len(widths)), Lg["threshold"],
                           min_finish=Lg["min_finish"][min(k, len(Lg["min_finish"]) - 1)], length=Lg["length"],
                           shape="filbert", target=lifted, mask=m_light)

        # 5b. the drawing restated: darks that the lights and the big brushes ran over
        #     ... placed where the picture is still most wrong (residual-max), then one last
        #     pass of the smallest brush on a grid shifted by half a cell, for what fell on
        #     the seams of the earlier grids
        R = prof.get("restate")
        if R:
            self.detail("drawing restated", R["width"], int(R["share"] * B), R["threshold"],
                        min_finish=R["min_finish"], length=R["length"], shape="filbert")
        HO = prof.get("half_offset")
        if HO:
            self.layer("half-offset detail", HO["width"], int(HO["share"] * B), HO["threshold"],
                       min_finish=HO["min_finish"], length=HO["length"], shape="filbert", offset=0.5)

        self.cut_edges()

        # 6. one warm transparent glaze to join the shadows
        G = prof["glaze"]
        t0, n0 = time.time(), c.n_strokes
        if G["strength"] > 0 and G["share"] > 0:
            c.dry(0.5)
            w = G["width"] * u
            # (only the unattended darks: a glaze over the subject browns its colour)
            m_gl = _blur(((value < G["below"]) & (finish < G["max_finish"])).astype(np.float32), 0.5 * w) > 0.5
            if m_gl.any():
                with c.marks("glaze", int(G["share"] * B)):
                    gcol = np.asarray(G["colour"], np.float64)
                    kcol = np.clip(key / max(float(key.max()), 1e-3) * float(gcol.max()), 0, 1)
                    gcol = gcol + (kcol - gcol) * float(BG.get("own_key", 0.0))
                    c.glaze(m_gl, tuple(float(x) for x in gcol), w, self.field(w), strength=G["strength"],
                            density=self.fill_density(m_gl, w, (3, 6), G["share"] * B), overshoot=0.6)
        self.stage("glaze", t0, n0)

        # 7. a handful of loaded accents, and then she stops
        A = prof["accents"]
        t0, n0 = time.time(), c.n_strokes
        w = max(A["width"] * u, self.floor)
        sm = _blur(value, 0.5 * w)
        theta = self.field(w)
        sep = int(max(4 * w, 3))

        def peaks(score, n):
            mx = ndi.maximum_filter(score, size=sep, mode="nearest")
            ys, xs = np.nonzero((score == mx) & (score > 0))
            o = np.argsort(-score[ys, xs])[:n]
            return xs[o], ys[o]

        hi = np.where(finish > 0.5, sm - float(np.quantile(sm, 0.9)), 0.0)
        if self.has_viv:                               # a vivid passage gets its own highlights, later
            hi = np.where(self.viv > 0.3, 0.0, hi)
        for x, y in zip(*peaks(hi, int(A["lights"]))):
            kw = self.handling(1.0)
            kw.update(load=1.3, pickup=0.05, ridge=1.0)
            col = self.brush_colour(wgm_mix(study[y, x], np.asarray(prof["pigments"][prof["white"]]), 0.22), kw)
            c.dab(x, y, w * 1.15, col, angle=float(theta[y, x]), length=1.7, shape="filbert", **kw)
        lo = np.where((finish > 0.45) & (ndi.maximum_filter(sm, size=sep) > 0.35), 0.22 - sm, 0.0)
        if self.has_viv:
            lo = np.where(self.viv > 0.3, 0.0, lo)
        for x, y in zip(*peaks(lo, int(A["darks"]))):
            kw = self.handling(0.0)
            kw.update(load=1.0, thin=0.1, pickup=0.2)
            col = self.brush_colour(study[y, x] * 0.5, kw)
            th = float(theta[y, x])
            d = 2.2 * w
            c.stroke([(x - d * np.cos(th), y - d * np.sin(th)), (x + d * np.cos(th), y + d * np.sin(th))],
                     w, col, shape="filbert", **kw)
        self.stage("accents", t0, n0, width=round(w, 1))

        self.rigger()
        self.vivid_pass()
        self.light_sources()
        self.speculars()
        c.relax(prof["surface"]["relax"])
        self.n_ground = n_ground
        return c


# ----------------------------------------------------------------------------- entry point
def paint_from_image(src_path, profile, out_path, size=(800, 1200), seed=1, masks=None, study_path=None,
                     trace_dir=None):
    """Paint the image at `src_path` the way the painter in `profile` would.

    src_path    any image Pillow can open
    profile     profile name ('oil_photo'), path to a profile .json, or a profile dict
    out_path    where the painting is written (PNG)
    size        (W, H) of the canvas; the source is centre-cropped to that aspect.
                None = the source's own aspect at about 800x1200 worth of pixels
    seed        random seed (same seed, same painting)
    masks       optional list of reserved regions, see build_mask()
    study_path  optional: also write the painter's study (her interpretation of the
                source before any paint goes down) for inspection
    Returns a dict of timings, stroke counts per stage and value statistics."""
    t_all = time.time()
    prof = load_profile(profile)
    src = load_source(src_path, size)
    H0, W0 = src.shape[:2]
    # she paints on a canvas `supersample` times larger each way than the picture asked for
    # (brushes and all scale with it), and it is photographed down: no mark is ever one pixel
    ss = float(prof["surface"].get("supersample", 1.0))
    if ss > 1.0:
        src = load_source(src_path, (int(round(W0 * ss)), int(round(H0 * ss))))
    return _paint_source(src, prof, out_path, (W0, H0), seed,
                         os.path.basename(src_path), t_all, masks=masks,
                         study_path=study_path, trace_dir=trace_dir)


def _paint_source(src, prof, out_path, output_size, seed, source, started, *,
                  masks=None, study_path=None, trace_dir=None, focus_mask=None,
                  authored_flow=None, output_format=None):
    W0, H0 = output_size
    H, W = src.shape[:2]
    pal = Palette(prof)
    quiet, darken = build_mask(masks, W, H) if masks else (None, None)
    t0 = time.time()
    st = interpret(src, prof, pal, quiet, darken, focus_mask=focus_mask)
    t_interp = time.time() - t0
    if study_path:
        for a_, sfx in ((st["study"], ""), (st["finish"], "_finish"), (st["importance"], "_importance")):
            Image.fromarray((a_ * 255 + 0.5).astype(np.uint8)).resize((W0, H0), Image.LANCZOS).save(
                re.sub(r"(\.\w+)$", sfx + r"\1", study_path))
    st["quiet"] = quiet
    if authored_flow is not None:
        st["authored_flow"] = authored_flow
    p = Painter(st, prof, pal, seed, src, trace_dir=trace_dir)
    c = p.paint()
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    sf = prof["surface"]
    im = Image.fromarray(c.render(gloss=sf["gloss"], grain_relief=sf["grain_relief"]))
    if (W, H) != (W0, H0):
        im = im.resize((W0, H0), Image.LANCZOS)
    im.save(out_path, format=output_format)
    val = np.asarray(Image.open(out_path).convert("L"), float) / 255.0
    used = np.argsort(-pal.used)[:8]
    fy, fx = np.unravel_index(int(np.argmax(_blur(st["finish"] * st["pool"], 4 * st["floor"]))), (H, W))
    fy, fx = int(fy * H0 / H), int(fx * W0 / W)
    return dict(
        source=source, out=out_path, profile=prof["name"], size=[W0, H0], painted_size=[W, H], seed=seed,
        seconds=round(time.time() - started, 1), interpret_seconds=round(t_interp, 1),
        strokes=int(c.n_strokes), strokes_after_ground=int(c.n_strokes - p.n_ground),
        stroke_budget=p.budget, min_brush_px=round(st["floor"], 1), stages=p.log,
        refused={k: v["refused"] for k, v in c.budgets.items()},
        piles_available=len(pal.rgb), piles_used=int((pal.used > 0).sum()),
        top_piles=[pal.describe(int(i)) for i in used if pal.used[i] > 0],
        dark_pct=round(100 * float((val < 0.25).mean()), 1), light_pct=round(100 * float((val > 0.6).mean()), 1),
        mean_value=round(float(val.mean()), 3), focus=[int(fx), int(fy)],
        lights=int(st["n_lights"]), discord=round(float(st["discord"]), 3), hues=st["hues"],
        vivid_pct=round(100 * float((st["vivid"] > 0.3).mean()), 1) if st["vivid"] is not None else 0.0,
        speculars=len(st["speculars"]), ground_pct=round(100 * float((st["sheet"] > 0.5).mean()), 1) if st["sheet"] is not None else 0.0,
        walk_steps=int(p.n_walked), walk_edge_stops=int(p.n_stopped),
        mean_rgb=[round(float(x), 3) for x in (np.asarray(Image.open(out_path).convert("RGB"), float) / 255).mean((0, 1))])


if __name__ == "__main__":
    a = sys.argv[1:]
    opt = {}
    for flag in ("--seed", "--study", "--trace"):
        if flag in a:
            i = a.index(flag)
            opt[flag] = a[i + 1]
            del a[i:i + 2]
    if len(a) < 3:
        sys.exit(__doc__)
    size = (int(a[3]), int(a[4])) if len(a) >= 5 else None
    s = paint_from_image(a[0], a[1], a[2], size=size, seed=int(opt.get("--seed", 1)), study_path=opt.get("--study"),
                         trace_dir=opt.get("--trace"))
    print(json.dumps(s, indent=1))

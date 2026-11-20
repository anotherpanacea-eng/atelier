"""linework.py -- a line and print medium beside the oil engine.

Two hands, chosen by the profile's "medium":
  pen     pen contour, directional hatching, diluted ink wash, red chalk (render_pen)
  burin   burin engraving: swelling lines, cross-hatching, stipple, plate tone,
          platemark and embossing, leader lines with blank figure labels (render_burin)
(The renderers are named after the two invented artists of the atelier who first used them.)

Photo-to-line, in the same spirit as photopaint.py: the source gives drawing and values
only. It is read into a *study* (simplified values, a figure mask, contour chains, a form
flow); every mark on the sheet is then a rendered stroke. No source pixel is copied.

Usage: py -3.12 -m atelier.kit.mediums.linework source.png profile out.png [WxH] [seed]
       (direction for a particular sheet -- red marks, leader lines -- is passed to
        draw_from_image() as `direction`)

Sizes in profiles are pixels on an 800-wide sheet and scale with the sheet width.
Pure numpy / Pillow / scipy. photopaint.py and engine.py are imported, never modified.
"""
import os
import sys
import json
import time
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

from atelier.kit.mediums.pen_svg import PenPaths, svg_destination
from atelier.kit.mediums.photopaint import load_profile, load_source, edge_tangent_flow, _ss, _luma, _blur

HERE = os.path.dirname(os.path.abspath(__file__))
REF_W = 800.0
F4 = np.float32


# ----------------------------------------------------------------------------- noise
def noise(shape, sigma, rng):
    """Smooth noise with zero mean and unit deviation; sigma in pixels."""
    H, W = shape
    k = max(1, int(sigma // 3))
    h, w = H // k + 2, W // k + 2
    a = ndi.gaussian_filter(rng.standard_normal((h, w)).astype(F4), sigma / k, mode="wrap")
    if k > 1:
        a = np.asarray(Image.fromarray(a).resize((w * k, h * k), Image.BICUBIC))
    a = a[:H, :W]
    return (a - a.mean()) / (a.std() + 1e-9)


def up(a, W, H):
    return np.asarray(Image.fromarray(np.asarray(a, F4)).resize((W, H), Image.BICUBIC))


# ----------------------------------------------------------------------------- paper
def make_paper(W, H, p, rng, s):
    """Paper colour (H,W,3) and height (H,W, about 0..1): tooth at two scales, slow
    mottling, fibres, optional laid lines. s = sheet width / 800."""
    tooth = 0.65 * noise((H, W), p["tooth"] * s, rng) + 0.35 * noise((H, W), p["tooth"] * s * 3.2, rng)
    cloud = noise((H, W), 90 * s, rng)
    fib = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(fib)
    for _ in range(int(p["fibres"] * W * H / 1e6)):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        a = rng.uniform(0, np.pi)
        L = rng.uniform(8, 34) * s
        b = a + rng.normal(0, 0.5)
        pts = [(x, y), (x + L * np.cos(a), y + L * np.sin(a)),
               (x + L * np.cos(a) + L * np.cos(b), y + L * np.sin(a) + L * np.sin(b))]
        d.line(pts, fill=int(rng.uniform(60, 255)), width=1)
    fib = ndi.gaussian_filter(np.asarray(fib, F4) / 255.0, 0.55 * s)
    sign = np.where(noise((H, W), 25 * s, rng) > 0.3, -1.0, 1.0)       # some fibres are pale
    height = 0.5 + 0.17 * tooth + 0.10 * fib
    laid = 0.0
    if p.get("laid", 0) > 0:
        xx = np.arange(W, dtype=F4)[None, :] + 1.5 * s * noise((H, W), 60 * s, rng)
        laid = p["laid"] * (np.cos(2 * np.pi * xx / (4.6 * s)) * 0.6
                            + 1.6 * np.exp(-((xx % (118 * s)) - 59 * s) ** 2 / (2 * (1.3 * s) ** 2)))
        height = height + 0.5 * laid
    gy, gx = np.gradient(ndi.gaussian_filter(height, 0.6))
    shade = 1.0 + p["relief"] * (-(gx + gy)) * 6.0 + 0.012 * cloud - 0.045 * fib * sign - 0.02 * laid
    col = np.asarray(p["color"], F4)[None, None, :] * shade[..., None]
    # foxing-warm drift: the sheet is not one colour
    col = col * (1.0 + np.asarray([0.006, 0.0, -0.012], F4) * noise((H, W), 160 * s, rng)[..., None])
    return np.clip(col, 0, 1).astype(F4), np.clip(height, 0, 1).astype(F4)


# ----------------------------------------------------------------------------- stroke layer
class Layer:
    """A coverage layer drawn supersampled with Pillow and reduced to the sheet."""

    def __init__(self, W, H, ss=3):
        self.W, self.H, self.ss = W, H, ss
        self.im = Image.new("L", (W * ss, H * ss), 0)
        self.d = ImageDraw.Draw(self.im)
        self.n = 0

    def stroke(self, x, y, w, v=255):
        """Ribbon through (x, y) (sheet px) with full width w (array) and ink value v."""
        x, y, w = np.asarray(x, float), np.asarray(y, float), np.asarray(w, float)
        n = len(x)
        if n < 2:
            return
        ss = self.ss
        tx, ty = np.gradient(x), np.gradient(y)
        nn = np.hypot(tx, ty) + 1e-9
        nx, ny = -ty / nn, tx / nn
        hw = np.maximum(w * 0.5 * ss, 0.0)
        lx, ly, rx, ry = x * ss + nx * hw, y * ss + ny * hw, x * ss - nx * hw, y * ss - ny * hw
        step = 10
        v = int(v)
        for i in range(0, n - 1, step):
            j = min(i + step + 1, n)
            poly = list(zip(lx[i:j], ly[i:j])) + list(zip(rx[i:j][::-1], ry[i:j][::-1]))
            self.d.polygon(poly, fill=v)
        self.n += 1

    def dot(self, x, y, r, v=255):
        ss = self.ss
        r = max(r * ss, 0.6)
        self.d.ellipse([x * ss - r, y * ss - r, x * ss + r, y * ss + r], fill=int(v))
        self.n += 1

    def get(self):
        return np.asarray(self.im.reduce(self.ss), F4) / 255.0


class _PenLayer(Layer):
    """A raster layer that also captures the pen's actual stroke centerlines."""

    def __init__(self, W, H, paths, group):
        super().__init__(W, H)
        self.paths = paths
        self.group = group

    def stroke(self, x, y, w, v=255):
        super().stroke(x, y, w, v)
        self.paths.record(self.group, x, y, w, v)


def taper(n, a, b, power=1.0):
    """Pressure envelope 0..1 over n samples: rises over a samples, falls over b."""
    t = np.arange(n, dtype=float)
    e = np.minimum(np.clip((t + 0.5) / max(a, 1e-6), 0, 1), np.clip((n - 0.5 - t) / max(b, 1e-6), 0, 1))
    return e ** power


def resample(x, y, spacing):
    x, y = np.asarray(x, float), np.asarray(y, float)
    d = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
    if d[-1] < spacing:
        return x, y
    t = np.linspace(0, d[-1], max(2, int(d[-1] / spacing) + 1))
    return np.interp(t, d, x), np.interp(t, d, y)


def sample(field, x, y, scale=1.0):
    """Nearest sample of a study field (study px) at sheet coordinates x, y."""
    H, W = field.shape
    xi = np.clip((np.asarray(x) / scale).astype(int), 0, W - 1)
    yi = np.clip((np.asarray(y) / scale).astype(int), 0, H - 1)
    return field[yi, xi]


# ----------------------------------------------------------------------------- contours
def link_chains(edge, min_len=10):
    """Link a thin boolean edge map into ordered pixel chains [(y, x), ...]."""
    e = np.pad(edge, 1).copy()
    nb = [(-1, 0), (0, -1), (0, 1), (1, 0), (-1, -1), (-1, 1), (1, -1), (1, 1)]
    deg = ndi.convolve(e.astype(np.int16), np.ones((3, 3), np.int16), mode="constant") - 1
    ys, xs = np.nonzero(e)
    order = np.argsort(deg[ys, xs], kind="stable")

    def walk(y, x, dy0, dx0):
        path = []
        while True:
            best, bs = None, -9.0
            n0 = np.hypot(dy0, dx0)
            for dy, dx in nb:
                if e[y + dy, x + dx]:
                    sc = 0.0 if n0 == 0 else (dy * dy0 + dx * dx0) / (n0 * np.hypot(dy, dx))
                    if n0 > 0 and sc < -0.2:
                        continue
                    sc += 0.15 * (dy == 0 or dx == 0)
                    if sc > bs:
                        best, bs = (dy, dx), sc
            if best is None:
                return path
            dy, dx = best
            y, x = y + dy, x + dx
            e[y, x] = False
            path.append((y - 1, x - 1))
            dy0, dx0 = 0.6 * dy0 + dy, 0.6 * dx0 + dx

    chains = []
    for i in order:
        y, x = int(ys[i]), int(xs[i])
        if not e[y, x]:
            continue
        e[y, x] = False
        a = walk(y, x, 0.0, 0.0)
        b = walk(y, x, -(a[0][0] + 1 - y), -(a[0][1] + 1 - x)) if a else []
        ch = b[::-1] + [(y - 1, x - 1)] + a
        if len(ch) >= min_len:
            chains.append(np.asarray(ch, float))
    return chains


def canny(img, sigma, lo, hi):
    """Thin edges of img with hysteresis; lo and hi are fractions of the strongest edge."""
    gy, gx = np.gradient(ndi.gaussian_filter(img, sigma))
    mag = np.hypot(gx, gy)
    q = np.round(np.arctan2(gy, gx) / (np.pi / 4)).astype(int) % 4
    keep = np.zeros(mag.shape, bool)
    for k, (dy, dx) in enumerate([(0, 1), (1, 1), (1, 0), (1, -1)]):
        a = np.roll(mag, (-dy, -dx), (0, 1))
        b = np.roll(mag, (dy, dx), (0, 1))
        keep |= (q == k) & (mag >= a) & (mag > b)
    ref = float(np.percentile(mag, 99.9))
    nms = mag * keep
    weak = nms > lo * ref
    lab, _ = ndi.label(weak, structure=np.ones((3, 3)))
    good = np.unique(lab[nms > hi * ref])
    edges = np.isin(lab, good[good > 0])
    edges[:2] = edges[-2:] = False
    edges[:, :2] = edges[:, -2:] = False
    return edges, mag / ref


def smooth_chain(ch, sigma):
    if len(ch) < 5:
        return ch[:, 1].copy(), ch[:, 0].copy()
    return (ndi.gaussian_filter1d(ch[:, 1], sigma, mode="nearest"),
            ndi.gaussian_filter1d(ch[:, 0], sigma, mode="nearest"))


# ----------------------------------------------------------------------------- study
def scene_surfaces(src, ga, sc, log):
    """Round 22. A picture that is a SCENE has no one ground: it has surfaces (a table, a wall, the dark behind), things
    on them, and the light and the shadows that lie over both. Read at the study's size, by three rules:

      regions   the picture is divided where it has a found edge (the gradient of the values over `edge` of its 99.5th
                percentile) or changes colour (`k` clusters of value, weighted `value`, and two opponent chroma;
                k-means from a fixed seed). Pieces under `min_region` of the sheet go to the nearest larger one.
      1 light changes a surface's value, not its colour. Two adjacent regions that have the same chromaticity either
                side of their common boundary (`d` px from it: r, g, b over their sum in linear light, L1 within
                `same`) are ONE surface, whatever their values, unless one is black beside the other (luminance ratio
                under `floor`: a black thing keeps no colour to compare). The edge between them is a line on the
                surface (a groove, a crease, the seam between two fingers), the edge of a shadow, or the edge of a
                pool of light.
      2 ground  a surface that runs off the sheet along at least `border` of the sheet's perimeter (always the one
                with the longest such run) is ground: the table, the wall. Everything else is a thing.
      3 shadow  the parts of a ground surface darker than its largest part by more than `ratio_line` are its cast
                shadows: tone (they are never a body's far side).
    The ground's value under a thing is carried in smoothly from the ground round it. Returns the figure (the things),
    the shadows, and the ground's value field; the numbers go to `log`."""
    H, W = ga.shape
    sm = ndi.gaussian_filter(ndi.median_filter(src.astype(F4), size=(5, 5, 1)), (1.5, 1.5, 0))
    lum = sm.mean(2) + 0.08
    feat = np.stack([ndi.gaussian_filter(ga, 1.5) * sc["value"], (sm[..., 0] - sm[..., 1]) / lum,
                     (sm[..., 0] + sm[..., 1] - 2 * sm[..., 2]) / (2 * lum)], -1).reshape(-1, 3).astype(np.float64)
    rg = np.random.default_rng(int(os.environ.get("LW_SCENE_SEED", 0)))       # (the seed is fixed; the variable is for testing how much hangs on it)
    sub = feat[rg.choice(len(feat), min(20000, len(feat)), replace=False)]
    cen = [sub[0]]
    for _ in range(sc["k"] - 1):                             # (k-means++ from the fixed seed)
        d2 = np.min([((sub - c_) ** 2).sum(1) for c_ in cen], 0)
        cen.append(sub[rg.choice(len(sub), p=d2 / d2.sum())])
    cen = np.array(cen)
    for _ in range(25):
        a_ = ((sub[:, None, :] - cen[None]) ** 2).sum(2).argmin(1)
        cen = np.array([sub[a_ == j].mean(0) if (a_ == j).any() else cen[j] for j in range(len(cen))])
    lab = np.concatenate([((feat[i:i + 200000, None, :] - cen[None]) ** 2).sum(2).argmin(1) for i in range(0, len(feat), 200000)]).reshape(H, W)
    lab = np.stack([ndi.gaussian_filter((lab == j).astype(F4), 2.0) for j in range(len(cen))]).argmax(0)
    gy, gx = np.gradient(ndi.gaussian_filter(ga, 1.5))
    G = np.hypot(gx, gy)
    barrier = G >= sc["edge"] * float(np.percentile(G, 99.5))
    reg = np.zeros((H, W), np.int32)
    n = 0
    for j in range(len(cen)):
        l_, n_ = ndi.label((lab == j) & ~barrier)
        reg[l_ > 0] = l_[l_ > 0] + n
        n += n_
    area = np.bincount(reg.ravel(), minlength=n + 1)
    big = area >= sc["min_region"] * H * W
    big[0] = False
    if not big.any():
        return None
    if (~big[reg]).any():
        iy, ix = ndi.distance_transform_edt(~big[reg], return_distances=False, return_indices=True)
        reg = reg[iy, ix]
    ids, reg = np.unique(reg, return_inverse=True)
    reg = reg.reshape(H, W)
    n = len(ids)
    lin = ndi.median_filter(src.astype(F4), size=(5, 5, 1)).astype(np.float64) ** 2.2
    wY = np.array([0.2126, 0.7152, 0.0722])
    d = int(sc["d"])

    def pairs(reg, n):
        """Common boundaries: {(a, b): [length, colour of a beside it, colour of b beside it, samples]} for a < b; the colours
        are read `d` px either side of the boundary, where that is still the same region."""
        acc = {}
        for ax in (1, 0):
            A, B = (reg[:, :-1], reg[:, 1:]) if ax else (reg[:-1], reg[1:])
            yy, xx = np.nonzero(A != B)
            a_, b_ = A[yy, xx], B[yy, xx]
            ya, xa = (yy, xx - d) if ax else (yy - d, xx)
            yb, xb = (yy, xx + 1 + d) if ax else (yy + 1 + d, xx)
            ok = (ya >= 0) & (xa >= 0) & (yb < H) & (xb < W)
            ok[ok] &= (reg[ya[ok], xa[ok]] == a_[ok]) & (reg[yb[ok], xb[ok]] == b_[ok])
            ca, cb = lin[np.clip(ya, 0, H - 1), np.clip(xa, 0, W - 1)], lin[np.clip(yb, 0, H - 1), np.clip(xb, 0, W - 1)]
            sw = a_ > b_
            lo, hi = np.where(sw, b_, a_), np.where(sw, a_, b_)
            clo, chi = np.where(sw[:, None], cb, ca), np.where(sw[:, None], ca, cb)
            code = lo.astype(np.int64) * n + hi
            u, inv = np.unique(code, return_inverse=True)
            ln = np.bincount(inv)
            ns_ = np.bincount(inv, weights=ok.astype(float))
            sl = np.stack([np.bincount(inv, weights=clo[:, c] * ok) for c in range(3)], 1)
            sh = np.stack([np.bincount(inv, weights=chi[:, c] * ok) for c in range(3)], 1)
            for i_, c_ in enumerate(u.tolist()):
                q = acc.setdefault((c_ // n, c_ % n), [0, np.zeros(3), np.zeros(3), 0.0])
                q[0] += int(ln[i_])
                q[1] += sl[i_]
                q[2] += sh[i_]
                q[3] += float(ns_[i_])
        return acc

    def beside(q, mean, a_, b_):
        """Colours either side of a common boundary (linear rgb), from the samples beside it, else the regions' means."""
        if q[3] >= sc["min_boundary"] / 2.0:
            return q[1] / q[3], q[2] / q[3]
        return mean[a_], mean[b_]

    def compare(ca, cb):
        Ya, Yb = float(ca @ wY), float(cb @ wY)
        return Ya / (Yb + 1e-6), float(np.abs(ca / (ca.sum() + 1e-6) - cb / (cb.sum() + 1e-6)).sum())

    idx = np.arange(n)
    mean = np.stack([ndi.mean(lin[..., c], reg, idx) for c in range(3)], 1)
    rarea = np.bincount(reg.ravel(), minlength=n)
    par = list(range(n))

    def root(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i
    for (a_, b_), q in sorted(pairs(reg, n).items()):
        if q[0] < sc["min_boundary"]:
            continue
        ca, cb = beside(q, mean, a_, b_)
        ratio, dc = compare(ca, cb)
        black = max(float(ca @ wY), float(cb @ wY)) < sc["black"]
        if black or (dc < sc["same"] and sc["floor"] < ratio < 1.0 / sc["floor"]):
            par[root(b_)] = root(a_)
    rt = np.array([root(i) for i in range(n)])
    ids, inv = np.unique(rt, return_inverse=True)
    surf = inv[reg]
    ns = len(ids)
    area = np.bincount(surf.ravel(), minlength=ns)
    contact = (np.bincount(surf[0], minlength=ns) + np.bincount(surf[-1], minlength=ns)
               + np.bincount(surf[:, 0], minlength=ns) + np.bincount(surf[:, -1], minlength=ns)) / (2.0 * (W + H))
    ground = contact >= sc["border"]
    ground[contact.argmax()] = True
    # the cast shadows: the regions of a ground surface darker than its largest region
    Yr = mean @ wY
    shadow_r = np.zeros(n, bool)
    rows = []
    for s_ in np.nonzero(ground)[0]:
        mem = np.nonzero(inv == s_)[0]
        ref = mem[rarea[mem].argmax()]
        for r_ in mem:
            if r_ != ref and Yr[r_] < Yr[ref] / sc["ratio_line"] and Yr[ref] >= sc["black"]:
                shadow_r[r_] = True
                if rarea[r_] >= 0.002 * H * W:
                    cy_, cx_ = ndi.center_of_mass(reg == r_)
                    rows.append({"kind": "darker part of a ground surface (scene): tone", "at": [int(cx_ * 2), int(cy_ * 2)], "area_share": round(float(rarea[r_]) / (H * W), 4),
                                 "value_ratio": round(float(Yr[r_] / (Yr[ref] + 1e-6)), 2), "chroma_apart": round(compare(mean[r_], mean[ref])[1], 3), "taken": True})
    shadow = np.zeros(ns, bool)
    shadow_map = shadow_r[reg]
    fig = ~(ground | shadow)[surf]
    fig = ndi.binary_opening(fig, structure=np.ones((3, 3), bool))
    known = ~fig
    num, den = np.zeros((H, W)), np.zeros((H, W))
    for sg in (8.0, 24.0, 72.0, 216.0):                      # the ground's value under a thing, from the ground round it
        w_ = ndi.gaussian_filter(known.astype(np.float64), sg)
        v_ = ndi.gaussian_filter(np.where(known, ga, 0.0).astype(np.float64), sg)
        take = (den == 0) & (w_ > 0.05)
        num[take], den[take] = v_[take], w_[take]
    fill = np.where(den > 0, num / np.maximum(den, 1e-9), float(np.median(ga[known])) if known.any() else 0.5)
    w_ = ndi.gaussian_filter(known.astype(np.float64), 3.0)
    own = ndi.gaussian_filter(np.where(known, ga, 0.0).astype(np.float64), 3.0) / np.maximum(w_, 1e-6)
    bg = np.where(known, own, fill).astype(F4)
    log.update({"regions": int(n), "surfaces": int(ns), "figure_share": round(float(fig.mean()), 3), "shadow_share": round(float(shadow_map.mean()), 3),
                "ground": [{"area_share": round(float(area[i]) / (H * W), 3), "runs_off_sheet": round(float(contact[i]), 3)} for i in np.nonzero(ground)[0]],
                "things_running_off_sheet": [{"area_share": round(float(area[i]) / (H * W), 3), "runs_off_sheet": round(float(contact[i]), 3)}
                                             for i in np.nonzero(~ground & (contact > 0.02))[0]],
                "shadows": rows})
    eb = np.zeros((H, W), bool)                              # the regions' boundaries (found edges and steps of colour)
    eb[:, :-1] |= reg[:, :-1] != reg[:, 1:]
    eb[:-1] |= reg[:-1] != reg[1:]
    return {"figure": fig, "shadow": shadow_map & ~fig, "ground": bg, "surf": surf, "edges": eb}


class Study:
    """What the artist takes from the source, at 800 px wide: simplified values g (0 dark
    .. 1 light), darkness D, the figure F (the lit forms), contour chains, form flow."""

    def __init__(self, src, P):
        st = P["study"]
        H, W = src.shape[:2]
        self.W, self.H = W, H
        lum = _luma(src)
        ga = np.clip(lum / max(float(np.percentile(lum, st["white_pct"])), 1e-3), 0, 1) ** st["gamma"]
        self.Dabs = (1.0 - ndi.gaussian_filter(ga, 3.0)).astype(F4)        # darkness as photographed
        # the ground: a smooth robust fit (the figure, lit or shadowed, is the outlier)
        k = 8
        gc = ndi.gaussian_filter(ga, 2.0)[::k, ::k]
        h, w = gc.shape
        yy, xx = np.mgrid[0:h, 0:w]
        X, Y = (xx / w * 2 - 1).ravel(), (yy / h * 2 - 1).ravel()
        A = np.stack([X ** i * Y ** j for i in range(6) for j in range(6 - i)], 1)
        z = gc.ravel().astype(float)
        wt = np.ones_like(z)
        for _ in range(12):
            c = np.linalg.lstsq(A * wt[:, None], z * wt, rcond=None)[0]
            r = z - A @ c
            sd = 1.5 * np.median(np.abs(r)) + 1e-3
            wt = np.where(np.abs(r) < 3 * sd, (1 - (r / (3 * sd)) ** 2) ** 2, 0)
        bg = np.asarray(Image.fromarray((A @ c).reshape(h, w).astype(F4)).resize((W, H), Image.BICUBIC))
        self.scene = None
        if st.get("scene"):
            # round 22: a picture of which less than `share` lies at one smooth ground's value is a scene (scene_surfaces)
            sc_ = st["scene"]
            inl = float((np.abs(ndi.gaussian_filter(ga - bg, 2.0)) < sc_["at_ground"]).mean())
            self.scene_log = {"at_one_ground": round(inl, 3), "scene": bool(inl < sc_["share"])}
            if inl < sc_["share"]:
                self.scene = scene_surfaces(src, ga, sc_, self.scene_log)
                if self.scene is not None:
                    bg = self.scene["ground"]
        self.ground = bg
        res = ga - bg
        # values relative to the ground: 0.5 is the ground, lights above, shadows below
        g = np.clip(0.5 + st["gain"] * res, 0, 1)
        if self.scene is not None and self.scene["figure"].any():
            # round 22: in a scene the things' lights and darks are judged against the things' own middle value (the
            # modelling); the tracer still reads each thing against the ground round it
            g = np.clip(0.5 + st["gain"] * (ga - float(np.median(ga[self.scene["figure"]]))), 0, 1)
        self.g_raw = ndi.gaussian_filter(g, 1.0)
        # value simplification: an edge-keeping smooth (median) and a soft posterise
        gs = ndi.median_filter(ndi.gaussian_filter(g, 1.5), size=7)
        n = st["levels"]
        q = gs * n
        self.g = (np.floor(q) + _ss((q - np.floor(q) - 0.5) / st["band_soft"] + 0.5)) / n
        self.g = ndi.gaussian_filter(np.clip(self.g, 0, 1), 1.2).astype(F4)
        self.D = (1.0 - self.g).astype(F4)
        # figure: whatever departs from the ground, grown from its strong parts
        ar = np.abs(ndi.gaussian_filter(res, st["figure_blur"]))
        F = ndi.binary_closing(ar > st["figure_lo"], iterations=st["figure_close"])
        F = ndi.binary_opening(F, iterations=st["figure_open"])
        lab, _ = ndi.label(F)
        good = np.unique(lab[ar > st["figure_hi"]])
        F = np.isin(lab, good[good > 0])
        # ...and filled out with the fainter departures that lie close to it (a palm in
        # half-shadow, a wrist going into the dark) but not with distant mottling
        near = ndi.binary_dilation(F, iterations=st["figure_fill_reach"])
        F = F | ((ar > st["figure_fill_lo"]) & near)
        F = ndi.binary_opening(ndi.binary_closing(F, iterations=4), iterations=st["figure_open"])
        F = ndi.binary_fill_holes(F)
        F = ndi.gaussian_filter(F.astype(F4), st["figure_smooth"]) > 0.5
        lab, n = ndi.label(F)
        if n:
            sizes = ndi.sum(F, lab, range(1, n + 1))
            F = np.isin(lab, 1 + np.nonzero(sizes > st["figure_min_area"])[0])
        if self.scene is not None:
            F = self.scene["figure"]
        self.F = F
        cols = np.arange(W)[None, :]
        any_ = F.any(1)
        lo = np.where(any_, np.argmax(F, 1), W)[:, None]
        hi = np.where(any_, W - 1 - np.argmax(F[:, ::-1], 1), -1)[:, None]
        self.span = ((cols >= lo) & (cols <= hi)).astype(F4)             # the figure and the air between its parts
        self.Fs = ndi.gaussian_filter(F.astype(F4), 1.5)
        # contours seen in the values
        edges, mag = canny(g, st["edge_sigma"], st["edge_lo"], st["edge_hi"])
        self.mag = mag
        self.chains = link_chains(edges, st["chain_min"])
        # the figure's outline (for an artist who closes forms)
        inner = F & ~ndi.binary_erosion(F, structure=ndi.generate_binary_structure(2, 1))
        inner[:1] = inner[-1:] = False
        inner[:, :1] = inner[:, -1:] = False
        self.outline = link_chains(inner, 40)
        # form flow: smoothed edge tangents (structure-tensor average), with a confidence
        tx, ty, m = edge_tangent_flow(self.g_raw, radius=4, iters=2)
        sg = st["flow_sigma"]
        jxx, jxy, jyy = (ndi.gaussian_filter(m * a, sg) for a in (tx * tx, tx * ty, ty * ty))
        self.flow = 0.5 * np.arctan2(2 * jxy, jxx - jyy)
        coh = np.hypot(jxx - jyy, 2 * jxy)
        self.conf = np.clip(coh / (np.percentile(coh[F], 80) + 1e-9), 0, 1) if F.any() else coh * 0

    def picture(self):
        """The study as an image: simplified values, figure tint, chains."""
        a = np.repeat(self.g[..., None], 3, 2)
        a[self.F] = a[self.F] * 0.8 + np.asarray([0.2, 0.16, 0.1], F4)
        im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        for ch in self.outline:
            d.line([(x, y) for y, x in ch], fill=(60, 110, 220))
        for ch in self.chains:
            d.line([(x, y) for y, x in ch], fill=(220, 40, 40))
        return im


# ----------------------------------------------------------------------------- hatching
def hatch_field(S, habit_deg, follow, across):
    """Stroke direction (radians): the artist's habit angle bent toward the form flow
    (along it, or across it) where the flow is sure of itself."""
    th = S.flow + (np.pi / 2 if across else 0.0)
    w = follow * S.conf
    h = np.deg2rad(habit_deg)
    c = w * np.cos(2 * th) + (1 - w) * np.cos(2 * h)
    s_ = w * np.sin(2 * th) + (1 - w) * np.sin(2 * h)
    c, s_ = ndi.gaussian_filter(c, 6.0), ndi.gaussian_filter(s_, 6.0)
    return 0.5 * np.arctan2(s_, c)


def streamlines(theta, region, dsep, rng, step=1.5, dtest=0.6, min_len=6.0, max_len=2000.0):
    """Evenly spaced streamlines of the direction field inside region (Jobard & Lefer):
    each new line is seeded one separation away from an earlier one and stops when it
    leaves the region or comes closer than dtest*dsep to another line. Study pixels."""
    H, W = region.shape
    ct, st_ = np.cos(theta), np.sin(theta)

    def disc(r):
        k = int(np.ceil(r))
        yy, xx = np.mgrid[-k:k + 1, -k:k + 1]
        return k, (xx * xx + yy * yy) <= r * r

    kt, dt_ = disc(dtest * dsep)
    ks, ds_ = disc(0.92 * dsep)
    pad = ks + 2
    occ_t = np.zeros((H + 2 * pad, W + 2 * pad), bool)
    occ_s = np.zeros_like(occ_t)

    def run(x, y, sgn):
        pts = []
        dx0, dy0 = ct[int(y), int(x)] * sgn, st_[int(y), int(x)] * sgn
        L = 0.0
        while L < max_len:
            xi, yi = int(x), int(y)
            dx, dy = ct[yi, xi], st_[yi, xi]
            if dx * dx0 + dy * dy0 < 0:
                dx, dy = -dx, -dy
            x, y = x + dx * step, y + dy * step
            xi, yi = int(x), int(y)
            if not (0 <= xi < W and 0 <= yi < H) or not region[yi, xi] or occ_t[yi + pad, xi + pad]:
                break
            pts.append((x, y))
            dx0, dy0 = dx, dy
            L += step
        return pts

    ys, xs = np.nonzero(region[::max(1, int(dsep)), ::max(1, int(dsep))])
    grid = [(x * max(1, int(dsep)) + 0.5, y * max(1, int(dsep)) + 0.5) for y, x in zip(ys, xs)]
    rng.shuffle(grid)
    queue, qi, gi, lines = [], 0, 0, []
    while True:
        if qi < len(queue):
            sx, sy = queue[qi]
            qi += 1
        elif gi < len(grid):
            sx, sy = grid[gi]
            gi += 1
        else:
            break
        xi, yi = int(sx), int(sy)
        if not (0 <= xi < W and 0 <= yi < H) or not region[yi, xi] or occ_s[yi + pad, xi + pad]:
            continue
        a = run(sx, sy, 1.0)
        b = run(sx, sy, -1.0)
        pts = b[::-1] + [(sx, sy)] + a
        if (len(pts) - 1) * step < min_len:
            occ_s[yi + pad, xi + pad] = True
            continue
        pts = np.asarray(pts)
        for x, y in pts:
            xi, yi = int(x) + pad, int(y) + pad
            occ_t[yi - kt:yi + kt + 1, xi - kt:xi + kt + 1] |= dt_
            occ_s[yi - ks:yi + ks + 1, xi - ks:xi + ks + 1] |= ds_
        lines.append(pts)
        k = max(2, int(dsep / step))
        for i in range(0, len(pts), k):
            x, y = pts[i]
            d = pts[min(i + 1, len(pts) - 1)] - pts[max(i - 1, 0)]
            n = np.hypot(*d) + 1e-9
            nx, ny = -d[1] / n, d[0] / n
            queue.append((x + nx * dsep, y + ny * dsep))
            queue.append((x - nx * dsep, y - ny * dsep))
    return lines


# ----------------------------------------------------------------------------- pen
def pen_hatch(layer, lines, S, sc, rng, hp, quiet):
    """Break streamlines into pen strokes: each put down, pulled and flicked off, with a
    little wobble and its own angle error; weight follows the darkness under it."""
    n = 0
    for pts in lines:
        x, y = resample(pts[:, 0] * sc, pts[:, 1] * sc, 1.5)
        i, N = 0, len(x)
        while i < N - 3:
            L = int(max(6, rng.lognormal(np.log(hp["length"] * sc / 1.5), 0.4)))
            j = min(N, i + L)
            if j - i >= 5 and rng.random() > hp["skip"]:
                xs, ys = x[i:j].copy(), y[i:j].copy()
                m = len(xs)
                cx, cy = xs.mean(), ys.mean()
                a = rng.normal(0, np.deg2rad(hp["angle_jitter"]))
                xs, ys = (cx + (xs - cx) * np.cos(a) - (ys - cy) * np.sin(a),
                          cy + (xs - cx) * np.sin(a) + (ys - cy) * np.cos(a))
                wob = hp["wobble"] * sc * 0.5 * np.sin(np.linspace(0, rng.uniform(1.5, 5), m) + rng.uniform(0, 6.28))
                tx, ty = np.gradient(xs), np.gradient(ys)
                nn = np.hypot(tx, ty) + 1e-9
                xs, ys = xs - ty / nn * wob, ys + tx / nn * wob
                tone = sample(S.D, xs, ys, sc)
                q = sample(quiet, xs, ys, sc)
                pr = taper(m, 0.12 * m, 0.45 * m, 0.7) * (0.55 + 0.75 * tone) * q
                if pr.max() > 0.12:
                    layer.stroke(xs, ys, hp["width"] * sc * pr, v=int(255 * rng.uniform(hp["ink_lo"], 1.0)))
                    n += 1
            i = j + int(rng.uniform(1, hp["gap"] * sc / 1.5 + 1))
    return n


def pen_contours(layer, S, sc, rng, cp, quiet):
    """Contours as she finds them: pressure from how sure the edge is, lifted where the
    edge is lost, some passages restated beside the first attempt."""
    n = 0
    for ch in S.chains:
        x, y = smooth_chain(ch, cp["smooth"])
        m = ndi.gaussian_filter1d(S.mag[ch[:, 0].astype(int), ch[:, 1].astype(int)], 4.0, mode="nearest")
        pr = np.clip(m / cp["sure"], 0, 1) ** 0.6
        x, y = x * sc, y * sc
        pr = pr * sample(quiet, x, y, sc)
        t = np.arange(len(x)) * sc
        d = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
        tt = np.linspace(0, d[-1], max(2, int(d[-1] / 1.5)))
        x, y, pr = np.interp(tt, d, x), np.interp(tt, d, y), np.interp(tt, d, pr)
        live = pr > cp["lift"]
        lab, k = ndi.label(live)
        for r in range(1, k + 1):
            idx = np.nonzero(lab == r)[0]
            if len(idx) < 8:
                continue
            xs, ys, p = x[idx], y[idx], pr[idx]
            L = len(xs)
            wob = cp["wobble"] * sc * noise1(L, 30 * sc / 1.5, rng)
            tx, ty = np.gradient(xs), np.gradient(ys)
            nn = np.hypot(tx, ty) + 1e-9
            nx, ny = -ty / nn, tx / nn
            # weight on the under side of a form: heavier where the normal to the dark side points down
            env = taper(L, 7, 14, 0.8)
            w = cp["width"] * sc * (0.4 + 0.9 * p) * env * (0.85 + 0.3 * noise1(L, 50, rng) * 0.5)
            layer.stroke(xs + nx * wob, ys + ny * wob, w, v=255)
            n += 1
            if L > 40 and rng.random() < cp["restate"]:
                a = int(rng.uniform(0, L * 0.5))
                b = int(min(L, a + rng.uniform(30, max(31, 0.6 * L))))
                off = rng.choice([-1, 1]) * rng.uniform(1.2, 2.6) * sc + cp["wobble"] * sc * noise1(b - a, 25, rng)
                e2 = taper(b - a, 10, 18)
                layer.stroke(xs[a:b] + nx[a:b] * off, ys[a:b] + ny[a:b] * off,
                             cp["width"] * sc * 0.55 * e2 * (0.4 + 0.6 * p[a:b]), v=int(255 * cp["restate_ink"]))
                n += 1
    return n


def noise1(n, sigma, rng):
    if n < 2:
        return np.zeros(n)
    a = ndi.gaussian_filter1d(rng.standard_normal(n + int(6 * sigma) + 1), sigma, mode="wrap")[:n]
    return a / (a.std() + 1e-9) if n > 3 * sigma else (a - a.mean()) / (np.abs(a).max() + 1e-9)


def ink_wash(S, W, H, sc, height, rng, wp, quiet):
    """Diluted ink laid in passes around the figure. Each pass has its own irregular
    edge, pools into a darker dried rim just inside that edge (and against the reserved
    paper of the figure), streaks with the brush and settles in the paper's valleys."""
    F = S.Fs
    env = ndi.gaussian_filter(S.span, (wp["reach"], wp["reach"] * 1.6))
    env = env / (env.max() + 1e-9)
    env = up(env * quiet, W, H)
    Fw = up(ndi.gaussian_filter(S.F.astype(F4), 0.8), W, H)
    Fw = _ss((Fw + 0.05 * noise((H, W), 9 * sc, rng) - 0.5) / 0.5 + 0.5)      # the wash misses the line a little
    Bd = up(ndi.gaussian_filter(S.D, 6.0), W, H)
    Bd = np.clip((Bd - 0.55) / 0.4, 0, 1)
    streak = ndi.gaussian_filter(rng.standard_normal((H, W)).astype(F4), (2.5 * sc, 28 * sc))
    streak = streak / (streak.std() + 1e-9)
    dens = np.zeros((H, W), F4)
    for ps in wp["passes"]:
        nz = ps["ragged"] * (noise((H, W), 45 * sc, rng) + 0.35 * noise((H, W), 9 * sc, rng))
        R = _ss((env + nz - ps["level"]) / ps["soft"] + 0.5)
        rim = np.clip(R * (1.0 - ndi.gaussian_filter(R, wp["rim_width"] * sc)), 0, 1)
        rim = ndi.gaussian_filter(rim, 0.6 * sc)
        dens += (ps["strength"] * R * (ps["follow"] * Bd + 1 - ps["follow"]) * (1 + wp["rim"] * rim * 2.5)
                 * (1.0 - wp["reserve"] * Fw))
    # a pale second tone inside the figure's shadows
    Rh = Fw * _ss((up(S.D, W, H) + 0.06 * noise((H, W), 14 * sc, rng) - wp["shadow_at"]) / 0.34 + 0.5)
    Rh *= up(quiet, W, H)
    rim = np.clip(Rh * (1.0 - ndi.gaussian_filter(Rh, wp["rim_width"] * sc)), 0, 1)
    dens += wp["shadow_strength"] * Rh * (1 + wp["rim"] * rim * 0.6)
    # blooms: where a wetter drop ran back into a drying pass
    yy, xx = np.mgrid[0:H, 0:W].astype(F4)
    for _ in range(wp["blooms"]):
        ys, xs = np.nonzero(dens > 0.5 * dens.max())
        if not len(ys):
            break
        k = rng.integers(len(ys))
        r = rng.uniform(18, 46) * sc
        dd = np.hypot(xx - xs[k], yy - ys[k]) + 0.09 * r * noise((H, W), 20 * sc, rng)
        inside = _ss((r - dd) / (0.12 * r) + 0.5)
        ring = np.exp(-((dd - r) / (0.07 * r)) ** 2)
        dens *= (1 - 0.22 * inside + 0.35 * ring * (dens > 0.05))
    dens *= (1 + wp["streak"] * streak) * (1 + wp["granulate"] * (0.5 - height) * 4.0)
    return np.clip(dens, 0, None)


def chalk_deposit(cov, height, rng, kp, sc):
    """Red chalk dragged over paper: it catches on the high grain and skips the valleys,
    more completely under pressure; a faint smudge trails from it."""
    H, W = cov.shape
    c = ndi.gaussian_filter(cov, 0.7 * sc)
    grain = (height - 0.5) * kp["grain"] + (0.10 * noise((H, W), 1.1 * sc, rng)
                                            + 0.05 * noise((H, W), 2.6 * sc, rng)) * kp["grain"]
    a = _ss((c * 1.45 + grain - kp["bite"]) / 0.45) * _ss(c / 0.10)          # only where the stick went
    sm = ndi.gaussian_filter(cov, (2.5 * sc, 7 * sc))
    sm = np.roll(sm, int(3 * sc), 1)
    return np.clip(a * kp["opacity"] + kp["smudge"] * sm * np.clip(0.7 + 0.3 * grain, 0, 1), 0, 1)


def chalk_stroke(layer, x, y, width, pressure, rng, sc):
    """One chalk mark: a few overlapping passes of a broad soft stick."""
    x, y = resample(x, y, 2.0)
    L = len(x)
    if L < 3:
        return
    env = taper(L, 0.08 * L, 0.2 * L, 0.6)
    for k in range(3):
        o = (k - 1) * 0.28 * width + 0.25 * width * noise1(L, 18, rng)
        tx, ty = np.gradient(x), np.gradient(y)
        nn = np.hypot(tx, ty) + 1e-9
        layer.stroke(x - ty / nn * o, y + tx / nn * o, width * (0.5 + 0.18 * noise1(L, 12, rng)) * env,
                     v=int(255 * np.clip(pressure * rng.uniform(0.55, 0.95), 0, 1)))


# ----------------------------------------------------------------------------- burin
def burin_line(layer, x, y, w, bp, sc, v=255, mask=None):
    """An engraved line: no wobble; width swells and tapers with w. Where the line would
    be thinner than the burin can hold, it breaks into flicked dots (stipple). mask (0..1
    per point) is applied after the swell is smoothed: the line stops cleanly there."""
    x, y = np.asarray(x, float), np.asarray(y, float)
    if len(x) < 3:
        return 0
    w = ndi.gaussian_filter1d(np.asarray(w, float), bp["swell_smooth"], mode="constant")
    if mask is not None:
        w = w * mask
    wmin, wdot = bp["w_min"] * sc, bp["w_dot"] * sc
    n = 0
    lab, k = ndi.label(w >= wmin)
    for r in range(1, k + 1):
        idx = np.nonzero(lab == r)[0]
        if len(idx) < 4:
            continue
        ww = w[idx].copy()
        L = len(idx)
        ww = ww * (0.25 + 0.75 * taper(L, bp["entry"], bp["exit"]))
        layer.stroke(x[idx], y[idx], ww, v)
        n += 1
    if bp.get("stipple", True):
        d = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
        pos = 0.0
        while pos < d[-1]:
            i = int(np.searchsorted(d, pos))
            if i >= len(x):
                break
            if wdot <= w[i] < wmin:
                rr = 0.5 * wmin * (0.75 + 0.6 * (w[i] - wdot) / (wmin - wdot + 1e-9))
                layer.dot(x[i], y[i], rr, v)
                n += 1
                pos += bp["dot_pitch"] * sc * (1.0 + 1.2 * (1 - (w[i] - wdot) / (wmin - wdot + 1e-9)))
            else:
                pos += 1.0
    return n


def plate(paper, W, H, sc, rng, pp):
    """Plate tone inside the platemark, wiped in streaks, heavier where the wiping hand
    could not reach (against the bevel); the platemark pressed into the sheet."""
    m = pp["margin"] * W
    yy, xx = np.mgrid[0:H, 0:W].astype(F4)
    r = pp["corner"] * sc
    dx = np.maximum(np.abs(xx - W / 2) - (W / 2 - m - r), 0)
    dy = np.maximum(np.abs(yy - H / 2) - (H / 2 - m - r), 0)
    ax, ay = (W / 2 - m) - np.abs(xx - W / 2), (H / 2 - m) - np.abs(yy - H / 2)
    sd = np.where((dx > 0) & (dy > 0), r - np.hypot(dx, dy), np.minimum(ax, ay))   # px inside the plate edge
    inside = np.clip(sd / (1.2 * sc) + 0.5, 0, 1)
    a = np.deg2rad(pp["wipe_angle"])
    wn = rng.standard_normal((H, W)).astype(F4)
    wipe = ndi.gaussian_filter(wn, (1.6 * sc, 45 * sc))
    wipe = ndi.rotate(np.pad(wipe, int(0.25 * H), mode="reflect"), pp["wipe_angle"], reshape=False, order=1,
                      mode="reflect")[int(0.25 * H):int(0.25 * H) + H, int(0.25 * H):int(0.25 * H) + W]
    wipe = wipe / (wipe.std() + 1e-9)
    tone = pp["tone"] * (1 + pp["wipe"] * wipe + 0.2 * noise((H, W), 120 * sc, rng))
    tone += pp["edge_tone"] * np.exp(-np.clip(sd, 0, None) / (pp["edge_reach"] * sc))
    tone = np.clip(tone, 0, 1) * inside
    out = paper * (1 - tone[..., None] * (1 - np.asarray(pp["tone_color"], F4)))
    # embossing: the plate area is pressed down; the bevel catches light on the lower right
    h = ndi.gaussian_filter(inside, 1.6 * sc)
    gy, gx = np.gradient(h)
    out = out * (1 + pp["emboss"] * (gx + gy) * 9.0 * sc)[..., None]
    return np.clip(out, 0, 1), sd


# ----------------------------------------------------------------------------- precise tracing (round 14)
def bilinear(a, x, y):
    """Bilinear samples of array a at float coordinates x, y (any shape)."""
    return ndi.map_coordinates(a, [np.asarray(y, float), np.asarray(x, float)], order=1, mode="nearest")


def crack_contours(mask):
    """Closed boundaries of a boolean mask, followed along the cracks between pixels with
    the figure on the right (outer boundaries run clockwise on screen, holes the other
    way). Returns a list of (N,2) arrays of (x, y) crack midpoints, in pixel-centre
    coordinates. Nothing is closed, blurred or dilated: a one-pixel gap stays a gap."""
    m = np.pad(np.asarray(mask, bool), 1)
    top = m[1:, :] & ~m[:-1, :]                    # top[y, x]: pixel (y+1, x) in, (y, x) out
    seen = np.zeros_like(top)
    out = []
    ys, xs = np.nonzero(top)
    for y0, x0 in zip(ys.tolist(), xs.tolist()):
        if seen[y0, x0]:
            continue
        vx, vy, dx, dy = x0, y0 + 1, 1, 0          # vertex at the top-left corner of pixel (y0+1, x0)
        sx, sy = vx, vy
        pts = []
        while True:
            if dx == 1:
                seen[vy - 1, vx] = True
            nx_, ny_ = vx + dx, vy + dy
            pts.append((vx + nx_, vy + ny_))       # twice the midpoint
            vx, vy = nx_, ny_
            rx, ry = -dy, dx
            al = m[vy + (dy - ry - 1) // 2, vx + (dx - rx - 1) // 2]
            ar = m[vy + (dy + ry - 1) // 2, vx + (dx + rx - 1) // 2]
            if ar and al:
                dx, dy = dy, -dx                   # turn left
            elif ar:
                pass
            else:
                dx, dy = rx, ry                    # turn right (4-connected figure: gaps stay open)
            if vx == sx and vy == sy and dx == 1 and dy == 0:
                break
        p = np.asarray(pts, float) * 0.5 - 1.5     # un-pad, vertex -> pixel-centre coordinates
        out.append(p)
    return out


def gsm(a, sigma, closed):
    return ndi.gaussian_filter1d(a, sigma, mode="wrap" if closed else "nearest")


def resample_chain(x, y, spacing, closed, extra=()):
    """Resample a chain at even arc length; extra arrays are carried along."""
    extra = list(extra)
    if closed:
        x, y = np.append(x, x[0]), np.append(y, y[0])
        extra = [np.append(e, e[0]) for e in extra]
    d = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))])
    n = max(4, int(d[-1] / spacing))
    t = np.linspace(0, d[-1], n, endpoint=not closed)
    return [np.interp(t, d, a) for a in [x, y] + extra]


def chain_normals(x, y, closed):
    if closed:
        tx, ty = np.roll(x, -1) - np.roll(x, 1), np.roll(y, -1) - np.roll(y, 1)
    else:
        tx, ty = np.gradient(x), np.gradient(y)
    n = np.hypot(tx, ty) + 1e-9
    return -ty / n, tx / n                          # the right-hand normal (into the figure for an outline)


def snap_to_edge(x, y, G, gref, reach, closed, smooth):
    """Move each chain point along its normal to the nearest peak of the gradient
    magnitude G (fitted to a parabola: sub-pixel). Returns the new chain and a confidence
    (peak height / gref, 0..1). Where no peak is found the point follows its neighbours:
    a lost edge is carried through, not invented."""
    nx, ny = chain_normals(x, y, closed)
    t = np.arange(-reach, reach + 0.01, 0.5)
    g = bilinear(G, x[:, None] + t[None, :] * nx[:, None], y[:, None] + t[None, :] * ny[:, None])
    near = np.exp(-0.5 * (t / (0.6 * reach)) ** 2)[None, :]
    k = np.argmax(g * near, 1)
    k = np.clip(k, 1, len(t) - 2)
    i = np.arange(len(x))
    a, b, c = g[i, k - 1], g[i, k], g[i, k + 1]
    den = a - 2 * b + c
    ispeak = (b >= a) & (b >= c) & (den < -1e-9)
    off = t[k] + np.where(ispeak, 0.25 * (a - c) / np.where(ispeak, den, -1.0), 0.0)
    off = np.where(ispeak, off, 0.0)
    conf = np.clip(b / gref, 0, 1) * ispeak
    # a robust, confidence-weighted smooth of the offsets along the chain
    if len(off) >= 9:
        off = ndi.median_filter(off, size=7, mode="wrap" if closed else "nearest")
    wgt = conf ** 2 + 1e-4
    off = gsm(off * wgt, smooth, closed) / gsm(wgt, smooth, closed)
    return x + off * nx, y + off * ny, gsm(conf, smooth, closed)


def fit_curve(x, y, tol, closed, sigmas=(1.0, 2.0, 3.5, 6.0, 10.0, 16.0, 26.0, 40.0)):
    """Smooth a chain (points about one pixel apart) as much as it will bear: at each
    point the widest Gaussian whose curve stays within tol (px, per point) of the traced
    points. Tight turns (a fingertip) keep their shape; long runs become clean curves;
    where tol is large (a lost edge) the curve is drawn broadly through the passage."""
    if len(x) < 8:
        return x, y
    tol = np.broadcast_to(np.asarray(tol, float), x.shape)
    X = [np.stack([gsm(x, s, closed), gsm(y, s, closed)]) for s in sigmas]
    dev = [gsm(np.hypot(c[0] - x, c[1] - y), max(s, 2.0), closed) for c, s in zip(X, sigmas)]
    level = np.zeros(len(x))
    for k in range(1, len(sigmas)):
        level = np.where((dev[k] <= tol) & (level >= k - 1), k, level)
    # the change from a tight fit to a broad one is itself made gradually, or the curve
    # would step from one to the other
    level = ndi.minimum_filter1d(level, 25, mode="wrap" if closed else "nearest")
    level = np.minimum(level, gsm(level, 12.0, closed))
    lo = np.clip(np.floor(level).astype(int), 0, len(sigmas) - 2)
    f = np.clip(level - lo, 0, 1)
    Xs = np.stack(X)                                           # (levels, 2, n)
    i = np.arange(len(x))
    out = Xs[lo, :, i] * (1 - f[:, None]) + Xs[lo + 1, :, i] * f[:, None]
    wide = np.clip(level - 2.0, 0, 1)                          # a last pass where the fit is broad
    ox = out[:, 0] * (1 - wide) + gsm(out[:, 0], 4.0, closed) * wide
    oy = out[:, 1] * (1 - wide) + gsm(out[:, 1], 4.0, closed) * wide
    return ox, oy


def faint_path(x, y, G, reach, stiff, smooth):
    """Round 16. The best path for a lost run of outline through a coarse gradient map G:
    each point may move up to `reach` px along the run's (smoothed) normal; the path
    gathers as much gradient as it can, pays `stiff` x its own mean gradient for every px
    it shifts from one point to the next, and is pinned to the run's two ends. Returns
    the path and the mean gradient gathered along it."""
    n = len(x)
    xs, ys = gsm(x, min(smooth, n / 6.0), False), gsm(y, min(smooth, n / 6.0), False)
    xs, ys = xs + (x[0] - xs[0]) + (np.arange(n) / max(n - 1, 1)) * ((x[-1] - xs[-1]) - (x[0] - xs[0])),         ys + (y[0] - ys[0]) + (np.arange(n) / max(n - 1, 1)) * ((y[-1] - ys[-1]) - (y[0] - ys[0]))
    nx, ny = chain_normals(xs, ys, False)
    t = np.arange(-reach, reach + 0.01, 1.0)
    g = bilinear(G, xs[:, None] + t[None, :] * nx[:, None], ys[:, None] + t[None, :] * ny[:, None])
    g = g * np.exp(-0.5 * (t / (0.6 * reach)) ** 2)[None, :]         # evidence nearer the traced run counts for more
    lam = stiff * float(g.mean())
    pen = lam * np.abs(t[:, None] - t[None, :])
    z = len(t) // 2
    cost = np.full(len(t), -1e9)
    cost[z] = g[0, z]
    back = np.zeros((n, len(t)), np.int32)
    for i in range(1, n):
        c = cost[None, :] - pen
        back[i] = np.argmax(c, 1)
        cost = c[np.arange(len(t)), back[i]] + g[i]
    j = z
    path = np.zeros(n, np.int32)
    for i in range(n - 1, -1, -1):
        path[i] = j
        j = back[i, j]
    off = gsm(t[path].astype(float), min(smooth / 2, n / 6.0), False)
    w_ = np.clip(np.minimum(np.arange(n), np.arange(n)[::-1]) / 6.0, 0, 1)
    off = off * w_
    return xs + off * nx, ys + off * ny, float(g[np.arange(n), path].mean())


def continue_lost(x, y, conf, hard, M, tone, cp, sure, k, faint=None, spare=None, shut=None):
    """Round 15. A long run of outline where the source has no edge is not left to follow
    a threshold. It is replaced by the curve that continues the found edges on either
    side of it (a cubic that leaves the one with its tangent and arrives at the other
    with its tangent) when that is safe:
      * what the curve cuts off must be tone, not form: a lobe bounded only by a lost
        edge, with almost no found edge inside it (tone[0], the fine interior edges) and
        almost nothing as strong as the body's own strong parts (tone[1]) is a cast
        shadow, a glow or a highlight;
      * what the curve adds must be modest (a sag filled out).
    If the cubic fails, the run's outer envelope is tried (see below); otherwise the run
    is kept as traced. hard marks points that are anchors but not
    edges (the edge of the sheet). Returns x, y, conf and a flag for continued points."""
    n = len(x)
    cont = np.zeros(n, bool)
    found = (conf >= sure) | hard
    if found.all() or not found.any():
        return x, y, conf, cont

    def roll_to_start(f):
        st = np.nonzero(f & ~np.roll(f, 1))[0]
        return int(st[0]) if len(st) else None

    s0 = roll_to_start(found)
    f = np.roll(found, -s0)
    lab, nl = ndi.label(f)
    for i in range(1, nl + 1):
        idx = np.nonzero(lab == i)[0]
        if len(idx) < cp["min_found"] * k and not np.roll(hard, -s0)[idx].any():
            f[idx] = False                                   # a blip of edge inside a lost run is not an end to build on
    found = np.roll(f, s0)
    s0 = roll_to_start(found)
    if s0 is None:
        return x, y, conf, cont
    x, y, conf, hard, found = (np.roll(a, -s0) for a in (x, y, conf, hard, found))
    x, y, conf = x.copy(), y.copy(), conf.copy()
    H, W = M.shape
    lab, nl = ndi.label(~found)
    tl = max(3, int(cp["tangent"] * k))
    for i in range(1, nl + 1):
        idx = np.nonzero(lab == i)[0]
        a, b = int(idx[0]), int(idx[-1]) + 1
        if b - a < cp["min_run"] * k:
            continue
        i0, i1 = a - 1, b % n
        p0, p1 = np.array([x[i0], y[i0]]), np.array([x[i1], y[i1]])
        chord = float(np.hypot(*(p1 - p0)))
        if chord < 2:
            continue
        if faint is not None and not (hard[i0] or hard[i1]) and b - a >= 8 and "faint_tone" not in cp:
            # Round 16: before the smooth curve, the faint evidence. If a path through the
            # coarse gradient gathers, on average, `faint_min` of a sure edge (and stands
            # clear of the ground's unevenness), the lost edge is drawn along it: the
            # contour follows what little the source shows.
            fx, fy, gm = faint_path(np.r_[p0[0], x[a:b], p1[0]], np.r_[p0[1], y[a:b], p1[1]], faint[0],
                                    cp["faint_reach"] * k, cp["faint_stiff"], cp["faint_smooth"] * k)
            if gm >= max(cp["faint_min"] * faint[1], faint[2]):
                x[a:b], y[a:b] = fx[1:-1], fy[1:-1]
                conf[a:b] = cp["conf"] * sure
                cont[a:b] = True
                continue
        # tangents from the found runs (not reaching back past their own start)
        j0 = max(i0 - tl, 0)
        while j0 < i0 and not found[j0]:
            j0 += 1
        j1 = min(i1 + tl, n - 1) if i1 != 0 else tl
        t0 = p0 - np.array([x[j0], y[j0]])
        t1 = np.array([x[j1 % n], y[j1 % n]]) - p1
        u = (p1 - p0) / chord
        t0 = t0 / (np.hypot(*t0) + 1e-9) if (np.hypot(*t0) > 1 and not hard[i0]) else u
        t1 = t1 / (np.hypot(*t1) + 1e-9) if (np.hypot(*t1) > 1 and not hard[i1]) else u
        # a tangent that runs away from the other end would loop: turn it no further than square to the chord
        for t in (t0, t1):
            d = float(t @ u)
            if d < 0.15:
                t += (0.15 - d) * u
                t /= np.hypot(*t) + 1e-9
        m = cp["reach"] * chord
        q = np.linspace(0, 1, b - a + 2)[:, None]
        C = ((2 * q ** 3 - 3 * q ** 2 + 1) * p0 + (q ** 3 - 2 * q ** 2 + q) * t0 * m
             + (-2 * q ** 3 + 3 * q ** 2) * p1 + (q ** 3 - q ** 2) * t1 * m)
        poly = np.vstack([np.stack([x[a:b], y[a:b]], 1), C[::-1]])
        x0, y0 = int(max(0, np.floor(poly[:, 0].min()) - 1)), int(max(0, np.floor(poly[:, 1].min()) - 1))
        x1, y1 = int(min(W, np.ceil(poly[:, 0].max()) + 2)), int(min(H, np.ceil(poly[:, 1].max()) + 2))
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        im = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(im).polygon([(float(px - x0), float(py - y0)) for px, py in poly], fill=1)
        L = np.asarray(im) > 0
        Mb = M[y0:y1, x0:x1]
        cut, add = L & Mb, L & ~Mb
        nc, na = int(cut.sum()), int(add.sum())
        is_form = False
        if nc:
            e_, s_ = tone[0][y0:y1, x0:x1], tone[1][y0:y1, x0:x1]
            is_form = (s_[cut].mean() > cp["cut_strong"]) or (e_[cut].sum() > cp["cut_edges"] * np.sqrt(nc))
            if spare is not None and spare[y0:y1, x0:x1][cut].sum() > cp["min_change"] * k * k:
                is_form = True                               # round 21: a body's own far side (Trace.shade) is not tone
        # a form that runs off the plate: a run that leaves the edge of the sheet and comes
        # back to it is closed along that edge, if what that takes in is not large
        add_lim = cp["add_max"] * chord * chord
        if hard[i0] and hard[i1]:
            add_lim = max(add_lim, cp["edge_add"] * W * H)
        if faint is not None and not (hard[i0] or hard[i1]) and b - a >= 8 and "faint_tone" in cp:
            # Round 17: the faint evidence is followed (round 16) unless the smooth curve is
            # safe and cuts off a real lobe of tone (at least `faint_tone` of chord^2): the
            # faint gradient there is the tone's own soft boundary (a highlight on the
            # table), and following it draws the tone as if it were the body
            # ...and unless the traced run has fine evidence of its own (its mean
            # confidence at least `faint_own` of a found edge's): it is nearly found, and
            # its snapped points are more precise than a path through the coarse gradient
            if not (not (is_form or na > add_lim) and nc >= cp["faint_tone"] * chord * chord)                     and float(conf[a:b].mean()) < cp.get("faint_own", 9.0) * sure:
                fx, fy, gm = faint_path(np.r_[p0[0], x[a:b], p1[0]], np.r_[p0[1], y[a:b], p1[1]], faint[0],
                                        cp["faint_reach"] * k, cp["faint_stiff"], cp["faint_smooth"] * k)
                fine_ = 1.0
                if len(faint) > 3 and "faint_fine" in cp:
                    # ...and it must not leave the fine evidence behind: along it the fine
                    # gradient is at least `faint_fine` of what the traced run has
                    fine_ = float(bilinear(faint[3], fx[1:-1], fy[1:-1]).mean()) / (float(bilinear(faint[3], x[a:b], y[a:b]).mean()) + 1e-9)
                    if fine_ < cp["faint_fine"]:
                        gm = 0.0
                if os.environ.get("LW_DEBUG"):
                    print(f"fine {fine_:.2f} faint run at ({x[a:b].mean():.0f},{y[a:b].mean():.0f}) len {b - a} gathers {gm / faint[1]:.2f} of a sure edge, "
                          f"own conf {conf[a:b].mean() / sure:.2f}, shift {np.hypot(fx[1:-1] - x[a:b], fy[1:-1] - y[a:b]).mean():.1f} px, "
                          f"cubic cuts {nc / chord ** 2:.3f} adds {na / chord ** 2:.3f} form {is_form}")
                if gm >= max(cp["faint_min"] * faint[1], faint[2]):
                    x[a:b], y[a:b] = fx[1:-1], fy[1:-1]
                    conf[a:b] = cp["conf"] * sure
                    cont[a:b] = True
                    continue
        if shut is not None and na and shut[y0:y1, x0:x1][add].sum() > cp["min_change"] * k * k:
            continue                                         # round 21: the curve would take a cast shadow (Trace.shade) back in
        if is_form or na > add_lim:
            # The cubic would cut real form (or add too much). Second choice: the run's
            # own outer envelope -- the path from end to end that only ever turns toward
            # the figure -- which fills the hollows between lobes and cuts nothing: three
            # soft lobes become one swelling (the heel of a palm).
            pts = np.stack([np.r_[p0[0], x[a:b], p1[0]], np.r_[p0[1], y[a:b], p1[1]]], 1)[::max(1, int(2 * k))]
            pts = np.vstack([pts, p1[None]])
            st = []
            for q_ in pts:
                while len(st) >= 2 and ((st[-1][0] - st[-2][0]) * (q_[1] - st[-1][1])
                                        - (st[-1][1] - st[-2][1]) * (q_[0] - st[-1][0])) < 0:
                    st.pop()
                st.append(q_)
            st = np.asarray(st)
            if len(st) < 2 or len(st) >= len(pts) - 1:
                continue
            ex, ey = resample(st[:, 0], st[:, 1], 1.0)
            if len(ex) < 8:
                continue
            sg_ = min(cp["hull_smooth"] * k, len(ex) / 6.0)
            ex, ey = gsm(ex, sg_, False), gsm(ey, sg_, False)
            w_ = np.clip(np.minimum(np.arange(len(ex)), np.arange(len(ex))[::-1]) / (2 * sg_), 0, 1)   # pinned ends
            ex0, ey0 = resample(st[:, 0], st[:, 1], 1.0)
            ex, ey = ex0 + (ex - ex0) * w_, ey0 + (ey - ey0) * w_
            tt_ = np.linspace(0, len(ex) - 1, b - a + 2)
            E = np.stack([np.interp(tt_, np.arange(len(ex)), ex), np.interp(tt_, np.arange(len(ex)), ey)], 1)
            poly = np.vstack([np.stack([x[a:b], y[a:b]], 1), E[::-1]])
            im = Image.new("L", (x1 - x0, y1 - y0), 0)
            ImageDraw.Draw(im).polygon([(float(px - x0), float(py - y0)) for px, py in poly], fill=1)
            L = np.asarray(im) > 0
            na = int((L & ~Mb).sum())
            if na > cp["hull_add_max"] * chord * chord or na < cp["min_change"] * k * k:
                continue
            rp_ = np.stack([x[a:b], y[a:b]], 1)[::max(1, (b - a) // 400)]
            dev = np.sqrt(((E[::max(1, len(E) // 300), None, :] - rp_[None]) ** 2).sum(-1)).min(1).max()
            if dev > cp["hull_dev"] * k:
                continue                                     # the envelope would leave the traced run too far behind
            x[a:b], y[a:b] = E[1:-1, 0], E[1:-1, 1]
            conf[a:b] = cp["conf"] * sure
            cont[a:b] = True
            continue
        if nc + na < cp["min_change"] * k * k:
            continue                                         # the traced run was already as good as the curve
        x[a:b], y[a:b] = C[1:-1, 0], C[1:-1, 1]
        conf[a:b] = cp["conf"] * sure
        cont[a:b] = True
    return tuple(np.roll(a_, s0) for a_ in (x, y, conf, cont))


def flood_down(v, M, lab, levels):
    """Grow the labelled lobes downhill over the figure M (a watershed of the values v by
    flooding, in `levels` steps from the lightest value to the darkest): at each level
    the pixels at least that light take the label of the nearest labelled pixel, if it
    lies in the same connected piece of that level. Two lobes therefore meet along the
    valley between them. Plain and slow-ish; meant for a coarse grid."""
    out = lab.astype(np.int32).copy()
    for L in np.quantile(v[M], np.linspace(1, 0, levels + 1)[1:]):
        mask = M & (v >= L)
        todo = mask & (out == 0)
        if not todo.any():
            continue
        comp, _ = ndi.label(mask)
        iy, ix = ndi.distance_transform_edt(out == 0, return_distances=False, return_indices=True)
        ok = todo & (comp[iy, ix] == comp)
        out[ok] = out[iy, ix][ok]
    todo = M & (out == 0)
    if todo.any() and (out > 0).any():
        comp, _ = ndi.label(M)
        iy, ix = ndi.distance_transform_edt(out == 0, return_distances=False, return_indices=True)
        ok = todo & (comp[iy, ix] == comp)
        out[ok] = out[iy, ix][ok]
    return out


def lit_lobes(M, res, fp, k):
    """The lit lobes of the figure M (see Trace.find_forms, step 1): labels, their number,
    the smoothed values and the figure's strong level."""
    v = ndi.gaussian_filter(res, fp["sigma"] * k)
    r = int(round(fp["window"] * k))
    hi = ndi.maximum_filter(np.where(M, v, -9.0).astype(F4), size=2 * r + 1)
    lo = ndi.minimum_filter(np.where(M, v, 9.0).astype(F4), size=2 * r + 1)
    Mf = ndi.gaussian_filter(M.astype(F4), r / 3.0) + 1e-6
    hi = ndi.gaussian_filter(np.where(M, hi, 0).astype(F4), r / 3.0) / Mf
    lo = ndi.gaussian_filter(np.where(M, lo, 0).astype(F4), r / 3.0) / Mf
    con = hi - lo
    top = float(np.percentile(np.abs(v[M]), fp["top_pct"]))
    lobe = M & (v > lo + fp["level"] * con) & (con > fp["contrast"] * top)
    lobe = ndi.binary_opening(lobe, iterations=max(1, int(round(fp["open"] * k))))
    lab, n = ndi.label(lobe)
    if n:
        idx = np.arange(1, n + 1)
        keep = ndi.sum(lobe, lab, idx) > fp["min_area"] * k * k
        lut = np.r_[0, np.where(keep, np.cumsum(keep), 0)]
        lab, n = lut[lab].astype(np.int32), int(keep.sum())
    return lab, n, v, top


def hull_of(pts):
    """Convex hull of points (n, 2), in order; the points themselves if it fails."""
    from scipy.spatial import ConvexHull
    pts = np.asarray(pts)
    try:
        return pts[ConvexHull(pts).vertices]
    except Exception:
        return pts


def disc_open(m, r):
    """Opening of the mask m by a disc of radius r (two distance transforms)."""
    return ndi.distance_transform_edt(~(ndi.distance_transform_edt(m) > r)) <= r


def lobe_axes(xs, ys):
    """Centre, long axis, extent along it (1st to 99th percentile) and width (3.46 sigma
    across it: the width of a uniform strip) of a set of pixels."""
    cx, cy = float(xs.mean()), float(ys.mean())
    ev, evec = np.linalg.eigh(np.cov(np.stack([xs - cx, ys - cy])))
    u = evec[:, 1]
    t = (xs - cx) * u[0] + (ys - cy) * u[1]
    return np.array([cx, cy]), u, float(np.percentile(t, 1)), float(np.percentile(t, 99)), 3.46 * float(np.sqrt(max(ev[0], 1e-6)))


def chain_light(x, y, rs, k, W, H):
    """Round 17. Where a body's light comes from, read off its own outline: every outline
    point votes with its outward normal, weighted by the (signed) departure from the
    ground of what lies just inside it (4 to 12 px in). A lit edge votes for its own
    side; an edge whose inside is darker than the ground votes for the opposite side.
    Returns the unit direction TOWARD the light (x, y) and how one-sided the vote is
    (0 = lit evenly all round, or no departure; near 1 = lit from one side only)."""
    nx, ny = chain_normals(x, y, True)                       # into the figure
    v = np.stack([bilinear(rs, x + nx * d * k, y + ny * d * k) for d in (4.0, 8.0, 12.0)])
    v = v[np.abs(v).argmax(0), np.arange(len(x))]
    v = np.where((x < 2) | (y < 2) | (x > W - 3) | (y > H - 3), 0.0, v)
    den = float(np.abs(v).sum()) + 1e-9
    lx, ly = -float((nx * v).sum()) / den, -float((ny * v).sum()) / den
    st = float(np.hypot(lx, ly))
    return np.array([lx, ly]) / (st + 1e-9), st


def end_fit(x, y, L):
    """Round 20. Where a chain ends (x, y run TOWARD the end; the last point is the end):
    its heading there (radians) and its curvature (1/px, signed), from a quadratic in arc
    length fitted to the last L px (three passes, reweighted). None if too short."""
    s_ = np.r_[0.0, np.cumsum(np.hypot(np.diff(x), np.diff(y)))]
    s_ = s_ - s_[-1]
    m = s_ >= -L
    if m.sum() < 8 or s_[m][0] > -0.5 * L:
        return None
    A = np.stack([np.ones(m.sum()), s_[m], s_[m] ** 2], 1)
    w = np.ones(m.sum())
    for _ in range(3):
        cx = np.linalg.lstsq(A * np.sqrt(w)[:, None], x[m] * np.sqrt(w), rcond=None)[0]
        cy = np.linalg.lstsq(A * np.sqrt(w)[:, None], y[m] * np.sqrt(w), rcond=None)[0]
        r = np.hypot(A @ cx - x[m], A @ cy - y[m])
        w = np.clip(1 - (r / (3 * max(1.0, 1.5 * float(np.median(r))))) ** 2, 0, None) ** 2
    v = float(np.hypot(cx[1], cy[1])) + 1e-9
    return float(np.arctan2(cy[1], cx[1])), float(2 * (cx[1] * cy[2] - cy[1] * cx[2]) / v ** 3)


def continue_curve(p0, th0, kap, length, ease, step=1.0):
    """Round 20. A chain carried on beyond its end: it leaves p0 with heading th0 and
    curvature kap, and the curvature eases out to nothing over `ease` px (an arc that
    straightens): heading(s) = th0 + kap * ease * (1 - exp(-s / ease)). Returns x, y."""
    s_ = np.arange(step, length + step, step)
    th = th0 + kap * ease * (1 - np.exp(-(s_ - 0.5 * step) / ease))
    return p0[0] + np.cumsum(np.cos(th)) * step, p0[1] + np.cumsum(np.sin(th)) * step


def continue_gap(xa, ya, xb, yb, fit, ease, kmax, curv=True):
    """Round 20. The lost stretch between two known pieces of one chain (a: runs toward the
    gap; b: runs away from it), continued from both: each end carried on by
    continue_curve, the two blended from the one to the other (smoothstep), so the curve
    leaves each known piece with its tangent. Returns x, y or None."""
    fa = end_fit(xa, ya, fit)
    fb = end_fit(xb[::-1], yb[::-1], fit)
    if fa is None or fb is None:
        return None
    ka, kb = (float(np.clip(fa[1], -kmax, kmax)), float(np.clip(fb[1], -kmax, kmax))) if curv else (0.0, 0.0)
    Lg = float(np.hypot(xb[0] - xa[-1], yb[0] - ya[-1]))
    for _ in range(2):
        n = max(4, int(Lg))
        ax, ay = continue_curve((xa[-1], ya[-1]), fa[0], ka, n, ease)
        bx, by = continue_curve((xb[0], yb[0]), fb[0], kb, n, ease)
        u = _ss((np.arange(n) + 0.5) / n)
        cx, cy = ax * (1 - u) + bx[::-1] * u, ay * (1 - u) + by[::-1] * u
        Lg = float(np.hypot(np.diff(cx), np.diff(cy)).sum()) + 2.0
    return cx, cy


def shifted(a, dx, dy):
    """b[y, x] = a[y + dy, x + dx], zero outside."""
    b = np.zeros_like(a)
    h, w = a.shape
    if abs(dy) >= h or abs(dx) >= w:
        return b
    b[max(0, -dy):min(h, h - dy), max(0, -dx):min(w, w - dx)] = a[max(0, dy):min(h, h + dy), max(0, dx):min(w, w + dx)]
    return b



class Trace:
    """The drawing, traced from the source's own edges at tw px wide (the sheet's
    resolution, not the 800 px study).

    figure    what departs from the ground, lighter or darker, at fine scale. Nothing is
              morphologically closed: the only bridging is of the seam where a form
              passes from lighter-than-ground to darker-than-ground (ground-valued pixels
              that have both a light part and a dark part within `seam` px).
    outline   the figure's boundary followed along pixel cracks, then moved onto the
              gradient peak of the source values (coarse, then fine: sub-pixel), then
              fitted with the smoothest curve that stays within `tol` px of the snapped
              points. conf (0..1) says how well the edge is defined at each point.
    inner     edges inside the figure (Canny on the fine values, sub-pixel, fitted the
              same way), each with a strength; the ones that repeat the outline are cut.
    All coordinates are in trace pixels (x, y). Sizes in the profile are px at 800 wide."""

    def __init__(self, src, S, P):
        tp, st = P["trace"], P["study"]
        H, W = src.shape[:2]
        self.W, self.H = W, H
        k = W / REF_W
        self.src = src
        lum = _luma(src)
        ga = np.clip(lum / max(float(np.percentile(lum, st["white_pct"])), 1e-3), 0, 1) ** st["gamma"]
        bg = up(S.ground, W, H)
        res = ga - bg
        self.res = res
        r = ndi.gaussian_filter(res, tp["figure_sigma"] * k)
        lo, hi = tp["figure_lo"], tp["figure_hi"]
        # the level is chosen per region: a share of the strongest departure of the same
        # sign nearby (so a cast shadow beside a dark form, or the glow beside a lit one,
        # is not the form, and the gap between two fingers stays open), never below lo
        wn = 2 * int(round(tp["level_window"] * k)) + 1
        lv, strong_part = [], np.zeros(r.shape, bool)
        for q in (np.clip(r, 0, None), np.clip(-r, 0, None)):
            top_ = ndi.gaussian_filter(ndi.maximum_filter(q, size=wn), wn / 6.0)
            lv.append(q > np.maximum(lo, tp["level"] * top_))
            strong_part |= q > np.maximum(lo, tp["level_strong"] * top_)
        pos, neg = lv
        rs = int(round(tp["seam"] * k))
        seam = ndi.binary_dilation(pos, iterations=rs) & ndi.binary_dilation(neg, iterations=rs) & ~pos & ~neg
        M = pos | neg | seam
        # the fainter departures that touch the figure (a palm in half shadow)
        # half shadow lying between parts of the figure (within faint_reach of both sides)
        # belongs to it; a gap that shows the ground itself does not, and stays open
        if tp["faint_reach"] > 0:
            faint = np.abs(ndi.gaussian_filter(res, tp["faint_sigma"] * k)) > tp["faint_lo"]
            rc = tp["faint_reach"] * k
            closed = ndi.distance_transform_edt(ndi.distance_transform_edt(~M) > rc) > rc
            M = M | (closed & faint)
        # A form lit from one side has passages exactly as light as the ground. The 800 px
        # study's figure (closed and blurred: the gestalt) says roughly where the form is;
        # inside it, whatever is not surely figure is either flesh or air. It is AIR if
        # it can be reached from outside the gestalt through an opening at least air_min
        # wide (the gap between two fingers); otherwise it is flesh (the back of a hand
        # at the ground's own value). Nothing is closed across an opening.
        opening = np.zeros(r.shape, bool)
        if tp.get("open_ratio", 0) > 0:
            gy, gx = np.gradient(ndi.gaussian_filter(res, tp["edge_sigma"] * k))
            G0 = np.hypot(gx, gy).astype(F4)
            b0 = ndi.binary_dilation(M, iterations=3) & ~ndi.binary_erosion(M, iterations=3)
            gref0 = float(np.percentile(G0[b0], tp["sure_pct"])) if b0.any() else 1.0
            Gmax0 = ndi.maximum_filter(G0, size=2 * int(round(3 * k)) + 1)
            del G0, gx, gy, b0
        if tp["air_min"] > 0 and S.F.any():
            Fc = up(S.F.astype(F4), W, H) > 0.5
            wa = tp["air_min"] * k
            core = ndi.distance_transform_edt(~M) > wa
            lab, _ = ndi.label(core)
            out_ = np.unique(lab[core & ~ndi.binary_dilation(Fc, iterations=int(2 * wa) + 1)])
            air_core = np.isin(lab, out_[out_ > 0])
            # ...or if it is an enclosed opening: at the ground's value, and ringed by
            # figure that departs strongly from it (a lens in its rim; not a half-tone
            # passage, whose surroundings shade into it)
            nl = int(lab.max())
            if nl:
                idx = np.arange(1, nl + 1)
                ar_ = ndi.sum(core, lab, idx)
                mr_ = ndi.mean(np.abs(r), lab, idx)
                sl = ndi.find_objects(lab)
                wr = int(round(wa + 3 * k))
                orat = tp.get("open_ratio", 0)             # round 15: an opening may be a little off the ground's value
                cand_ = (ar_ > tp["min_hole"] * k * k) & ~np.isin(idx, out_) & ((mr_ < lo) if orat <= 0 else (mr_ < hi))
                for i in np.nonzero(cand_)[0]:
                    y0, y1 = max(0, sl[i][0].start - wr - 1), min(H, sl[i][0].stop + wr + 1)
                    x0, x1 = max(0, sl[i][1].start - wr - 1), min(W, sl[i][1].stop + wr + 1)
                    c_ = lab[y0:y1, x0:x1] == i + 1
                    ring = ndi.binary_dilation(c_, iterations=wr + int(wa)) & ~ndi.binary_dilation(c_, iterations=int(wa) + 1)
                    if not ring.any():
                        continue
                    rm_ = float(np.median(np.abs(r[y0:y1, x0:x1])[ring]))
                    if orat > 0:
                        # round 15: ...and it must have an edge: a found edge runs round most
                        # of it (a lens has a rim; a half-tone passage shades into the form)
                        d_ = ndi.binary_dilation(c_, iterations=int(wa) + 1)
                        rim_ = d_ & ~ndi.binary_erosion(d_)
                        edged = float((Gmax0[y0:y1, x0:x1][rim_] >= tp["sure"] * gref0).mean()) if rim_.any() else 0.0
                        if not (rm_ > hi and mr_[i] < orat * rm_ and edged >= tp["open_edged"]):
                            continue
                        air_core[y0:y1, x0:x1] |= c_
                        opening[y0:y1, x0:x1] |= ndi.binary_fill_holes(d_)
                        continue
                    if rm_ > hi and (mr_[i] < lo or mr_[i] < orat * rm_):
                        air_core[y0:y1, x0:x1] |= c_
                        opening[y0:y1, x0:x1] |= ndi.binary_dilation(c_, iterations=int(wa) + 1)
            air = ndi.distance_transform_edt(~air_core) <= wa + 1.5
            flesh = Fc & ~air
            if tp.get("flesh_max", 0) > 0:
                # ...and flesh is at the ground's value: a passage that departs from the
                # ground, but too weakly beside the form to be the form (a cast shadow), is neither
                flesh &= np.abs(ndi.gaussian_filter(res, tp["faint_sigma"] * k)) < tp["flesh_max"]
            M = M | flesh
            if tp.get("open_ratio", 0) > 0:
                M = M & ~(opening & ~strong_part)          # the opening is seen through, up to the strong rim
        # a weak passage has to be broad to count (a smear of glow off a fingertip does
        # not); a strong one may be as thin as it likes (a thin wire rod)
        wo = tp["weak_open"] * k
        if wo > 0:
            M = strong_part & M | (ndi.distance_transform_edt(ndi.distance_transform_edt(M) <= wo) <= wo + 1) & M
        scn = getattr(S, "scene", None) if tp.get("scene") else None
        self.scene_on = scn is not None
        if scn is not None:
            # round 22: in a scene the figure is the things the study found (scene_surfaces); the tracer follows their
            # edges, snaps them to the source's own and fits them as it does any figure
            M = up(scn["figure"].astype(F4), W, H) > 0.5
            strong_part = M.copy()
            opening = np.zeros(r.shape, bool)
        M = ndi.binary_opening(M, structure=np.ones((3, 3), bool))
        lab, n = ndi.label(M)
        if n:
            idx = np.arange(1, n + 1)
            strong = ndi.maximum(np.abs(r), lab, idx)
            # a plate shows a part: a body that lies mostly out at the margins of the
            # sheet (a frame, a far corner) is not the subject, nor is a slight one
            yy, xx = np.mgrid[0:H, 0:W].astype(F4)
            mid = np.exp(-0.5 * (((xx - W / 2) / (tp["middle"] * W)) ** 2 + ((yy - H / 2) / (tp["middle"] * H)) ** 2))
            sal = ndi.sum(np.abs(r), lab, idx)
            central = ndi.mean(mid, lab, idx)
            del yy, xx
            area = ndi.sum(M, lab, idx)
            keep = (strong > hi) & (area > tp["min_area"] * k * k) & (sal > tp["min_salience"] * sal.max()) & (central > tp["middle_min"])
            M = np.isin(lab, idx[keep])
        # small pinholes are noise; a real opening (a lens, a dial hole) stays open
        holes, nh = ndi.label(~M)
        if nh:
            idx = np.arange(1, nh + 1)
            ha = ndi.sum(~M, holes, idx)
            hm = ndi.mean(np.abs(r), holes, idx)
            edge_lab = np.unique(np.r_[holes[0], holes[-1], holes[:, 0], holes[:, -1]])
            inner_hole = ~np.isin(idx, edge_lab)
            fill = (ha < tp["min_hole"] * k * k) | (inner_hole & (hm > tp["faint_lo"]))
            if tp.get("open_ratio", 0) > 0:
                # round 15: a form that runs off the plate does not open onto the plate's
                # edge unless an edge says so. A pocket of ground shut in between the figure
                # and the edge of the sheet (not the main ground, not large) is flesh,
                # unless a found edge runs round most of it.
                sl_ = ndi.find_objects(holes)
                for i in np.nonzero(~inner_hole & (ha < tp["pocket_max"] * W * H) & (ha < ha.max()))[0]:
                    y0, y1 = max(0, sl_[i][0].start - 2), min(H, sl_[i][0].stop + 2)
                    x0, x1 = max(0, sl_[i][1].start - 2), min(W, sl_[i][1].stop + 2)
                    c_ = holes[y0:y1, x0:x1] == i + 1
                    rim_ = ndi.binary_dilation(c_) & ~c_ & M[y0:y1, x0:x1]
                    edged = float((Gmax0[y0:y1, x0:x1][rim_] >= tp["sure"] * gref0).mean()) if rim_.any() else 1.0
                    if edged < tp["open_edged"]:
                        fill[i] = True
                # round 15: an opening that the rule above found stays open
                kept_open = ndi.sum(opening, holes, idx) > 0.5 * ha
                fill &= ~(kept_open & (ha >= tp["min_hole"] * k * k))
            M = M | np.isin(holes, idx[fill])
        self.tone = np.zeros(M.shape, bool)
        if "bodies" in tp and M.any():
            # Round 15: a body is bounded by found edges; a soft-edged passage beside it is
            # tone. Within each body, the passages that are weak beside the body's own
            # strong parts (below `level` x its strongest departure, and more than `apart`
            # px from anything that strong) are looked at one by one. Such a passage is
            # TONE (a cast shadow, a glow, a highlight on the table), and is taken out of
            # the figure, if where it meets the outside its boundary is lost (no found
            # edge) for at least `lost` of the length, AND that is clearly softer than the
            # rest of its body (by `softer`). The second condition is what keeps a
            # motion-blurred hand whole: there every edge is soft, so no part of it is
            # softer than the rest.
            bp_ = tp["bodies"]
            gy, gx = np.gradient(ndi.gaussian_filter(res, tp["inner_sigma"] * k))
            Gb = np.hypot(gx, gy).astype(F4)
            b0 = ndi.binary_dilation(M, iterations=3) & ~ndi.binary_erosion(M, iterations=3)
            gb = float(np.percentile(Gb[b0], tp["sure_pct"])) if b0.any() else 1.0
            found_px = ndi.maximum_filter(Gb, size=2 * int(round(bp_["edge_reach"] * k)) + 1) >= tp["sure"] * gb
            # found edges inside the figure are walls between passages (the foot of a
            # lamp against the table it stands on)
            q = np.round(np.arctan2(gy, gx) / (np.pi / 4)).astype(int) % 4
            keep = np.zeros(Gb.shape, bool)
            for kk, (dy, dx) in enumerate([(0, 1), (1, 1), (1, 0), (1, -1)]):
                keep |= (q == kk) & (Gb >= np.roll(Gb, (-dy, -dx), (0, 1))) & (Gb > np.roll(Gb, (dy, dx), (0, 1)))
            nms = Gb * keep
            wk = nms > bp_["wall_lo"] * gb
            lab, _ = ndi.label(wk, structure=np.ones((3, 3)))
            good = np.unique(lab[nms > bp_["wall_hi"] * gb])
            walls = ndi.binary_dilation(np.isin(lab, good[good > 0]), structure=np.ones((3, 3), bool))
            del Gb, gx, gy, b0, q, keep, nms, wk, lab
            comp0, n0 = ndi.label(M)
            ci = np.arange(1, n0 + 1)
            top_c = np.r_[0, ndi.maximum(np.abs(r), comp0, ci)]
            if bp_.get("top_pct"):
                # round 16: a body's strength is judged by a high percentile of its departure
                # from the ground, not by its single strongest part (a white dial does not
                # make the whole object weak)
                ar_ = np.abs(r)
                for i_, sl_ in enumerate(ndi.find_objects(comp0)):
                    if sl_ is not None:
                        top_c[i_ + 1] = float(np.percentile(ar_[sl_][comp0[sl_] == i_ + 1], bp_["top_pct"]))
            body_strong = M & (np.abs(r) > bp_["level"] * top_c[comp0])
            weak = M & (ndi.distance_transform_edt(~body_strong) > bp_["apart"] * k) & ~walls
            outer = M & ~ndi.binary_erosion(M)
            edge_ = np.zeros(M.shape, bool)
            edge_[:2] = edge_[-2:] = edge_[:, :2] = edge_[:, -2:] = True
            outer &= ~edge_                                   # the edge of the sheet is not a boundary of anything
            lost_px = outer & ~found_px
            body_out = np.r_[0, ndi.sum(outer, comp0, ci)]
            body_lost = np.r_[0, ndi.sum(lost_px, comp0, ci)]
            # a passage is of one sign: the shadow under a thing (darker than the ground)
            # and the highlight beyond it (lighter) are two passages, not one
            reg, nr = ndi.label(weak & (r > 0))
            reg2, nr2 = ndi.label(weak & (r <= 0))
            reg = np.where(reg2 > 0, reg2 + nr, reg)
            nr += nr2
            del reg2
            if nr:
                idx = np.arange(1, nr + 1)
                area_ = ndi.sum(weak, reg, idx)
                # the passage's share of the outside boundary: outer pixels within `apart` of it
                near = ndi.maximum_filter(reg, size=2 * int(round(bp_["apart"] * k)) + 3)
                n_out = ndi.sum(outer, near, idx)
                n_lost = ndi.sum(lost_px, near, idx)
                body_of = ndi.maximum(comp0, reg, idx).astype(int)
                lostf = n_lost / np.maximum(n_out, 1)
                # "the rest of its body" is the boundary of the body's strong form: what is
                # left of the body's boundary when every weak passage's share is taken away
                p_out = np.r_[0, ndi.sum(n_out, body_of, ci)]
                p_lost = np.r_[0, ndi.sum(n_lost, body_of, ci)]
                rest_n = np.maximum(body_out - p_out, 0)
                rest = np.where(rest_n[body_of] > bp_["min_outer"] * k,
                                np.maximum(body_lost - p_lost, 0)[body_of] / np.maximum(rest_n[body_of], 1), 0.0)
                tone_r = ((area_ > bp_["min_area"] * k * k) & (n_out > bp_["min_outer"] * k)
                          & (lostf >= bp_["lost"]) & (lostf - rest >= bp_["softer"]))
                if os.environ.get("LW_DEBUG"):
                    for i_ in np.argsort(-area_)[:12]:
                        cy_, cx_ = ndi.center_of_mass(reg == i_ + 1)
                        print(f"passage at ({cx_:.0f},{cy_:.0f}) area {area_[i_]:.0f} outer {n_out[i_]:.0f} lost {lostf[i_]:.2f} "
                              f"rest of body {rest[i_]:.2f} tone {bool(tone_r[i_])}")
                self.tone = np.isin(reg, idx[tone_r])
                if self.tone.any():
                    # the fringe between the passage and the strong form goes with the passage
                    self.tone = M & ~body_strong & (ndi.distance_transform_edt(~self.tone) <= bp_["apart"] * k + 1)
                hp_ = bp_.get("hue")
                if hp_ and src.ndim == 3:
                    # A shadow or a highlight keeps the colour of what it falls on. Where a
                    # body clearly has a colour of its own (the median of its chroma is
                    # `body` ground-deviations from the ground's), the parts of it that
                    # have the GROUND's chroma (within `near`) and reach its outside are
                    # tone, however dark and however sharply edged: the cast shadow of an
                    # amber bottle. A body without a colour of its own (a hand in a sepia
                    # photograph, a black wire on white) is left to the rules above.
                    sm = ndi.gaussian_filter(src.astype(F4), (hp_["sigma"] * k, hp_["sigma"] * k, 0))
                    lum_ = sm.mean(2) + 0.08
                    c1, c2 = (sm[..., 0] - sm[..., 1]) / lum_, (sm[..., 0] + sm[..., 1] - 2 * sm[..., 2]) / (2 * lum_)
                    del sm, lum_
                    gnd = ~ndi.binary_dilation(M, iterations=int(hp_["clear"] * k))
                    if gnd.sum() > 1000:
                        hd = np.zeros(M.shape, F4)
                        for c_ in (c1, c2):
                            med_ = float(np.median(c_[gnd]))
                            hd += ((c_ - med_) / (1.4826 * float(np.median(np.abs(c_[gnd] - med_))) + 0.01)) ** 2
                        hd = np.sqrt(hd)
                        own = np.r_[0, ndi.median(hd, comp0, ci)] >= hp_["body"]
                        cand = ndi.binary_opening(M & own[comp0] & (hd < hp_["near"]), iterations=max(1, int(k)))
                        hl, hn = ndi.label(cand)
                        if hn:
                            hi_ = np.arange(1, hn + 1)
                            ok_ = ((ndi.sum(cand, hl, hi_) > bp_["min_area"] * k * k)
                                   & (ndi.sum(outer, ndi.maximum_filter(hl, size=5), hi_) > bp_["min_outer"] * k))
                            if os.environ.get("LW_DEBUG"):
                                print("hue rule: bodies with a colour of their own", int(own.sum()), "tone regions", int(ok_.sum()))
                            self.tone |= ndi.binary_dilation(np.isin(hl, hi_[ok_]), iterations=max(1, int(k))) & M
                    del c1, c2
                    M = ndi.binary_opening(M & ~self.tone, structure=np.ones((3, 3), bool))
                    lab, n = ndi.label(M)
                    if n:
                        i3 = np.arange(1, n + 1)
                        M = np.isin(lab, i3[ndi.sum(M, lab, i3) > tp["min_area"] * k * k])
        if scn is not None:
            self.tone |= (up(scn["shadow"].astype(F4), W, H) > 0.5) & ~M        # round 22: a scene's cast shadows are tone
        self.plane_log = []
        self.plane_mask = np.zeros(M.shape, bool)
        if tp.get("ground_plane") and M.any():
            M = self.ground_plane(M, res, tp, k)             # round 18: the surface a body stands on
        self.far_dark = np.zeros(M.shape, bool)
        self.cast = np.zeros(M.shape, bool)
        self.carried = np.zeros(M.shape, bool)
        self.shade_log = []
        if scn is not None:
            self.shade_log += list(getattr(S, "scene_log", {}).get("shadows", []))
        if tp.get("shade") and "bodies" in tp and M.any():
            M = self.shade(M, res, tp, k, found_px, walls)          # round 21: a dark passage beside a body, read both ways
        if os.environ.get("LW_STASH"):
            self._stash = {"M": M.copy(), "walls": walls.copy(), "found_px": found_px.copy(), "tone": self.tone.copy(), "strong": strong_part.copy()}
        self.seam = np.zeros(M.shape, bool)
        self.shadow_runs, self.hands, self.light, self.inferred, self.conf_log = [], [], [], [], []
        self.palm_log = []
        if tp.get("shadow") and M.any():
            M = self.shadow_seams(M, res, tp, k)             # round 17: a form passes through the ground's value
        self.F = M
        self.comp, self.ncomp = ndi.label(M)
        self.dist_in = ndi.distance_transform_edt(M).astype(F4)
        # gradient of the values, coarse and fine
        Gs = []
        for sg in (tp["coarse_sigma"] * k, tp["edge_sigma"] * k):
            gy, gx = np.gradient(ndi.gaussian_filter(res, sg))
            Gs.append((np.hypot(gx, gy).astype(F4), gx, gy))
        Gc, Gf = Gs[0][0], Gs[1][0]
        band = ndi.binary_dilation(M, iterations=3) & ~ndi.binary_erosion(M, iterations=3)
        self.gref = gref = float(np.percentile(Gf[band], tp["sure_pct"])) if band.any() else 1.0
        gref_c = float(np.percentile(Gc[band], tp["sure_pct"])) if band.any() else 1.0
        self.G = Gf
        # the fine edges inside the figure (used twice: to tell a lobe of tone from a lobe
        # of form, and for the interior drawing)
        gy, gx = np.gradient(ndi.gaussian_filter(res, tp["inner_sigma"] * k))
        Gi = np.hypot(gx, gy).astype(F4)
        gref_i = float(np.percentile(Gi[band], tp["sure_pct"])) if band.any() else 1.0
        if scn is not None and tp["scene"].get("inner") and band.any():
            # round 22: in a scene a body is several things together, and the lines inside it are things' own edges as often
            # as modelling: they are judged against the edges of the regions inside the things (scene_surfaces), with the
            # figure's outline, not against the outline alone
            eb = (up(ndi.binary_dilation(scn["edges"]).astype(F4), W, H) > 0.5) & ndi.binary_erosion(M, iterations=3)
            gref_i = float(np.percentile(Gi[eb | band], tp["sure_pct"]))
            if os.environ.get("LW_DEBUG"):
                print("scene: inner edges judged against", round(gref_i, 4), "(the outline alone:", round(float(np.percentile(Gi[band], tp["sure_pct"])), 4), ")")
        q = np.round(np.arctan2(gy, gx) / (np.pi / 4)).astype(int) % 4
        keep = np.zeros(Gi.shape, bool)
        for kk, (dy, dx) in enumerate([(0, 1), (1, 1), (1, 0), (1, -1)]):
            a = np.roll(Gi, (-dy, -dx), (0, 1))
            b = np.roll(Gi, (dy, dx), (0, 1))
            keep |= (q == kk) & (Gi >= a) & (Gi > b)
        nms_all = Gi * keep
        del q, keep, gx, gy

        def inner_edges(dist_in):
            nms = nms_all * (dist_in > tp["inner_inset"] * k)
            weak = nms > tp["inner_lo"] * gref_i
            lab_, _ = ndi.label(weak, structure=np.ones((3, 3)))
            good = np.unique(lab_[nms > tp["inner_hi"] * gref_i])
            return np.isin(lab_, good[good > 0])

        tone_test = None
        if "continue" in tp and self.ncomp:
            idx = np.arange(1, self.ncomp + 1)
            top_c = np.r_[0, ndi.maximum(np.abs(r), self.comp, idx)]
            tone_test = (nms_all * (self.dist_in > tp["inner_inset"] * k) > tp["inner_lo"] * gref_i,
                         np.abs(r) > tp["continue"]["cut_level"] * top_c[self.comp])
        faint = None
        if "continue" in tp and "faint_sigma" in tp["continue"]:
            Gq = ndi.gaussian_gradient_magnitude(res, tp["continue"]["faint_sigma"] * k).astype(F4)
            gnd = ~ndi.binary_dilation(M, iterations=int(10 * k))
            faint = (Gq, float(np.percentile(Gq[band], tp["sure_pct"])) if band.any() else 1.0,
                     tp["continue"]["faint_noise"] * float(np.percentile(Gq[gnd], 90)) if gnd.sum() > 1000 else 0.0, Gf)
            self.faint_ref = faint[1:3]
        # ---- outline
        self.outline = []
        self.raw = []
        self.dropped = []
        for p in crack_contours(M):
            if len(p) < tp["min_outline"] * k:
                continue
            x, y = resample_chain(p[:, 0], p[:, 1], 1.0, True)
            x, y = gsm(x, 1.5, True), gsm(y, 1.5, True)                      # take the stairs off
            x, y, _ = snap_to_edge(x, y, Gc, gref_c, tp["coarse_reach"] * k, True, 6.0 * k)
            x, y, conf = snap_to_edge(x, y, Gf, gref, tp["fine_reach"] * k, True, 3.0 * k)
            x, y, conf = resample_chain(x, y, 1.0, True, (conf,))
            self.raw.append((x.copy(), y.copy()))
            edge_of_sheet = (x < 2) | (y < 2) | (x > W - 3) | (y > H - 3)
            conf = np.where(edge_of_sheet, 0, conf)
            cont = np.zeros(len(x), bool)
            if "continue" in tp:
                area0 = float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))
                if area0 > 0:                                # outer boundaries only
                    if (conf >= tp["sure"])[~edge_of_sheet].mean() < tp["continue"]["body_found"] if (~edge_of_sheet).any() else True:
                        self.dropped.append((x, y))          # a body with no found edge is not a body: it is tone
                        continue
                    x, y, conf, cont = continue_lost(x, y, conf, edge_of_sheet, M, tone_test, tp["continue"],
                                                     tp["sure"], k, faint, spare=self.far_dark if self.far_dark.any() else None,
                                                     shut=self.cast if self.cast.any() else None)
            tol = (tp["tol_lost"] + (tp["tol"] - tp["tol_lost"]) * _ss(conf / tp["sure"])) * k
            tol = np.where(cont, tp["tol"] * 4 * k, tol)
            x, y = fit_curve(x, y, tol, True)
            x, y = np.clip(x, 0, W - 1), np.clip(y, 0, H - 1)
            nx, ny = chain_normals(x, y, True)
            c = self.comp[np.clip((y + 2 * ny).astype(int), 0, H - 1), np.clip((x + 2 * nx).astype(int), 0, W - 1)]
            c = int(np.bincount(c[c > 0]).argmax()) if (c > 0).any() else 0
            area2 = float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))   # >0: clockwise on screen: an outer boundary
            self.outline.append({"x": x, "y": y, "conf": conf, "comp": c, "hole": area2 < 0,
                                 "area": abs(area2) / 2, "cont": cont})
        # the figure is from here on what the fitted outline encloses, so that the ruling
        # and the modelling stop exactly at the engraved line
        self.F_seen = M
        self.strong = strong_part

        def enclose():
            fim = Image.new("L", (W, H), 0)
            dr = ImageDraw.Draw(fim)
            for ch in sorted(self.outline, key=lambda c: (c["hole"], -c["area"])):
                dr.polygon(list(zip(ch["x"].tolist(), ch["y"].tolist())), fill=0 if ch["hole"] else 1)
            self.F = np.asarray(fim) > 0
            self.comp, self.ncomp = ndi.label(self.F)
            self.dist_in = ndi.distance_transform_edt(self.F).astype(F4)
            # ---- forms inside the figure (round 16)
            self.forms = []
            self.form_lab = np.zeros(self.F.shape, np.int32)
            if tp.get("forms") and self.F.any():
                self.find_forms(res, tp, k, Gc, gref_c)

        enclose()
        if tp.get("shadow") and self.F.any():
            # round 17: the far side of a form whose edge is lost in its own shadow is
            # inferred (see far_side); the figure, and its forms, are then taken again
            if self.far_side(res, tp, k):
                enclose()
            Fin = ndi.binary_erosion(self.F, iterations=max(1, int(2 * k)))
            keep = []
            for ch in self.inferred:
                inside = Fin[np.clip(ch["y"].astype(int), 0, H - 1), np.clip(ch["x"].astype(int), 0, W - 1)]
                ch["inf"] = ndi.binary_opening(ch["inf"] & inside, structure=np.ones(int(tp["shadow"]["min_run"] * k / 4) | 1, bool))
                if ch["inf"].any():
                    keep.append(ch)
            allch = list(self.inferred)
            self.inferred = keep
            if (tp["shadow"].get("hand") or {}).get("order") and self.hands:
                self.order_digits(tp, k, allch, res)           # round 19: the digits front to back
        M = self.F
        # ---- interior edges
        Gf, gref = Gi, gref_i
        edges = inner_edges(self.dist_in)
        self.inner = []
        for ch in link_chains(edges, int(tp["inner_min"] * k)):
            x, y = ch[:, 1], ch[:, 0]
            x, y = gsm(x, 1.2, False), gsm(y, 1.2, False)
            x, y, conf = snap_to_edge(x, y, Gf, gref, 2.0, False, 2.0 * k)
            x, y, conf = resample_chain(x, y, 1.0, False, (conf,))
            x, y = fit_curve(x, y, tp["tol"] * k, False)
            closed = np.hypot(x[0] - x[-1], y[0] - y[-1]) < 0.08 * len(x)
            self.inner.append({"x": x, "y": y, "conf": conf, "closed": bool(closed)})
        si = tp.get("soft_inner")
        if si:
            # Round 15: soft forms. Where the source is blurred (a hand in motion) two
            # forms meet in a soft step or a soft valley that the fine pass cannot find.
            # A second pass at a coarse scale finds the long soft steps, and the long
            # valleys of the values (the dark crease between two fingers); they
            # are drawn as the lightest rank. Whatever repeats a line already drawn is cut.
            vs = ndi.gaussian_filter(res, si["sigma"] * k)
            gy, gx = np.gradient(vs)
            Gs = np.hypot(gx, gy).astype(F4)
            gs = float(np.percentile(Gs[band], tp["sure_pct"])) if band.any() else 1.0
            q = np.round(np.arctan2(gy, gx) / (np.pi / 4)).astype(int) % 4
            keep = np.zeros(Gs.shape, bool)
            for kk, (dy, dx) in enumerate([(0, 1), (1, 1), (1, 0), (1, -1)]):
                keep |= (q == kk) & (Gs >= np.roll(Gs, (-dy, -dx), (0, 1))) & (Gs > np.roll(Gs, (dy, dx), (0, 1)))
            inside = self.dist_in > si["inset"] * k
            nms = Gs * keep * inside
            lab, _ = ndi.label(nms > si["lo"] * gs, structure=np.ones((3, 3)))
            good = np.unique(lab[nms > si["hi"] * gs])
            steps = np.isin(lab, good[good > 0])
            # valleys and ridges: where the second derivative across the line is strong
            gyy, gyx = np.gradient(gy)
            gxy, gxx = np.gradient(gx)
            tr, det = gxx + gyy, gxx * gyy - gxy * gyx
            disc = np.sqrt(np.maximum(tr * tr / 4 - det, 0))
            l1, l2 = tr / 2 + disc, tr / 2 - disc
            cur = np.where(np.abs(l1) > np.abs(l2), l1, l2)                 # the stronger principal curvature
            cs = float(np.percentile(np.abs(cur[band]), tp["sure_pct"])) if band.any() else 1.0
            # direction across the line: the eigenvector of that curvature
            ang = 0.5 * np.arctan2(2 * gxy, gxx - gyy) + np.where(np.abs(l1) > np.abs(l2), 0, np.pi / 2)
            q = np.round(ang / (np.pi / 4)).astype(int) % 4
            ac = np.clip(cur, 0, None).astype(F4)                           # valleys only: the dark crease between two forms
            keep = np.zeros(ac.shape, bool)
            for kk, (dy, dx) in enumerate([(0, 1), (1, 1), (1, 0), (1, -1)]):
                keep |= (q == kk) & (ac >= np.roll(ac, (-dy, -dx), (0, 1))) & (ac > np.roll(ac, (dy, dx), (0, 1)))
            nmc = ac * keep * inside
            lab, _ = ndi.label(nmc > si["valley_lo"] * cs, structure=np.ones((3, 3)))
            good = np.unique(lab[nmc > si["valley_hi"] * cs])
            creases = np.isin(lab, good[good > 0])
            occ = Image.new("L", (W, H), 0)
            do = ImageDraw.Draw(occ)
            wd = int(2 * si["dup"] * k)
            for ch in self.inner + self.outline:
                do.line(list(zip(ch["x"].tolist(), ch["y"].tolist())), fill=255, width=wd)
            for ch in self.forms:
                lab, nl_ = ndi.label(ch["free"])
                for i_ in range(1, nl_ + 1):
                    j_ = np.nonzero(lab == i_)[0]
                    do.line(list(zip(ch["x"][j_].tolist(), ch["y"][j_].tolist())), fill=255, width=wd)
            for kind, emap in (("step", steps), ("crease", creases)):
                for ch in link_chains(emap, int(si["min"] * k)):
                    x, y = gsm(ch[:, 1], 2.0, False), gsm(ch[:, 0], 2.0, False)
                    x, y = resample_chain(x, y, 1.0, False)
                    x, y = fit_curve(x, y, si["tol"] * k, False)
                    free = np.asarray(occ)[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)] == 0
                    free = ndi.binary_opening(free, structure=np.ones(int(si["min"] * k / 3) | 1, bool))
                    if free.sum() < si["min"] * k:
                        continue
                    self.inner.append({"x": x, "y": y, "conf": np.full(len(x), 0.0), "closed": False, "soft": kind,
                                       "free": free})
                    do.line(list(zip(x.tolist(), y.tolist())), fill=255, width=wd)
            for sg_, lo_, hi_, min_ in si.get("fine", []):
                # Round 16: creases. The thin dark lines of the surface itself (the folds
                # over a knuckle, the edge of a nail, the fold of the palm) are valleys of
                # the values at a fine scale: the larger principal curvature of the values
                # smoothed by sg_, thinned across the line, linked and curve-fitted like
                # every other line; kept from lo_/hi_ of the 99th percentile of that
                # curvature inside the figure, and at least min_ px long. Lightest rank.
                vs = ndi.gaussian_filter(res, sg_ * k)
                gy, gx = np.gradient(vs)
                gyy, gyx = np.gradient(gy)
                gxy, gxx = np.gradient(gx)
                tr, det = gxx + gyy, gxx * gyy - gxy * gyx
                disc = np.sqrt(np.maximum(tr * tr / 4 - det, 0))
                ac = np.clip(tr / 2 + disc, 0, None).astype(F4)
                ang = 0.5 * np.arctan2(2 * gxy, gxx - gyy)
                q = np.round(ang / (np.pi / 4)).astype(int) % 4
                keep = np.zeros(ac.shape, bool)
                for kk, (dy, dx) in enumerate([(0, 1), (1, 1), (1, 0), (1, -1)]):
                    keep |= (q == kk) & (ac >= np.roll(ac, (-dy, -dx), (0, 1))) & (ac > np.roll(ac, (dy, dx), (0, 1)))
                nmc = ac * keep * inside
                cs = float(np.percentile(ac[inside], 99)) if inside.any() else 1.0
                lab, _ = ndi.label(nmc > lo_ * cs, structure=np.ones((3, 3)))
                good = np.unique(lab[nmc > hi_ * cs])
                for ch in link_chains(np.isin(lab, good[good > 0]), int(min_ * k)):
                    x, y = gsm(ch[:, 1], 1.5, False), gsm(ch[:, 0], 1.5, False)
                    x, y = resample_chain(x, y, 1.0, False)
                    x, y = fit_curve(x, y, tp["tol"] * 2 * k, False)
                    free = np.asarray(occ)[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)] == 0
                    free = ndi.binary_opening(free, structure=np.ones(int(min_ * k / 3) | 1, bool))
                    if free.sum() < min_ * k:
                        continue
                    fo = si.get("fold")
                    if fo:
                        # round 17: a crease is drawn on a lit form (most of it lies in a
                        # lit lobe of the figure) and is at least `min` long where it is free
                        lob_ = getattr(self, "lobes", None)
                        on = (lob_[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)] > 0) if lob_ is not None else np.zeros(len(x), bool)
                        if free.sum() < fo["min"] * k or on[free].mean() < fo["lit"]:
                            continue
                    self.inner.append({"x": x, "y": y, "conf": np.full(len(x), 0.0), "closed": False, "soft": "fold",
                                       "free": free})
                    do.line(list(zip(x.tolist(), y.tolist())), fill=255, width=wd)

    def ground_plane(self, M, res, tp, k):
        """Round 18. The surface a body stands on. A thing on a table has its own shadow
        under it (the contact shadow), and the lit table beyond that shadow is not part
        of the thing. A lighter-than-ground passage of a body leaves the figure (and is
        marked as tone) when all of this holds:
          * it runs to the edge of the sheet, at a side or at the bottom;
          * it is flat: at least `flat` times as wide as it is high (median height), and
            at least `span` of its body's width;
          * along at least `dark` of its width, what lies just above it (within `reach`
            px) is figure DARKER than the ground: it lies under a contact shadow;
          * under it there is nothing more of the body (along at most `below` of its width).
        A hand cannot meet the third and fourth together: a lit thumb or forearm that
        runs off the sheet has the open ground above it, or the hand's own shadow side
        under it. self.plane_log keeps every passage looked at, with its numbers."""
        gp = tp["ground_plane"]
        H, W = M.shape
        rs = ndi.gaussian_filter(res, gp["sigma"] * k)
        comp, n = ndi.label(M)
        out = M.copy()
        reach = int(round(gp["reach"] * k))
        for c, sl in enumerate(ndi.find_objects(comp), 1):
            m = comp[sl] == c
            if m.sum() < gp["min_body"] * k * k:
                continue
            bw = int(m.any(0).sum())
            y0, x0 = sl[0].start, sl[1].start
            r_ = rs[sl]
            dark = m & (r_ < -tp["figure_lo"])
            lab, nl = ndi.label(m & (r_ > tp["figure_lo"]))
            for i, sl2 in enumerate(ndi.find_objects(lab), 1):
                p = lab[sl2] == i
                if p.sum() < gp["min_area"] * k * k:
                    continue
                ya, xa = sl2[0].start, sl2[1].start
                at_edge = (x0 + xa <= 1) or (x0 + sl2[1].stop >= W - 1) or (y0 + sl2[0].stop >= H - 1)
                cols = p.any(0)
                wid = int(cols.sum())
                hgt = float(np.median(p.sum(0)[cols]))
                top = ya + p.argmax(0)                                   # (rows in the body's box)
                bot = ya + p.shape[0] - 1 - p[::-1].argmax(0)
                above = below = 0
                for j in np.nonzero(cols)[0]:
                    xc = xa + j
                    above += bool(dark[max(0, top[j] - reach):top[j], xc].any())
                    below += bool(m[min(m.shape[0], bot[j] + reach):, xc].any())
                rec = {"at": [int(x0 + xa + wid / 2), int(y0 + ya + p.shape[0] / 2)], "width": wid, "height": round(hgt, 1), "body_width": bw,
                       "at_sheet_edge": bool(at_edge), "dark_above": round(above / max(wid, 1), 3), "body_below": round(below / max(wid, 1), 3)}
                rec["plane"] = bool(at_edge and wid >= gp["flat"] * hgt and wid >= gp["span"] * bw
                                    and rec["dark_above"] >= gp["dark"] and rec["body_below"] <= gp["below"])
                self.plane_log.append(rec)
                if os.environ.get("LW_DEBUG"):
                    print("ground plane:", rec)
                if rec["plane"]:
                    full = np.zeros(m.shape, bool)
                    full[sl2] = p
                    full = ndi.binary_dilation(full, iterations=max(1, int(gp["fringe"] * k))) & m & ~dark
                    out[sl] &= ~full
                    self.tone[sl] |= full
                    self.plane_mask[sl] |= full
        if self.plane_log and any(r["plane"] for r in self.plane_log):
            out = ndi.binary_opening(out, structure=np.ones((3, 3), bool))
            lab, n = ndi.label(out)
            if n:
                idx = np.arange(1, n + 1)
                out = np.isin(lab, idx[ndi.sum(out, lab, idx) > tp["min_area"] * k * k])
        return out

    def shade(self, M, res, tp, k, found_px, walls):
        """Round 21. A dark passage beside a body, read both ways. The darks are the values
        (smoothed by `sigma`) below the ground's by more than `level` of the darkest
        departure nearby (within `window`: the half level of a soft step), never by less
        than `lo` (round 20's reading). What a dark passage beside a body IS depends on
        whether a surface lies under it:

          a surface  the body stands on a ground plane (round 18 found one against it).
                     The plane is followed, at `plane_lo`, as far as it shows (no further
                     up than `plane_up` of its own depth above its top line). A passage of
                     the figure that lies ON the plane (the plane begins within `reach` px
                     under it) and has over it, no higher than `plane_up` of the plane's
                     depth, either open ground (it lies free on the plane) or a found edge
                     of the body (the body's base: where that edge is found over a stretch
                     and is straight, it is carried across its gaps and `carry` of its
                     length past its ends), that is flat (`flat` times as wide as high)
                     and mostly dark (`dark`), is a CAST SHADOW: it leaves the figure, as
                     tone. No dark passage of such a body is taken as its far side.
          no surface the body is in the air, and a soft dark passage against its side
                     turned from the light is the body's own FAR SIDE: the darks joined to
                     the body beyond the figure as first seen (without tone and the other
                     bodies), opened by a disc of `open` px, in pieces of at least
                     `min_area`, each lying against a boundary of the body that is at
                     least `lost` lost and turned from the light, join the figure, with
                     what the body, such a piece and the sheet's edge shut in. The figure
                     cut of round 15 spares them (continue_lost, `spare`), and their edge
                     is traced, snapped and fitted like every other edge.
        Only a body lit from one side (chain_light at least `light_min`) is read as having
        a far side. Rows in self.shade_log; self.far_dark = what joined the figure."""
        sd = tp["shade"]
        H, W = M.shape
        rc = ndi.gaussian_filter(res, sd["sigma"] * k)
        q = np.clip(-rc, 0, None)
        wn = 2 * int(round(sd["window"] * k)) + 1
        top = ndi.gaussian_filter(ndi.maximum_filter(q, size=wn), wn / 6.0)
        dark = q > np.maximum(sd["lo"], sd["level"] * top)
        comp, n = ndi.label(M)
        out = M.copy()
        reach = int(round(sd["reach"] * k))
        plane = np.zeros(M.shape, bool)
        if self.plane_mask.any():
            rows = np.nonzero(self.plane_mask.any(1))[0]
            hp_ = float(np.median(self.plane_mask.sum(0)[self.plane_mask.any(0)]))
            lvl = np.zeros(M.shape, bool)
            lvl[max(0, int(rows[0] - sd["plane_up"] * hp_)):] = True       # (not followed further up than its own depth above its top line)
            lab, _ = ndi.label(((rc > sd["plane_lo"]) & ~M & lvl) | self.plane_mask)
            ids = np.unique(lab[self.plane_mask])
            plane = np.isin(lab, ids[ids > 0])
            near_plane = ndi.binary_dilation(self.plane_mask, iterations=reach + 2)
            hmax = int(sd["plane_up"] * hp_)
        rsl = ndi.gaussian_filter(res, tp["shadow"]["sigma"] * k) if tp.get("shadow") else rc
        removed = False
        if os.environ.get("LW_STASH"):
            self._shade = {"plane": plane, "dark": dark, "M0": M.copy()}
        for c, sl in enumerate(ndi.find_objects(comp), 1):
            m = comp[sl] == c
            if m.sum() < sd["min_body"] * k * k:
                continue
            y0, x0 = sl[0].start, sl[1].start
            if plane.any() and (near_plane[sl] & m).any():
                # ---- a surface under the body: the cast shadow lying on it
                dm = comp[:, sl[1]] == c                                 # (whole columns)
                dd = dm & dark[:, sl[1]]
                wl = walls[:, sl[1]] & ndi.binary_dilation(dm, iterations=2)
                wlab, wn_ = ndi.label(wl, structure=np.ones((3, 3)))          # (an edge long enough to be the base of anything)
                if wn_:
                    wo = ndi.find_objects(wlab)
                    long_ = np.array([False] + [(o[1].stop - o[1].start) >= sd["base_min"] * k for o in wo])
                    wl = long_[wlab]
                pb = plane[:, sl[1]]
                under = np.zeros(dm.shape, bool)                         # the plane begins within `reach` px under this pixel
                for s_ in range(1, reach + 1):
                    under[:-s_] |= pb[s_:]
                bot = dm & ~np.r_[dm[1:], np.zeros((1, dm.shape[1]), bool)] & under
                mk = np.zeros(dm.shape, bool)
                skip = int(round(sd["base_skip"] * k))
                base, open_, unk, crr = {}, {}, {}, {}
                for b, j in zip(*np.nonzero(bot)):
                    col = dm[:b + 1, j][::-1]
                    r_ = int((~col).argmax()) if not col.all() else b + 1   # the figure runs up from there for r_ px
                    if r_ <= hmax:
                        open_[j] = (b - r_ + 1, b)                       # open ground over it: a passage lying free on the plane
                        continue
                    wc = wl[b - min(r_, hmax) + 1:b + 1 - skip, j][::-1]
                    if wc.any():
                        base[j] = (b - skip - int(wc.argmax()) + 1, b)   # a found edge over it: the body's base
                    else:
                        unk[j] = b
                if len(base) >= tp["shadow"]["min_run"] * k:
                    # the base edge, where it is found over a stretch, is a line: carried across its gaps and on past its
                    # ends (no further than `carry` of its found length), if the found part is straight to `straight` px
                    jb = np.array(sorted(base))
                    yb_ = np.array([base[j][0] for j in jb], float)
                    # (the straight line most of them lie on, within `straight` px: pairs tried in a fixed order)
                    rg, best_ = np.random.default_rng(0), None
                    for _ in range(300):
                        a_, b_ = rg.integers(0, len(jb), 2)
                        if abs(int(jb[a_]) - int(jb[b_])) < 10 * k:
                            continue
                        sl_ = (yb_[b_] - yb_[a_]) / (jb[b_] - jb[a_])
                        okf = np.abs(yb_ - (yb_[a_] + sl_ * (jb - jb[a_]))) <= sd["straight"] * k
                        if best_ is None or okf.sum() > best_.sum():
                            best_ = okf
                    okf = best_ if best_ is not None else np.ones(len(jb), bool)
                    cf = np.polyfit(jb[okf], yb_[okf], 1)
                    rsd = np.abs(yb_ - np.polyval(cf, jb))
                    okf = rsd <= sd["straight"] * k
                    mad = float(np.median(rsd[okf]))
                    span = int(jb[okf].max() - jb[okf].min())
                    self.shade_log.append({"kind": "base edge of the body over the plane", "found_px": int(okf.sum()), "span_px": span, "straight_px": round(mad, 2),
                                           "carried": bool(okf.sum() >= tp["shadow"]["min_run"] * k)})
                    if os.environ.get("LW_DEBUG"):
                        print("shade base line:", cf, "inliers", int(okf.sum()), "of", len(jb), "outlier cols", (jb[~okf] + x0)[::10], "unk cols", sorted(np.array(list(unk)) + x0)[::20])
                    for j in jb[~okf]:
                        unk[j] = base.pop(j)[1]                          # (a stray edge inside the body is not its base)
                    if okf.sum() >= tp["shadow"]["min_run"] * k:
                        for j, b in unk.items():
                            if jb[okf].min() - sd["carry"] * span <= j <= jb[okf].max() + sd["carry"] * span:
                                t = int(round(float(np.polyval(cf, j))))
                                if b - hmax < t <= b - skip:
                                    base[j] = (t, b)
                                    crr[j] = t
                for dct in (open_, base):
                    for j, (t, b) in dct.items():
                        mk[t:b + 1, j] = True
                lab, nl = ndi.label(mk)
                for i, sl2 in enumerate(ndi.find_objects(lab), 1):
                    p = lab[sl2] == i
                    cols = p.any(0)
                    wid, hgt = int(cols.sum()), float(np.median(p.sum(0)[cols]))
                    dsh = float(dd[sl2][p].mean())
                    rec = {"kind": "cast shadow on the plane", "at": [int(x0 + sl2[1].start + wid / 2), int(sl2[0].start + p.shape[0] / 2)],
                           "width": wid, "height": round(hgt, 1), "area": int(p.sum()), "dark": round(dsh, 2),
                           "under_a_found_base": round(float(np.mean([(j_ + sl2[1].start) in base for j_ in np.nonzero(cols)[0]])), 2),
                           "taken": bool(p.sum() >= sd["min_area"] * k * k and wid >= sd["flat"] * hgt and dsh >= sd["dark"])}
                    self.shade_log.append(rec)
                    if os.environ.get("LW_DEBUG"):
                        print("shade:", rec)
                    if rec["taken"]:
                        full = np.zeros(dm.shape, bool)
                        full[sl2] = p
                        out[:, sl[1]] &= ~full
                        self.tone[:, sl[1]] |= full
                        self.cast[:, sl[1]] |= full
                        for j_ in np.nonzero(cols)[0] + sl2[1].start:
                            if j_ in crr:
                                self.carried[max(0, crr[j_] - 2):crr[j_] + 1, x0 + j_] = True
                        removed = True
                continue
            # ---- no surface: the body's own far side
            m0 = np.zeros((H, W), bool)
            m0[sl] = m
            cc = [p_ for p_ in crack_contours(m0)]
            if not cc:
                continue
            p_ = max(cc, key=len)
            bx, by = resample_chain(p_[:, 0], p_[:, 1], 1.0, True)
            bx, by = gsm(bx, 4.0 * k, True), gsm(by, 4.0 * k, True)
            if float(np.sum(bx * np.roll(by, -1) - np.roll(bx, -1) * by)) < 0:
                bx, by = bx[::-1], by[::-1]
            L, st = chain_light(bx, by, rsl, k, W, H)
            if st < sd["light_min"]:
                self.shade_log.append({"kind": "body not lit from one side", "at": [int(bx.mean()), int(by.mean())], "light": round(st, 3), "taken": False})
                continue
            nx, ny = chain_normals(bx, by, True)
            f0, f1 = tp["shadow"]["facing"]
            yi, xi = np.clip(by.astype(int), 0, H - 1), np.clip(bx.astype(int), 0, W - 1)
            at_edge = (bx < 2) | (by < 2) | (bx > W - 3) | (by > H - 3)
            wv = _ss((nx * L[0] + ny * L[1] - f0) / (f1 - f0)) * ~found_px[yi, xi] * ~at_edge      # lost, and turned from the light
            others = (M & ~m0) | self.tone
            cand = (dark | m0) & ~ndi.binary_dilation(others, iterations=max(1, int(2 * k)))
            lab, _ = ndi.label(cand)
            ids = np.unique(lab[m0])
            add = disc_open(np.isin(lab, ids[ids > 0]) & ~m0, max(1.0, sd["open"] * k))
            lab, nl = ndi.label(add)
            keep = np.zeros((H, W), bool)
            for i, sl2 in enumerate(ndi.find_objects(lab), 1):
                p = lab[sl2] == i
                ar = int(p.sum())
                if ar < sd["min_area"] * k * k:
                    continue
                full = np.zeros((H, W), bool)
                full[sl2] = p
                tch = ndi.binary_dilation(full, iterations=max(2, int(5 * k)))[yi, xi] & ~at_edge
                sh = float((wv[tch] > 0.5).mean()) if tch.any() else 0.0
                ok = bool(tch.sum() >= tp["shadow"]["min_run"] * k and sh >= sd["lost"])
                cy_, cx_ = ndi.center_of_mass(full)
                rec = {"kind": "far side", "at": [int(cx_), int(cy_)], "area": ar, "against_body_px": int(tch.sum()), "lost_and_turned_away": round(sh, 2), "light": round(st, 3), "taken": ok}
                self.shade_log.append(rec)
                if os.environ.get("LW_DEBUG"):
                    print("shade:", rec)
                if ok:
                    keep |= full
            if not keep.any():
                continue
            # ...and what the body, its far side and the edge of the sheet shut in between them
            bk = ndi.binary_closing(np.pad(m0 | keep, 4), iterations=max(1, int(k)))[4:-4, 4:-4] | m0 | keep
            bd = int(3 * k)
            wall = np.zeros((H, W), bool)
            wall[:, :bd], wall[:, -bd:] = bk[:, :bd + 2].any(), bk[:, -bd - 2:].any()
            wall[:bd] |= bk[:bd + 2].any()
            wall[-bd:] |= bk[-bd - 2:].any()
            whole = ndi.binary_fill_holes(bk | wall) & ~wall & ~others
            whole |= wall & ndi.binary_dilation(whole, iterations=bd + 1)
            whole |= m0
            lab, _ = ndi.label(whole)
            whole = lab == int(np.bincount(lab[m0]).argmax())
            self.far_dark |= whole & ~M
            out |= whole
        if removed:
            out = ndi.binary_opening(out, structure=np.ones((3, 3), bool))
            lab, n = ndi.label(out)
            if n:
                idx = np.arange(1, n + 1)
                out = np.isin(lab, idx[ndi.sum(out, lab, idx) > tp["min_area"] * k * k])
        return out

    def shadow_seams(self, M, res, tp, k):
        """Round 17. A form lit from one side fades, across its shadow line, from lighter
        than the ground to darker than the ground, and somewhere on the way it has exactly
        the ground's value: there the eye of the engine saw nothing and cut the form in
        two. Such a seam is flesh, not air, when all of this holds:
          * the body has a light direction (chain_light, at least `light_min` one-sided);
          * going from the seam TOWARD the light, the first figure met (within `seam` px)
            is the lit, lighter-than-ground part of that body; going AWAY from the light,
            the first figure met (within `seam` px) is the same body again;
          * the seam itself is near the ground's value (under `seam_value`), is not a
            passage of tone, and the figure's edges along it are lost (no found edge
            along at least `seam_lost` of them): a real gap between two fingers has a
            lit edge with a step on at least one side, or the dark form is the upper one.
        Returns the figure with the seams filled; self.seam keeps what was filled.

        Round 18 (`confidence`): the two limits above (`light_min`, `seam_lost`) are one
        number. The confidence that a passage is the body's own flesh in shadow is
            c = (how one-sided the body's light is) x (the passage's own evidence),
        the light read off the body's outline with its candidate passages filled in (the
        hypothesis under test), the passage's own evidence the share of its walls that
        are lost, squared (a seam has two walls, and both must be lost), or the share
        of it that lies in the palm of a hand found on the body
        (`palm`: find_hands on the figure as it stands), whichever is more. The hand
        itself is only believed as far as the light is one-sided (slender lit lobes are
        found on other objects too), so the palm's share counts times the light once more.
        A passage is filled at c >= `min`; far_side() completes a body whose light alone
        reaches `min`.
        self.conf_log keeps every decision with its c."""
        sp = tp["shadow"]
        H, W = M.shape
        cf = sp.get("confidence")
        self.conf_log = []
        rs = ndi.gaussian_filter(res, sp["sigma"] * k)
        G = ndi.gaussian_gradient_magnitude(res, sp["edge_sigma"] * k).astype(F4)
        band = ndi.binary_dilation(M, iterations=3) & ~ndi.binary_erosion(M, iterations=3)
        gref = float(np.percentile(G[band], tp["sure_pct"])) if band.any() else 1.0
        comp, _ = ndi.label(M)
        D = int(round(sp["seam"] * k))
        out = M.copy()
        palms = {}
        if cf and sp.get("palm") and tp.get("forms"):
            self.find_hands(tp, k, F=M, comp=comp, lob=lit_lobes(M, res, tp["forms"], k)[0])
            for hd in self.hands:
                km = Image.new("L", (W, H), 0)
                ImageDraw.Draw(km).polygon([tuple(v) for v in hd["palm"].tolist()], fill=1)
                palms[hd["body"]] = palms.get(hd["body"], False) | (np.asarray(km) > 0)
            self.hands, self.digit_of = [], {}
        for p in crack_contours(M):
            if len(p) < tp["min_outline"] * k:
                continue
            x, y = resample_chain(p[:, 0], p[:, 1], 1.0, True)
            x, y = gsm(x, 3.0, True), gsm(y, 3.0, True)
            if float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y)) <= 0:
                continue                                     # outer boundaries only
            L, st = chain_light(x, y, rs, k, W, H)
            if os.environ.get("LW_DEBUG"):
                print(f"body at ({x.mean():.0f},{y.mean():.0f}): light toward ({L[0]:.2f},{L[1]:.2f}), one-sided {st:.2f}")
            if not cf and st < sp["light_min"]:
                continue
            nx, ny = chain_normals(x, y, True)
            c = comp[np.clip((y + 2 * ny).astype(int), 0, H - 1), np.clip((x + 2 * nx).astype(int), 0, W - 1)]
            if not (c > 0).any():
                continue
            c = int(np.bincount(c[c > 0]).argmax())
            y0, y1 = max(0, int(y.min()) - D - 2), min(H, int(y.max()) + D + 3)
            x0, x1 = max(0, int(x.min()) - D - 2), min(W, int(x.max()) + D + 3)
            m = comp[y0:y1, x0:x1] == c
            anyb = M[y0:y1, x0:x1]
            sign = np.where(m, np.where(rs[y0:y1, x0:x1] > 0, 1, -1), 0).astype(np.int8)
            sign = np.where(anyb & ~m, 2, sign).astype(np.int8)
            up_, dn_ = np.zeros(sign.shape, np.int8), np.zeros(sign.shape, np.int8)
            for d in range(1, D + 1):
                dx, dy = int(round(L[0] * d)), int(round(L[1] * d))
                s1, s2 = shifted(sign, dx, dy), shifted(sign, -dx, -dy)
                up_ = np.where(up_ == 0, s1, up_)
                dn_ = np.where(dn_ == 0, s2, dn_)
            cand = ~anyb & (up_ == 1) & ((dn_ == 1) | (dn_ == -1)) & (np.abs(rs[y0:y1, x0:x1]) < sp["seam_value"]) & ~self.tone[y0:y1, x0:x1]
            cand = ndi.binary_opening(cand, iterations=max(1, int(k)))
            lab, n = ndi.label(cand)
            if cf:
                # the body's light, with its candidate passages filled in
                big = np.isin(lab, 1 + np.nonzero(np.bincount(lab.ravel())[1:] >= sp["seam_area"] * k * k)[0])
                st2 = st
                if big.any():
                    for p2 in crack_contours(np.pad(m | big, 1)):
                        if len(p2) < tp["min_outline"] * k:
                            continue
                        x2, y2 = resample_chain(p2[:, 0] - 1.0 + x0, p2[:, 1] - 1.0 + y0, 1.0, True)
                        x2, y2 = gsm(x2, 3.0, True), gsm(y2, 3.0, True)
                        if float(np.sum(x2 * np.roll(y2, -1) - np.roll(x2, -1) * y2)) > 0:
                            st2 = max(st2, chain_light(x2, y2, rs, k, W, H)[1])
                self.conf_log.append({"kind": "body", "at": [int(x.mean()), int(y.mean())], "light": round(st, 3), "light_filled": round(st2, 3)})
                if os.environ.get("LW_DEBUG"):
                    print(f"  light with the candidate passages filled {st2:.2f}")
            for i in range(1, n + 1):
                ci = lab == i
                if ci.sum() < sp["seam_area"] * k * k:
                    continue
                walls = ndi.binary_dilation(ci, iterations=int(round(sp["edge_reach"] * k))) & ~ndi.binary_erosion(ci, iterations=2)
                lost = float((G[y0:y1, x0:x1][walls] < sp["edge_found"] * gref).mean()) if walls.any() else 0.0
                if os.environ.get("LW_DEBUG"):
                    cy_, cx_ = ndi.center_of_mass(ci)
                    print(f"seam at ({cx_ + x0:.0f},{cy_ + y0:.0f}) area {int(ci.sum())} walls lost {lost:.2f}")
                if cf:
                    pm = palms.get(c)
                    in_palm = float(pm[y0:y1, x0:x1][ci].mean()) if pm is not None else 0.0
                    conf = st2 * max(lost * lost, st2 * in_palm)
                    cy_, cx_ = ndi.center_of_mass(ci)
                    self.conf_log.append({"kind": "passage", "at": [int(cx_ + x0), int(cy_ + y0)], "area": int(ci.sum()), "light": round(st2, 3),
                                          "walls_lost": round(lost, 3), "in_palm": round(in_palm, 3), "c": round(conf, 3), "filled": bool(conf >= cf["min"])})
                    if os.environ.get("LW_DEBUG"):
                        print(f"    in palm {in_palm:.2f}, confidence {conf:.2f} (limit {cf['min']})")
                    if conf < cf["min"]:
                        continue
                elif lost < sp["seam_lost"]:
                    continue
                ci = ndi.binary_dilation(ci, iterations=2) & ~anyb | ci
                out[y0:y1, x0:x1] |= ci
                self.seam[y0:y1, x0:x1] |= ci
        if self.seam.any():
            out = ndi.binary_closing(out, structure=np.ones((3, 3), bool), iterations=max(1, int(k))) | out
            # what a filled seam shuts in is part of the same passage
            holes, nh = ndi.label(~out)
            if nh > 1:
                idx = np.arange(1, nh + 1)
                near = ndi.sum(ndi.binary_dilation(self.seam, iterations=3), holes, idx)
                ar = ndi.sum(~out, holes, idx)
                shut = (ar < ar.max()) & (near > 0) & (ar < sp["seam_hole"] * k * k)
                out |= np.isin(holes, idx[shut])
                self.seam |= np.isin(holes, idx[shut])
        return out

    def find_hands(self, tp, k, F=None, comp=None, lob=None):
        """Round 17. The hand prior, fitted to what was found. It applies to a body that has
        at least `min_digits` digit-like lit lobes: elongated (length at least `elong`
        times the width, by the lobe's principal axes), at least `min_len` long, and of
        like width (within `w_spread` of their median). Nothing else makes a body a hand.
        Each such lobe is the lit side of one digit, which is modelled as a tapered
        capsule: axis = the lobe's long axis, tip = the end farther from the body's
        middle; full width = the hand's digit width (digits of one hand are of like width:
        the median lobe width / lobe_frac, a lit lobe being about that share of a digit;
        `thumb` times that for the widest digit if it stands out), and never less than
        the digit's own lobe / lobe_whole (a lobe as wide as that is the digit lit almost
        whole); the width runs from taper[0] at the base to taper[1] at the tip,
        with a slight swelling at the two knuckles (`knuckles`, fractions of the length
        from the base). The palm is a rounded quad from the digits' bases back along
        their mean direction by `palm_len` of their mean length. The prior only gives
        far_side() a width for a digit whose far edge is lost; it moves no found edge.

        Round 18 (`split`): a lit lobe that is too wide to be a digit may still be one
        digit wide at one end (the index finger, lit in one piece with the back of the
        hand). What an opening by a disc as wide as the widest digit allowed (`w_spread`
        times the median lit width of the body's digits) takes off such a lobe is looked
        at as a lobe of its own, by the same tests. The digit labels (the lobes, with the
        split-off digits under new numbers) are kept in self.digit_lab.
        F, comp, lob: the figure, its bodies and its lit lobes, if not the final ones
        (the seam stage looks for the palm before the outline is traced)."""
        sp = tp["shadow"]
        hp = sp.get("hand")
        lob = getattr(self, "lobes", None) if lob is None else lob
        F = self.F if F is None else F
        comp = self.comp if comp is None else comp
        self.hands, self.digit_of = [], {}
        self.digit_lab = lob
        if not hp or lob is None or lob.max() == 0:
            return
        cand = {}
        wide = {}
        dlab = lob.copy() if hp.get("split") else lob
        self.digit_lab = dlab
        nlab = int(lob.max())
        for i, sl in enumerate(ndi.find_objects(lob)):
            if sl is None:
                continue
            ys, xs = np.nonzero(lob[sl] == i + 1)
            if len(ys) < 30:
                continue
            xs, ys = xs + sl[1].start, ys + sl[0].start
            body = int(np.bincount(comp[ys, xs]).argmax())
            wide.setdefault(body, []).append(i + 1)
            cx, cy = float(xs.mean()), float(ys.mean())
            cov = np.cov(np.stack([xs - cx, ys - cy]))
            ev, evec = np.linalg.eigh(cov)
            u = evec[:, 1]
            t = (xs - cx) * u[0] + (ys - cy) * u[1]
            t0, t1 = float(np.percentile(t, 1)), float(np.percentile(t, 99))
            wid = 3.46 * float(np.sqrt(max(ev[0], 1e-6)))
            if os.environ.get("LW_DEBUG"):
                print(f"lobe {i + 1} at ({cx:.0f},{cy:.0f}) body {body} length {t1 - t0:.0f} width {wid:.0f}")
            if body == 0 or (t1 - t0) < hp["elong"] * wid or (t1 - t0) < hp["min_len"] * k or wid < hp["min_w"] * k:
                continue
            cand.setdefault(body, []).append({"lobe": i + 1, "c": np.array([cx, cy]), "u": u, "t0": t0, "t1": t1, "w_lit": wid})
        for body, ds in cand.items():
            ys, xs = np.nonzero(comp == body)
            mid = np.array([xs.mean(), ys.mean()])
            # a digit is slender beside its body, and its lit lobe runs out to the body's
            # edge at one end (a finger has a tip; a highlight along a capsule, or a part
            # in the middle of a long object, has not)

            def slender_free(d):
                if d["w_lit"] > hp["slender"] * np.sqrt(len(ys)):
                    return False
                free = False
                for t_ in [d["t0"] - m_ * d["w_lit"] for m_ in hp["tip"]] + [d["t1"] + m_ * d["w_lit"] for m_ in hp["tip"]]:
                    q_ = d["c"] + d["u"] * t_
                    xi, yi = int(round(q_[0])), int(round(q_[1]))
                    free |= not (0 <= xi < self.W and 0 <= yi < self.H) or not F[yi, xi]
                return free

            ok = [d for d in ds if slender_free(d)]
            if os.environ.get("LW_DEBUG"):
                print(f"body {body}: digit-like lobes {[d['lobe'] for d in ds]}, slender with a free end {[d['lobe'] for d in ok]}, limit {hp['slender'] * np.sqrt(len(ys)):.0f}")
            if hp.get("split") and len(ok) >= hp["split"]["min_digits"]:
                # round 18: a lobe too wide for a digit, one digit wide at one end
                r_ = 0.5 * hp["w_spread"] * float(np.median([d["w_lit"] for d in ok]))
                taken = [d["lobe"] for d in ok]
                for li in wide.get(body, []):
                    if li in taken:
                        continue
                    sl = ndi.find_objects((lob == li).astype(np.int8))[0]
                    y0, x0 = max(0, sl[0].start - 2), max(0, sl[1].start - 2)
                    m_ = np.pad(lob[y0:sl[0].stop + 2, x0:sl[1].stop + 2] == li, 1)
                    rest, nr_ = ndi.label(ndi.binary_opening(m_ & ~disc_open(ndi.binary_fill_holes(m_), r_), iterations=max(1, int(k))))
                    for j in range(1, nr_ + 1):
                        py_, px_ = np.nonzero(rest == j)
                        if len(py_) < 30:
                            continue
                        px_, py_ = px_ + x0 - 1, py_ + y0 - 1
                        c_, u_, t0_, t1_, wid_ = lobe_axes(px_, py_)
                        wid_ = min(wid_, len(py_) / max(t1_ - t0_, 1.0))      # (a bent strip: its area over its length)
                        d = {"lobe": nlab + 1, "c": c_, "u": u_, "t0": t0_, "t1": t1_, "w_lit": wid_, "split": li}
                        good = ((t1_ - t0_) >= hp["elong"] * wid_ and (t1_ - t0_) >= hp["min_len"] * k and wid_ >= hp["min_w"] * k and slender_free(d))
                        if os.environ.get("LW_DEBUG"):
                            print(f"  split off lobe {li}: at ({c_[0]:.0f},{c_[1]:.0f}) length {t1_ - t0_:.0f} width {wid_:.0f} digit {bool(good)}")
                        if good:
                            nlab += 1
                            dlab[py_, px_] = nlab
                            ok.append(d)
            ds = ok
            if len(ds) < hp["min_digits"]:
                continue
            med = float(np.median([d["w_lit"] for d in ds]))
            ds = [d for d in ds if med / hp["w_spread"] <= d["w_lit"] <= med * hp["w_spread"]]
            # the digits of a hand run more or less one way (within `fan` degrees of their
            # median direction, as undirected lines)
            ang = np.array([np.arctan2(d["u"][1], d["u"][0]) for d in ds])
            m2 = 0.5 * np.arctan2(np.median(np.sin(2 * ang)), np.median(np.cos(2 * ang))) if len(ds) else 0.0
            dev = np.abs((ang - m2 + np.pi / 2) % np.pi - np.pi / 2)
            ds = [d for d, v in zip(ds, dev) if v <= np.deg2rad(hp["fan"])]
            if len(ds) < hp["min_digits"]:
                continue
            # ...and lie together: each within `near` median digit lengths of their middle
            cm = np.median([d["c"] for d in ds], 0)
            ln = float(np.median([d["t1"] - d["t0"] for d in ds]))
            ds = [d for d in ds if np.hypot(*(d["c"] - cm)) <= hp["near"] * ln]
            if len(ds) < hp["min_digits"]:
                continue
            if os.environ.get("LW_DEBUG"):
                print(f"body {body}: {len(ds)} digits after the width, fan and nearness tests")
            if len(ds) > hp.get("max_digits", 99):
                continue                                     # round 18: a hand has five digits at most
            w_hand = float(np.median([d["w_lit"] for d in ds])) / hp["lobe_frac"]
            widest = max([d for d in ds if "split" not in d] or ds, key=lambda d: d["w_lit"])
            tip_end = {}
            if hp.get("fit"):
                # round 18: the tip is the end beyond which the figure ends ON the sheet (a
                # thumb that runs off the sheet at its base has one such end; a thumb lying
                # across the fingers has none). A digit with no such end, or two, points
                # the way the hand's other digits point.
                def ends_free(d):
                    out = []
                    for sgn, t_e in ((-1, d["t0"]), (1, d["t1"])):
                        fr = False
                        for m_ in hp["tip"]:
                            q_ = d["c"] + d["u"] * (t_e + sgn * m_ * d["w_lit"])
                            xi, yi = int(round(q_[0])), int(round(q_[1]))
                            fr |= (0 <= xi < self.W and 0 <= yi < self.H) and not F[yi, xi]
                        out.append(fr)
                    return out
                fr_ = {id(d): ends_free(d) for d in ds}
                sure_ = [d["u"] * (1 if fr_[id(d)][1] else -1) for d in ds if fr_[id(d)][0] != fr_[id(d)][1]]
                if sure_:
                    um_ = np.mean(sure_, 0)
                    for d in ds:
                        f0, f1 = fr_[id(d)]
                        tip_end[id(d)] = (1 if f1 else -1) if f0 != f1 else (1 if d["u"] @ um_ > 0 else -1)
            for d in ds:
                a, b = d["c"] + d["u"] * d["t0"], d["c"] + d["u"] * d["t1"]
                if (tip_end[id(d)] < 0) if id(d) in tip_end else (np.hypot(*(a - mid)) > np.hypot(*(b - mid))):   # (round 17: the tip is the end farther from the body's middle)
                    d["u"], d["t0"], d["t1"] = -d["u"], -d["t1"], -d["t0"]
                d["thumb"] = bool(d is widest and d["w_lit"] > 1.15 * med)
                d["w"] = max(w_hand * (hp["thumb"] if d["thumb"] else 1.0), d["w_lit"] / hp["lobe_whole"])
                self.digit_of[d["lobe"]] = d
            um = np.mean([d["u"] for d in ds], 0)
            um = um / (np.hypot(*um) + 1e-9)
            back = hp["palm_len"] * float(np.mean([d["t1"] - d["t0"] for d in ds]))
            pts = []
            for d in ds:
                base = d["c"] + d["u"] * d["t0"]
                pn = np.array([-d["u"][1], d["u"][0]]) * d["w"] / 2
                pts += [base + pn, base - pn, base + pn - um * back, base - pn - um * back]
            hd = {"body": body, "digits": ds, "w_hand": w_hand, "palm": hull_of(pts)}
            if sp.get("palm"):
                hd["palm"] = self.palm_quad(hd, sp)
            self.hands.append(hd)

    def palm_quad(self, hd, sp):
        """Round 18. The palm of a hand: the digits' bases at their full widths, each
        carried back along its own digit by `len` digit widths (a palm is about four
        fingers long and four wide); the convex hull of those. Its side beside an outer
        digit therefore continues that digit's edge. Uses the fitted capsule of a digit
        where there is one (fit_digit), else its lobe and the hand's width."""
        pts = []
        back = sp["palm"]["len"] * hd["w_hand"]
        for d in hd["digits"]:
            ft = d.get("fit")
            if ft:
                base, u, h = ft["base"], ft["u0"], ft["h0"]
            else:
                base, u, h = d["c"] + d["u"] * d["t0"], d["u"], d["w"] / 2
            pn = np.array([-u[1], u[0]]) * h
            pts += [base + pn, base - pn, base + pn - u * back, base - pn - u * back]
        return hull_of(pts)

    def palm_curve(self, hd, sp, tp, k):
        """Round 19. The palm fitted to the found outline, with curved edges. The round-18
        palm is a convex hull with straight sides. Each side of it that runs along the
        body's outline (the outline passes within `band` digit widths of it along at
        least `cover` of its length) becomes a curve: its distance outward from the
        straight side is  c0 (1 - t) + c1 t + c2 4 t (1 - t)  (t along the side; c0, c1 the
        two ends, c2 the bulge at the middle), fitted by least squares to the FOUND
        outline points near the side (Tukey reweighting, scale 0.15 digit widths), with
        ridge terms: the ends toward the straight side (`w_end` px of outline) and the
        bulge toward the prior (`w_bulge` px). The prior bulge is that of the sides that
        ARE found along at least half their length (their median curvature, convex or
        none); with no such side, `bulge` of the side's length (a palm's edge is convex:
        the heel of the hand, the ball of the thumb). So a side lost in shadow gets the
        curvature of the sides that are found.

        Hold-out (self.palm_log): for each side with at least `min_found` px of found
        outline, the found points of one half of it (by t) are hidden, the side is fitted
        to the rest, and the miss at the hidden points is measured; both halves in
        turn. The straight side's miss at the same points is given beside it.
        Returns the palm's polygon with the curved sides."""
        cp_ = sp["palm"]["curve"]
        hull = np.asarray(hd["palm"], float)
        cen = hull.mean(0)
        Wd = hd["w_hand"]
        H, W = self.F.shape
        X, Y, Fd = [], [], []
        for ch in self.outline:
            if ch["hole"] or ch["comp"] != hd["body"]:
                continue
            x, y = ch["x"], ch["y"]
            ok = ~((x < 2) | (y < 2) | (x > W - 3) | (y > H - 3))
            X.append(x[ok]), Y.append(y[ok]), Fd.append(((ch["conf"] >= tp["sure"]) & ~ch["cont"])[ok])
        if not X:
            return hull
        X, Y, Fd = np.concatenate(X), np.concatenate(Y), np.concatenate(Fd)
        sc = 0.15 * Wd

        def fitq(t, o, prior_b):
            A = np.stack([1 - t, t, 4 * t * (1 - t)], 1)
            Pr = np.diag([np.sqrt(cp_["w_end"] * k), np.sqrt(cp_["w_end"] * k), np.sqrt(cp_["w_bulge"] * k)])
            pr = Pr @ np.array([0.0, 0.0, prior_b])
            w = np.ones(len(t))
            c = np.array([0.0, 0.0, prior_b])
            for f_ in (4.0, 2.0, 1.0, 1.0, 1.0):                # (the scale comes down: the straight side may lie far from the outline)
                c = np.linalg.lstsq(np.vstack([A * np.sqrt(w)[:, None], Pr]), np.r_[o * np.sqrt(w), pr], rcond=None)[0]
                w = np.clip(1 - ((A @ c - o) / (2 * sc * f_)) ** 2, 0, None) ** 2
            return np.clip(c, -cp_["max"] * Wd, cp_["max"] * Wd)

        sides = []
        for i in range(len(hull)):
            a, b = hull[i], hull[(i + 1) % len(hull)]
            Le = float(np.hypot(*(b - a)))
            sd = {"a": a, "b": b, "Le": Le, "fit": False}
            sides.append(sd)
            if Le < cp_["min_len"] * Wd:
                continue
            e = (b - a) / Le
            nrm = np.array([e[1], -e[0]])
            nrm = nrm if nrm @ (0.5 * (a + b) - cen) > 0 else -nrm
            t = ((X - a[0]) * e[0] + (Y - a[1]) * e[1]) / Le
            o = (X - a[0]) * nrm[0] + (Y - a[1]) * nrm[1]
            near = (t >= 0) & (t <= 1) & (np.abs(o) <= cp_["band"] * Wd)
            bins = lambda m_: float(np.bincount(np.clip((t[m_] * 20).astype(int), 0, 19), minlength=20).astype(bool).mean())
            sd.update({"e": e, "nrm": nrm, "t": t[near & Fd], "o": o[near & Fd], "cover": bins(near), "cover_found": bins(near & Fd)})
            sd["fit"] = sd["cover"] >= cp_["cover"]
        kap = [8 * fitq(sd["t"], sd["o"], 0.0)[2] / sd["Le"] ** 2 for sd in sides if sd["fit"] and sd["cover_found"] >= 0.5]
        kap0 = max(0.0, float(np.median(kap))) if kap else None
        pts = []
        for sd in sides:
            if not sd["fit"]:
                pts.append(sd["a"][None, :])
                continue
            Le = sd["Le"]
            pb = min(kap0 * Le * Le / 8 if kap0 is not None else cp_["bulge"] * Le, cp_["max"] * Wd)
            c = fitq(sd["t"], sd["o"], pb)
            tt = np.linspace(0, 1, max(4, int(Le / 4)), endpoint=False)
            off = c[0] * (1 - tt) + c[1] * tt + c[2] * 4 * tt * (1 - tt)
            pts.append(sd["a"][None, :] + sd["e"][None, :] * (tt * Le)[:, None] + sd["nrm"][None, :] * off[:, None])
            row = {"hand_body": hd["body"], "side_at": [int((sd["a"][0] + sd["b"][0]) / 2), int((sd["a"][1] + sd["b"][1]) / 2)], "length_px": int(Le),
                   "found_px": int(len(sd["t"])), "found_along": round(sd["cover_found"], 2), "ends_px": [round(float(c[0]), 1), round(float(c[1]), 1)],
                   "bulge_px": round(float(c[2]), 1), "prior_bulge_px": round(float(pb), 1), "prior_from": "found sides" if kap0 is not None else "bulge"}
            if len(sd["t"]) >= cp_["min_found"] * k:
                tm = float(np.median(sd["t"]))
                miss, flat = [], []
                for hide in (sd["t"] >= tm, sd["t"] < tm):
                    c2 = fitq(sd["t"][~hide], sd["o"][~hide], pb)
                    th_ = sd["t"][hide]
                    miss.append(np.abs(c2[0] * (1 - th_) + c2[1] * th_ + c2[2] * 4 * th_ * (1 - th_) - sd["o"][hide]))
                    flat.append(np.abs(sd["o"][hide]))
                miss, flat = np.concatenate(miss), np.concatenate(flat)
                row.update({"held_out": True, "curved_median_px": round(float(np.median(miss)), 2), "curved_p90_px": round(float(np.percentile(miss, 90)), 2),
                            "straight_median_px": round(float(np.median(flat)), 2), "straight_p90_px": round(float(np.percentile(flat, 90)), 2)})
            else:
                row["held_out"] = False
            self.palm_log.append(row)
            if os.environ.get("LW_DEBUG"):
                print("palm side", row)
        return np.vstack(pts)

    def palm_follow_holdout(self, hd, sp, tp, k):
        """Round 20. The hold-out check of the continuation (continue_curve, continue_gap),
        on the hand's own FOUND outline. Rows go to self.palm_log.
          windows   on every found run of the body's outline (found = sure and not
                    continued; gaps of up to 8 px closed), a window of h px is hidden and
                    carried on from the `fit` px before it (one end), or from both sides
                    (two ends); the miss is the distance from each hidden point to the
                    curve. For h in `holdout`; with the curvature and with the tangent
                    alone (a straight line), so the curvature term is judged by itself;
          palm sides  the round-19 check again: the found outline points near each side of
                    the round-18 palm hull, half of them hidden at a time, now carried on
                    from the outline on both sides of the hidden stretch; the straight
                    hull side's miss at the same points beside it."""
        fo = sp["palm"]["follow"]
        Wd = hd["w_hand"]
        Lf, ease, kmax = fo["fit"] * Wd, fo["ease"] * Wd, max(fo["kappa"], fo.get("kappa_try", 0.0)) / Wd
        H, W = self.F.shape
        chs = [ch for ch in self.outline if not ch["hole"] and ch["comp"] == hd["body"] and len(ch["x"]) > 4 * Lf]

        def near(px, py, cx, cy):
            return np.sqrt(((px[:, None] - cx[None, :]) ** 2 + (py[:, None] - cy[None, :]) ** 2).min(1))

        res = {}
        for ch in chs:
            x, y = ch["x"], ch["y"]
            n = len(x)
            fnd = (ch["conf"] >= tp["sure"]) & ~ch["cont"] & ~((x < 2) | (y < 2) | (x > W - 3) | (y > H - 3))
            fnd = ndi.binary_closing(np.r_[fnd, fnd, fnd], structure=np.ones(9, bool))[n:2 * n]
            if fnd.all() or not fnd.any():
                continue
            r0 = int(np.nonzero(~fnd)[0][0])
            xr, yr, fr = np.roll(x, -r0), np.roll(y, -r0), np.roll(fnd, -r0)
            lab, nl = ndi.label(fr)
            for i in range(1, nl + 1):
                j = np.nonzero(lab == i)[0]
                for h in fo["holdout"]:
                    for rev in (False, True):
                        jx, jy = (xr[j][::-1], yr[j][::-1]) if rev else (xr[j], yr[j])
                        a0 = int(Lf)
                        while a0 + h <= len(jx):
                            f = end_fit(jx[:a0], jy[:a0], Lf)
                            if f is not None:
                                for nm, kp in (("curved", float(np.clip(f[1], -kmax, kmax))), ("straight", 0.0)):
                                    cx, cy = continue_curve((jx[a0 - 1], jy[a0 - 1]), f[0], kp, h + 4, ease)
                                    d_ = near(jx[a0:a0 + h], jy[a0:a0 + h], cx, cy)
                                    res.setdefault(("one end", h, nm), []).append((float(np.median(d_)), float(d_[-1])))
                            if a0 + h + int(Lf) <= len(jx) and not rev:
                                for nm, cv in (("curved", True), ("straight", False)):
                                    c_ = continue_gap(jx[:a0], jy[:a0], jx[a0 + h:], jy[a0 + h:], Lf, ease, kmax, cv)
                                    if c_ is not None:
                                        d_ = near(jx[a0:a0 + h], jy[a0:a0 + h], c_[0], c_[1])
                                        res.setdefault(("two ends", h, nm), []).append((float(np.median(d_)), float(d_.max())))
                            a0 += max(10, h // 2)
        for (kind, h, nm), v in sorted(res.items()):
            v = np.array(v)
            self.palm_log.append({"kind": "continued " + kind, "hand_body": hd["body"], "hidden_px": int(h), "curve": nm, "windows": int(len(v)),
                                  "median_px": round(float(np.median(v[:, 0])), 2), "p90_px": round(float(np.percentile(v[:, 0], 90)), 2),
                                  ("end_median_px" if kind == "one end" else "worst_median_px"): round(float(np.median(v[:, 1])), 2), "held_out": True})
        # the round-19 palm sides
        hull = np.asarray(hd.get("palm_hull", hd["palm"]), float)
        cp_ = sp["palm"].get("curve", {"band": 0.6, "min_len": 1.0, "min_found": 30})
        for i in range(len(hull)):
            a, b = hull[i], hull[(i + 1) % len(hull)]
            Le = float(np.hypot(*(b - a)))
            if Le < cp_["min_len"] * Wd:
                continue
            e = (b - a) / Le
            nrm = np.array([e[1], -e[0]])
            miss, flat, npts = [], [], 0
            for ch in chs:
                x, y = ch["x"], ch["y"]
                n = len(x)
                fnd = (ch["conf"] >= tp["sure"]) & ~ch["cont"] & ~((x < 2) | (y < 2) | (x > W - 3) | (y > H - 3))
                t = ((x - a[0]) * e[0] + (y - a[1]) * e[1]) / Le
                o = (x - a[0]) * nrm[0] + (y - a[1]) * nrm[1]
                sel = (t >= 0) & (t <= 1) & (np.abs(o) <= cp_["band"] * Wd) & fnd
                if sel.sum() < 5:
                    continue
                npts += int(sel.sum())
                tm = float(np.median(t[sel]))
                for hide in (sel & (t >= tm), sel & (t < tm)):
                    hide = ndi.binary_closing(np.r_[hide, hide, hide], structure=np.ones(9, bool))[n:2 * n]
                    if hide.all() or not hide.any():
                        continue
                    r0 = int(np.nonzero(~hide)[0][0])
                    xr, yr, hr, orr = np.roll(x, -r0), np.roll(y, -r0), np.roll(hide, -r0), np.roll(o, -r0)
                    lab, nl = ndi.label(hr)
                    for q in range(1, nl + 1):
                        j = np.nonzero(lab == q)[0]
                        ia = np.arange(j[0] - int(Lf), j[0]) % n
                        ib = np.arange(j[-1] + 1, j[-1] + 1 + int(Lf)) % n
                        c_ = continue_gap(xr[ia], yr[ia], xr[ib], yr[ib], Lf, ease, kmax)
                        if c_ is None:
                            continue
                        miss.append(near(xr[j], yr[j], c_[0], c_[1]))
                        flat.append(np.abs(orr[j]))
            if npts >= cp_["min_found"] * k and miss:
                miss, flat = np.concatenate(miss), np.concatenate(flat)
                self.palm_log.append({"kind": "palm side, continued", "hand_body": hd["body"], "side_at": [int((a[0] + b[0]) / 2), int((a[1] + b[1]) / 2)], "found_px": npts,
                                      "held_out": True, "continued_median_px": round(float(np.median(miss)), 2), "continued_p90_px": round(float(np.percentile(miss, 90)), 2),
                                      "straight_median_px": round(float(np.median(flat)), 2), "straight_p90_px": round(float(np.percentile(flat, 90)), 2)})

    def dark_side(self, hd, res, sp, tp, k, wgts):
        """Round 20. The palm from the photograph. The side of a hand that is turned from the
        light is seldom LOST: it is darker than the ground, and it ends where the values
        come back up to the ground's. Round 15 cuts such a passage off where its edge is
        soft (a lobe bounded only by a lost edge may be a cast shadow), and rounds 17 to 19
        then put a hull in its place. A hand in the air has no cast shadow lying against
        it, so for a hand the passage is taken as seen:

          dark     the values (smoothed by `sigma`) below the ground's by more than `level`
                   of the darkest departure nearby (within `window`: the half level of a
                   soft step), and never by less than `lo`;
          joined   what of that, together with the figure as first seen (before round 15
                   cut it), is connected to the hand's body, without the passages of tone
                   and the other bodies;
          between  what the body, such a piece and the edge of the sheet shut in between them
                   goes with them (the band where the form turns from the light passes
                   through the ground's value);
          tidied   only what lies outside the body's outline, opened by a disc of `open`
                   digit widths (a sliver along a found edge, or a thread of mottled
                   ground, is not a palm), each piece at least `min_area` digit widths
                   squared;
          shadow side  a piece is kept if at least `lost` of the outline it lies against is
                   lost (or continued, or already inferred) and turned from the light.

        The body's outline is then drawn again round the body WITH those pieces: where the
        new outline runs along the old one (within `same` px) the old points are kept as
        they are, with all they carry; the new stretches are marked inferred (they are
        seen, but softly: they are cut at the inferred rank) and smoothed by `smooth`.
        Returns True if the outline changed. Rows in self.dark_log."""
        from scipy.spatial import cKDTree
        ds = sp["palm"]["follow"]["side"]
        H, W = self.F.shape
        Wd = hd["w_hand"]
        chs = [ch for ch in self.outline if not ch["hole"] and ch["comp"] == hd["body"]]
        if not chs:
            return False
        ch = max(chs, key=lambda c: c["area"])
        xo, yo = ch["x"], ch["y"]
        n = len(xo)
        km = Image.new("L", (W, H), 0)
        ImageDraw.Draw(km).polygon(list(zip(xo.tolist(), yo.tolist())), fill=1)
        body = np.asarray(km) > 0
        rc = ndi.gaussian_filter(res, ds["sigma"] * k)
        q = np.clip(-rc, 0, None)
        wn = 2 * int(round(ds["window"] * k)) + 1
        top = ndi.gaussian_filter(ndi.maximum_filter(q, size=wn), wn / 6.0)
        dark = q > np.maximum(ds["lo"], ds["level"] * top)
        others = (self.F & ~(self.comp == hd["body"]) & ~body) | self.tone
        cand = (dark | self.F_seen) & ~ndi.binary_dilation(others, iterations=max(1, int(2 * k)))
        # (a check, not a hold-out: where the outline IS found on the side turned from the light, with
        # the darks inside it, how far the half level of the darks lies from the found edge)
        nxo, nyo = chain_normals(gsm(xo, 4.0 * k, True), gsm(yo, 4.0 * k, True), True)
        fnd = (ch["conf"] >= tp["sure"]) & ~ch["cont"] & ~ch["inf"] & (wgts.get(id(ch), np.zeros(n)) > 0.5)
        fnd &= dark[np.clip((yo + 6 * k * nyo).astype(int), 0, H - 1), np.clip((xo + 6 * k * nxo).astype(int), 0, W - 1)]
        if fnd.sum() >= 20:
            De = ndi.distance_transform_edt(~(dark ^ ndi.binary_erosion(dark)))
            dv = De[np.clip(yo[fnd].astype(int), 0, H - 1), np.clip(xo[fnd].astype(int), 0, W - 1)]
            self.palm_log.append({"kind": "half level of the darks against the found edge", "hand_body": hd["body"], "found_px": int(fnd.sum()),
                                  "median_px": round(float(np.median(dv)), 2), "p90_px": round(float(np.percentile(dv, 90)), 2), "held_out": False})
        lab, _ = ndi.label(body | cand)
        ids = np.unique(lab[body])
        add = disc_open(np.isin(lab, ids[ids > 0]) & ~body, max(1.0, ds["open"] * Wd))
        lab, nl = ndi.label(add)
        if not nl:
            return False
        lost = ((ch["conf"] < tp["sure"]) | ch["cont"] | ch["inf"]) & (wgts.get(id(ch), np.zeros(n)) > 0.5)
        yi, xi = np.clip(yo.astype(int), 0, H - 1), np.clip(xo.astype(int), 0, W - 1)
        keep = np.zeros((H, W), bool)
        for i in range(1, nl + 1):
            m = lab == i
            ar = int(m.sum())
            if ar < ds["min_area"] * Wd * Wd:
                continue
            tch = ndi.binary_dilation(m, iterations=max(2, int(1.5 * k)))[yi, xi]
            sh = float(lost[tch].mean()) if tch.any() else 0.0
            cy_, cx_ = ndi.center_of_mass(m)
            ok = bool(tch.sum() >= sp["min_run"] * k and sh >= ds["lost"])
            self.dark_log.append({"hand_body": hd["body"], "at": [int(cx_), int(cy_)], "area_kpx": round(ar / 1000.0, 1), "against_outline_px": int(tch.sum()),
                                  "lost_and_turned_away": round(sh, 2), "taken": ok})
            if os.environ.get("LW_DEBUG"):
                print("dark side", self.dark_log[-1])
            if ok:
                keep |= m
        if not keep.any():
            return False
        # ...and what the body, its dark side and the edge of the sheet shut in between them: where a
        # form turns from the light its values pass through the ground's (a band between the two)
        bk = ndi.binary_closing(np.pad(body | keep, 4), iterations=max(1, int(k)))[4:-4, 4:-4] | body | keep
        bd = int(3 * k)                                        # (the outline stops a few px short of the sheet's edge: that margin is wall)
        wall = np.zeros((H, W), bool)
        wall[:, :bd], wall[:, -bd:] = bk[:, :bd + 2].any(), bk[:, -bd - 2:].any()
        wall[:bd] |= bk[:bd + 2].any()
        wall[-bd:] |= bk[-bd - 2:].any()
        whole = ndi.binary_fill_holes(bk | wall) & ~wall
        whole |= wall & ndi.binary_dilation(whole, iterations=bd + 1)
        whole, _ = ndi.label(whole)
        whole = whole == int(np.bincount(whole[body]).argmax())
        best = None
        for p_ in crack_contours(whole):
            a2 = float(np.sum(p_[:, 0] * np.roll(p_[:, 1], -1) - np.roll(p_[:, 0], -1) * p_[:, 1]))
            if a2 > 0 and (best is None or a2 > best[0]):
                best = (a2, p_)
        if best is None:
            return False
        xn, yn = resample_chain(best[1][:, 0], best[1][:, 1], 1.0, True)
        xn, yn = np.clip(xn, 0, W - 1), np.clip(yn, 0, H - 1)
        m_ = len(xn)
        d_, ix = cKDTree(np.stack([xo, yo], 1)).query(np.stack([xn, yn], 1))
        same = d_ <= ds["same"]
        run = int(sp["min_run"] * k) | 1
        same = ndi.binary_opening(np.r_[same, same, same], structure=np.ones(run, bool))[m_:2 * m_]       # (a new stretch may touch the old outline in passing)
        same = ndi.binary_closing(np.r_[same, same, same], structure=np.ones(run, bool))[m_:2 * m_]
        if same.all() or not same.any():
            return False
        # the old outline's direction along the new one
        fwd = float(np.median(((np.roll(ix, -5) - ix + n // 2) % n - n // 2)[same & np.roll(same, -5)])) > 0
        if not fwd:
            xn, yn, d_, ix, same = xn[::-1], yn[::-1], d_[::-1], ix[::-1], same[::-1]
        r0 = int(np.nonzero(same & ~np.roll(same, 1))[0][0])
        xn, yn, d_, ix, same = (np.roll(a_, -r0) for a_ in (xn, yn, d_, ix, same))
        lab, nl = ndi.label(same)
        X, Y, C, CT, IN = [], [], [], [], []
        edge = lambda x_, y_: (x_ < 2) | (y_ < 2) | (x_ > W - 3) | (y_ > H - 3)
        new_runs = []
        ends = [(int(np.nonzero(lab == i)[0][0]), int(np.nonzero(lab == i)[0][-1])) for i in range(1, nl + 1)]
        for q_, (a_, b_) in enumerate(ends):
            ia, ib = int(ix[a_]), int(ix[b_])
            sl = np.arange(ia, ib + 1 if ib >= ia else ib + n + 1) % n
            if len(sl) > 3 * (b_ - a_ + 1) + 20:
                sl = ix[a_:b_ + 1]                              # (not one run of the old outline: take the nearest points)
            X.append(xo[sl]), Y.append(yo[sl]), C.append(ch["conf"][sl]), CT.append(ch["cont"][sl]), IN.append(ch["inf"][sl])
            c0 = b_ + 1
            c1 = ends[q_ + 1][0] if q_ + 1 < len(ends) else m_
            if c1 > c0:
                gx, gy = xn[c0:c1].copy(), yn[c0:c1].copy()
                eg = edge(gx, gy)
                sm = ds["smooth"] * k
                if len(gx) > 6 * sm:
                    # smoothed, pinned to its ends and to the sheet's edge
                    w_ = np.clip(np.minimum(np.arange(len(gx)), np.arange(len(gx))[::-1]) / (2 * sm), 0, 1) * ~ndi.binary_dilation(eg, iterations=int(sm))
                    gx, gy = gx * (1 - w_) + gsm(gx, sm, False) * w_, gy * (1 - w_) + gsm(gy, sm, False) * w_
                if (~eg).sum() < sp["min_run"] * k:
                    eg = np.ones(len(gx), bool)                 # (a few px beside the sheet's edge are not a stretch of palm)
                X.append(gx), Y.append(gy), C.append(np.where(eg, 0.0, sp["conf"] * tp["sure"])), CT.append(~eg), IN.append(~eg)
                new_runs.append((gx, gy, d_[c0:c1], eg))
        ch["x"], ch["y"], ch["conf"], ch["cont"], ch["inf"] = (np.concatenate(a_) for a_ in (X, Y, C, CT, IN))
        # where a new stretch meets the old outline, the inferred points either side are eased into one
        # another (a digit's fitted edge ends square at its base; the palm does not begin with a step)
        sm = ds["smooth"] * k
        jn = np.cumsum([len(a_) for a_ in X])
        nn = int(jn[-1])
        dj = np.full(nn, 1e9)
        for j_ in jn:
            dj = np.minimum(dj, np.abs((np.arange(nn) - j_ + nn // 2) % nn - nn // 2))
        wj = np.clip(1.5 - dj / (2 * sm), 0, 1) * ch["inf"]
        ch["x"], ch["y"] = ch["x"] * (1 - wj) + gsm(ch["x"], sm, True) * wj, ch["y"] * (1 - wj) + gsm(ch["y"], sm, True) * wj
        ch["area"] = 0.5 * abs(float(np.sum(ch["x"] * np.roll(ch["y"], -1) - np.roll(ch["x"], -1) * ch["y"])))
        hm = Image.new("L", (W, H), 0)
        ImageDraw.Draw(hm).polygon([tuple(v) for v in np.asarray(hd["palm"]).tolist()], outline=1)
        Dh = ndi.distance_transform_edt(np.asarray(hm) == 0)
        for gx, gy, dd, eg in new_runs:
            if (~eg).sum() < 4:
                continue
            hv = Dh[np.clip(gy[~eg].astype(int), 0, H - 1), np.clip(gx[~eg].astype(int), 0, W - 1)]
            self.palm_log.append({"kind": "palm from the dark side", "hand_body": hd["body"], "at": [int(gx[~eg].mean()), int(gy[~eg].mean())], "length_px": int((~eg).sum()),
                                  "from_old_outline_median_px": round(float(np.median(dd[~eg])), 1), "from_old_outline_max_px": round(float(dd[~eg].max()), 1),
                                  "hull_from_it_median_px": round(float(np.median(hv)), 1), "hull_from_it_p90_px": round(float(np.percentile(hv, 90)), 1), "held_out": False})
            self.shadow_runs.append({"x": gx[~eg], "y": gy[~eg], "x2": gx[~eg], "y2": gy[~eg], "moved": float(dd[~eg].mean()), "moved_max": float(dd[~eg].max()),
                                     "visible": 0.0, "digit": False, "dark": True})
        return True

    def digit_width(self, d, t, hp):
        """Full width of digit d at axis position t (the capsule's profile)."""
        tau = np.clip((t - d["t0"]) / max(d["t1"] - d["t0"], 1e-6), 0, 1)     # 0 base .. 1 tip
        w = hp["taper"][0] + (hp["taper"][1] - hp["taper"][0]) * tau
        for kn in hp["knuckles"]:
            w = w + hp["knuckle_w"] * np.exp(-0.5 * ((tau - kn) / 0.06) ** 2)
        return d["w"] * w

    def measure_digit(self, d, L, G, gref, F, lob, sp, k):
        """Round 18. What the source says about one digit, in the digit's own frame (t along
        its lobe's long axis from base to tip, s across it toward the light), per 2 px of t:
          s_lit   the lit edge: the lit side of the lobe, moved onto the gradient peak
                  within 6 px where there is a found edge (lit_found);
          o_far   the first found edge met going from the lobe's shadow side away from
                  the light, within `reach` px and not beyond the figure (far_found):
                  the digit's far edge if it shows, or the edge of whatever hides it.
        A found edge is one of at least `edge` of a sure edge's gradient."""
        hp = sp["hand"]
        u = d["u"]
        q = np.array([-u[1], u[0]])
        q = q if q @ L > 0 else -q                          # across the digit, toward the light
        sl = ndi.find_objects((lob == d["lobe"]).astype(np.int8))[0]
        ys, xs = np.nonzero(lob[sl] == d["lobe"])
        xs, ys = xs + sl[1].start - d["c"][0], ys + sl[0].start - d["c"][1]
        t, sv = xs * u[0] + ys * u[1], xs * q[0] + ys * q[1]
        tb = np.arange(d["t0"], d["t1"], 2.0)
        n = len(tb)
        if n < 12:
            return None
        ib = np.clip(((t - d["t0"]) / 2.0).astype(int), 0, n - 1)
        cnt = np.bincount(ib, minlength=n)
        ar = np.arange(n)

        def per_bin(f):
            v = f(sv, ib, ar).astype(float)
            v = np.interp(ar, np.nonzero(cnt)[0], v[cnt > 0])
            return gsm(ndi.median_filter(v, size=9, mode="nearest"), 4.0 * k, False)

        s_hi, s_lo = per_bin(ndi.maximum), per_bin(ndi.minimum)
        H, W = F.shape

        def at(a, s_):
            return bilinear(a, d["c"][0] + u[0] * tb[:, None] + q[0] * s_, d["c"][1] + u[1] * tb[:, None] + q[1] * s_)

        dl = np.arange(-6.0 * k, 6.0 * k + 1)
        g = at(G, s_hi[:, None] + dl[None, :])
        b = g.argmax(1)
        lit_found = g[ar, b] >= hp["edge"] * gref
        lit_found = ndi.binary_opening(lit_found, structure=np.ones(int(5 * k) | 1, bool))
        s_lit = np.where(lit_found, s_hi + dl[b], s_hi)
        o = np.arange(3.0 * k, hp["fit"]["reach"] * sp["reach"] * k + 1)[None, :] + np.clip(s_lit - s_lo, 0, None)[:, None]
        g = at(G, s_lit[:, None] - o)
        inside = np.cumprod(at(F.astype(F4), s_lit[:, None] - o + 3.0 * k) > 0.5, 1).astype(bool)
        hit = (g >= hp["edge"] * gref) & inside
        first = hit.argmax(1)
        far_found = hit.any(1)
        # ...at its peak: the strongest gradient within 4 px after the first crossing
        w4 = int(4 * k) + 1
        idx = np.clip(first[:, None] + np.arange(w4)[None, :], 0, o.shape[1] - 1)
        pk = idx[ar, g[ar[:, None], idx].argmax(1)]
        far_found = ndi.binary_opening(far_found, structure=np.ones(int(5 * k) | 1, bool))
        o_far = np.where(far_found, o[ar, pk], np.nan)
        far_dark = np.zeros(n, bool)
        dk = sp.get("dark")
        rs = getattr(self, "_rs_dark", None)
        if dk and rs is not None:
            # round 20: the far side of a digit is often not LOST: its shadow side is DARKER
            # than the ground, and ends where the values come back up to the ground's (or
            # to the lit top of the next digit). Going from the lobe's shadow side away
            # from the light: once the values have gone at least `min` below the ground's,
            # the far edge is where they are back at `half` of the darkest value passed
            # (the half level of a blurred step). A strong found edge met before that, or
            # within `near` px of it, is taken instead (it is the same edge, at its peak).
            v = at(rs, s_lit[:, None] - o)
            vmin = np.minimum.accumulate(v, 1)
            back = (vmin <= -dk["min"]) & (v >= dk["half"] * vmin)
            fd = back.argmax(1)
            has = back.any(1) & (fd > 0)
            od = ndi.median_filter(np.where(has, o[ar, fd], 0.0), size=9, mode="nearest")
            has = ndi.binary_opening(has, structure=np.ones(int(5 * k) | 1, bool))
            strong = far_found & (~has | (o[ar, pk] <= od + dk["near"] * k))
            far_dark = has & ~strong
            o_far = np.where(strong, o[ar, pk], np.where(far_dark, od, np.nan))
            far_found = strong | far_dark
        return {"u": u, "q": q, "tb": tb, "tau": (tb - d["t0"]) / max(d["t1"] - d["t0"], 1e-6), "s_lit": s_lit, "lit_found": lit_found,
                "o_far": o_far, "far_found": far_found, "far_dark": far_dark, "w_lobe": np.clip(s_lit - s_lo, 0, None)}

    def fit_digit(self, d, m, Wd, hp, k):
        """Round 18. One digit as ONE capsule: a chain of three tapered segments with two
        knuckle joints, fitted by least squares to the found edges on both sides.

          centre      c(tau) = a0 + a1 tau + b1 (tau - k1)+ + b2 (tau - k2)+   (tau = 0 base .. 1 tip;
                      k1, k2 the knuckles: the centre line may bend there and nowhere else)
          half width  h(tau) = h0 + h1 tau
          lit edge    c + h, against the lit edge found (weight `w_lost` where it is not found)
          far edge    c - h, against the far edge found (nothing where there is none)
          prior       full width Wd x taper[0] at the base and Wd x taper[1] at the tip (the hand's
                      digit width; weights `w_width`, `w_taper`, as shares of the digit's
                      length in observations), and straight (weight `w_bend`).

        All of it is linear in the six numbers; it is solved four times, the observations
        reweighted by their misfit (Tukey, scale `tol` x Wd), so a found edge that is not
        the digit's (a crease, the finger beside it) drops out. Then the far edge:
          * where a found edge lies within `tol` x Wd of the fitted far edge, the far edge IS
            that found edge (nothing is inferred there);
          * where a found edge lies nearer than that, the digit's far edge is hidden
            behind what the found edge belongs to: nothing is drawn;
          * elsewhere the far edge is INFERRED: the fitted curve, plus the found edge's
            departure from the fit carried on from each junction with its slope and eased
            to nothing over `ramp` x Wd, so the inferred curve leaves a found edge with
            its position and tangent (G1).
        The tip is closed by a half circle. Sets d["fit"], d["poly"], d["knuckle_ticks"];
        returns the far edge as a chain {x, y, inf}."""
        fp = hp["fit"]
        # a digit is at most `max_len` widths long: what the lobe has beyond that, at its
        # base, is the hand (the lit back of the hand runs on from the index finger)
        keep = m["tb"] >= d["t1"] - fp["max_len"] * Wd
        if keep.sum() >= 12 and not keep.all():
            m = dict(m, **{k_: m[k_][keep] for k_ in ("tb", "s_lit", "lit_found", "o_far", "far_found", "w_lobe", "far_dark") if k_ in m})
            m["tau"] = (m["tb"] - m["tb"][0]) / max(d["t1"] - m["tb"][0], 1e-6)
        tau, s_lit, n = m["tau"], m["s_lit"], len(m["tau"])
        k1, k2 = hp["knuckles"]
        B = np.stack([np.ones(n), tau, np.clip(tau - k1, 0, None), np.clip(tau - k2, 0, None)], 1)
        Al, Af = np.hstack([B, np.ones((n, 1)), tau[:, None]]), np.hstack([B, -np.ones((n, 1)), -tau[:, None]])
        ff = m["far_found"]
        yl, yf = s_lit, np.where(ff, s_lit - np.nan_to_num(m["o_far"]), 0.0)
        wl = np.where(m["lit_found"], 1.0, fp["w_lost"])
        wf = ff.astype(float)
        Ld = max(d["t1"] - m["tb"][0], 1.0)
        t0_, t1_ = hp["taper"]
        P = np.zeros((4, 6))
        P[0, 4] = np.sqrt(fp["w_width"] * n)
        P[1, 5] = np.sqrt(fp["w_taper"] * n)
        P[2, 2] = P[3, 3] = np.sqrt(fp["w_bend"] * n) * 0.25 * Wd / Ld
        py_ = np.array([P[0, 4] * Wd * t0_ / 2, P[1, 5] * Wd * (t1_ - t0_) / 2, 0.0, 0.0])
        sc = fp["tol"] * Wd
        for _ in range(4):
            A = np.vstack([Al * np.sqrt(wl)[:, None], Af * np.sqrt(wf)[:, None], P])
            y = np.r_[yl * np.sqrt(wl), yf * np.sqrt(wf), py_]
            th = np.linalg.lstsq(A, y, rcond=None)[0]
            rl, rf = (Al @ th - yl) / (2 * sc), (Af @ th - yf) / (2 * sc)
            wl = np.where(m["lit_found"], 1.0, fp["w_lost"]) * np.clip(1 - rl ** 2, 0, None) ** 2
            wf = ff * np.clip(1 - rf ** 2, 0, None) ** 2
        if hp.get("own"):
            # round 20: a digit that shows both its edges has its own width. With the far-edge
            # observations the fit above has kept (those that agree with the hand's width
            # to within the tolerance; an edge beyond that is another form's), the prior
            # (the hand's width and taper) now counts only in proportion to the share of
            # the digit's length that shows NO far edge of its own, never less than `floor`,
            # and the fit is taken three times more
            own = max(hp["own"]["floor"], 1.0 - float((wf > 0.5).mean()))
            P[0, 4] *= np.sqrt(own)
            if hp["own"].get("taper", True):
                P[1, 5] *= np.sqrt(own)
            py_ = np.array([P[0, 4] * Wd * t0_ / 2, P[1, 5] * Wd * (t1_ - t0_) / 2, 0.0, 0.0])
            for _ in range(3):
                A = np.vstack([Al * np.sqrt(wl)[:, None], Af * np.sqrt(wf)[:, None], P])
                y = np.r_[yl * np.sqrt(wl), yf * np.sqrt(wf), py_]
                th = np.linalg.lstsq(A, y, rcond=None)[0]
                rl, rf = (Al @ th - yl) / (2 * sc), (Af @ th - yf) / (2 * sc)
                wl = np.where(m["lit_found"], 1.0, fp["w_lost"]) * np.clip(1 - rl ** 2, 0, None) ** 2
                wf = ff * (wf > 0) * np.clip(1 - rf ** 2, 0, None) ** 2
        sg = fp["joint"] * Wd / 2.0                            # (bins) a joint is rounded, not a corner
        lit_fit, far_fit = gsm(np.pad(Al @ th, int(3 * sg) + 1, mode="reflect", reflect_type="odd"), sg, False)[int(3 * sg) + 1:-int(3 * sg) - 1], \
            gsm(np.pad(Af @ th, int(3 * sg) + 1, mode="reflect", reflect_type="odd"), sg, False)[int(3 * sg) + 1:-int(3 * sg) - 1]
        obs = np.where(ff, yf, far_fit)
        on = ff & (np.abs(obs - far_fit) <= sc)                 # the found edge is the digit's far edge
        hid = ff & (obs - far_fit > sc)                         # a found edge nearer than the fit: the far edge is hidden
        run = int(fp["run"] * Wd / 2.0) | 1                      # (bins of 2 px) a found stretch, or an inferred one, has some length
        on = ndi.binary_opening(on, structure=np.ones(run, bool))
        hid = ndi.binary_closing(np.pad(hid | on, run), structure=np.ones(run, bool))[run:-run] & ~on
        r = np.where(on, obs - far_fit, 0.0)
        dk = getattr(self, "_dark_p", None)
        if dk and m.get("far_dark") is not None and m["far_dark"].any():
            # round 20: an edge read off the darks is soft; it is smoothed along the digit (`smooth` px)
            sg_ = dk["smooth"] / 2.0
            r = np.where(on, gsm(r * on, sg_, False) / np.maximum(gsm(on.astype(float), sg_, False), 1e-3), 0.0)
        ramp = max(4.0, fp["ramp"] * Wd / 2.0)                  # in bins of 2 px
        lab, nl = ndi.label(~on)
        rs_ = gsm(r, 2.0, False)
        for i in range(1, nl + 1):
            j = np.nonzero(lab == i)[0]
            add = np.zeros(len(j))
            for end, sgn in ((j[0] - 1, 1), (j[-1] + 1, -1)):
                if 0 <= end < n and on[end]:
                    e2 = int(np.clip(end - sgn * 4, 0, n - 1))
                    slope = float(np.clip((rs_[end] - rs_[e2]) / max(1, abs(end - e2)), -0.3, 0.3)) if on[e2] else 0.0
                    dd = np.abs(j - end).astype(float)
                    add += (rs_[end] + slope * dd) * (1 - _ss(dd / ramp))
            r[j] = add
        far = far_fit + r
        inf = ~ndi.binary_dilation(on, structure=np.ones(3, bool)) & ~hid
        u, q, tb, c0 = m["u"], m["q"], m["tb"], d["c"]
        # the sides stop half a width short of the lobe's end: the tip's half circle ends where the lobe ends
        nc = max(8, n - int(round((lit_fit[-1] - far[-1]) / 4.0)))
        lit_fit, far, inf, tb = lit_fit[:nc], far[:nc], inf[:nc], tb[:nc]
        lx, ly = c0[0] + u[0] * tb + q[0] * lit_fit, c0[1] + u[1] * tb + q[1] * lit_fit
        fx, fy = c0[0] + u[0] * tb + q[0] * far, c0[1] + u[1] * tb + q[1] * far
        # the tip: a half circle from the far side round to the lit side
        dirv = np.array([lx[-1] - lx[-4] + fx[-1] - fx[-4], ly[-1] - ly[-4] + fy[-1] - fy[-4]])
        dirv = dirv / (np.hypot(*dirv) + 1e-9)
        cq = np.array([lx[-1] - fx[-1], ly[-1] - fy[-1]])
        r_ = float(np.hypot(*cq)) / 2
        cq = cq / (2 * r_ + 1e-9)
        cx_, cy_ = (lx[-1] + fx[-1]) / 2, (ly[-1] + fy[-1]) / 2
        th_ = np.linspace(np.pi, 0, int(max(8, np.pi * r_ / 2.0)))[1:-1]
        capx, capy = cx_ + r_ * (np.cos(th_) * cq[0] + np.sin(th_) * dirv[0]), cy_ + r_ * (np.cos(th_) * cq[1] + np.sin(th_) * dirv[1])
        d["poly"] = np.stack([np.r_[lx, capx[::-1], fx[::-1]], np.r_[ly, capy[::-1], fy[::-1]]], 1)
        d["sides"] = np.stack([np.r_[lx, fx[::-1]], np.r_[ly, fy[::-1]]], 1)       # without the tip: what the outline may be moved to
        e1, e2 = np.array([lx[-1], ly[-1]]) + cq * Wd, np.array([fx[-1], fy[-1]]) - cq * Wd
        d["tip_block"] = np.stack([e1, e1 + dirv * (r_ + Wd), e2 + dirv * (r_ + Wd), e2])
        d["knuckle_ticks"] = [((float(lx[j]), float(ly[j])), (float(fx[j]), float(fy[j])))
                              for j in (np.clip((np.asarray(hp["knuckles"]) * n).astype(int), 0, nc - 1))]
        cb = (lit_fit[0] + far_fit[0]) / 2
        u0 = u + q * (th[1] / Ld)
        d["fit"] = {"base": c0 + u * tb[0] + q * cb, "u0": u0 / (np.hypot(*u0) + 1e-9), "h0": float(th[4]), "width": [float(2 * th[4]), float(2 * (th[4] + th[5]))],
                    "bend_deg": [float(np.degrees(np.arctan(th[2] / Ld))), float(np.degrees(np.arctan(th[3] / Ld)))],
                    "lit_found": float(m["lit_found"].mean()), "far_found": float(ff.mean()), "far_used": float(on.mean()), "far_hidden": float(hid.mean()),
                    "length": float(Ld)}
        # (round 19, for the hold-out check and the occlusion order: the fit in the digit's frame)
        d["_fa"] = {"tb": m["tb"], "obs": yf, "ff": ff, "on": on, "hid": hid, "far_fit": far_fit, "far": far_fit + r, "lit_fit": gsm(np.pad(Al @ th, int(3 * sg) + 1, mode="reflect", reflect_type="odd"), sg, False)[int(3 * sg) + 1:-int(3 * sg) - 1], "nc": nc, "Wd": Wd,
                    "u": u, "q": q, "c0": c0, "litf": m["lit_found"], "ncap": len(capx)}
        half = len(capx) // 2
        cap_inf = np.r_[np.full(half, bool(inf[-1])), np.zeros(len(capx) - half, bool)]
        return {"x": np.r_[fx, capx], "y": np.r_[fy, capy], "inf": np.r_[inf, cap_inf], "lobe": d["lobe"]}

    def fit_hand(self, hd, L, G, gref, F, lob, sp, k):
        """Round 18. Measures and fits every digit of a hand. The hand's digit width: where
        digits show an edge on both sides, the most common distance between the two
        (each put back to the base width by the taper; a far edge that is hidden gives
        less, one that is lost gives the next edge beyond it, so it is the mode that
        counts, not a mean); counted against the round-17 estimate from the lit lobes as
        `w_prior` px of digit. Returns the far edges as chains."""
        hp = sp["hand"]
        fp = hp["fit"]
        ms, pool, thumbs = [], [], []
        for d in hd["digits"]:
            m = self.measure_digit(d, L, G, gref, F, lob, sp, k)
            ms.append(m)
            if m is not None and m["far_found"].any():
                tw = hp["taper"][0] + (hp["taper"][1] - hp["taper"][0]) * m["tau"][m["far_found"]]
                pool.append(m["o_far"][m["far_found"]] / tw / (hp["thumb"] if d["thumb"] else 1.0))
                thumbs.append(bool(d["thumb"]))
        if hp.get("thumb_apart") and not all(thumbs):
            # round 20: a thumb's width is its own. Where a finger shows both edges, the
            # thumb's does not count toward the fingers' width
            pool = [p_ for p_, t_ in zip(pool, thumbs) if not t_]
        pool = np.concatenate(pool) if pool else np.zeros(0)
        n0 = fp["w_prior"] * k / 2.0
        w0 = hd["w_hand"]
        hd["w_lobes"] = w0
        oth = [p_ for b_, p_ in getattr(self, "_pools", {}).items() if b_ != hd["body"] and len(p_)]
        if hp.get("width_shared") and oth:
            # round 19: the hands of one picture are of one size. What the OTHER hands show
            # between a digit's two edges (the mode, as below) counts toward this hand's
            # starting width, each of their observations as `width_shared` of one of its own
            po = np.concatenate(oth)
            lw_ = np.log(np.clip(po, 1.0, None))
            grid = np.linspace(lw_.min(), lw_.max(), 200)
            dens = np.exp(-0.5 * ((grid[:, None] - lw_[None, :]) / fp["w_kernel"]) ** 2).sum(1) * np.exp(-0.5 * ((grid - np.log(w0)) / fp["w_log"]) ** 2)
            no = hp["width_shared"] * len(po)
            w0 = (no * float(np.exp(grid[dens.argmax()])) + n0 * w0) / (no + n0)
            hd["w_other_hands"] = float(np.exp(grid[dens.argmax()]))
        hd["w_start"] = w0
        if len(pool):
            # the most common width seen: the mode of the log widths (kernel `w_kernel`),
            # under a broad prior round the lobes' estimate (`w_log` either way, in logs)
            lw_ = np.log(np.clip(pool, 1.0, None))
            grid = np.linspace(lw_.min(), lw_.max(), 200)
            dens = np.exp(-0.5 * ((grid[:, None] - lw_[None, :]) / fp["w_kernel"]) ** 2).sum(1) * np.exp(-0.5 * ((grid - np.log(w0)) / fp["w_log"]) ** 2)
            hd["w_seen"] = float(np.exp(grid[dens.argmax()]))
            hd["w_hand"] = (len(pool) * hd["w_seen"] + n0 * w0) / (len(pool) + n0)
        hd["w_bins"] = int(len(pool))
        hd["_ho"] = {"ms": ms, "L": L, "sp": sp, "k": k}      # (round 19: what holdout() needs)
        out = []
        for d, m in zip(hd["digits"], ms):
            if m is None:
                continue
            d["w"] = hd["w_hand"] * (hp["thumb"] if d["thumb"] else 1.0)
            out.append(self.fit_digit(d, m, d["w"], hp, k))
            if os.environ.get("LW_DEBUG"):
                ft = d["fit"]
                print(f"  digit lobe {d['lobe']}{' (thumb)' if d['thumb'] else ''}{' (split)' if 'split' in d else ''}: length {ft['length']:.0f} width {ft['width'][0]:.0f} to {ft['width'][1]:.0f} "
                      f"(prior {d['w']:.0f}), bends {ft['bend_deg'][0]:.0f} and {ft['bend_deg'][1]:.0f} deg, lit edge found {ft['lit_found']:.2f}, "
                      f"far edge found {ft['far_found']:.2f} used {ft['far_used']:.2f} hidden {ft['far_hidden']:.2f}")
        if os.environ.get("LW_DEBUG"):
            print(f"hand body {hd['body']}: digit width {hd['w_hand']:.0f} (lobes {w0:.0f}, seen {hd.get('w_seen', 0):.0f} over {len(pool)} bins)")
        if sp.get("palm"):
            hd["palm"] = self.palm_quad(hd, sp)
        return out

    def order_digits(self, tp, k, chains, res):
        """Round 19. The digits of a hand, front to back, and each drawn as one form whose
        outline passes behind the digit in front of it.

          evidence   X is in front of Y where a FOUND edge of X (its lit edge where found,
                     its far edge where the fit took a found edge as its own) lies inside
                     Y's capsule, deeper than `tol` digit widths: an edge seen inside a
                     body is the edge of something in front of it. e(X, Y) counts those
                     places (2 px each); X is in front of Y if e(X, Y) > e(Y, X).
          no evidence  two capsules that overlap with no found edge of either inside the
                     other: the one on the shadow side is in front (the other's far edge
                     is the one lost in shadow; the lit edge beside it is what is seen).
          order      a painter's order from those pairs (back first).
          regions    the capsules painted back to front inside the figure: what shows of
                     each digit. Each is one form for the modelling (form_lab), so the
                     lines cross the whole digit, lit side and shadow side, as one
                     cylinder and stop at the digit in front.
          contours   a lit lobe's contour inside a digit, where the values are LIGHTER on
                     the side toward the light and darker on the far side, is the line
                     where the form turns from the light (a terminator), unless it lies
                     on the digit's own far edge (within `band` widths of the region's
                     edge and in the last `far` of the way across): it is not an edge,
                     and it is not drawn. (The lit edge of the digit in front is the other
                     way round: dark toward the light, light beyond.) A
                     digit's far edge is drawn where it shows, found or inferred, and
                     ends where it passes behind the digit in front (a T-junction)."""
        sp = tp["shadow"]
        hp = sp["hand"]
        op = hp["order"]
        H, W = self.F.shape
        self.digit_region = np.zeros((H, W), np.int32)
        self.digit_frame = np.zeros((6 if hp.get("knuckle") else 5, H, W), F4)             # per pixel of a digit: its axis (x, y, toward the tip), across it toward the light (x, y), and where across (-1 far edge .. 1 lit edge)
        cut = Image.new("L", (W, H), 0)
        dcut = ImageDraw.Draw(cut)
        nid = 0
        by_lobe = {ch["lobe"]: ch for ch in chains if "lobe" in ch}
        for hd in self.hands:
            ds = [d for d in hd["digits"] if "_fa" in d and "poly" in d]
            L = hd["_ho"]["L"]
            deep, pts = [], []
            for d in ds:
                fa = d["_fa"]
                km = Image.new("L", (W, H), 0)
                ImageDraw.Draw(km).polygon([tuple(v) for v in d["poly"].tolist()], fill=1)
                d["_mask"] = np.asarray(km) > 0
                deep.append(ndi.distance_transform_edt(d["_mask"]) > op["tol"] * fa["Wd"])
                nc = fa["nc"]
                tb, u, q, c0 = fa["tb"][:nc], fa["u"], fa["q"], fa["c0"]
                lit = np.stack([c0[0] + u[0] * tb + q[0] * fa["lit_fit"][:nc], c0[1] + u[1] * tb + q[1] * fa["lit_fit"][:nc]], 1)[fa["litf"][:nc]]
                far = np.stack([c0[0] + u[0] * tb + q[0] * fa["far"][:nc], c0[1] + u[1] * tb + q[1] * fa["far"][:nc]], 1)[fa["on"][:nc]]
                pts.append(np.vstack([lit, far]))
            n = len(ds)
            E = np.zeros((n, n))
            for i in range(n):
                p = pts[i]
                xi, yi = np.clip(p[:, 0].astype(int), 0, W - 1), np.clip(p[:, 1].astype(int), 0, H - 1)
                for j in range(n):
                    if i != j and len(p):
                        E[i, j] = float(deep[j][yi, xi].sum())
            front = np.zeros((n, n), bool)                       # front[i, j]: i is in front of j
            log = []
            for i in range(n):
                for j in range(i + 1, n):
                    ov = int((ds[i]["_mask"] & ds[j]["_mask"]).sum())
                    if ov < op["min_overlap"] * k * k:
                        continue
                    if abs(E[i, j] - E[j, i]) >= op["min_edge"] * k:
                        f = i if E[i, j] > E[j, i] else j
                        why = "found edge"
                    else:
                        f = i if (ds[i]["c"] - ds[j]["c"]) @ L < 0 else j
                        why = "shadow side"
                    b_ = j if f == i else i
                    front[f, b_] = True
                    log.append({"front": [int(ds[f]["c"][0]), int(ds[f]["c"][1])], "behind": [int(ds[b_]["c"][0]), int(ds[b_]["c"][1])],
                                "edges_px": [int(2 * E[f, b_]), int(2 * E[b_, f])], "overlap_px": ov, "by": why})
            left, back_first = list(range(n)), []
            while left:
                # the one with the fewest left behind it goes down next (none, unless the pairs make a ring)
                i = min(left, key=lambda a_: (sum(front[a_, b_] for b_ in left), (ds[a_]["c"] @ L) * -1.0))
                back_first.append(i)
                left.remove(i)
            hd["order"] = [[int(ds[i]["c"][0]), int(ds[i]["c"][1])] for i in back_first[::-1]]
            hd["order_log"] = log
            if os.environ.get("LW_DEBUG"):
                print("order (front first)", hd["order"])
                [print("  ", l_) for l_ in log]
            for i in back_first:
                nid += 1
                ds[i]["region"] = nid
                mk_ = ds[i]["_mask"] & self.F
                self.digit_region[mk_] = nid
                # the digit's own frame at each of its pixels (for the modelling: see form_field)
                fa = ds[i]["_fa"]
                nc = fa["nc"]
                u, q, c0 = fa["u"], fa["q"], fa["c0"]
                ys_, xs_ = np.nonzero(mk_)
                tt = (xs_ - c0[0]) * u[0] + (ys_ - c0[1]) * u[1]
                sv = (xs_ - c0[0]) * q[0] + (ys_ - c0[1]) * q[1]
                jb = np.clip(((tt - fa["tb"][0]) / 2.0).astype(int), 0, nc - 1)
                mid_ = 0.5 * (fa["lit_fit"][:nc] + fa["far"][:nc])
                half_ = np.clip(0.5 * (fa["lit_fit"][:nc] - fa["far"][:nc]), 2.0, None)
                sl_ = gsm(np.gradient(gsm(mid_, 6.0, False)) / 2.0, 6.0, False)      # the centre line's slope
                ax, ay = u[0] + q[0] * sl_[jb], u[1] + q[1] * sl_[jb]
                an = np.hypot(ax, ay) + 1e-9
                ax, ay = ax / an, ay / an
                qs = np.where((-ay * q[0] + ax * q[1]) > 0, 1.0, -1.0)
                self.digit_frame[0][ys_, xs_], self.digit_frame[1][ys_, xs_] = ax, ay
                self.digit_frame[2][ys_, xs_], self.digit_frame[3][ys_, xs_] = -ay * qs, ax * qs
                self.digit_frame[4][ys_, xs_] = np.clip((sv - mid_[jb]) / half_[jb], -1.0, 1.0)
                if hp.get("knuckle"):
                    self.digit_frame[5][ys_, xs_] = np.clip((tt - fa["tb"][0]) / fa["Wd"], 0.0, None)    # round 20: how far from the digit's base, in digit widths
                # (the base of a capsule is where the digit joins the hand, not an edge)
                sd_ = ds[i]["sides"]
                dcut.line([tuple(sd_[0].tolist()), tuple(sd_[-1].tolist())], fill=255, width=int(2 * op["band"] * ds[i]["_fa"]["Wd"]) + 3)
            for d in ds:
                d.pop("_mask")
        R = self.digit_region
        if not nid:
            return
        # the edges of the regions (a digit against the next, against the hand, against the ground)
        edge = np.zeros((H, W), bool)
        edge[:, 1:] |= R[:, 1:] != R[:, :-1]
        edge[1:] |= R[1:] != R[:-1]
        edge |= (R > 0) & ~ndi.binary_erosion(self.F)
        edge &= ~(np.asarray(cut) > 0)
        De = ndi.distance_transform_edt(~edge)
        Wm = float(np.mean([hd["w_hand"] for hd in self.hands]))
        self.terminators = []
        v = ndi.gaussian_filter(res, tp["forms"]["sigma"] * k)
        fr_ = self.digit_frame
        for ch in self.forms:
            yi, xi = np.clip(ch["y"].astype(int), 0, H - 1), np.clip(ch["x"].astype(int), 0, W - 1)
            qx_, qy_ = fr_[2][yi, xi], fr_[3][yi, xi]
            d_ = op["step"] * k
            step = bilinear(v, ch["x"] + qx_ * d_, ch["y"] + qy_ * d_) - bilinear(v, ch["x"] - qx_ * d_, ch["y"] - qy_ * d_)
            own_far = (De[yi, xi] <= op["band"] * Wm) & (fr_[4][yi, xi] < -1.0 + op["far"])
            term = (R[yi, xi] > 0) & (gsm(step, 3.0 * k, True) > 0) & ~own_far
            if not (term & ch["free"]).any():
                continue
            self.terminators.append({"x": ch["x"][term & ch["free"]], "y": ch["y"][term & ch["free"]]})
            ch["free"] = ndi.binary_opening(ch["free"] & ~term, structure=np.ones(int(tp["forms"]["min_len"] * k / 3) | 1, bool))
        self.forms = [ch for ch in self.forms if ch["free"].sum() >= tp["forms"]["min_len"] * k]
        fl = self.form_lab
        base = int(fl.max())
        self.form_lab = np.where(R > 0, base + R, fl).astype(np.int32)
        # each digit's far edge, where it shows
        Fin = ndi.binary_erosion(self.F, iterations=max(1, int(2 * k)))
        keep = []
        for hd in self.hands:
            for d in hd["digits"]:
                ch = by_lobe.get(d["lobe"])
                if ch is None or "region" not in d:
                    continue
                fa = d["_fa"]
                near = ndi.binary_dilation(R == d["region"], iterations=max(1, int(1.5 * k)))
                yi, xi = np.clip(ch["y"].astype(int), 0, H - 1), np.clip(ch["x"].astype(int), 0, W - 1)
                vis = near[yi, xi] & Fin[yi, xi]
                on = np.r_[fa["on"][:fa["nc"]], np.zeros(fa["ncap"], bool)][:len(vis)]
                if len(on) < len(vis):
                    on = np.r_[on, np.zeros(len(vis) - len(on), bool)]
                ch["inf"] = ndi.binary_opening(ch["inf"] & vis, structure=np.ones(int(sp["min_run"] * k / 4) | 1, bool))
                ch["draw"] = ndi.binary_opening((ch["inf"] | on) & vis, structure=np.ones(int(sp["min_run"] * k / 4) | 1, bool))
                if ch["draw"].any():
                    keep.append(ch)
        self.inferred = keep

    def holdout(self, ref=None):
        """Round 19. The check the inferred lines lacked. For each digit that has found
        edges on both sides (a lit edge, and a far edge the fit took as the digit's own
        over at least 20 px), the found far edge is hidden and the far edge is inferred
        as it would be for a digit whose far side is lost; the miss is the distance
        across the digit between the inferred far edge and the found one, in sheet px.
          all    every far-edge observation of the digit is hidden, and the hand's digit
                 width is taken again WITHOUT this digit (leave one digit out): the far
                 edge is then the lit edge, the hand's width from the other digits and
                 the prior, nothing else;
          tip    the half of the found far edge nearer the tip is hidden; the rest is
                 kept: tests the carrying-on of a found edge (the G1 join);
          base   likewise the half nearer the base.
        Measured only where the full fit took the found edge as the digit's own (`on`):
        that choice is the fit's, so an edge the fit wrongly rejected is not counted.
        Returns one row per digit.
        Round 20: `ref` = the rows of another trace's holdout() (an earlier round's rules
        on the same source). The "all" case is then also measured at THAT trace's found
        far-edge points (`all_at_ref`), so two rounds are compared on the same points
        although this round finds more of the far edge."""
        import copy as _copy
        rows = []
        hp = getattr(self, "hand_profile", None)
        for hi, hd in enumerate(getattr(self, "hands", [])):
            ho = hd.get("_ho")
            if not ho:
                continue
            fp, k = hp["fit"], ho["k"]
            pools = []
            for d, m in zip(hd["digits"], ho["ms"]):
                if m is not None and m["far_found"].any():
                    tw = hp["taper"][0] + (hp["taper"][1] - hp["taper"][0]) * m["tau"][m["far_found"]]
                    pools.append(m["o_far"][m["far_found"]] / tw / (hp["thumb"] if d["thumb"] else 1.0))
                else:
                    pools.append(np.zeros(0))
            n0, w0 = fp["w_prior"] * k / 2.0, hd["w_start"]

            def width_without(i):
                use = [j for j in range(len(pools)) if j != i]
                if hp.get("thumb_apart") and any(len(pools[j]) and not hd["digits"][j]["thumb"] for j in use):
                    use = [j for j in use if not hd["digits"][j]["thumb"]]       # (round 20: the thumb's width apart, as in fit_hand)
                pool = np.concatenate([pools[j] for j in use] or [np.zeros(0)])
                if not len(pool):
                    return w0
                lw_ = np.log(np.clip(pool, 1.0, None))
                grid = np.linspace(lw_.min(), lw_.max(), 200)
                dens = np.exp(-0.5 * ((grid[:, None] - lw_[None, :]) / fp["w_kernel"]) ** 2).sum(1) * np.exp(-0.5 * ((grid - np.log(w0)) / fp["w_log"]) ** 2)
                return (len(pool) * float(np.exp(grid[dens.argmax()])) + n0 * w0) / (len(pool) + n0)

            for i, (d, m) in enumerate(zip(hd["digits"], ho["ms"])):
                fa = d.get("_fa")
                if m is None or fa is None:
                    continue
                row = {"hand": hi, "body": hd["body"], "at": [int(d["c"][0]), int(d["c"][1])], "thumb": bool(d["thumb"]), "split": "split" in d,
                       "lit_found": round(float(m["lit_found"].mean()), 2), "far_used_px": int(2 * fa["on"].sum()), "width_px": round(fa["Wd"], 1)}
                if fa["on"].sum() < 10 or m["lit_found"].mean() < 0.3:
                    row["held_out"] = False
                    rows.append(row)
                    continue
                row["held_out"] = True
                on_tb = fa["tb"][fa["on"]]
                row["_truth"] = (on_tb.copy(), fa["obs"][fa["on"]].copy())
                row["_truth_xy"] = fa["c0"][None, :] + fa["u"][None, :] * on_tb[:, None] + fa["q"][None, :] * fa["obs"][fa["on"]][:, None]
                rf = [r_ for r_ in (ref or []) if r_.get("_truth") is not None and np.hypot(r_["at"][0] - row["at"][0], r_["at"][1] - row["at"][1]) < 30]
                truth = dict(zip(np.round(fa["tb"], 3).tolist(), fa["obs"].tolist()))
                mid = float(np.median(on_tb))
                for name, hide, Wd in (("all", np.ones(len(m["tb"]), bool), width_without(i) * (hp["thumb"] if d["thumb"] else 1.0)),
                                       ("tip", m["tb"] >= mid, fa["Wd"]), ("base", m["tb"] <= mid, fa["Wd"])):
                    ff2 = m["far_found"] & ~hide
                    m2 = dict(m, far_found=ff2, o_far=np.where(ff2, m["o_far"], np.nan))
                    d2 = {k_: v_ for k_, v_ in d.items() if k_ not in ("fit", "_fa", "poly", "sides", "tip_block", "knuckle_ticks")}
                    self.fit_digit(d2, m2, Wd, hp, k)
                    f2 = d2["_fa"]
                    sel = np.isin(np.round(f2["tb"], 3), np.round(on_tb, 3)) & np.isin(np.round(f2["tb"], 3), np.round(m["tb"][hide], 3))
                    if sel.sum() < 5:
                        continue
                    miss = np.abs(f2["far"][sel] - np.array([truth[t_] for t_ in np.round(f2["tb"][sel], 3).tolist()]))
                    sgn = f2["far"][sel] - np.array([truth[t_] for t_ in np.round(f2["tb"][sel], 3).tolist()])
                    row[name] = {"px_hidden": int(2 * sel.sum()), "median_px": round(float(np.median(miss)), 2), "p90_px": round(float(np.percentile(miss, 90)), 2),
                                 "bias_px": round(float(np.median(sgn)), 2), "width_used_px": round(float(Wd), 1)}
                    if name == "all" and rf:
                        rt, ro = rf[0]["_truth"]
                        t2 = np.round(f2["tb"], 3)
                        sel = np.isin(t2, np.round(rt, 3))
                        if sel.sum() >= 5:
                            tr_ = dict(zip(np.round(rt, 3).tolist(), ro.tolist()))
                            sgn = f2["far"][sel] - np.array([tr_[t_] for t_ in t2[sel].tolist()])
                            row["all_at_ref"] = {"px_hidden": int(2 * sel.sum()), "median_px": round(float(np.median(np.abs(sgn))), 2), "p90_px": round(float(np.percentile(np.abs(sgn), 90)), 2),
                                                 "bias_px": round(float(np.median(sgn)), 2), "width_used_px": round(float(Wd), 1)}
                        elif rf[0].get("_truth_xy") is not None:
                            # round 21: the two traces' digits need not share an axis: the other round's found points are
                            # taken where they lie on the sheet and read in this digit's frame
                            pr = rf[0]["_truth_xy"] - f2["c0"][None, :]
                            tt_, ss_ = pr @ f2["u"], pr @ f2["q"]
                            sel = (tt_ >= f2["tb"][0]) & (tt_ <= f2["tb"][-1])
                            if sel.sum() >= 5:
                                sgn = np.interp(tt_[sel], f2["tb"], f2["far"]) - ss_[sel]
                                row["all_at_ref"] = {"px_hidden": int(sel.sum()), "median_px": round(float(np.median(np.abs(sgn))), 2), "p90_px": round(float(np.percentile(np.abs(sgn), 90)), 2),
                                                     "bias_px": round(float(np.median(sgn)), 2), "width_used_px": round(float(Wd), 1), "matched": "on the sheet"}
                rows.append(row)
        return rows

    def far_side(self, res, tp, k):
        """Round 17. Form completion through shadow. The outline of a lit form on a dark
        ground is found on the lit side and LOST on the side turned from the light: there
        the form's own shadow has the ground's value, and the traced boundary runs along
        the shadow line, not along the form's edge. The edge is inferred from the shape:

          shadow-lost   an outline point that is lost (or continued), faces away from the
                        body's light (chain_light; weight from facing[0] to facing[1] of
                        the cosine), and has a lit form behind it: going inward from it
                        the values rise to at least `lit` of the body's light level;
          visible       how much of that form shows: from the point inward, past the
                        peak of the values, to where they fall under half the peak or
                        the figure ends (the form's lit edge);
          full width    a form that turns from the light is a cylinder of which
                        `lit_frac` shows: full = visible / lit_frac. For a digit of a
                        hand (find_hands) the capsule's width at that place instead;
          the far edge  the point moves outward by full - visible, at most `ext_max`, no
                        further than `clear` of the way to the next figure, and never
                        across a found edge of the source.

        The amounts are smoothed along the outline and eased to nothing over `ramp` px at
        both ends of a stretch, so the inferred edge leaves the found outline along its
        tangent and rejoins it along its tangent; found points are not moved. Returns
        True if anything was inferred. self.shadow_runs keeps the shadow lines replaced."""
        sp = tp["shadow"]
        hp = sp.get("hand")
        H, W = self.F.shape
        rs = ndi.gaussian_filter(res, sp["sigma"] * k)
        Mf = self.F.astype(F4)
        G = ndi.gaussian_gradient_magnitude(res, sp["edge_sigma"] * k).astype(F4)
        band = ndi.binary_dilation(self.F, iterations=3) & ~ndi.binary_erosion(self.F, iterations=3)
        gref = float(np.percentile(G[band], tp["sure_pct"])) if band.any() else 1.0
        self.find_hands(tp, k)
        self._rs_dark = rs if sp.get("dark") else None      # round 20: the darks (see measure_digit)
        self._dark_p = sp.get("dark")
        lob = getattr(self, "lobes", None)
        fit = bool(hp and hp.get("fit"))
        if fit:
            lob = self.digit_lab
        lmin = sp["confidence"]["min"] if sp.get("confidence") else sp["light_min"]   # round 18: one confidence (see shadow_seams)
        self.hand_profile = hp
        s_in = np.arange(0.0, sp["reach"] * k + 1.0)
        fo = (sp.get("palm") or {}).get("follow") if fit else None
        s_out = np.arange(1.0, (max(sp["ext_max"], sp["reach"]) if fit else sp["ext_max"]) * k + 2.0)
        self.dark_log = []
        fdn = None
        if self.far_dark.any():
            fdn = ndi.binary_dilation(self.far_dark, iterations=max(2, int(3 * k))) & ~ndi.binary_erosion(self.F_seen & ~self.far_dark, iterations=max(2, int(3 * k)))
        if self.cast.any():                                  # (so is the body's edge against its cast shadow, where no edge is found)
            cd_ = ndi.binary_dilation(self.cast, iterations=max(2, int(3 * k)))
            fdn = cd_ if fdn is None else fdn | cd_
        wgts = {}
        any_ = False
        meas = []
        at_edge_ = {}
        # the light of each body
        light = {}
        hlight = light                                       # (the light a hand is read by)
        if getattr(self, "scene_on", False) and (hp or {}).get("scene_light"):
            # round 22, tried and switched off (no `scene_light` in the profile): in a scene a body is several things
            # together (a hand, the paper under it), and its outline does not say how one-sidedly the hand is lit; a hand
            # found there was read by the body's light, however weak. It let three false hands through and no true one.
            hlight = {}
        for ch in self.outline:
            ch["inf"] = np.zeros(len(ch["x"]), bool)
            if ch["hole"] or len(ch["x"]) < 40:
                continue
            L, st = chain_light(ch["x"], ch["y"], rs, k, W, H)
            self.light.append((float(ch["x"].mean()), float(ch["y"].mean()), float(L[0]), float(L[1]), st))
            ch["light"] = (L, st)
            if sp.get("confidence"):
                self.conf_log.append({"kind": "far side", "at": [int(ch["x"].mean()), int(ch["y"].mean())], "c": round(st, 3), "completed": bool(st >= lmin)})
            if st >= lmin:
                light[ch["comp"]] = L
            if hlight is not light:
                hlight[ch["comp"]] = L
        # ---- the hand prior: each digit's far edge. The lit edge of the digit is the lit
        # side of its lobe; the far edge lies the capsule's width from it, on the side
        # turned from the light. Where the source has a found edge near that place (from
        # 0.5 to 1.4 of the width) the far edge IS that edge (a found edge is a hard
        # constraint); elsewhere it is inferred, and it passes from the one to the other
        # smoothly. K is what the capsules cover.
        # (a hand is only a hand here if its body is lit from one side: nothing else is completed)
        self.hands = [hd for hd in self.hands if hd["body"] in hlight]
        self.digit_of = {d["lobe"]: d for hd in self.hands for d in hd["digits"]}
        K = np.zeros((H, W), bool)
        Pm = np.zeros((H, W), bool)
        Z = np.zeros((H, W), bool)
        self.inferred = []
        self._pools = {}
        if fit and hp.get("width_shared") and len(self.hands) > 1:
            for hd in self.hands:                            # round 19: what each hand shows of its digits' widths (see fit_hand)
                pl_, th_ = [], []
                for d in hd["digits"]:
                    m = self.measure_digit(d, hlight[hd["body"]], G, gref, self.F, lob, sp, k)
                    if m is not None and m["far_found"].any():
                        tw = hp["taper"][0] + (hp["taper"][1] - hp["taper"][0]) * m["tau"][m["far_found"]]
                        pl_.append(m["o_far"][m["far_found"]] / tw / (hp["thumb"] if d["thumb"] else 1.0))
                        th_.append(bool(d["thumb"]))
                if hp.get("thumb_apart") and not all(th_):
                    pl_ = [p_ for p_, t_ in zip(pl_, th_) if not t_]
                self._pools[hd["body"]] = np.concatenate(pl_) if pl_ else np.zeros(0)
        for hd in (self.hands if fit else []):
            # round 18: each digit fitted as one capsule (fit_digit); the palm from the fitted bases
            for ch_ in self.fit_hand(hd, hlight[hd["body"]], G, gref, self.F, lob, sp, k):
                self.inferred.append(ch_)
            km = Image.new("L", (W, H), 0)
            for d in hd["digits"]:
                if "sides" in d:
                    ImageDraw.Draw(km).polygon([tuple(v) for v in d["sides"].tolist()], fill=1)
            K |= np.asarray(km) > 0
            km = Image.new("L", (W, H), 0)
            for d in hd["digits"]:
                if "tip_block" in d:
                    ImageDraw.Draw(km).polygon([tuple(v) for v in d["tip_block"].tolist()], fill=1)
            Z |= np.asarray(km) > 0
            if fo:
                self.palm_follow_holdout(hd, sp, tp, k)
            if sp.get("palm"):
                if sp["palm"].get("curve"):
                    # round 19: the palm's sides fitted to the found outline, curved. Its hold-out check
                    # is always taken (palm_log); the curved palm is USED only with `draw` (off: the
                    # hold-out did not show it nearer the found outline than the straight sides)
                    pc_ = self.palm_curve(hd, sp, tp, k)
                    if sp["palm"]["curve"].get("draw"):
                        hd["palm_hull"], hd["palm"] = hd["palm"], pc_
                km = Image.new("L", (W, H), 0)
                ImageDraw.Draw(km).polygon([tuple(v) for v in hd["palm"].tolist()], fill=1)
                Pm |= np.asarray(km) > 0
        if fit and Z.any():
            # (eased in over half a digit's width before the tip)
            Zw = _ss(ndi.distance_transform_edt(~Z) / (0.5 * float(np.mean([hd["w_hand"] for hd in self.hands])))).astype(F4)
        for hd in (self.hands if hp and not fit else []):
            L = light.get(hd["body"])
            if L is None:
                continue
            for d in hd["digits"]:
                u = d["u"]
                q = np.array([-u[1], u[0]])
                q = q if q @ L > 0 else -q                          # across the digit, toward the light
                sl = ndi.find_objects((lob == d["lobe"]).astype(np.int8))[0]
                ys, xs = np.nonzero(lob[sl] == d["lobe"])
                xs, ys = xs + sl[1].start - d["c"][0], ys + sl[0].start - d["c"][1]
                t, sv = xs * u[0] + ys * u[1], xs * q[0] + ys * q[1]
                tb = np.arange(d["t0"], d["t1"], 2.0)
                if len(tb) < 12:
                    continue
                ib = np.clip(((t - d["t0"]) / 2.0).astype(int), 0, len(tb) - 1)
                s_lit = ndi.maximum(sv, ib, np.arange(len(tb))).astype(float)
                cnt = np.bincount(ib, minlength=len(tb))
                s_lit = np.interp(np.arange(len(tb)), np.nonzero(cnt)[0], s_lit[cnt > 0])
                s_lit = gsm(ndi.median_filter(s_lit, size=9, mode="nearest"), 4.0 * k, False)
                wt = self.digit_width(d, tb, hp)
                f = np.linspace(0.5, 1.4, 46)
                o = f[None, :] * wt[:, None]
                gx = d["c"][0] + u[0] * tb[:, None] + q[0] * (s_lit[:, None] - o)
                gy = d["c"][1] + u[1] * tb[:, None] + q[1] * (s_lit[:, None] - o)
                g = bilinear(G, gx, gy)
                best = g.argmax(1)
                fnd = g[np.arange(len(tb)), best] >= hp["edge"] * gref
                fnd = ndi.binary_opening(fnd, structure=np.ones(int(5 * k) | 1, bool))
                off = gsm(np.where(fnd, o[np.arange(len(tb)), best], wt), 5.0 * k, False)
                inf = ~ndi.binary_dilation(fnd, structure=np.ones(3, bool))
                lx, ly = d["c"][0] + u[0] * tb + q[0] * s_lit, d["c"][1] + u[1] * tb + q[1] * s_lit
                fx, fy = lx - q[0] * off, ly - q[1] * off
                th = np.linspace(0, np.pi, 13)[1:-1]
                r_ = off[-1] / 2
                cx_, cy_ = (lx[-1] + fx[-1]) / 2, (ly[-1] + fy[-1]) / 2
                capx, capy = cx_ + r_ * (np.cos(th) * q[0] + np.sin(th) * u[0]), cy_ + r_ * (np.cos(th) * q[1] + np.sin(th) * u[1])
                poly = np.stack([np.r_[lx, capx, fx[::-1]], np.r_[ly, capy, fy[::-1]]], 1)
                d["poly"] = poly
                d["knuckle_ticks"] = [((float(lx[j]), float(ly[j])), (float(fx[j]), float(fy[j])))
                                      for j in (np.clip((np.asarray(hp["knuckles"]) * len(tb)).astype(int), 0, len(tb) - 1))]
                km = Image.new("L", (W, H), 0)
                ImageDraw.Draw(km).polygon([tuple(v) for v in poly.tolist()], fill=1)
                K |= np.asarray(km) > 0
                self.inferred.append({"x": fx, "y": fy, "inf": inf, "lobe": d["lobe"]})
        for ch in self.outline:
            x, y, conf, cont = ch["x"], ch["y"], ch["conf"], ch["cont"]
            n = len(x)
            if "light" not in ch:
                continue
            L, st = ch.pop("light")
            if st < lmin:
                continue
            xs, ys = gsm(x, 4.0 * k, True), gsm(y, 4.0 * k, True)
            nx, ny = chain_normals(xs, ys, True)
            at_edge = (x < 2) | (y < 2) | (x > W - 3) | (y > H - 3)
            at_edge_[id(ch)] = at_edge
            lost = ((conf < tp["sure"]) | cont) & ~at_edge
            f0, f1 = sp["facing"]
            wgt = _ss((nx * L[0] + ny * L[1] - f0) / (f1 - f0))
            if fdn is not None:
                wgt = wgt * ~fdn[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)]   # round 21: the far side as traced is left as traced
            px, py = x[:, None] + nx[:, None] * s_in[None, :], y[:, None] + ny[:, None] * s_in[None, :]
            v = bilinear(rs, px, py)
            inm = bilinear(Mf, px, py) > 0.5
            inm[:, :3] = True
            valid = np.cumprod(inm, 1).astype(bool)
            vv = np.where(valid, v, -9.0)
            ip = vv.argmax(1)
            i_ = np.arange(n)
            peak = vv[i_, ip]
            after = (s_in[None, :] > ip[:, None]) & ((v < 0.5 * peak[:, None]) | ~valid)
            vis = np.where(after.any(1), after.argmax(1), len(s_in) - 1).astype(float)
            lit_edge = after.any(1)                                 # no lit edge within reach: a broad form, of no known width
            vis = ndi.median_filter(vis, size=2 * int(7 * k) + 1, mode="wrap")
            qx, qy = px[i_, ip], py[i_, ip]                         # the lit ridge behind each point
            body = self.comp[np.clip(qy.astype(int), 0, H - 1), np.clip(qx.astype(int), 0, W - 1)]
            b_ = int(np.bincount(body[body > 0]).argmax()) if (body > 0).any() else 0
            top = float(np.percentile(rs[self.comp == b_], 95)) if b_ else 1.0
            lit = (peak >= sp["lit"] * top) & lit_edge
            lb = lob[np.clip(qy.astype(int), 0, H - 1), np.clip(qx.astype(int), 0, W - 1)] if lob is not None else np.zeros(n, int)
            meas.append((ch, nx, ny, wgt, lost, lit, vis, lb, qx, qy))
        for ch, nx, ny, wgt, lost, lit, vis, lb, qx, qy in meas:
            x, y, conf, cont = ch["x"], ch["y"], ch["conf"], ch["cont"]
            n = len(x)
            wgts[id(ch)] = wgt
            full = vis / sp["lit_frac"]
            e = np.clip(full - vis, 0, sp["ext_max"] * k) * wgt * lost * lit
            ox, oy = x[:, None] - nx[:, None] * s_out[None, :], y[:, None] - ny[:, None] * s_out[None, :]
            e_in = None
            if fit and K.any():
                # round 18: a lost outline point inside a fitted capsule goes OUT to the
                # capsule's far edge; one that lies outside it, with the capsule's far
                # edge no more than `in` digit widths inside it, comes IN to that edge (the
                # blurred or shadowed fringe beyond the digit is not the digit). Inside
                # the palm, a lost point that meets no other part of the figure on its
                # way goes out to the palm's edge (the hand's corner, lost in shadow).
                oyi, oxi = np.clip(oy.astype(int), 0, H - 1), np.clip(ox.astype(int), 0, W - 1)
                ink = K[oyi, oxi]
                yi0, xi0 = np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)
                in0 = K[yi0, xi0]
                # (a found stretch shorter than `min_run` between lost ones is not an edge of its own)
                lost = ndi.binary_closing(np.r_[lost, lost, lost], structure=np.ones(int(sp["min_run"] * k) | 1, bool))[n:2 * n] & ~at_edge_[id(ch)]
                ek = np.where(in0 & ink[:, 0], np.where((~ink).any(1), s_out[(~ink).argmax(1)] - 1.0, s_out[-1]), 0.0)
                ek = np.minimum(ek, sp["ext_max"] * k)
                if Pm.any():
                    inp = Pm[oyi, oxi]
                    # (no other part of the figure on the way: looked for well beyond the reach)
                    s_far = np.arange(3.0 * k, sp["palm"]["clear"] * sp["reach"] * k, 2.0)
                    fx_, fy_ = x[:, None] - nx[:, None] * s_far[None, :], y[:, None] - ny[:, None] * s_far[None, :]
                    ins = (fx_ >= 0) & (fx_ < W) & (fy_ >= 0) & (fy_ < H)
                    fig = self.F[np.clip(fy_.astype(int), 0, H - 1), np.clip(fx_.astype(int), 0, W - 1)] & ins
                    free = ~fig.any(1)
                    ep = np.where(Pm[yi0, xi0] & inp[:, 0] & free, np.where((~inp).any(1), s_out[(~inp).argmax(1)] - 1.0, s_out[-1]), 0.0)
                    if fo:
                        ep = np.zeros(n)                       # round 20: no hull (see dark_side, below)
                    ek = np.maximum(ek, ep)
                e = np.where(ek > 0, ek * wgt * lost, e)
                w_in = np.zeros(n)
                for hd in self.hands:
                    w_in = np.maximum(w_in, hp["fit"]["in"] * hd["w_hand"])
                s_i = np.arange(1.0, float(w_in.max()) + 2.0)
                ik = K[np.clip((y[:, None] + ny[:, None] * s_i[None, :]).astype(int), 0, H - 1),
                       np.clip((x[:, None] + nx[:, None] * s_i[None, :]).astype(int), 0, W - 1)]
                # (not round a tip: beyond the end of a digit's sides its blurred tip is left alone)
                e_in = np.where(~in0 & ik.any(1) & (ek <= 0), s_i[ik.argmax(1)], 0.0) * wgt * lost * Zw[yi0, xi0]
                # where a capsule speaks, the cylinder rule is silent
                e = np.where((e_in > 0) | (np.isin(lb, list(self.digit_of)) & (ek <= 0)), 0.0, e)
            elif K.any():
                # a digit's shadow-lost outline goes out to its capsule's far edge
                ink = K[np.clip(oy.astype(int), 0, H - 1), np.clip(ox.astype(int), 0, W - 1)]
                ek = np.where(ink[:, 0], np.where((~ink).any(1), s_out[(~ink).argmax(1)] - 1.0, s_out[-1]), 0.0)
                on_digit = np.isin(lb, list(self.digit_of))
                e = np.where(on_digit, ek * wgt * lost, e)
            # outward: the next figure, and any found edge of the source, limit it
            hit = bilinear(Mf, ox, oy) > 0.5
            hit[:, :int(3 * k)] = False
            e = np.minimum(e, np.where(hit.any(1), sp["clear"] * s_out[hit.argmax(1)], 1e9))
            # ...and a passage of tone: there round 15 decided where the body ends (a cast
            # shadow is not the body's far side)
            tn = self.tone[np.clip(oy.astype(int), 0, H - 1), np.clip(ox.astype(int), 0, W - 1)]
            e = np.minimum(e, np.where(tn.any(1), s_out[tn.argmax(1)] - 1.0, 1e9))
            edge = bilinear(G, ox, oy) >= gref                      # (a sure edge, not grain)
            edge[:, :int(2 * k)] = False
            e = np.minimum(e, np.where(edge.any(1), s_out[edge.argmax(1)] - 2 * k, 1e9))

            def settle(e):
                """The amounts, cleared of short runs, smoothed along the outline and eased
                to nothing at both ends of each stretch; None if nothing is left. (Round 18:
                signed, outward positive and inward negative, settled as one.)"""
                e = ndi.median_filter(e if e_in is not None else np.clip(e, 0, None), size=2 * int(6 * k) + 1, mode="wrap")
                elig = np.abs(e) > 0.5
                lab, nl = ndi.label(np.r_[elig, elig])                 # (doubled: a run may pass the chain's start)
                for i in range(1, nl + 1):
                    j = np.nonzero(lab == i)[0]
                    if len(j) < sp["min_run"] * k:
                        elig[j % n] = False
                if not elig.any() or elig.all():
                    return None
                dist = ndi.distance_transform_edt(np.r_[elig, elig, elig])[n:2 * n]
                e = gsm(e * elig, sp["smooth"] * k, True) * _ss(dist / (sp["ramp"] * k)) * elig
                return None if np.abs(e).max() < 1.0 else e

            e = settle(np.clip(e, 0, None) - e_in * (e < 0.5) if e_in is not None else e)
            if e is not None and fdn is not None and self.far_dark.any():
                # round 21: beside a far side that was read off the darks the outline does not come IN to a digit's
                # inferred far edge: what lies beyond that edge there is the hand's own dark side, not a fringe
                onf = fdn[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)]
                nearf = ndi.binary_dilation(np.r_[onf, onf, onf], structure=np.ones(2 * int(sp["min_run"] * k) + 1, bool))[n:2 * n]
                neg = e < -0.5
                lab, nl = ndi.label(np.r_[neg, neg])
                for i in range(1, nl + 1):
                    j = np.nonzero(lab == i)[0] % n
                    if nearf[j].any():
                        e[j] = 0.0
                if np.abs(e).max() < 1.0:
                    e = None
            if e is None:
                continue
            x2, y2 = x - nx * e, y - ny * e
            inf = np.abs(e) > 0.75
            # the inferred stretch is one smooth curve; where it is blended back the found points stay
            wsm = np.clip(gsm(inf.astype(float), 2.0 * k, True) * 1.5 - 0.25, 0, 1) * inf
            x2 = x2 * (1 - wsm) + gsm(x2, 3.0 * k, True) * wsm
            y2 = y2 * (1 - wsm) + gsm(y2, 3.0 * k, True) * wsm
            lab, nl = ndi.label(inf)
            for i in range(1, nl + 1):
                j = np.nonzero(lab == i)[0]
                dg = [(lobe, int((lb[j] == lobe).sum())) for lobe in self.digit_of]
                dg = max(dg, key=lambda t_: t_[1]) if dg else (0, 0)
                self.shadow_runs.append({"x": x[j].copy(), "y": y[j].copy(), "x2": x2[j].copy(), "y2": y2[j].copy(),
                                         "moved": float(e[j].mean()), "moved_max": float(e[j].max()),
                                         "visible": float(np.median(vis[j])), "digit": bool(dg[1] > 0.5 * len(j))})
            ch["x"], ch["y"] = np.clip(x2, 0, W - 1), np.clip(y2, 0, H - 1)
            ch["inf"] = inf
            ch["conf"] = np.where(inf, sp["conf"] * tp["sure"], conf)
            ch["cont"] = cont | inf
            any_ = True
        if fo and fo.get("side") and not tp.get("shade"):
            for hd in self.hands:                            # round 20: the palm as the photograph has it
                any_ |= self.dark_side(hd, res, sp, tp, k, wgts)
        if fdn is not None:
            # round 21: the far side's edge where it is soft is marked as seen softly (cut at the inferred rank)
            for ch in self.outline:
                if ch.get("inf") is None:
                    continue
                x, y = ch["x"], ch["y"]
                on = fdn[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)] & (ch["conf"] < tp["sure"]) & ~((x < 2) | (y < 2) | (x > W - 3) | (y > H - 3))
                on = ndi.binary_opening(np.r_[on, on, on], structure=np.ones(int(sp["min_run"] * k) | 1, bool))[len(x):2 * len(x)]
                if not on.any():
                    continue
                ch["inf"] = ch["inf"] | on
                ch["cont"] = ch["cont"] | on
                any_ = True
                lab, nl = ndi.label(on)
                for i in range(1, nl + 1):
                    j = np.nonzero(lab == i)[0]
                    self.shadow_runs.append({"x": x[j].copy(), "y": y[j].copy(), "x2": x[j].copy(), "y2": y[j].copy(), "moved": 0.0, "moved_max": 0.0,
                                             "visible": 0.0, "digit": False, "dark": True})
        return any_

    def find_forms(self, res, tp, k, Gc, gref_c):
        """Round 16. A body is made of forms (a hand of fingers), and each form gets its own
        contour. Forms show in the values as lit ridges divided by dark valleys:
          1. lobes: the smoothed values inside the figure, cut at `level` between the
             local low and the local high (each taken within `window` px, inside the
             figure only), where that local contrast is at least `contrast` of the
             figure's strong level. One lobe is the lit side of one form.
          2. each lobe is grown downhill over its body (a watershed of the smoothed
             values): the figure is divided along the valley lines, the darkest line
             between two lit forms. Two lobes with only a shallow saddle between them
             (under `merge` of the strong level below the lower of their two peaks) are
             one form.
          3. the contour of each lobe is traced like the outline (crack contour, moved
             onto the gradient peak coarse then fine, curve-fitted). The lit side of a
             form ends in a step against the shadow of the form beside it (a finger
             against the one above): that step is the form's contour, and with the next
             form's contour, or the outline, on its far side the form is closed. Where a
             lobe only shades away (the turn of the form from the light) there is no step,
             and nothing is drawn: conf must stand clear of the ground's own unevenness.
        The division (form_lab) gives the modelling its cylinders and the count of forms.
        Contours that repeat the outline, or one already drawn, are marked not `free`."""
        fp = tp["forms"]
        M = self.F
        H, W = M.shape
        lab, n, v, top = lit_lobes(M, res, fp, k)
        self.lobes = lab
        if n < 2:
            return
        st = max(1, int(round(k)))                           # the flood is coarse work: done at 800 px
        ws = flood_down(v[::st, ::st], M[::st, ::st], lab[::st, ::st], fp["levels"])
        ws = np.repeat(np.repeat(ws, st, 0), st, 1)[:H, :W]
        ws = np.where(lab > 0, lab, ws).astype(np.int32)
        ws[~M] = 0
        # two lobes with only a shallow saddle between them are one form
        N = n + 1
        peak = np.r_[0, ndi.maximum(v, lab, np.arange(1, N))]
        key, val = [], []
        for a_, b_, v_ in ((ws[:, :-1], ws[:, 1:], np.maximum(v[:, :-1], v[:, 1:])),
                           (ws[:-1], ws[1:], np.maximum(v[:-1], v[1:]))):
            m_ = (a_ != b_) & (a_ > 0) & (b_ > 0)
            key.append(np.minimum(a_[m_], b_[m_]).astype(np.int64) * N + np.maximum(a_[m_], b_[m_]))
            val.append(v_[m_])
        key, val = np.concatenate(key), np.concatenate(val)
        parent = np.arange(N)

        def root(i_):
            while parent[i_] != i_:
                parent[i_] = parent[parent[i_]]
                i_ = parent[i_]
            return i_

        self.form_borders = []
        if len(key):
            uk, inv = np.unique(key, return_inverse=True)
            saddle = ndi.maximum(val, inv, np.arange(len(uk)))
            for kk, sd_ in sorted(zip(uk.tolist(), saddle.tolist()), key=lambda t: -t[1]):
                a_, b_ = kk // N, kk % N
                depth = (min(peak[a_], peak[b_]) - sd_) / top
                self.form_borders.append((a_, b_, round(depth, 3)))
                if depth < fp["merge"]:
                    ra, rb = root(a_), root(b_)
                    parent[ra] = rb
                    peak[rb] = max(peak[ra], peak[rb])
        roots = np.array([root(i_) for i_ in range(N)])
        _, new = np.unique(roots, return_inverse=True)
        ws = new[ws].astype(np.int32)
        ws[~M] = 0
        n = int(ws.max())
        self.form_lab = ws
        # evidence has to stand clear of the ground's own unevenness: `noise` times the
        # 90th percentile of the gradient over the bare ground
        floor = fp["min_conf"]
        occ = Image.new("L", (W, H), 0)
        do = ImageDraw.Draw(occ)
        wd = int(2 * fp["dup"] * k)
        for ch in self.outline:
            do.line(list(zip(ch["x"].tolist(), ch["y"].tolist())) + [(float(ch["x"][0]), float(ch["y"][0]))], fill=255, width=wd)
        sl = ndi.find_objects(lab)
        area = ndi.sum(lab > 0, lab, np.arange(1, len(sl) + 1))
        for i in np.argsort(-area):
            if sl[i] is None:
                continue
            y0, x0 = max(0, sl[i][0].start - 1), max(0, sl[i][1].start - 1)
            m = lab[y0:sl[i][0].stop + 1, x0:sl[i][1].stop + 1] == i + 1
            for p in crack_contours(m):
                if len(p) < fp["min_len"] * k:
                    continue
                x, y = resample_chain(p[:, 0] + x0, p[:, 1] + y0, 1.0, True)
                x, y = gsm(x, 1.5, True), gsm(y, 1.5, True)
                x, y, cc = snap_to_edge(x, y, Gc, gref_c, fp["reach"] * k, True, 6.0 * k)
                x, y, cf = snap_to_edge(x, y, self.G, self.gref, tp["fine_reach"] * k, True, 3.0 * k)
                x, y, cf = resample_chain(x, y, 1.0, True, (np.maximum(cc, cf),))
                tol = (fp["tol_lost"] + (tp["tol"] - fp["tol_lost"]) * _ss(cf / tp["sure"])) * k
                x, y = fit_curve(x, y, tol, True)
                x, y = np.clip(x, 0, W - 1), np.clip(y, 0, H - 1)
                # the evidence for the contour: how much lighter the form is than what lies
                # beside it, `base` px either side of the line, against the figure's strong
                # level (a step shows whole across that distance; a slow turn from the light does not)
                nx, ny = chain_normals(x, y, True)
                d_ = fp["base"] * k
                conf = np.clip((bilinear(v, x + nx * d_, y + ny * d_) - bilinear(v, x - nx * d_, y - ny * d_)) / (fp["step"] * top), 0, 1)
                conf = np.maximum(conf, cf)
                free = np.asarray(occ)[y.astype(int), x.astype(int)] == 0
                free &= gsm(conf, 3.0 * k, True) >= floor
                free = ndi.binary_opening(free, structure=np.ones(int(fp["min_len"] * k / 3) | 1, bool))
                if free.sum() < fp["min_len"] * k:
                    continue
                self.forms.append({"x": x, "y": y, "conf": conf, "free": free, "form": int(new[i + 1])})
                do.line(list(zip(x.tolist(), y.tolist())) + [(float(x[0]), float(y[0]))], fill=255, width=wd)

    def picture(self, marks=None):
        """The traced drawing over the source: outline (green where the edge is sure,
        orange where it is lost), interior edges (cyan), landmarks and red target."""
        a = np.clip(self.src ** 0.6 * 1.25, 0, 1)
        im = Image.fromarray((a * 255).astype(np.uint8))
        d = ImageDraw.Draw(im)
        for ch in self.inner:
            d.line(list(zip(ch["x"].tolist(), ch["y"].tolist())),
                   fill={"step": (90, 120, 255), "crease": (190, 120, 255), "fold": (255, 120, 170)}.get(ch.get("soft"), (60, 200, 230)))
        for ch in getattr(self, "forms", []):
            x, y, fr_ = ch["x"], ch["y"], ch["free"]
            for i in range(0, len(x), 6):
                j = min(len(x), i + 7)
                if fr_[i:j].all():
                    d.line(list(zip(x[i:j].tolist(), y[i:j].tolist())),
                           fill=(255, 240, 0) if ch["conf"][i:j].mean() > 0.35 else (240, 240, 240))
        for ch in self.outline:
            x, y, c = ch["x"], ch["y"], ch["conf"]
            for i in range(0, len(x), 6):
                j = min(len(x), i + 7)
                sure = c[i:j].mean() > 0.35
                col = (80, 255, 90) if sure else (255, 150, 30)
                if "cont" in ch and ch["cont"][i:j].any():
                    col = (255, 60, 255)                     # continued from the found edges either side
                d.line(list(zip(x[i:j].tolist(), y[i:j].tolist())), fill=col)
        # round 17: the shadow line that was replaced (red), the inferred far edge (white,
        # heavier), a seam filled (dotted blue edge), the fitted hand prior (blue: each
        # digit's capsule with its knuckles; dashed: the palm), the light (yellow arrow)
        for ch in self.outline:
            inf = ch.get("inf")
            if inf is not None and inf.any():
                lab, nl = ndi.label(inf)
                for i in range(1, nl + 1):
                    j = np.nonzero(lab == i)[0]
                    d.line(list(zip(ch["x"][j].tolist(), ch["y"][j].tolist())), fill=(255, 255, 255), width=3)
        for rn in getattr(self, "shadow_runs", []):
            if rn.get("dark"):                               # round 20: the palm's edge as the darks have it (cyan)
                d.line(list(zip(rn["x"].tolist(), rn["y"].tolist())), fill=(60, 230, 255), width=3)
                continue
            d.line(list(zip(rn["x"].tolist(), rn["y"].tolist())), fill=(255, 40, 40), width=2)
        sm = getattr(self, "seam", None)
        if sm is not None and sm.any():
            ys, xs = np.nonzero(sm & ~ndi.binary_erosion(sm))
            for x_, y_ in zip(xs[::3].tolist(), ys[::3].tolist()):
                d.point((x_, y_), fill=(120, 170, 255))
        hp = getattr(self, "hand_profile", None)
        for hd in getattr(self, "hands", []):
            pl = [tuple(q) for q in hd["palm"].tolist()]
            if "palm_hull" in hd:                             # round 19: the curved palm, dashed
                for i_ in range(0, len(pl), 6):
                    d.line(pl[i_:i_ + 4] if i_ + 4 <= len(pl) else pl[i_:] + pl[:1], fill=(70, 130, 255), width=2)
                pl = []
            for a_, b_ in zip(pl, pl[1:] + pl[:1]):
                for f_ in np.arange(0, 1, 0.1):
                    d.line([(a_[0] + (b_[0] - a_[0]) * f_, a_[1] + (b_[1] - a_[1]) * f_),
                            (a_[0] + (b_[0] - a_[0]) * (f_ + 0.05), a_[1] + (b_[1] - a_[1]) * (f_ + 0.05))], fill=(70, 130, 255), width=2)
            for dg in hd["digits"]:
                if "poly" not in dg:
                    continue
                d.line([tuple(q) for q in dg["poly"].tolist()], fill=(255, 200, 60) if dg["thumb"] else (70, 130, 255), width=2)
                for a_, b_ in dg["knuckle_ticks"]:
                    d.line([a_, b_], fill=(70, 130, 255), width=1)
        for ch in getattr(self, "inferred", []):
            if "draw" in ch:                                 # round 19: a digit's far edge where it shows and is found (pale green)
                lab, nl = ndi.label(ch["draw"] & ~ch["inf"])
                for i in range(1, nl + 1):
                    j = np.nonzero(lab == i)[0]
                    if len(j) > 1:
                        d.line(list(zip(ch["x"][j].tolist(), ch["y"][j].tolist())), fill=(170, 255, 200), width=3)
            lab, nl = ndi.label(ch["inf"])
            for i in range(1, nl + 1):
                j = np.nonzero(lab == i)[0]
                if len(j) > 1:
                    d.line(list(zip(ch["x"][j].tolist(), ch["y"][j].tolist())), fill=(255, 255, 255), width=3)
        for tm in getattr(self, "terminators", []):            # round 19: a terminator, not drawn (grey dots)
            for x_, y_ in zip(tm["x"][::4].tolist(), tm["y"][::4].tolist()):
                d.point((x_, y_), fill=(150, 150, 150))
        for cx_, cy_, lx_, ly_, st_ in getattr(self, "light", []):
            if st_ > 0.05:
                d.line([(cx_, cy_), (cx_ + 60 * lx_, cy_ + 60 * ly_)], fill=(255, 255, 0), width=3)
                d.ellipse([cx_ + 60 * lx_ - 5, cy_ + 60 * ly_ - 5, cx_ + 60 * lx_ + 5, cy_ + 60 * ly_ + 5], fill=(255, 255, 0))
        for kind, x, y in (marks or []):
            r = 7
            col = {"landmark": (255, 255, 0), "red": (255, 40, 40), "label": (255, 255, 255)}.get(kind, (255, 0, 255))
            d.ellipse([x - r, y - r, x + r, y + r], outline=col, width=2)
        return im


# ----------------------------------------------------------------------------- what the plate names, and what it cannot (round 14)
def ridge_walk(D, x, y, hx, hy, length, step=4.0):
    """Walk into a form along the ridge of its inside-distance D (its axis), starting at
    (x, y) with heading (hx, hy). Stops at the edge of the form or of the array."""
    H, W = D.shape
    pts = [(x, y)]
    L = 0.0
    while L < length:
        best, bs = None, -1.0
        h0 = np.arctan2(hy, hx)
        for da in np.linspace(-0.9, 0.9, 13):
            ux, uy = np.cos(h0 + da), np.sin(h0 + da)
            px, py = x + ux * step * 2, y + uy * step * 2
            if not (1 <= px < W - 1 and 1 <= py < H - 1):
                continue
            sc_ = D[int(py), int(px)] * (1 - 0.25 * abs(da))
            if sc_ > bs:
                best, bs = (ux, uy), sc_
        if best is None or bs <= 0.5:
            break
        hx, hy = 0.7 * hx + 0.3 * best[0], 0.7 * hy + 0.3 * best[1]
        n = np.hypot(hx, hy)
        hx, hy = hx / n, hy / n
        x, y = x + hx * step, y + hy * step
        if D[int(y), int(x)] <= 0:
            break
        pts.append((x, y))
        L += step
    return np.asarray(pts)


def seg_cross(a, b):
    """Do segments a=(x0,y0,x1,y1) and b cross?"""
    def o(px, py, qx, qy, rx, ry):
        return np.sign((qx - px) * (ry - py) - (qy - py) * (rx - px))
    return (o(a[0], a[1], a[2], a[3], b[0], b[1]) != o(a[0], a[1], a[2], a[3], b[2], b[3])
            and o(b[0], b[1], b[2], b[3], a[0], a[1]) != o(b[0], b[1], b[2], b[3], a[2], a[3]))


def plan_plate(T, P, allowed, rows, xlim):
    """THE RULE (the burin hand runs leader lines to a form's knuckle and wrist, and leaves
    the figure letters blank: the most important part of the plate is the part with no label.)

    Red -- the thing the diagram cannot classify -- is chosen first:
      * if the figure is two or more bodies, the narrowest gap between the two largest
        (the relation between them is not a part and has no name);
      * if it is one body, the largest void it encloses or embraces (a hole, or a bay of
        its convex hull, scored area x enclosure^2), crossed at its narrowest.
      She rings it, draws one line through it from body to body, continues the line as
      dashes into each body along that body's axis, and raises a leader from the ring
      to the label row, where there is no label.
    Black leaders -- the ordinary parts -- then go to the plate's best-defined landmarks:
      convex turns of the outline (a fingertip, a knuckle, the end of a temple arm),
      the rim of an opening (a lens, a dial), the place a form leaves the plate (a
      wrist), scored by how sharply the outline turns there times how sure the edge is.
      They are taken in order of score, kept apart, never at the red, and each runs
      straight to a blank ring on the row above or below the figure, whichever it can
      reach without crossing the figure, another leader, or the red.

    allowed: bool map (trace px) of where marks may go (inside the frame, outside the
    quiet band). rows: (y_top, y_bottom) of the label rows; xlim: (x0, x1) for labels.
    Returns dict(leaders=[(x0,y0,x1,y1)], red=None or dict(a, b, c, r, dashes, leader),
    landmarks=[(x, y, score, kind)]) in trace pixels."""
    ap = P["annotate"]
    W, H = T.W, T.H
    F = T.F
    out = {"leaders": [], "red": None, "landmarks": []}
    if not F.any():
        return out

    def ok(x, y):
        xi, yi = int(np.clip(x, 0, W - 1)), int(np.clip(y, 0, H - 1))
        return bool(allowed[yi, xi])

    # ---------------- red
    red = None
    idx = np.arange(1, T.ncomp + 1)
    area = ndi.sum(F & allowed, T.comp, idx)
    order = np.argsort(-area)
    majors = [int(idx[i]) for i in order if area[i] >= ap["major"] * area[order[0]] and area[i] > 0]
    sp = ap.get("subject")
    Fsub = F
    tone = getattr(T, "tone", None)
    if sp:
        # Round 15: which bodies are the SUBJECT. Not the largest: the one with the most
        # to say. A body scores sqrt(area) x (closed_base + closedness, the share of its
        # outline that is a found edge) x (base + interior detail), detail being the length of the
        # edges and openings drawn inside it over sqrt(area). A redaction bar is closed
        # and empty; a wire rack is closed and full of rims. Bodies within `major`
        # of the best score are subjects; the red is chosen among them only.
        cm = ndi.maximum_filter(T.comp, size=7)
        det, found, total = np.zeros(T.ncomp + 1), np.zeros(T.ncomp + 1), np.zeros(T.ncomp + 1)

        def comp_of(ch):
            c_ = cm[np.clip(ch["y"][::8].astype(int), 0, H - 1), np.clip(ch["x"][::8].astype(int), 0, W - 1)]
            c_ = c_[c_ > 0]
            return int(np.bincount(c_).argmax()) if len(c_) else 0

        for ch in T.outline:
            c_ = comp_of(ch)
            if ch["hole"]:
                det[c_] += len(ch["x"])
            else:
                found[c_] += float((ch["conf"] > sp["found"]).sum())
                total[c_] += len(ch["x"])
        for ch in T.inner:
            if not ch.get("soft"):
                det[comp_of(ch)] += len(ch["x"])
        ra = np.sqrt(np.maximum(area, 1.0))
        score = ra * (sp["closed_base"] + found[1:] / np.maximum(total[1:], 1)) * (sp["base"] + det[1:] / ra) * (area > 0)
        order = np.argsort(-score)
        majors = [int(idx[i]) for i in order if score[i] >= sp["major"] * score[order[0]] and score[i] > 0]
        out["subjects"] = [(int(idx[i]), float(score[i])) for i in order[:4]]
        if os.environ.get("LW_DEBUG"):
            for i in order[:5]:
                print(f"body {idx[i]} sqrt-area {ra[i]:.0f} found {found[i + 1] / max(total[i + 1], 1):.2f} detail {det[i + 1] / ra[i]:.2f} score {score[i]:.0f}")
        Fsub = T.comp == majors[0] if majors else F
    if len(majors) >= 2:
        A, B = T.comp == majors[0], T.comp == majors[1]
        d, (iy, ix) = ndi.distance_transform_edt(~A, return_indices=True)
        dB = np.where(B & allowed, d, np.inf)
        by, bx = np.unravel_index(np.argmin(dB), dB.shape)
        ay, ax = int(iy[by, bx]), int(ix[by, bx])
        if np.isfinite(dB[by, bx]) and ok(ax, ay):
            red = {"a": (ax, ay), "b": (int(bx), int(by)), "c": ((ax + bx) / 2, (ay + by) / 2),
                   "gap": float(d[by, bx]), "kind": "gap between two bodies"}
            if sp:
                # the ringed gap must be empty ground: inside the ring nothing but the two
                # bodies and bare ground (no third figure, no passage of tone), and the
                # line from body to body crosses no figure
                r_ = float(np.clip(ap["ring_gap"] * red["gap"], ap["ring_min"] * W, ap["ring_max"] * W))
                yy_, xx_ = np.ogrid[0:H, 0:W]
                disc = (xx_ - red["c"][0]) ** 2 + (yy_ - red["c"][1]) ** 2 < r_ * r_
                rest_ = disc & ~A & ~B
                third = float((rest_ & F).sum()) / max(1, int(rest_.sum()))
                toned = float((rest_ & tone).sum()) / max(1, int(rest_.sum())) if tone is not None else 0.0
                if tone is not None and sp.get("own_tone"):
                    # round 17: the tone that counts against the gap is tone that is not the
                    # two bodies' own (their contact shadows touch them); what is left of
                    # the ring must still be bare ground for the most part
                    tl_, _ = ndi.label(tone)
                    own_ = np.unique(tl_[ndi.binary_dilation(A | B, iterations=max(2, int(3 * W / REF_W))) & tone])
                    own_m = np.isin(tl_, own_[own_ > 0])
                    bare = float((rest_ & ~tone).sum()) / max(1, int(rest_.sum()))
                    out["gap_tone"] = {"all": round(toned, 3), "bare": round(bare, 3)}
                    toned = float((rest_ & tone & ~own_m).sum()) / max(1, int(rest_.sum()))
                    if bare < sp["own_tone"]:
                        toned = 1.0
                tt = np.linspace(0.1, 0.9, 40)
                lx_, ly_ = ax + (bx - ax) * tt, ay + (by - ay) * tt
                crosses = bool(F[np.clip(ly_.astype(int), 0, H - 1), np.clip(lx_.astype(int), 0, W - 1)].any())
                out["gap_check"] = {"third": round(third, 3), "tone": round(toned, 3), "crosses": crosses,
                                    "ground": round(float(rest_.sum()) / max(1, int(disc.sum())), 3)}
                if third > sp["third_max"] or toned > sp["tone_max"] or crosses or rest_.sum() < sp["ground_min"] * disc.sum():
                    red = None
    if red is None:
        from scipy.spatial import ConvexHull
        # (round 15: the voids of the subject body; a void is ground, never another figure)
        filled = ndi.binary_fill_holes(Fsub)
        ys, xs = np.nonzero(Fsub & ~ndi.binary_erosion(Fsub))
        try:
            hull = ConvexHull(np.stack([xs, ys], 1))
            him = Image.new("L", (W, H), 0)
            ImageDraw.Draw(him).polygon([(float(xs[v]), float(ys[v])) for v in hull.vertices], fill=1)
            V = (np.asarray(him) > 0) & ~F
        except Exception:
            V = filled & ~F
        V = ndi.binary_opening(V | (filled & ~F), iterations=max(1, int(ap["void_open"] * W / REF_W)))
        vl, nv = ndi.label(V)
        best, bs = None, 0.0
        near_fig = ndi.binary_dilation(Fsub, iterations=2 + max(1, int(ap["void_open"] * W / REF_W)))
        for v in range(1, nv + 1):
            m = vl == v
            a_ = float(m.sum())
            if a_ < ap["void_min"] * (W / REF_W) ** 2:
                continue
            edge = m & ~ndi.binary_erosion(m)
            encl = float((edge & near_fig).sum()) / max(1.0, float(edge.sum()))
            if sp and tone is not None and float((m & tone).sum()) > sp["tone_max"] * a_:
                continue                                     # a passage of tone is not empty ground
            dv = ndi.distance_transform_edt(m)
            cy, cx = np.unravel_index(np.argmax(dv), dv.shape)
            if not ok(cx, cy):
                continue
            s_ = min(a_, ap["void_cap"] * W * W) * encl ** 2
            if s_ > bs:
                best, bs = (m, int(cx), int(cy)), s_
        if best is not None:
            m, cx, cy = best
            chord = None
            for ang in np.deg2rad(np.arange(0, 180, 5)):
                ends = []
                for sgn in (1, -1):
                    ux, uy = np.cos(ang) * sgn, np.sin(ang) * sgn
                    t = 0.0
                    while True:
                        t += 1.0
                        px, py = int(cx + ux * t), int(cy + uy * t)
                        if not (0 <= px < W and 0 <= py < H):
                            ends.append((px, py, t, False))
                            break
                        if not m[py, px]:
                            hit = Fsub[max(0, py - 4):py + 5, max(0, px - 4):px + 5].any()
                            ends.append((px, py, t, bool(hit)))
                            break
                both = ends[0][3] and ends[1][3]
                key = (not both, ends[0][2] + ends[1][2])
                if chord is None or key < chord[0]:
                    chord = (key, ends)
            (ex0, ey0, _, _), (ex1, ey1, _, _) = chord[1]
            red = {"a": (ex0, ey0), "b": (ex1, ey1), "c": (cx, cy), "gap": float(np.hypot(ex1 - ex0, ey1 - ey0)),
                   "kind": "void"}
    segs = []
    used = {0: [], 1: []}
    if red is not None:
        ax, ay = red["a"]
        bx, by = red["b"]
        cx, cy = red["c"]
        r = float(np.clip(ap["ring_gap"] * red["gap"], ap["ring_min"] * W, ap["ring_max"] * W))
        g = np.hypot(ax - bx, ay - by) + 1e-9
        ux, uy = (ax - bx) / g, (ay - by) / g
        red["r"] = r
        red["dashes"] = []
        Dw = T.dist_in * allowed
        for (px, py, sx, sy) in ((ax, ay, ux, uy), (bx, by, -ux, -uy)):
            w_ = ridge_walk(Dw, px + sx * 3, py + sy * 3, sx, sy, ap["dash_len"] * W)
            if len(w_) > 6:
                w_[:, 0], w_[:, 1] = gsm(w_[:, 0], 4.0, False), gsm(w_[:, 1], 4.0, False)
                red["dashes"].append(w_)
        # the red leader: from the ring to the nearer label row
        row = 0 if (rows[1] is None or abs(cy - rows[0]) <= abs(rows[1] - cy)) else 1
        lean = ap["red_lean"] * W * (1 if cx < W / 2 else -1)
        lx = float(np.clip(cx + lean, xlim[0], xlim[1]))
        ly = rows[row]
        if sp:
            # the red leader crosses no figure if it can help it: both rows and several
            # leans are tried, and the one that crosses least (then the shortest) is taken
            best_ = None
            for row_ in (0, 1):
                if rows[row_] is None:
                    continue
                for ln in (1, -1, 0.3, -0.3, 2, -2, 3.5, -3.5):
                    lx_ = float(np.clip(cx + ln * lean, xlim[0], xlim[1]))
                    tt = np.linspace(0, 1, 120)
                    sx, sy = cx + (lx_ - cx) * tt, cy + (rows[row_] - cy) * tt
                    far = np.hypot(sx - cx, sy - cy) > r
                    over = float((F[np.clip(sy.astype(int), 0, H - 1), np.clip(sx.astype(int), 0, W - 1)] & far).mean())
                    key = (round(over, 2), np.hypot(lx_ - cx, rows[row_] - cy))
                    if best_ is None or key < best_[0]:
                        best_ = (key, row_, lx_)
            _, row, lx = best_
            ly = rows[row]
        g = np.hypot(lx - cx, ly - cy) + 1e-9
        red["leader"] = (cx + (lx - cx) / g * r * 0.8, cy + (ly - cy) / g * r * 0.8, lx, ly)
        segs.append(red["leader"])
        used[row].append(lx)
        out["red"] = red

    # ---------------- landmarks
    cands = []
    win = max(4, int(ap["turn_window"] * W))
    ein = int(ap["exit_in"] * W)
    for ch in T.outline:
        x, y, conf = ch["x"], ch["y"], ch["conf"]
        n = len(x)
        if n < 4 * win:
            continue
        if sp and sp.get("label_subjects") and majors and comp_of(ch) not in majors:
            continue                                         # round 16: only the subject is named (not the redaction bars)
        cw = ndi.uniform_filter1d(conf, 2 * win + 1, mode="wrap")
        if ch["hole"]:
            if ch["area"] > ap["rim_min"] * W * W:
                i = int(np.argmin(y))                                       # the rim of an opening, at its top
                cands.append((ap["rim_score"] * (0.3 + cw[i]), x[i], y[i], "rim"))
            continue
        xs, ys = gsm(x, ap["turn_smooth"] * W, True), gsm(y, ap["turn_smooth"] * W, True)
        ang = np.arctan2(np.roll(ys, -1) - ys, np.roll(xs, -1) - xs)
        turn = np.angle(np.exp(1j * (np.roll(ang, -1) - ang)))          # >0: convex (figure on the right)
        tw = ndi.uniform_filter1d(turn, 2 * win + 1, mode="wrap") * (2 * win + 1)
        peak = (tw == ndi.maximum_filter1d(tw, 2 * win + 1, mode="wrap")) & (tw > ap["turn_min"])
        for i in np.nonzero(peak)[0]:
            cands.append((float(tw[i] * cw[i]), x[i], y[i], "turn"))
        # where the form leaves the plate
        al = allowed[np.clip(y[::4].astype(int), 0, H - 1), np.clip(x[::4].astype(int), 0, W - 1)]
        for f in np.nonzero(al[1:] != al[:-1])[0]:
            j = (f * 4 + (ein if al[f + 1] else -ein)) % n
            cands.append((ap["exit_score"] * (0.3 + cw[j]), x[j], y[j], "exit"))
    for ch in T.inner:
        if ch["closed"] and len(ch["x"]) > ap["rim_len"] * W:
            i = int(np.argmin(ch["y"]))
            cands.append((ap["rim_score"] * (0.3 + float(ch["conf"].mean())), ch["x"][i], ch["y"][i], "rim"))
    cands.sort(key=lambda c: -c[0])
    Fd = ndi.binary_dilation(F, iterations=2)
    lab_r = ap["label_gap"] * W
    chosen = []
    gyD, gxD = np.gradient(ndi.gaussian_filter(T.dist_in, 3.0))
    sd_ = ap.get("sides")
    if sd_:
        used[2], used[3] = [], []
        Fl = ndi.binary_dilation(F, iterations=max(1, int(sd_["clear"] * W)))
    # Round 15: a plate has `min_leaders` to `max` leaders. The strict pass comes first (a
    # leader crosses no figure and ends on the row above or below). If that leaves the
    # plate short -- the figure fills the field -- further passes open the side margins,
    # then let a leader cross the figure (as an anatomical plate's leaders do, to reach a
    # part in the middle of the form) and take lesser landmarks, closer together.
    passes = [(0, ap["over_figure"], ap["score_min"], 1.0)]
    for o_, s_, a_ in ap.get("more_passes", []) if ap.get("min_leaders") else []:
        passes.append((len(passes), o_, ap["score_min"] * s_, a_))
    for pass_, over_max, score_min, apart_k, sc_, x, y, kind in [p_ + c for p_ in passes for c in cands]:
        if len(out["leaders"]) >= ap["max"]:
            break
        if pass_ > 0 and len(out["leaders"]) >= ap["min_leaders"]:
            break
        if not ok(x, y) or sc_ < score_min:
            continue
        if red is not None and np.hypot(x - red["c"][0], y - red["c"][1]) < red["r"] + ap["apart"] * W * 0.6:
            continue
        if any(np.hypot(x - cx_, y - cy_) < ap["apart"] * apart_k * W for cx_, cy_ in chosen):
            continue
        # the leader starts a little inside the form
        xi, yi = int(np.clip(x, 0, W - 1)), int(np.clip(y, 0, H - 1))
        gn = np.hypot(gxD[yi, xi], gyD[yi, xi]) + 1e-9
        x0, y0 = x + gxD[yi, xi] / gn * ap["start_in"] * W, y + gyD[yi, xi] / gn * ap["start_in"] * W
        best = None
        # label sites: the row above, the row below and (round 15) the two side margins,
        # nearest first; a side costs `cost` times its distance
        sites = [(abs(rows[r_] - y0), r_) for r_ in (0, 1) if rows[r_] is not None]
        if sd_ and pass_ > 0 and rows[0] is not None and rows[1] is not None:
            sites += [(abs(xlim[0] - x0) * sd_["cost"], 2), (abs(xlim[1] - x0) * sd_["cost"], 3)]
        for _, row in sorted(sites):
            fan = float(np.clip(ap["fan"] * (x0 - W / 2), -ap["fan_max"] * W, ap["fan_max"] * W))
            for shift in (0, 1, -1, 2, -2, 3, -3):
                if row < 2:
                    lx, ly = float(np.clip(x0 + fan + shift * lab_r, xlim[0], xlim[1])), rows[row]
                    if any(abs(lx - u) < lab_r for u in used[row]):
                        continue
                else:
                    fy_ = float(np.clip(ap["fan"] * (y0 - (rows[0] + rows[1]) / 2), -ap["fan_max"] * W, ap["fan_max"] * W))
                    lx = xlim[row - 2]
                    ly = float(np.clip(y0 + fy_ + shift * lab_r, rows[0] + 1.5 * lab_r, rows[1] - 1.5 * lab_r))
                    if any(abs(ly - u) < lab_r for u in used[row]):
                        continue
                seg = (x0, y0, lx, ly)
                if sd_ and Fl[int(np.clip(ly, 0, H - 1)), int(np.clip(lx, 0, W - 1))]:
                    continue                                 # a label stands on bare ground, clear of the figure
                tt = np.linspace(0, 1, 80)
                sx, sy = x0 + (lx - x0) * tt, y0 + (ly - y0) * tt
                far = np.hypot(sx - x0, sy - y0) > ap["start_in"] * W * 2.5
                over = Fd[np.clip(sy.astype(int), 0, H - 1), np.clip(sx.astype(int), 0, W - 1)] & far
                if over.mean() > over_max:
                    continue
                if any(seg_cross(seg, s_) for s_ in segs):
                    continue
                if red is not None and np.hypot(sx - red["c"][0], sy - red["c"][1]).min() < red["r"] * 1.25:
                    continue
                best = (seg, row, lx)
                break
            if best:
                break
        if best:
            seg, row, lx = best
            segs.append(seg)
            used[row].append(lx if row < 2 else seg[3])
            chosen.append((x, y))
            out["leaders"].append(seg)
            out["landmarks"].append((float(x), float(y), float(sc_), kind))
    return out


# ----------------------------------------------------------------------------- the two renderers
def quiet_field(S, direction, edge_fade):
    """1 where the artist may work, falling to 0 in the reserved band (for a title) and,
    for a drawing that trails off, toward the sheet's side edges. Study pixels."""
    H, W = S.H, S.W
    q = np.ones((H, W), F4)
    y = np.arange(H, dtype=F4)[:, None] / H
    x = np.arange(W, dtype=F4)[None, :] / W
    qb = direction.get("quiet_below")
    if qb:
        q = q * (1 - _ss((y - (qb - 0.07)) / 0.07))
    qa = direction.get("quiet_above")
    if qa:
        q = q * _ss((y - qa) / 0.07)
    if edge_fade > 0:
        q = q * _ss(x / edge_fade) * _ss((1 - x) / edge_fade)
    return q


def pts_of(spec, W, H):
    a = np.asarray(spec, float)
    return a[:, 0] * W, a[:, 1] * H


def spline(x, y, spacing=2.0):
    """A smooth curve through a few control points (Catmull-Rom), resampled."""
    if len(x) < 3:
        return resample(x, y, spacing)
    P = np.stack([x, y], 1)
    P = np.vstack([2 * P[0] - P[1], P, 2 * P[-1] - P[-2]])
    out = []
    for i in range(1, len(P) - 2):
        t = np.linspace(0, 1, 24, endpoint=False)[:, None]
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t
                          + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out = np.vstack(out + [P[-2][None]])
    return resample(out[:, 0], out[:, 1], spacing)


def render_pen(S, P, W, H, rng, direction, *, contour_only=None, paths=None):
    """Draw the pen study, optionally reserving space or recording centerlines."""
    sc = W / S.W
    s = W / REF_W
    t = {}
    t0 = time.time()
    paper, height = make_paper(W, H, P["paper"], rng, s)
    t["paper"] = time.time() - t0
    quiet = quiet_field(S, direction, P["line"]["edge_fade"])
    counts = {}
    # 1. wash first (it is under the line, and paler than it)
    t0 = time.time()
    dens = ink_wash(S, W, H, sc, height, rng, P["wash"], quiet)
    if contour_only is not None:
        counts["wash pixels suppressed"] = int(np.count_nonzero(dens[contour_only]))
        dens[contour_only] = 0
    img = paper * np.exp(-dens[..., None] * np.asarray(P["wash"]["absorb"], F4))
    t["wash"] = time.time() - t0
    # 2. hatching, lighter ink, in layers by darkness
    t0 = time.time()
    hl = _PenLayer(W, H, paths, "hatch") if paths is not None and P["hatch"]["ink"] > 0 else Layer(W, H)
    n = 0
    for hp in P["hatch"]["layers"]:
        theta = hatch_field(S, hp["habit"], hp["follow"], hp.get("across", False))
        where = hp.get("where", "figure")
        base = S.F if where == "figure" else (~S.F if where == "ground" else np.ones_like(S.F))
        region = base & (S.D > hp["darker_than"]) & (S.D < hp.get("lighter_than", 2.0)) & (quiet > 0.15)
        if where == "ground":
            env = ndi.gaussian_filter(S.F.astype(F4), hp.get("reach", 30))
            region &= env / (env.max() + 1e-9) > hp.get("env", 0.3)
        lines = streamlines(theta, region, hp["spacing"], rng, min_len=hp.get("min_len", 6))
        hh = dict(P["hatch"], **hp)
        n += pen_hatch(hl, lines, S, sc, rng, hh, quiet)
    counts["hatch strokes"] = n
    t["hatch"] = time.time() - t0
    # 3. contour
    t0 = time.time()
    cl = _PenLayer(W, H, paths, "contour") if paths is not None else Layer(W, H)
    counts["contour strokes"] = pen_contours(cl, S, sc, rng, P["line"], quiet)
    t["contour"] = time.time() - t0
    t0 = time.time()
    ink = np.asarray(P["ink"]["color"], F4)
    tooth_skip = 1 - P["ink"]["skip"] * np.clip((0.5 - height) * 5, 0, 1)        # a light pen skips the valleys
    for lay, k in ((hl, P["hatch"]["ink"]), (cl, 1.0)):
        c = lay.get()
        c = np.clip(c * (0.9 + 0.1 * noise((H, W), 3 * s, rng)), 0, 1)
        c = np.where(c < 0.6, c * tooth_skip, c) * k
        if contour_only is not None and lay is hl:
            counts["hatch pixels suppressed"] = int(np.count_nonzero(c[contour_only]))
            c[contour_only] = 0
        img = img * (1 - c[..., None] * (1 - ink))
    # 4. red chalk: the correction, made after the drawing was finished
    kl = Layer(W, H)
    kp = P["chalk"]
    nred = 0
    for mk in direction.get("chalk", []):
        x, y = spline(*pts_of(mk["pts"], W, H))
        for rep in range(mk.get("passes", 1)):
            j = kp["restate_jitter"] * s
            chalk_stroke(kl, x + rng.normal(0, j) * (rep > 0), y + rng.normal(0, j) * (rep > 0),
                         mk.get("width", kp["width"]) * s, mk.get("pressure", 0.9), rng, s)
            nred += 1
    if nred:
        a = chalk_deposit(kl.get(), height, rng, kp, s)
        img = img * (1 - a[..., None] * (1 - np.asarray(kp["color"], F4)))
    counts["chalk marks"] = nred
    t["ink+chalk"] = time.time() - t0
    return np.clip(img, 0, 1), counts, t


def form_field(S, hp):
    """Direction of the modelling lines (radians, study px): across the form. Near a
    contour the lines run square to it (down the gradient of the distance from the
    outline), so they meet the outline at right angles and wrap a finger like rings; deep
    inside a broad form they turn across the flow of the values; where neither says
    anything they keep the engraver's habit angle. One smooth field for all systems."""
    walls = getattr(S, "form_walls", None)
    Fw = S.F if walls is None else S.F & ~walls      # round 16: each form inside the figure is modelled as its own cylinder
    if getattr(S, "form_lab", None) is not None:
        fl = S.form_lab
        Fw = Fw & (fl == np.roll(fl, 1, 0)) & (fl == np.roll(fl, 1, 1))
    dist = ndi.gaussian_filter(ndi.distance_transform_edt(Fw).astype(F4), 2.0 if walls is None else 1.0)
    gy, gx = np.gradient(dist)
    phi = np.arctan2(gy, gx)
    near = hp["follow"] * np.exp(-dist / hp["reach"]) * S.F
    thv = S.flow + np.pi / 2
    val = hp["follow"] * S.conf * (1 - np.exp(-dist / hp["reach"])) * hp.get("value_flow", 1.0)
    h = np.deg2rad(hp["habit"])
    hab = np.clip(1 - near - val, 0.05, 1)
    c = near * np.cos(2 * phi) + val * np.cos(2 * thv) + hab * np.cos(2 * h)
    s_ = near * np.sin(2 * phi) + val * np.sin(2 * thv) + hab * np.sin(2 * h)
    lab = getattr(S, "form_lab", None)
    if lab is None:
        c, s_ = ndi.gaussian_filter(c, hp["field_smooth"]), ndi.gaussian_filter(s_, hp["field_smooth"])
        return 0.5 * np.arctan2(s_, c)
    # round 16: the field is smoothed inside each form by itself, and broadly, so that the
    # lines cross one finger consistently along its whole length (its cylinder) and do
    # not take their direction from the finger beside it
    sg = hp.get("form_smooth", hp["field_smooth"])
    c0, s0 = ndi.gaussian_filter(c, hp["field_smooth"]), ndi.gaussian_filter(s_, hp["field_smooth"])
    pad = int(3 * sg) + 1
    H, W = lab.shape
    for i, sl in enumerate(ndi.find_objects(lab)):
        if sl is None:
            continue
        y0, y1 = max(0, sl[0].start - pad), min(H, sl[0].stop + pad)
        x0, x1 = max(0, sl[1].start - pad), min(W, sl[1].stop + pad)
        m = (lab[y0:y1, x0:x1] == i + 1)
        mf = m.astype(F4)
        den = ndi.gaussian_filter(mf, sg) + 1e-6
        cc = ndi.gaussian_filter(c[y0:y1, x0:x1] * mf, sg) / den
        ss = ndi.gaussian_filter(s_[y0:y1, x0:x1] * mf, sg) / den
        c0[y0:y1, x0:x1][m] = cc[m]
        s0[y0:y1, x0:x1][m] = ss[m]
    dg = getattr(S, "digit_field", None)
    to = hp.get("turn_over")
    if dg is not None and to:
        # round 19: a digit is a cylinder. Inside each digit's region (Trace.order_digits)
        # the lines run ACROSS the digit's own axis, from its lit edge to its far edge,
        # bowed toward the tip as a ring round a cylinder is seen (the arc of an ellipse
        # of depth `bow`: steeper toward both edges, where the form turns away)
        m, ax, ay, qx, qy, sn = dg[:6]
        b_ = -to["bow"] * sn / np.sqrt(np.clip(1.0 - sn * sn, to["edge"], None))
        vx, vy = qx + ax * b_, qy + ay * b_
        th = np.arctan2(vy, vx)
        kn = hp.get("knuckle")
        if kn and len(dg) > 6:
            # round 20: where digits meet the hand. Over the first `len` digit widths from a
            # digit's base, and on into the hand beside it, the rings' direction is blended
            # (as a direction, smoothed over `smooth` px) with that of the neighbouring digits
            # and of the hand, so three systems of rings do not meet at three angles
            gen = 0.5 * np.arctan2(s0, c0)
            c1, s1 = np.where(m, np.cos(2 * th), np.cos(2 * gen)), np.where(m, np.sin(2 * th), np.sin(2 * gen))
            wk = np.where(m, 1.0 - _ss(dg[6] / kn["len"]), 0.0).astype(F4)
            wk = np.clip(np.maximum(wk, ndi.gaussian_filter(wk, kn["smooth"]) * kn["spread"]), 0, 1)
            S.knuckle_zone = wk                                # (round 21: where digits meet the hand, 0..1; see hatch.thin)
            cb, sb = ndi.gaussian_filter(c1.astype(F4), kn["smooth"]), ndi.gaussian_filter(s1.astype(F4), kn["smooth"])
            return 0.5 * np.arctan2(s1 * (1 - wk) + sb * wk, c1 * (1 - wk) + cb * wk)
        return np.where(m, th, 0.5 * np.arctan2(s0, c0))
    return 0.5 * np.arctan2(s0, c0)


def traced_contours(lay, T, S, P, W, H, s, infield, quiet, sc):
    """Engrave the traced drawing by rank. The outline is heaviest and closed: where the
    source edge is lost it is still cut, lighter (never broken). It is cut deeper on the
    shadow side (light from the upper left). Interior forms are lighter, by the strength
    of their edge; creases lightest. Interior lines that only repeat the outline are
    dropped. No line wobbles."""
    cp, bp = P["contour"], P["burin"]
    tsc = W / T.W
    okf = infield.astype(F4)
    n = 0
    near_outline = np.ones((T.H, T.W), bool)
    for ch in T.outline:
        near_outline[np.clip(ch["y"].astype(int), 0, T.H - 1), np.clip(ch["x"].astype(int), 0, T.W - 1)] = False
    forms = getattr(T, "forms", [])
    for ch in forms:
        f_ = ch["free"]
        near_outline[np.clip(ch["y"][f_].astype(int), 0, T.H - 1), np.clip(ch["x"][f_].astype(int), 0, T.W - 1)] = False
    d_out = ndi.distance_transform_edt(near_outline)
    for ch in forms:
        # round 16: the contour of a form inside the figure (a finger): closed, of the
        # inner rank where its step is found, the lightest rank where it is not
        rank = _ss(ndi.gaussian_filter1d(ch["conf"], 6.0, mode="wrap") / P["trace"]["sure"])
        w0 = (cp["form_lost"] + (cp["form"] - cp["form_lost"]) * rank) * s * ch["free"]
        x, y, w = resample_chain(ch["x"] * tsc, ch["y"] * tsc, 2.0, True, (w0,))
        nx, ny = chain_normals(x, y, True)
        w = w * (0.75 + 0.5 * np.clip(0.5 + 0.5 * (-nx * 0.5 - ny * 0.87), 0, 1))
        w = w * okf[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)] * sample(quiet, x, y, sc)
        k_ = int(np.argmin(w))
        x, y, w = np.roll(x, -k_), np.roll(y, -k_), np.roll(w, -k_)
        n += burin_line(lay, x, y, w, dict(bp, stipple=False, swell_smooth=4.0, entry=10, exit=14), s)
    for ch in getattr(T, "inferred", []):
        # round 17: the inferred far edge of a digit, inside the figure: a form contour,
        # cut shallowly, entering and leaving with a long taper
        keep = d_out[np.clip(ch["y"].astype(int), 0, T.H - 1), np.clip(ch["x"].astype(int), 0, T.W - 1)] > cp["dup"] * (T.W / REF_W)
        lab_, nl_ = ndi.label(ch.get("draw", ch["inf"]) & keep)
        for i_ in range(1, nl_ + 1):
            j_ = np.nonzero(lab_ == i_)[0]
            if len(j_) < 12 * T.W / REF_W:
                continue
            if "draw" in ch:
                # round 19: a digit's far edge where it shows: of the form rank where it is a
                # found edge, lighter where it is inferred; it ends bluntly where it passes
                # behind the digit in front (a T-junction), with a short taper
                x, y, fi_ = resample_chain(ch["x"][j_] * tsc, ch["y"][j_] * tsc, 2.0, False, (ch["inf"][j_].astype(float),))
                w = (cp["form"] + (cp.get("inferred_form", 1.0) - cp["form"]) * gsm(fi_, 4.0, False)) * s
                w = w * okf[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)] * sample(quiet, x, y, sc)
                n += burin_line(lay, x, y, w, dict(bp, stipple=False, swell_smooth=4.0, entry=5, exit=5), s)
                continue
            x, y = resample_chain(ch["x"][j_] * tsc, ch["y"][j_] * tsc, 2.0, False)
            w = cp.get("inferred_form", 1.0) * s * okf[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)] * sample(quiet, x, y, sc)
            n += burin_line(lay, x, y, w, dict(bp, stipple=False, swell_smooth=4.0, entry=16, exit=16), s)
    for ch in T.outline:
        inf_ = ch["inf"].astype(float) if ch.get("inf") is not None else np.zeros(len(ch["x"]))
        x, y, conf, inf_ = resample_chain(ch["x"] * tsc, ch["y"] * tsc, 2.0, True, (ch["conf"], inf_))
        nx, ny = chain_normals(x, y, True)                  # into the figure
        ok = okf[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)] * sample(quiet, x, y, sc)
        shade = np.clip(0.5 + 0.5 * (-nx * 0.5 - ny * 0.87), 0, 1)
        sure = cp["lost"] + (1 - cp["lost"]) * _ss(conf / P["trace"]["sure"])
        w = cp["outline"] * s * (cp["outline_min"] + (1 - cp["outline_min"]) * shade) * sure * ok
        w = w * (1 - (1 - cp.get("inferred", 1.0)) * gsm(inf_, 4.0, True))     # round 17: an inferred far edge is cut more shallowly
        # a closed line has no beginning: start it where it is hidden, or let it overlap itself
        k = int(np.argmin(ok)) if ok.min() < 0.5 else 0
        x, y, w = np.roll(x, -k), np.roll(y, -k), np.roll(w, -k)
        if ok.min() >= 0.5:
            x, y, w = np.r_[x, x[:16]], np.r_[y, y[:16]], np.r_[w, w[:16]]
        n += burin_line(lay, x, y, w, dict(bp, stipple=False, swell_smooth=5.0), s)
    k = T.W / REF_W
    for ch in T.inner:
        xt, yt = ch["x"], ch["y"]
        keep = d_out[np.clip(yt.astype(int), 0, T.H - 1), np.clip(xt.astype(int), 0, T.W - 1)] > cp["dup"] * k
        if keep.mean() < 0.3 and not ch.get("soft"):
            continue
        m = ndi.gaussian_filter1d(ch["conf"], 6.0, mode="nearest")
        rank = np.clip((m - cp["crease_at"]) / (cp["form_at"] - cp["crease_at"]), 0, 1)
        w0 = (cp["crease"] + (cp["inner"] - cp["crease"]) * rank) * s * (m > cp["ignore_below"]) * keep
        if ch.get("soft"):
            w0 = cp["fold" if ch["soft"] == "fold" and "fold" in cp else "soft"] * s * (ch["free"] & keep)   # the lightest ranks, where nothing else is drawn
        x, y, w = resample_chain(xt * tsc, yt * tsc, 2.0, False, (w0,))
        w = w * okf[np.clip(y.astype(int), 0, H - 1), np.clip(x.astype(int), 0, W - 1)] * sample(quiet, x, y, sc)
        n += burin_line(lay, x, y, w, dict(bp, stipple=False, swell_smooth=4.0, entry=14, exit=20), s)
    return n


def render_burin(S, P, W, H, rng, direction, *, authored=False):
    sc = W / S.W
    s = W / REF_W
    t = {}
    t0 = time.time()
    paper, height = make_paper(W, H, P["paper"], rng, s)
    img, sd = plate(paper, W, H, s, rng, P["plate"])
    t["paper+plate"] = time.time() - t0
    bp = P["burin"]
    counts = {}
    # the engraved field stops at a ruled frame inside the platemark
    fr = P["plate"]["frame"] * W
    sdw = np.asarray(Image.fromarray(sd).resize((S.W, S.H), Image.BILINEAR))
    infield = sdw > fr
    quiet = quiet_field(S, direction, 0.0)
    T = getattr(S, "T", None)
    rp = P["ruled"]
    # the field: a ruled rectangle around the figure (or the one the direction gives)
    ys, xs = np.nonzero(S.F)
    if "field" in direction:
        fx0, fy0, fx1, fy1 = direction["field"]
    elif len(ys):
        fx0, fx1 = 0.0, 1.0
        fy0, fy1 = ys.min() / S.H - rp["pad"], ys.max() / S.H + rp["pad"]
    else:
        fx0, fy0, fx1, fy1 = 0.0, 0.3, 1.0, 0.6
    m_ = P["plate"]["margin"] * W + fr
    plan = None
    if (T is not None and "annotate" in P and direction.get("auto", True)
            and not any(k in direction for k in ("leaders", "red", "red_rings"))):
        # the engine chooses what the plate names and what it cannot: see plan_plate()
        ap = P["annotate"]
        kt = T.W / W
        allowed = (up(sd, T.W, T.H) > fr + 2 * s) & (up(quiet, T.W, T.H) > 0.6)
        y_top = max(fy0 * H - ap["row_gap"] * H, m_ + 0.02 * H)
        y_bot = min(fy1 * H + ap["row_gap"] * H, H - m_ - 0.02 * H)
        if direction.get("quiet_below"):
            y_bot = min(y_bot, (direction["quiet_below"] - 0.018) * H)
        plan = plan_plate(T, P, allowed, (y_top * kt, y_bot * kt), ((m_ + 0.03 * W) * kt, (W - m_ - 0.03 * W) * kt))
        fr_ = lambda x, y: [float(x) / T.W, float(y) / T.H]
        auto = {"leaders": [{"from": fr_(a, b), "to": fr_(c, d)} for a, b, c, d in plan["leaders"]], "red": [], "red_rings": []}
        red = plan["red"]
        if red is not None:
            auto["red"].append({"pts": [fr_(*red["a"]), fr_(*red["c"]), fr_(*red["b"])], "width": 3.0})
            for w_ in red["dashes"]:
                q = w_[::max(1, len(w_) // 12)]
                auto["red"].append({"pts": [fr_(a, b) for a, b in q], "dash": [10, 5], "width": 2.0})
            a, b, c, d = red["leader"]
            auto["red"].append({"pts": [fr_(a, b), fr_(c, d)], "width": 1.6})
            auto["red_rings"].append({"at": fr_(*red["c"]), "r": red["r"] / kt / s, "squash": 0.85})
        direction = dict(direction, **auto)
        S.marks = ([("landmark", x, y) for x, y, _, _ in plan["landmarks"]]
                   + [("label", c, d) for _, _, c, d in plan["leaders"]]
                   + ([("red", *red["c"])] if red is not None else []))
    # leader lines are planned first so that the tint can be cut away around them
    leaders = []
    knock = np.zeros((S.H, S.W), F4)
    for ld in direction.get("leaders", []):
        (x0, y0), (x1, y1) = ld["from"], ld["to"]
        leaders.append((x0 * W, y0 * H, x1 * W, y1 * H, ld.get("mark", "ring")))
        kim = Image.new("L", (S.W, S.H), 0)
        dk = ImageDraw.Draw(kim)
        dk.line([(x0 * S.W, y0 * S.H), (x1 * S.W, y1 * S.H)], fill=255, width=int(bp["leader_clear"]))
        r = bp["label_r"] * 1.7
        dk.ellipse([x1 * S.W - r, y1 * S.H - r, x1 * S.W + r, y1 * S.H + r], fill=255)
        knock = np.maximum(knock, np.asarray(kim, F4) / 255.0)
    knock = ndi.gaussian_filter(knock, 1.2) * (1 - S.Fs)       # channels are cut in the tint, not in the figure
    lay = Layer(W, H, ss=4)
    t0 = time.time()
    # 1. ruled tint behind the figure: straight machine-ruled lines whose weight is the
    #    darkness of the ground, vignetted, fraying into stipple
    yy, xx = np.mgrid[0:S.H, 0:S.W].astype(F4)
    field = ((xx / S.W >= fx0) & (xx / S.W <= fx1) & (yy / S.H >= fy0) & (yy / S.H <= fy1)) & infield
    Bd = np.clip((ndi.gaussian_filter(S.Dabs, 22.0) - rp["d0"]) / (rp["d1"] - rp["d0"]), 0, 1)
    halo = 1 - np.clip(ndi.gaussian_filter(S.F.astype(F4), rp["halo"]) * 2.0, 0, 1) if rp["halo"] > 0 else 1 - S.Fs
    if T is not None:
        halo = 1.0                    # the ruling runs up to the traced outline itself (cut at sheet resolution below)
    tint = (rp["floor"] + (1 - rp["floor"]) * Bd) * halo * (1 - knock) * field * (quiet > 0.5)
    self_field = (fx0, fy0, fx1, fy1)
    # The ruling is computed, not drawn: exact line weight at every pixel, so a slow
    # change of weight across the field shows no steps.
    a = np.deg2rad(rp["angle"])
    yy, xx = np.mgrid[0:H, 0:W].astype(F4)
    u = -(xx - W / 2) * np.sin(a) + (yy - H / 2) * np.cos(a)
    pitch = rp["pitch"] * s
    du = np.abs(u - np.round(u / pitch) * pitch)
    wr = rp["w_max"] * s * np.clip(up(tint, W, H), 0, 1)
    if T is not None:
        wr = wr * (1 - np.clip(up(ndi.gaussian_filter(T.F.astype(F4), 0.6), W, H), 0, 1))
    ruled = np.clip(wr / 2 + 0.5 - du, 0, 1) * _ss((wr - bp["w_dot"] * s) / ((bp["w_min"] - bp["w_dot"]) * s))
    del yy, xx, u, du
    n = int(round(H * (self_field[3] - self_field[1]) / pitch))
    counts["ruled lines"] = n
    t["ruled tint"] = time.time() - t0
    # 2. modelling of the figure: lines across the form, swelling with the shadow;
    #    a second and third system cross them in the darks
    t0 = time.time()
    n = 0
    if T is not None:
        tsc = W / T.W
        inside = np.clip((T.dist_in - P["contour"]["hatch_inset"] * T.W / REF_W) / 1.5, 0, 1)
        base = form_field(S, P["hatch"])
        Dm = ndi.gaussian_filter(S.D, P["hatch"].get("tone_smooth", 0))
        to = P["hatch"].get("turn_over")
        if to and getattr(S, "digit_field", None) is not None:
            # round 19: the tone of a digit turns over its form. The darkness seen is mixed
            # (share `mix`) with that of a cylinder lit from the digit's lit edge: nothing
            # down to `lit` of the way across, then swelling to the far edge, and a little
            # lighter again in the last `reflect` of the way (the reflected light that
            # sets a form's shadow edge off from what lies behind it)
            dgm_, sn_ = S.digit_field[0], S.digit_field[5]
            dm_ = to["lo"] + (to["hi"] - to["lo"]) * _ss((to["lit"] - sn_) / (to["lit"] + 0.8))
            dm_ = dm_ * (1 - to["reflect_by"] * _ss((-1.0 + to["reflect"] - sn_) / to["reflect"]))
            mm_ = ndi.gaussian_filter(dgm_.astype(F4), 1.5) * to["mix"]
            kn_ = P["hatch"].get("knuckle")
            if kn_ and len(S.digit_field) > 6:
                # round 20: toward a digit's base the cylinder's tone gives way to what the source shows
                mm_ = mm_ * (1.0 - kn_["tone"] * (1.0 - _ss(S.digit_field[6] / kn_["len"])))
            Dm = Dm * (1 - mm_) + dm_ * mm_
    thin_ = P["hatch"].get("thin") if (T is not None and getattr(S, "knuckle_zone", None) is not None) else None
    if thin_ is not None:
        thin_z = ndi.gaussian_filter(S.knuckle_zone.astype(F4), thin_["smooth"])
    for hp in P["hatch"]["layers"]:
        if T is not None:
            theta = base + np.deg2rad(hp.get("turn", 0))
            region = ndi.binary_dilation(S.F) & (Dm > hp["from"] - hp["lead"]) & infield & (quiet > 0.2)
            if getattr(S, "form_walls", None) is not None:
                region &= ~S.form_walls                      # a modelling line stops at the contour of its form
        else:
            theta = hatch_field(S, hp["habit"], hp["follow"], hp.get("across", True)) + np.deg2rad(hp.get("turn", 0))
            region = S.F & (S.D > hp["from"] - hp["lead"]) & infield & (quiet > 0.2)
        lines = streamlines(theta, region, hp["spacing"], rng, min_len=hp.get("min_len", 5), dtest=0.75)
        for pts in lines:
            x, y = pts[:, 0], pts[:, 1]
            if len(x) > 6:
                x, y = ndi.gaussian_filter1d(x, 2.0, mode="nearest"), ndi.gaussian_filter1d(y, 2.0, mode="nearest")
            x, y = resample(x * sc, y * sc, 2.0)
            d = sample(Dm if T is not None else S.D, x, y, sc)
            w = hp["w_max"] * s * np.clip((d - hp["from"] + hp["lead"]) / (hp["full"] - hp["from"] + hp["lead"]), 0, 1)
            w = w * sample(quiet, x, y, sc)
            if thin_ is not None and hp.get("turn"):
                # round 21: where digits meet the hand the crossing systems are thinned (by `by`, the later ones by
                # `more`): the rings of several digits already meet there, and a second and third system over them
                # make the knuckles the busiest passage of the plate
                w = w * (1.0 - min(1.0, thin_["by"] * (thin_["more"] if hp is P["hatch"]["layers"][-1] else 1.0)) * sample(thin_z, x, y, sc))
            n += burin_line(lay, x, y, w, dict(bp, stipple=hp.get("stipple", True)), s,
                            mask=sample(inside, x, y, tsc) if T is not None else None)
    counts["modelling lines+dots"] = n
    t["modelling"] = time.time() - t0
    # 3. contours, by rank: outline, then interior forms, then creases
    t0 = time.time()
    cp = P["contour"]
    n = 0
    if T is not None:
        n += traced_contours(lay, T, S, P, W, H, s, sd > fr, quiet, sc)
    for ch in ([] if T is not None else S.outline):
        x, y = smooth_chain(ch, cp["smooth"])
        x, y = resample(x * sc, y * sc, 2.0)
        ok = sample(infield.astype(F4), x, y, sc) * sample(quiet, x, y, sc)
        tx, ty = np.gradient(x), np.gradient(y)
        nn = np.hypot(tx, ty) + 1e-9
        # the shadow side of every form is cut deeper (light from the upper left)
        nx, ny = -ty / nn, tx / nn
        gin = sample(S.Fs, x + nx * 3 * sc, y + ny * 3 * sc, sc) - sample(S.Fs, x - nx * 3 * sc, y - ny * 3 * sc, sc)
        ox, oy = -np.sign(gin) * nx, -np.sign(gin) * ny            # outward normal
        shade = np.clip(0.5 + 0.5 * (ox * 0.5 + oy * 0.87), 0, 1)
        w = cp["outline"] * s * (cp["outline_min"] + (1 - cp["outline_min"]) * shade) * ok
        n += burin_line(lay, x, y, w, dict(bp, stipple=False, swell_smooth=5.0), s)
    inset = int(cp["inset"])
    Fin = S.F if authored and inset == 0 else ndi.binary_erosion(S.F, iterations=inset)
    for ch in ([] if T is not None else S.chains):
        x, y = smooth_chain(ch, cp["smooth"])
        m = ndi.gaussian_filter1d(S.mag[ch[:, 0].astype(int), ch[:, 1].astype(int)], 5.0, mode="nearest")
        ins = ndi.gaussian_filter1d(Fin[ch[:, 0].astype(int), ch[:, 1].astype(int)].astype(float), 3.0, mode="nearest")
        rank = np.clip((m - cp["crease_at"]) / (cp["form_at"] - cp["crease_at"]), 0, 1)
        w0 = (cp["crease"] + (cp["inner"] - cp["crease"]) * rank) * s * (ins > 0.6) * (m > cp["ignore_below"])
        d = np.concatenate([[0], np.cumsum(np.hypot(np.diff(x), np.diff(y)))]) * sc
        tt = np.linspace(0, d[-1], max(3, int(d[-1] / 2.0)))
        xs, ys, w = np.interp(tt, d, x * sc), np.interp(tt, d, y * sc), np.interp(tt, d, w0)
        w = w * sample(infield.astype(F4), xs, ys, sc) * sample(quiet, xs, ys, sc)
        n += burin_line(lay, xs, ys, w, dict(bp, stipple=False, swell_smooth=4.0, entry=14, exit=20), s)
    counts["contour lines"] = n
    # 4. frame rule, leader lines, blank figure labels
    for k, (inset, wd) in enumerate(P["plate"]["frame_rules"]):
        o = m_ - inset * s
        xs = np.array([o, W - o, W - o, o, o])
        ys = np.array([o, o, H - o, H - o, o])
        for i in range(4):
            x, y = resample(xs[i:i + 2], ys[i:i + 2], 4.0)
            lay.stroke(x, y, np.full(len(x), wd * s), 255)
    fx0, fy0, fx1, fy1 = self_field
    bx0, bx1 = max(fx0 * W, m_), min(fx1 * W, W - m_)
    for yb in (fy0 * H, fy1 * H):
        x, y = resample(np.array([bx0, bx1]), np.array([yb, yb]), 4.0)
        lay.stroke(x, y, np.full(len(x), rp["border"] * s), 255)
    for x0, y0, x1, y1, mark in leaders:
        L = np.hypot(x1 - x0, y1 - y0)
        r = bp["label_r"] * s
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        x, y = resample(np.array([x0, x1 - ux * r]), np.array([y0, y1 - uy * r]), 3.0)
        lay.stroke(x, y, np.full(len(x), bp["leader_w"] * s) * (0.35 + 0.65 * taper(len(x), 6, 1)), 255)
        if mark == "ring":
            th = np.linspace(0, 2 * np.pi, 80)
            lay.stroke(x1 + r * np.cos(th), y1 + r * np.sin(th), np.full(80, bp["leader_w"] * s * 1.1), 255)
        elif mark == "none":
            pass
        n += 1
    counts["leaders"] = len(leaders)
    t["contour+letters"] = time.time() - t0
    # print it: ink sits in the cut and stands on the paper
    t0 = time.time()
    c = ndi.gaussian_filter(np.maximum(lay.get(), ruled), 0.32 * s)
    c = np.clip(c * (0.94 + 0.06 * noise((H, W), 2.5 * s, rng)) * 1.06, 0, 1)
    ink = np.asarray(P["ink"]["color"], F4)
    img = img * (1 - c[..., None] * (1 - ink))
    gy, gx = np.gradient(ndi.gaussian_filter(c, 0.8 * s))
    img = img * (1 - P["ink"]["raise"] * (gx + gy) * 2.0)[..., None]
    # 5. the red: added by hand, in pen, after the plate was printed
    rl = Layer(W, H)
    rp_ = P["red"]
    nred = 0
    for mk in direction.get("red", []):
        x, y = spline(*pts_of(mk["pts"], W, H))
        L = len(x)
        tx, ty = np.gradient(x), np.gradient(y)
        nn = np.hypot(tx, ty) + 1e-9
        wob = rp_["wobble"] * s * noise1(L, 22, rng)
        x, y = x - ty / nn * wob, y + tx / nn * wob
        wd = mk.get("width", rp_["width"]) * s * (0.8 + 0.2 * noise1(L, 30, rng))
        dash = mk.get("dash")
        if dash:
            on, off = dash[0] * s / 2.0, dash[1] * s / 2.0
            i = 0
            while i < L - 2:
                j = int(min(L, i + on * rng.uniform(0.8, 1.2)))
                if j - i > 2:
                    rl.stroke(x[i:j], y[i:j], wd[i:j] * (0.5 + 0.5 * taper(j - i, 2, 3)), 255)
                i = j + int(off * rng.uniform(0.8, 1.2)) + 1
        else:
            rl.stroke(x, y, wd * (0.4 + 0.6 * taper(L, 4, 8)), 255)
        nred += 1
    for mk in direction.get("red_rings", []):
        cx, cy, r = mk["at"][0] * W, mk["at"][1] * H, mk["r"] * s
        th = np.linspace(0.2, 2 * np.pi + 0.5, 90)
        rr = r * (1 + 0.05 * noise1(90, 20, rng)) + np.linspace(0, 0.08 * r, 90)
        rl.stroke(cx + rr * np.cos(th), cy + rr * np.sin(th) * mk.get("squash", 1.0),
                  np.full(90, rp_["width"] * s) * (0.5 + 0.5 * taper(90, 5, 10)), 255)
        nred += 1
    for mk in direction.get("red_tint", []):
        # a hand-coloured passage: thin transparent red over the print
        x, y = pts_of(mk["poly"], W, H)
        tim = Image.new("L", (W, H), 0)
        ImageDraw.Draw(tim).polygon(list(zip(x, y)), fill=255)
        tm = ndi.gaussian_filter(np.asarray(tim, F4) / 255.0, mk.get("soft", 4) * s)
        tm = _ss((tm + 0.12 * noise((H, W), 10 * s, rng) - 0.5) / 0.3 + 0.5)
        if mk.get("inside_figure", True):
            tm = tm * up(S.Fs, W, H)
        rim = np.clip(tm * (1 - ndi.gaussian_filter(tm, 2.5 * s)), 0, 1)
        a = mk.get("strength", 0.3) * tm * (1 + 1.5 * rim) * (1 + 0.5 * (0.5 - height))
        img = img * np.exp(-a[..., None] * np.asarray(rp_["tint_absorb"], F4))
        nred += 1
    if nred:
        c = rl.get()
        c = c * (0.85 + 0.15 * noise((H, W), 4 * s, rng))
        img = img * (1 - c[..., None] * (1 - np.asarray(rp_["color"], F4)))
    counts["red marks"] = nred
    if plan is not None:
        counts["red rule"] = plan["red"]["kind"] if plan["red"] else "none"
        counts["subjects"] = [[c, round(v, 1)] for c, v in plan.get("subjects", [])]
        counts["gap check"] = plan.get("gap_check")
        counts["landmarks"] = [k for _, _, _, k in plan["landmarks"]]
    t["print+red"] = time.time() - t0
    return np.clip(img, 0, 1), counts, t


RENDERERS = {"pen": render_pen, "burin": render_burin}


def draw_from_image(src_path, profile, out_path, size=(1600, 2400), seed=1, direction=None, study_path=None,
                    *, svg_path=None):
    """Draw the source as the profile's artist would. direction: this picture's own
    instructions (quiet_below, chalk / red marks, leaders), in fractions of the sheet.
    svg_path optionally writes pen centerlines alongside the raster image."""
    t00 = time.time()
    P = load_profile(profile)
    W, H = size
    paths = None
    if svg_path is not None:
        if P["medium"] != "pen":
            raise ValueError("SVG export requires the pen medium")
        svg_path = svg_destination(svg_path, profile, out_path, study_path or None, src_path)
        paths = PenPaths(W, H)
    rng = np.random.default_rng(seed)
    sw = int(REF_W)
    src = load_source(src_path, (sw, int(round(sw * H / W))))
    t0 = time.time()
    S = Study(src, P)
    ts = time.time() - t0
    tt = None
    if "trace" in P:
        # the drawing is traced at the sheet's resolution; the 800 px study keeps the
        # values and the flow, and takes its figure from the trace
        t0 = time.time()
        tw = int(P["trace"].get("width", W))
        S.T = Trace(load_source(src_path, (tw, int(round(tw * H / W)))), S, P)
        F = np.asarray(Image.fromarray(S.T.F.astype(F4)).resize((S.W, S.H), Image.BILINEAR)) > 0.5
        S.F, S.Fs = F, ndi.gaussian_filter(F.astype(F4), 1.5)
        if getattr(S.T, "forms", None):
            wim = Image.new("L", (S.W, S.H), 0)
            dw = ImageDraw.Draw(wim)
            q_ = S.W / tw
            for ch in S.T.forms:
                ok_ = ch["free"] & (ch["conf"] >= P["trace"]["forms"]["wall_conf"])
                lab_, nl_ = ndi.label(ok_)
                for i_ in range(1, nl_ + 1):
                    j_ = np.nonzero(lab_ == i_)[0]
                    if len(j_) > 4:
                        dw.line(list(zip((ch["x"][j_] * q_).tolist(), (ch["y"][j_] * q_).tolist())), fill=255, width=2)
            for ch in getattr(S.T, "inferred", []):
                lab_, nl_ = ndi.label(ch.get("draw", ch["inf"]))
                for i_ in range(1, nl_ + 1):
                    j_ = np.nonzero(lab_ == i_)[0]
                    if len(j_) > 4:
                        dw.line(list(zip((ch["x"][j_] * q_).tolist(), (ch["y"][j_] * q_).tolist())), fill=255, width=2)
            S.form_walls = np.asarray(wim) > 0
            fl = np.asarray(Image.fromarray(S.T.form_lab).resize((S.W, S.H), Image.NEAREST)).astype(np.int32)
            cl, _ = ndi.label(F)
            S.form_lab = np.where(F, np.where(fl > 0, fl, fl.max() + cl), 0).astype(np.int32)
            if getattr(S.T, "digit_region", None) is not None and S.T.digit_region.any():
                rs_ = lambda a_: np.asarray(Image.fromarray(a_).resize((S.W, S.H), Image.NEAREST))
                S.digit_field = (rs_(S.T.digit_region) > 0,) + tuple(rs_(S.T.digit_frame[i_]) for i_ in range(len(S.T.digit_frame)))
        tt = time.time() - t0
    if study_path and tt is None:
        os.makedirs(os.path.dirname(study_path) or ".", exist_ok=True)
        S.picture().save(study_path)
    if paths is None:
        img, counts, t = RENDERERS[P["medium"]](S, P, W, H, rng, direction or {})
    else:
        img, counts, t = render_pen(S, P, W, H, rng, direction or {}, paths=paths)
    t = dict({"study": ts}, **({"trace": tt} if tt is not None else {}), **t)
    if study_path and tt is not None:
        os.makedirs(os.path.dirname(study_path) or ".", exist_ok=True)
        S.T.picture(getattr(S, "marks", None)).save(study_path)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save(out_path)
    if paths is not None:
        paths.save(svg_path)
    return {"artist": P["name"], "source": os.path.basename(src_path), "out": out_path, "size": [W, H],
            "seed": seed, "marks": counts, "chains": len(S.chains),
            "stage_seconds": {k: round(v, 1) for k, v in t.items()}, "seconds": round(time.time() - t00, 1)}


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) < 3:
        sys.exit(__doc__)
    size = tuple(int(v) for v in a[3].lower().split("x")) if len(a) > 3 else (1600, 2400)
    st = draw_from_image(a[0], a[1], a[2], size=size, seed=int(a[4]) if len(a) > 4 else 1,
                         study_path=os.path.splitext(a[2])[0] + "_study.png")
    print(json.dumps(st, indent=1))

"""OilCanvas: the oil engine's canvas with a loaded brush, a palette knife, glaze layers,
curved-stroke auto-painting and raking-light rendering.

`OilCanvas` subclasses `atelier.hands.engine.Canvas` and keeps its per-pixel state (`rgb`
linear reflectance of the film, `h` paint thickness, `wet`, `grain`), so the engine's own
methods still work on it. Only the grain differs: an irregular linen weave.

Transfer follows IMPaSTo (Baxter, Wendt and Lin 2004, Algorithm 1) with the bidirectional,
volume-conserving pickup of Chu et al. (2010): at every step each bristle takes up some of the
wet paint under it and lays down some of its own; part of what it meets is ploughed ahead and
pushed to the edges of the mark. Colours mix as Kubelka-Munk K and S.
"""
import numpy as np
from scipy import ndimage as ndi
from scipy.signal import lfilter

from atelier.hands.brush import km
from atelier.hands.brush.brush import Brush
from atelier.hands.engine import Canvas, _snoise, _ss, km_over, lin_to_srgb, srgb_to_lin, smooth_field

DS = 0.6        # path sampling step, px
BOW = 0.3       # share of picked-up paint that is ploughed ahead rather than taken into the brush
PICK = 0.22     # largest share of the wet paint under a bristle it can take in one step
HIDE = 5.0      # optical thickness of one unit of laid paint relative to its height (body colour hides)
SQUEEZE = 0.22  # share of a pressed bristle's deposit squeezed outward to the edges of the mark


# ----------------------------------------------------------------------------- weave
def irregular_linen(H, W, pitch, irregular, rng):
    """Plain-weave linen height in 0..1: threads at uneven spacing, each with its own
    thickness, wandering a little, with slubs. Warp over weft alternates cell by cell."""
    pitch = float(pitch)
    irr = float(np.clip(irregular, 0.0, 1.0))

    def threads(n_px, n_other):
        # thread centres at gamma-distributed gaps
        k = max(4.0, 12.0 * (1.0 - irr) + 2.0)
        gaps = rng.gamma(k, pitch / k, size=int(n_px / pitch * 1.6) + 8)
        edges = np.concatenate([[-pitch * rng.random()], np.cumsum(gaps)])
        thick = np.clip(1.0 + irr * 0.6 * rng.normal(size=len(edges)), 0.45, 1.8)
        return edges, thick

    def coord(n_px, n_other, edges, thick):
        # thread index as a continuous coordinate along this axis, wandering along the other
        x = np.arange(n_px, dtype=np.float64)
        wander = 0.8 * pitch * irr * _snoise(n_other, pitch * 4, rng)
        X = x[None, :] + wander[:, None]
        i = np.clip(np.searchsorted(edges, X) - 1, 0, len(edges) - 2)
        f = np.clip((X - edges[i]) / (edges[i + 1] - edges[i]), 0.0, 1.0)
        return i, f, thick[i]

    ex, tx = threads(W, H)
    ey, ty = threads(H, W)
    ix, fx, thx = coord(W, H, ex, tx)               # (H, W): which warp thread, where across it
    iy, fy, thy = coord(H, W, ey, ty)
    iy, fy, thy = iy.T, fy.T, thy.T
    cx = np.sin(np.pi * fx)                          # round profile across a warp thread
    cy = np.sin(np.pi * fy)
    over = ((ix + iy) % 2) == 0                      # warp on top here, else weft
    # the thread on top shows a rounded length; the one underneath dips between
    warp = cx ** 0.6 * (0.55 + 0.45 * cy) * thx
    weft = cy ** 0.6 * (0.55 + 0.45 * cx) * thy
    g = np.where(over, warp, weft)
    slub = np.clip(smooth_field(H, W, pitch * 3, rng) - 1.6, 0, None) * 0.8 * irr
    g = g + slub + 0.12 * ndi.gaussian_filter(rng.normal(size=(H, W)), 0.6)
    g = ndi.gaussian_filter(g, 0.5)
    lo, hi = np.percentile(g, [1, 99])
    return np.clip((g - lo) / (hi - lo + 1e-9), 0, 1).astype(np.float32)


def _resample(path, smooth):
    pts = np.asarray(path, dtype=np.float64).reshape(-1, 2)
    if len(pts) == 0 or not np.isfinite(pts).all():
        raise ValueError("path must be a nonempty array of finite (x, y) points")
    if len(pts) < 2:
        pts = np.vstack([pts, pts + [0.6, 0.0]])
    seg = np.hypot(np.diff(pts[:, 0]), np.diff(pts[:, 1]))
    s = np.concatenate([[0.0], np.cumsum(seg)])
    if s[-1] < 0.6:
        pts = np.vstack([pts[0], pts[0] + [0.6, 0.0]])
        s = np.array([0.0, 0.6])
    total = s[-1]
    L = max(int(total / DS) + 1, 3)
    si = np.linspace(0, total, L)
    cx = np.interp(si, s, pts[:, 0])
    cy = np.interp(si, s, pts[:, 1])
    sg = smooth / DS
    if sg > 0.5 and L > 6:
        sg = min(sg, L / 6.0)
        cx = ndi.gaussian_filter1d(cx, sg, mode="nearest")
        cy = ndi.gaussian_filter1d(cy, sg, mode="nearest")
    return cx, cy, si, total


def _profile(v, L):
    a = np.atleast_1d(np.asarray(v, dtype=np.float64))
    if not np.isfinite(a).all():
        raise ValueError("profiles must be finite")
    return np.full(L, a[0]) if len(a) == 1 else np.interp(np.linspace(0, 1, L), np.linspace(0, 1, len(a)), a)


class OilCanvas(Canvas):
    """An oil canvas for loaded brushes. `weave` is the mean thread pitch (px), `irregular`
    (0..1) how uneven the linen is."""

    def __init__(self, width, height, *, ground=(0.78, 0.74, 0.66), weave=5.0, irregular=0.6, seed=1):
        if int(width) < 8 or int(height) < 8:
            raise ValueError("canvas must be at least 8 x 8 px")
        gr = np.asarray(ground, np.float64)
        if gr.shape != (3,) or not np.isfinite(gr).all() or (gr < 0).any() or (gr > 1).any():
            raise ValueError("ground must be an sRGB triple in 0..1")
        if not np.isfinite(weave) or weave <= 0 or not 0 <= irregular <= 1:
            raise ValueError("weave must be positive and irregular in 0..1")
        super().__init__(width, height, ground=ground, seed=seed, weave=weave)
        self.grain = irregular_linen(self.H, self.W, weave, irregular, self.rng)
        g = srgb_to_lin(ground)
        self.rgb = np.clip(g[None, None, :] * (0.93 + 0.12 * self.grain[..., None]), 0.0, 0.98).astype(np.float32)

    # ------------------------------------------------------------------ helpers
    def _contact(self, idx, pe, stiff, load, noise, tooth, dry):
        g = self.grain.reshape(-1)[idx].astype(np.float64)
        h = self.h.reshape(-1)[idx].astype(np.float64)
        # a full brush is pressed into the weave; a starved one only grazes the tops
        T = (g - 0.5) * tooth * np.exp(-h / 0.3) * (0.35 + 0.65 * np.clip(1.0 - load, 0.0, 1.0))
        return np.clip(2.5 * (0.6 * pe * stiff + 0.8 * np.sqrt(load) + T - 0.55 - dry
                                     + noise * (1.0 - 0.7 * np.clip(load, 0, 1))), 0.0, 1.0)

    def total_paint(self):
        """Paint volume on the canvas (sum of thickness)."""
        return float(self.h.astype(np.float64).sum())

    # ------------------------------------------------------------------ the loaded brush
    def drag(self, brush, path, *, pressure=1.0, width=None, pickup=0.5, reach=5.0, dry=0.0,
             drag=0.25, splay=0.5, ridge=0.6, thin=0.0, tooth=1.0, taper=(0.15, 0.35), smooth=None,
             flow=0.5, relief=1.0):
        """Drag a loaded `Brush` along `path` ((N,2) x, y px). `pressure` and `width` (a share
        of the brush width) may be sequences interpolated along the path. `pickup` (0..1) is
        how readily the bristles take up wet paint; `reach` the distance, in brush widths,
        over which a full load runs down to about 1/e; `dry` makes contact harder (broken,
        dry-brush marks); `drag` the bristle lag in brush widths; `splay` how much pressed
        bristles spread and part into clumps; `ridge` how much ploughed paint goes to the
        edges; `thin` medium in the paint (0..1, a thinner, leaner film); `tooth` how strongly
        the weave breaks a starved stroke; `taper` the blunt start and pointed tail as shares
        of the length; `flow` (0..1) how much the fresh paint levels out a little after the
        brush leaves it (0 keeps every bristle mark; volume is conserved only with 0);
        `relief` (0..2) scales the height the laid paint stands up from the canvas without
        changing its colour or how much leaves the brush: a painter keeps darks thin (low
        relief) and builds lights thick (volume is conserved only at relief 1).
        Returns dict(laid, picked, length): paint laid directly by the bristles and taken up
        by them (ridge and lip beads, which return ploughed paint, are not counted)."""
        if not isinstance(brush, Brush):
            raise TypeError("drag needs a Brush")
        for name, v in (("pickup", pickup), ("splay", splay), ("ridge", ridge), ("thin", thin)):
            if not 0 <= v <= 1:
                raise ValueError(f"{name} must be in 0..1")
        if not 0 <= flow <= 1:
            raise ValueError("flow must be in 0..1")
        if not np.isfinite(relief) or not 0 <= relief <= 2:
            raise ValueError("relief must be in 0..2")
        for name, v in (("reach", reach), ("drag", drag), ("tooth", tooth), ("dry", dry)):
            if not np.isfinite(v):
                raise ValueError(f"{name} must be finite")
        if reach <= 0 or drag < 0 or tooth < 0:
            raise ValueError("reach must be positive; drag and tooth nonnegative")
        if len(taper) != 2 or not all(np.isfinite(taper)) or min(taper) < 0 or sum(taper) > 1:
            raise ValueError("taper must be two nonnegative shares summing to at most 1")
        rng = self.rng
        H, W = self.H, self.W
        w = brush.width
        cx, cy, si, total = _resample(path, 0.15 * w if smooth is None else smooth)
        L = len(cx)
        t = si / total
        wf = _profile(1.0 if width is None else width, L)
        pr = np.clip(_profile(pressure, L), 0.0, 2.0)
        ts, te = float(taper[0]), float(taper[1])
        tp = np.ones(L)
        if ts > 0:
            tp = np.where(t < ts, 0.6 + 0.4 * np.sqrt(np.clip(t / ts, 0, 1)), tp)
        if te > 0:
            tp = np.where(t > 1 - te, np.sqrt(np.clip((1 - t) / te, 0, 1)) * 0.85 + 0.15, tp)
        hx, hy = np.gradient(cx), np.gradient(cy)
        n_ = np.hypot(hx, hy) + 1e-9
        hx, hy = hx / n_, hy / n_
        if drag > 0 and L > 6:
            a_ = 1.0 - np.exp(-DS / max(drag * w, 1e-3))
            cx = lfilter([a_], [1.0, a_ - 1.0], cx - cx[0]) + cx[0]
            cy = lfilter([a_], [1.0, a_ - 1.0], cy - cy[0]) + cy[0]
        nx, ny = -hy, hx
        B = brush.B
        u = brush.u
        spread = 1.0 + 0.4 * splay * (np.clip(pr, 0, 1.3) - 0.6)
        half = 0.5 * w * wf * tp * spread                                  # (L,)
        dev = 0.0
        if splay > 0 and B > 6 and L > 6:
            nsp = int(np.clip(B // 8, 2, 8))
            spn = np.stack([_snoise(L, 3.0 * w / DS, rng) for _ in range(nsp)], 1)
            lp = np.linspace(0, nsp - 1, B)
            k0 = np.minimum(lp.astype(int), nsp - 2)
            fk = lp - k0
            dev = (spn[:, k0] * (1 - fk) + spn[:, k0 + 1] * fk) * (0.06 * splay * w * np.sqrt(np.clip(pr, 0, 1.3)))[:, None]
        off = u[None, :] * half[:, None] + dev
        X = cx[:, None] + nx[:, None] * off
        Y = cy[:, None] + ny[:, None] * off
        s_ = si[:, None]
        act = (s_ >= brush.rag_start[None, :] * w) & (s_ <= total - brush.rag_end[None, :] * w)
        if not act.any(0).any() or total < w:
            act = np.ones_like(act)
        # each bristle wets a footprint about one bristle spacing wide: two half-weight
        # samples either side of its centre line, so neighbouring bristles meet
        q = (0.5 * half / B)[:, None]
        XA = np.concatenate([X - nx[:, None] * q, X + nx[:, None] * q], 1)
        YA = np.concatenate([Y - ny[:, None] * q, Y + ny[:, None] * q], 1)
        actA = np.concatenate([act, act], 1)
        # streaky contact: slow noise along each bristle, correlated between neighbours
        nc = max(L // 10 + 2, 3)
        coarse = rng.normal(size=(nc, B))
        coarse = ndi.gaussian_filter1d(coarse, 1.0, axis=1, mode="nearest") * 1.4
        fi = np.arange(L) / 10.0
        i0 = fi.astype(int)
        fr = (fi - i0)[:, None]
        noise = (coarse[i0] * (1 - fr) + coarse[np.minimum(i0 + 1, nc - 1)] * fr) * 0.12
        pe = pr * _ss((np.arange(L) + 1.0) / max(0.05 * L, 1.0))            # quick touch-down

        kdep = DS / (reach * w)
        bow = BOW * min(ridge / 0.6, 1.0)          # a soft, low-ridge stroke ploughs less
        thinf = (1.0 - 0.6 * thin) / (1.0 + 6.0 * thin)
        rgbf = self.rgb.reshape(-1, 3)
        hf = self.h.reshape(-1)
        wetf = self.wet.reshape(-1)
        carry = np.zeros(B)
        au = np.abs(u)
        edge = np.clip((au - 0.7) / 0.3, 0.0, 1.0)
        order = np.argsort(u)
        outward = np.sign(u[order])
        laid = picked = 0.0
        chunk = max(4, int(0.25 * w / DS))
        touched = []
        lastx = np.rint(X[0]).astype(np.int64)
        lasty = np.rint(Y[0]).astype(np.int64)
        for i0_ in range(0, L, chunk):
            i1_ = min(i0_ + chunk, L)
            xi = np.rint(XA[i0_:i1_]).astype(np.int64)
            yi = np.rint(YA[i0_:i1_]).astype(np.int64)
            ok = actA[i0_:i1_] & (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
            # where each bristle is now: carried paint is released there (off the canvas it
            # is gone)
            lastx = np.rint(X[i1_ - 1]).astype(np.int64)
            lasty = np.rint(Y[i1_ - 1]).astype(np.int64)
            if ok.any():
                ss, col = np.nonzero(ok)
                bb = col % B
                idx = yi[ss, col] * W + xi[ss, col]
                p = pe[i0_ + ss]
                load = brush.V[bb] / brush.vfull
                c = self._contact(idx, p, brush.stiff[bb], load, noise[i0_ + ss, bb], tooth, dry)
                hc = hf[idx].astype(np.float64)
                hw = hc * wetf[idx]
                _, inv, cnt = np.unique(idx, return_inverse=True, return_counts=True)
                share = 1.0 / cnt[inv]
                room = np.clip(1.25 - 0.5 * brush.V[bb] / brush.vfull, 0.2, 1.0)
                up = np.minimum(PICK * pickup * c * room, 1.0) * hw * share
                d = 0.5 * kdep * c * brush.V[bb] * np.minimum(p, 1.3) ** 0.6 * brush.groove[bb]
                # per-bristle totals; never lay more than the bristle holds
                dsum = np.bincount(bb, d, minlength=B)
                scale = np.where(dsum > brush.V, brush.V / np.maximum(dsum, 1e-12), 1.0)
                d = d * scale[bb]
                dsum = np.bincount(bb, d, minlength=B)
                # a bristle cannot take up more than it has room for; the rest stays put
                cap = np.maximum(1.5 * brush.vfull * brush.hold - (brush.V - dsum), 0.0)
                want = np.bincount(bb, up * (1.0 - bow), minlength=B)
                ok_ = np.where(want > cap, cap / np.maximum(want, 1e-12), 1.0)
                up = up * ok_[bb]
                Rc = np.clip(rgbf[idx].astype(np.float64), 0.0, 0.98)
                Kc, Sc = km.ks(Rc)
                # the film laid: the brush's paint churned with the wet paint already there
                wet_left = hw - up
                f = (0.35 * wet_left / (wet_left + 4.0 * d + 1e-9))[:, None]
                Ke = brush.K[bb] * (1 - f) + Kc * f
                Se = brush.S[bb] * (1 - f) + Sc * f
                # colour from the film laid, evened over the clump (furrows show in the height)
                self._composite(idx, Ke, Se, d / brush.groove[bb] * thinf * HIDE, d, Rc)
                # the brush: empties, then takes up what it picked (by volume: it dirties)
                to_res = up * (1.0 - bow)
                rsum = np.bincount(bb, to_res, minlength=B)
                Kin = np.stack([np.bincount(bb, Kc[:, k] * to_res, minlength=B) for k in range(3)], 1)
                Sin = np.stack([np.bincount(bb, Sc[:, k] * to_res, minlength=B) for k in range(3)], 1)
                V1 = brush.V - dsum
                tot = V1 + rsum
                nz = tot > 1e-12
                brush.K[nz] = (brush.K[nz] * V1[nz, None] + Kin[nz]) / tot[nz, None]
                brush.S[nz] = (brush.S[nz] * V1[nz, None] + Sin[nz]) / tot[nz, None]
                brush.V = np.maximum(tot, 0.0)
                # pressed paint is squeezed out from under the middle of the brush
                sq = d * (SQUEEZE * ridge * np.clip(p, 0, 1.3)) * (1.0 - edge[bb]) * relief
                carry += np.bincount(bb, up * bow + sq, minlength=B)
                np.add.at(hf, idx, (d * relief - sq - up).astype(np.float32))
                laid += float(d.sum())
                picked += float(up.sum())
                touched.append(idx[(d > 1e-7) | (up > 1e-7)])
            # ploughed paint moves outward across the bristles and is let go at the edges,
            # more readily where the pressure falls (ridges along the sides of the mark)
            if B > 2:
                cs = carry[order]
                mv = cs * 0.35 * ridge
                cs = cs - mv
                mid = len(cs) // 2
                cs[mid:][1:] += mv[mid:][:-1]
                cs[mid:][-1] += mv[mid:][-1]
                cs[:mid][:-1] += mv[:mid][1:]
                cs[:mid][0] += mv[:mid][0]
                carry[order] = cs
            rel = carry * edge * (0.08 + 0.3 * (1.0 - np.clip(pe[i1_ - 1], 0, 1)))
            carry -= rel
            self._release(rel, lastx, lasty, km.rgb(brush.K, brush.S))
        # the lip: what the brush still pushes is left along the last stretch of each
        # bristle's track, thickest where it lifts
        if np.any(carry > 0) and act.any():
            k = max(3, int(0.3 * w / DS))
            iend = np.where(act.any(0), L - 1 - np.argmax(act[::-1], axis=0), L - 1)
            wts = np.linspace(0.5, 1.5, k)
            wts = wts / wts.sum()
            for j in range(k):
                pos = np.maximum(iend - (k - 1 - j), 0)
                xs = np.rint(X[pos, np.arange(B)]).astype(np.int64)
                ys = np.rint(Y[pos, np.arange(B)]).astype(np.int64)
                self._release(carry * wts[j], xs, ys, km.rgb(brush.K, brush.S))
        else:
            self._release(carry, lastx, lasty, km.rgb(brush.K, brush.S))
        moved = np.concatenate(touched) if touched else np.zeros(0, np.int64)
        if flow > 0 and len(moved):
            self._level(moved, flow)
        self.n_strokes += 1
        return dict(laid=laid, picked=picked, length=float(total))

    def _level(self, idx, flow):
        """Fresh wet paint levels out a little where the brush went: bristle-scale
        jaggedness relaxes, the clump-scale furrows stay."""
        ys, xs = np.divmod(np.unique(idx), self.W)
        x0, x1 = max(xs.min() - 3, 0), min(xs.max() + 4, self.W)
        y0, y1 = max(ys.min() - 3, 0), min(ys.max() + 4, self.H)
        near = np.zeros((y1 - y0, x1 - x0), bool)
        near[ys - y0, xs - x0] = True
        near = ndi.binary_dilation(near, iterations=2)
        hb = self.h[y0:y1, x0:x1].astype(np.float64)
        wb = np.clip(self.wet[y0:y1, x0:x1].astype(np.float64), 0, 1) * flow * near
        # conservative diffusion: equal and opposite fluxes between wet neighbours
        for _ in range(2):
            cx_ = 0.12 * np.minimum(wb[:, :-1], wb[:, 1:])
            F = cx_ * (hb[:, :-1] - hb[:, 1:])
            hb[:, :-1] -= F
            hb[:, 1:] += F
            cy_ = 0.12 * np.minimum(wb[:-1], wb[1:])
            F = cy_ * (hb[:-1] - hb[1:])
            hb[:-1] -= F
            hb[1:] += F
        self.h[y0:y1, x0:x1] = hb.astype(np.float32)

    def _composite(self, idx, K, S, dopt, d, Rc):
        """Lay this step's films: samples that hit one pixel are combined into one film
        (pigment averaged by paint laid, optical thicknesses added) over the old colour."""
        lay = d > 1e-7
        if not lay.any():
            return
        il, wd = idx[lay], d[lay]
        ui, first, inv = np.unique(il, return_index=True, return_inverse=True)
        n = len(ui)
        Kp = np.zeros((n, 3))
        Sp = np.zeros((n, 3))
        np.add.at(Kp, inv, K[lay] * wd[:, None])
        np.add.at(Sp, inv, S[lay] * wd[:, None])
        den = np.bincount(inv, wd, minlength=n)[:, None]
        dsum = np.bincount(inv, dopt[lay], minlength=n)
        Rn, _ = km_over(Kp / den, Sp / den, dsum, Rc[lay][first])
        self.rgb.reshape(-1, 3)[ui] = np.clip(Rn, 0.0, 0.98).astype(np.float32)
        np.maximum.at(self.wet.reshape(-1), il, np.clip(wd / 0.02, 0, 1).astype(np.float32))

    def _release(self, amount, x, y, R=None):
        """Drop `amount` of paint at bristle positions, spread over a small blob (a lip or a
        ridge is a bead, not a spike). Positions off the canvas drop nothing (that paint
        went over the edge). The bead is wet paint of colour `R` (linear, one per position)."""
        amount = np.asarray(amount, np.float64)
        on = (x >= 0) & (x < self.W) & (y >= 0) & (y < self.H) & (amount > 0)
        if not on.any():
            return
        amount, x, y = amount[on], x[on], y[on]
        hf = self.h.reshape(-1)
        wf = self.wet.reshape(-1)
        rgbf = self.rgb.reshape(-1, 3)
        if R is not None:
            R = np.clip(np.asarray(R, np.float64)[on], 0.0, 0.98)
        for dx, dy, wgt in ((0, 0, 0.4), (1, 0, 0.15), (-1, 0, 0.15), (0, 1, 0.15), (0, -1, 0.15)):
            xi = np.clip(x + dx, 0, self.W - 1)
            yi = np.clip(y + dy, 0, self.H - 1)
            c = yi * self.W + xi
            a = amount * wgt
            if R is not None:
                f = np.clip(a / (hf[c] + a + 0.02), 0.0, 1.0)[:, None]
                rgbf[c] = (rgbf[c] * (1 - f) + R * f).astype(np.float32)
            np.add.at(hf, c, a.astype(np.float32))
            wf[c] = np.maximum(wf[c], np.clip(a / (hf[c] + 1e-6), 0.0, 1.0)).astype(np.float32)

    # ------------------------------------------------------------------ the knife
    def knife(self, path, color, *, width=30.0, amount=1.0, pressure=0.6, angle=None, churn=0.5,
              tilt=0.5, relief=1.0):
        """Spread paint with a palette knife along `path`. The blade fills the weave and older
        paint below its level and scrapes what stands above it, leaving flat planes with sharp
        edges, a ridge at each side and a lip at the end; where its load runs out it skips.
        `angle` (radians) holds the blade at a fixed angle; None keeps it square to the path.
        `color` may be None to scrape and drag what is there. `tilt` (-1..1) presses one edge
        of the blade harder, so the film wedges from thick to skipping across the pull.
        `relief` (0..2) scales the height of the laid film, not its colour.
        Returns dict(laid, scraped)."""
        for name, v in (("width", width), ("amount", amount), ("pressure", pressure), ("tilt", tilt),
                        ("churn", churn)):
            if not np.isfinite(v):
                raise ValueError(f"{name} must be finite")
        if width <= 0 or amount < 0 or not 0 <= pressure <= 1.5 or not 0 <= churn <= 1:
            raise ValueError("width must be positive, amount >= 0, pressure in 0..1.5, churn in 0..1")
        if angle is not None and not np.isfinite(angle):
            raise ValueError("angle must be finite or None")
        if not np.isfinite(relief) or not 0 <= relief <= 2:
            raise ValueError("relief must be in 0..2")
        H, W = self.H, self.W
        cx, cy, si, total = _resample(path, 0.05 * width)
        L = len(cx)
        hx, hy = np.gradient(cx), np.gradient(cy)
        n_ = np.hypot(hx, hy) + 1e-9
        hx, hy = hx / n_, hy / n_
        if angle is None:
            bx, by = -hy, hx
        else:
            bx, by = np.full(L, np.cos(angle)), np.full(L, np.sin(angle))
        Ns = max(int(np.ceil(width / 0.7)), 4)
        u = np.linspace(-1, 1, Ns)
        # a slightly flexible blade: the middle presses a little lower than the ends
        level0 = 0.5 * (1.0 - 0.6 * min(pressure, 1.2))
        bend = 0.03 * (1.0 - u ** 2) + 0.12 * float(np.clip(tilt, -1, 1)) * u
        V = np.full(Ns, amount * 0.22 * total) if color is not None else np.zeros(Ns)
        V = V * (1.0 - 0.15 * u ** 4)
        if color is not None:
            Kb, Sb = km.ks(srgb_to_lin(km.check_srgb(color)))
        else:
            Kb, Sb = km.ks(np.full(3, 0.5))
        K = np.tile(Kb, (Ns, 1))
        S = np.tile(Sb, (Ns, 1))
        rgbf = self.rgb.reshape(-1, 3)
        hf = self.h.reshape(-1)
        wetf = self.wet.reshape(-1)
        gf = self.grain.reshape(-1)
        side = np.abs(u) > 0.9
        laid = scraped = 0.0
        lastx = lasty = None                                    # the blade's current pixels
        attack = _ss((np.arange(L) + 1.0) / max(0.04 * L, 1.0))
        chunk = 3
        for i0_ in range(0, L, chunk):
            i1_ = min(i0_ + chunk, L)
            off = u[None, :] * 0.5 * width
            X = cx[i0_:i1_, None] + bx[i0_:i1_, None] * off
            Y = cy[i0_:i1_, None] + by[i0_:i1_, None] * off
            xi = np.rint(X).astype(np.int64)
            yi = np.rint(Y).astype(np.int64)
            ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
            lastx, lasty = xi[-1], yi[-1]                           # where the blade is now
            if not ok.any():
                continue
            ss, bb = np.nonzero(ok)
            idx = yi[ss, bb] * W + xi[ss, bb]
            idx, first = np.unique(idx, return_index=True)        # one sample per pixel
            ss, bb = ss[first], bb[first]
            lvl = level0 * attack[i0_ + ss] + bend[bb]
            hc = hf[idx].astype(np.float64)
            z = 0.15 * gf[idx] + hc                                 # weave top + paint
            wet = wetf[idx]
            # fill below the level from the blade, scrape above it into the blade
            avail = V[bb] / max(1, i1_ - i0_)
            fill = np.clip(lvl - z, 0.0, None)
            fill = np.minimum(fill, np.maximum(avail, 0.0) * 0.5)
            scr = np.minimum(np.clip(z - lvl, 0.0, None), hc * wet) * 0.85
            Rc = np.clip(rgbf[idx].astype(np.float64), 0.0, 0.98)
            Kc, Sc = km.ks(Rc)
            fsum = np.bincount(bb, fill, minlength=Ns)
            ssum = np.bincount(bb, scr, minlength=Ns)
            Kin = np.stack([np.bincount(bb, Kc[:, k] * scr, minlength=Ns) for k in range(3)], 1)
            Sin = np.stack([np.bincount(bb, Sc[:, k] * scr, minlength=Ns) for k in range(3)], 1)
            fr_ = (hc * wet / (hc * wet + fill + 1e-9) * churn)[:, None]
            Ke = K[bb] * (1 - fr_) + Kc * fr_
            Se = S[bb] * (1 - fr_) + Sc * fr_
            Rn, _ = km_over(Ke, Se, fill * HIDE, Rc)
            # scraped places show what is left under the blade: thinned toward the ground
            lay = fill > 1e-6
            rgbf[idx[lay]] = np.clip(Rn[lay], 0.0, 0.98).astype(np.float32)
            wetf[idx[lay]] = 1.0
            hf[idx] = (hc + fill * relief - scr).astype(np.float32)
            V1 = V - fsum
            tot = V1 + ssum
            nz = tot > 1e-12
            K[nz] = (K[nz] * V1[nz, None] + Kin[nz]) / tot[nz, None]
            S[nz] = (S[nz] * V1[nz, None] + Sin[nz]) / tot[nz, None]
            V = np.maximum(tot, 0.0)
            # paint pressed out at the sides of the blade
            out = np.where(side, V * 0.06, 0.0)
            V = V - out
            self._release(out, lastx, lasty, km.rgb(K, S))
            laid += float(fill.sum())
            scraped += float(scr.sum())
        # lip: a share of what is left is dropped at the end of the pull
        if lastx is not None:
            self._release(V * 0.5, lastx, lasty, km.rgb(K, S))
        self.n_strokes += 1
        return dict(laid=laid, scraped=scraped)

    # ------------------------------------------------------------------ glaze
    def glaze_layer(self, color, density, *, mask=None, soften=2.0, angle=0.0, streak=0.5, pool=0.6):
        """One transparent Kubelka-Munk film of an sRGB colour over the canvas (or `mask`, a
        boolean or 0..1 array, softened by `soften` px). `density` 1 is about the colour's
        masstone; 0.1 to 0.4 are veils. The glaze is brushed on: `streak` (0..1) leaves brush
        streaks at `angle` (radians), and `pool` (0..1) lets it collect in the weave and in
        the furrows of the paint. Glazes compose: each one is laid over the last."""
        if not np.isfinite(density) or density < 0 or not 0 <= streak <= 1 or not 0 <= pool <= 1:
            raise ValueError("density must be finite and >= 0; streak and pool in 0..1")
        if not np.isfinite(angle) or not np.isfinite(soften) or soften < 0:
            raise ValueError("angle must be finite and soften >= 0")
        K, _ = km.glaze_ks(km.check_srgb(color), 1.0)
        m = np.ones((self.H, self.W)) if mask is None else np.asarray(mask, dtype=np.float64)
        if m.shape != (self.H, self.W):
            raise ValueError("mask must match the canvas")
        if not np.isfinite(m).all():
            raise ValueError("mask must be finite")
        m = np.clip(m, 0.0, 1.0)
        if mask is not None and soften > 0:
            m = ndi.gaussian_filter(m, soften)
        f = np.ones((self.H, self.W))
        if streak > 0:
            D = int(np.ceil(np.hypot(self.H, self.W))) + 8
            n = ndi.gaussian_filter(self.rng.normal(size=(D, D)), (0.9, 22.0))
            n = ndi.rotate(n, -np.degrees(angle), reshape=False, order=1, mode="reflect")
            y0, x0 = (D - self.H) // 2, (D - self.W) // 2
            n = n[y0:y0 + self.H, x0:x0 + self.W]
            n = (n - n.mean()) / (n.std() + 1e-9)
            f = f * np.clip(1.0 + 0.45 * streak * n, 0.2, 2.0)
        if pool > 0:
            hs = ndi.gaussian_filter(self.h.astype(np.float64), 1.5) - self.h
            f = f * np.clip(1.0 + pool * (1.2 * (0.5 - self.grain) * np.exp(-self.h / 0.3) + 4.0 * hs), 0.3, 2.5)
        d = 0.1 * float(density) * m * f
        # a glaze absorbs on the way down and back up and scatters (almost) nothing back, so
        # it can only darken: the absorption-only limit of the KM layer (Beer-Lambert)
        self.rgb = (self.rgb.astype(np.float64) * km.glaze_transmit(K, d)).astype(np.float32)
        self.h += (0.02 * d).astype(np.float32)

    # ------------------------------------------------------------------ auto-paint
    def autopaint(self, target, *, mask=None, radii=(24, 12, 6, 3), threshold=0.06, impasto=0.6,
                  max_len=10, curvature=0.6, pickup=0.45, dry=0.0, seed=1, brushes=None, log=None,
                  highlights=None):
        """Paint an sRGB `target` (H, W, 3; float 0..1 or uint8) with Hertzmann's curved
        strokes, coarse to fine, using one loaded brush per radius. Each stroke reloads the
        brush with its colour without a full wipe and varies its load, width and pressure.
        `impasto` (0..1) thickens the lightest values only. Each stroke's relief follows the
        light: near flat below mid-value, rising into the lights (and wherever `highlights`, an
        optional (H, W) 0..1 mask, is set), and only the last, small passes carry full body.
        Returns the number of strokes."""
        from atelier.hands.brush.draw import plan_strokes
        tgt = np.asarray(target)
        if tgt.dtype == np.uint8:
            tgt = tgt.astype(np.float64) / 255.0
        tgt = np.asarray(tgt, np.float64)
        if tgt.shape != (self.H, self.W, 3) or not np.isfinite(tgt).all():
            raise ValueError("target must be finite (H, W, 3) matching the canvas")
        tgt = np.clip(tgt, 0.0, 1.0)
        radii = tuple(float(r) for r in radii)
        if not radii or any(not np.isfinite(r) or r <= 0 for r in radii):
            raise ValueError("radii must be positive")
        if brushes is not None and (len(brushes) != len(radii) or not all(isinstance(b, Brush) for b in brushes)):
            raise ValueError("brushes must be one Brush per radius")
        if mask is not None and np.shape(mask) != (self.H, self.W):
            raise ValueError("mask must match the canvas")
        if not 0 <= pickup <= 1 or not np.isfinite(threshold) or not 0 <= impasto <= 1:
            raise ValueError("pickup and impasto in 0..1, threshold finite")
        if not np.isfinite(dry) or not np.isfinite(curvature) or int(max_len) < 1:
            raise ValueError("dry and curvature must be finite, max_len >= 1")
        if log is not None and not callable(log):
            raise ValueError("log must be callable")
        hi = None
        if highlights is not None:
            hi = np.asarray(highlights, np.float64)
            if hi.shape != (self.H, self.W) or not np.isfinite(hi).all():
                raise ValueError("highlights must be a finite (H, W) array")
            hi = np.clip(hi, 0.0, 1.0)
        rng = np.random.default_rng(seed)
        nl = len(radii)
        n = 0
        for li, R in enumerate(radii):
            # compare against the canvas seen at the stroke's scale, not its texture
            canvas_srgb = lin_to_srgb(self.rgb.astype(np.float64))
            canvas_srgb = np.stack([ndi.gaussian_filter(canvas_srgb[..., k], 0.5 * R) for k in range(3)], -1)
            strokes = plan_strokes(tgt, R, canvas_srgb if li else None, threshold=threshold,
                                   mask=mask, max_len=max_len, curvature=curvature, rng=rng)
            br = brushes[li] if brushes is not None else Brush(2.0 * R, shape="filbert" if R > 4 else "round",
                                                                seed=int(rng.integers(1 << 30)))
            first = li == 0
            # coarse passes stay thin; body is built in the last, small passes
            body = 0.15 + 0.85 * ((li / (nl - 1)) ** 2 if nl > 1 else 1.0)
            for k in rng.permutation(len(strokes)):
                st = strokes[k]
                col = np.asarray(st.color, np.float64)
                lum = float(0.3 * col[0] + 0.59 * col[1] + 0.11 * col[2])
                # the lights are laid thick, the rest thin; a lean first layer
                light = impasto * 2.5 * max(lum - 0.62, 0.0) / 0.38
                small = float(np.clip(R / 10.0, 0.35, 1.0))     # small brushes carry thin paint
                amount = rng.uniform(0.5, 0.8) * (0.6 * small + light)
                # a painter wipes the brush harder when the colour changes a lot
                old = br.color()
                dc = 1.0 if old is None else float(np.abs(np.asarray(old) - col).sum())
                br.load(col, amount, clean=float(np.clip(0.45 + 2.0 * dc, 0.45, 0.97)))
                lit = float(_ss((lum - 0.45) / 0.4))          # thin below mid-value, up into the lights
                if hi is not None:
                    x0, y0 = st.path[0]
                    lit = max(lit, float(hi[min(max(int(round(y0)), 0), self.H - 1),
                                            min(max(int(round(x0)), 0), self.W - 1)]))
                relief = body * (0.08 + 0.92 * lit) * (1.0 + 0.6 * impasto * lit)
                p0 = rng.uniform(0.65, 1.0)
                pres = [p0 * 0.8, p0, p0 * rng.uniform(0.5, 0.9)]
                self.drag(br, st.path, pressure=pres, width=rng.uniform(0.75, 1.05), pickup=pickup,
                          reach=rng.uniform(4.0, 8.0), dry=dry, drag=0.2, thin=0.5 if first else 0.0,
                          ridge=0.6 * small if light == 0 else 0.8, relief=float(min(relief, 2.0)))
                n += 1
            if log is not None:
                log(f"radius {R}: {len(strokes)} strokes")
        return n

    # ------------------------------------------------------------------ render
    def render_raking(self, *, azimuth=135.0, elevation=25.0, relief=1.0, gloss=0.05, weave_show=0.4):
        """Light the paint height from a low angle and return uint8 sRGB. `azimuth` is where
        the light comes from (degrees, 0 = right, 90 = top); `elevation` its height above the
        canvas, between 1 and 90. The weave shows through where the paint is thin."""
        if not 1.0 <= elevation <= 90.0 or not np.isfinite(azimuth):
            raise ValueError("elevation must be in 1..90 degrees and azimuth finite")
        el, az = np.radians(elevation), np.radians(azimuth)
        l = np.array([np.cos(el) * np.cos(az), -np.cos(el) * np.sin(az), np.sin(el)])
        hs = ndi.gaussian_filter(self.h.astype(np.float64), 0.6)
        Z = relief * 4.0 * hs + weave_show * 0.9 * self.grain * np.exp(-hs / 0.15)
        gy, gx = np.gradient(Z)
        inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
        nx, ny, nz = -gx * inv, -gy * inv, inv
        lam = nx * l[0] + ny * l[1] + nz * l[2]
        shade = np.clip(0.55 + 0.45 * lam / l[2], 0.3, 1.8)
        hv = l + np.array([0, 0, 1.0])
        hv /= np.linalg.norm(hv)
        spec = np.clip(nx * hv[0] + ny * hv[1] + nz * hv[2], 0, 1) ** 30
        spec = np.clip(spec - hv[2] ** 30, 0, 1) * np.clip(hs / 0.25, 0, 1)
        out = self.rgb.astype(np.float64) * shade[..., None] + (gloss * spec)[..., None]
        return (lin_to_srgb(out) * 255 + 0.5).astype(np.uint8)

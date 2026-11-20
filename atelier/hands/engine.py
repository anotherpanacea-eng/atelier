"""
engine.py -- a small oil-paint engine (pure numpy / scipy / Pillow).

Model
-----
Canvas   per-pixel state: `rgb` (linear reflectance of the paint film as seen from above),
         `h` (paint thickness), `wet` (0..1), and a fixed linen `grain` height field.
Brush    a stroke is a strip of bristle "lanes" swept along a path. Every lane carries its
         own load, stiffness (pressure response) and start/end lag (drag). Load is used up
         along the stroke; a starved lane only touches the tops of the weave (dry-brush).
Paint    lanes pick up wet paint from the canvas and carry it (wet-into-wet). Each lane has
         a fast-fouling tip and a slow reservoir, so under-colour is dragged in streaks. A
         brush can be double-loaded with two colours (broken colour in one mark). Mixing in
         the brush is done in a two-constant Kubelka-Munk-like space (K and S per channel),
         not by RGB averaging. Laying paint *over* paint is optical coverage.
         The over-painting is a Kubelka-Munk film whose reflectance and
         transmittance depend on its thickness (km_over), and wet paint has volume that
         the brush moves: pushed along, squeezed to the edges, left as a lip, or taken up.
         The bristle tips lag the handle (drag), a flat can be held at an angle (hold),
         and pressed bristles part into clumps (splay).
Impasto  `h` is lit by a directional light at render time (ridges, bristle furrows, weave).

Unity   one painter, one set of brushes: `min_brush` is the smallest brush on the table
         (every stroke is at least that wide unless it is the rigger, fine=True), and
         `marks(name, budget)` gives an object a fixed number of strokes, so a small thing
         gets fewer marks, not finer ones.

All geometry is in pixels. Colours passed to the API are sRGB triples in 0..1.

Public API
----------
Canvas(width, height, ground=..., seed=..., weave=...)
    .stroke(path, width, color, load, pressure, ...)   one brush stroke
    .fill(mask, color, width, angle, ...)              cover a region with many strokes
    .tone_ground(color)       thin scrubbed imprimatura
    .block_in(mask, color, width, angle)               thin, big-brush lay-in
    .scumble(mask, color, width, angle)                starved, light-pressure dry-brush
    .soften(mask, color, width, angle)                 near-empty brush that blends wet paint
    .veil(mask, color, width, angle)                   thin semi-opaque haze (glow, halo)
    .glaze(mask, color, width, angle, strength)        transparent subtractive film
    .glow(mask, color, width, angle, strength)         light in the air: lifts, never covers
    .found(path, width, color, pieces)                 one long edge in a few broken strokes
    .refine(mask, source, widths, angle)               big brushes to small, only where still wrong
    .relax(amount)            wet paint settles (sharp furrows round off)
    .marks(name, budget)      context manager: a mark budget for one object
    .dab(x, y, width, color)                           one short loaded touch
    .dry(amount)              let the surface set a little
    .render() / .save(path)   lit image
mix(colors, weights)          pigment-like mix of sRGB colours
"""
import time
from contextlib import contextmanager
import numpy as np
from scipy import ndimage as ndi
from scipy.signal import lfilter
from PIL import Image

DS = 0.75  # strip sampling step in px (along and across the stroke)
KM_D = 10.0  # optical density of one unit of paint thickness (Kubelka-Munk S*d scale)
XFER = 0.1   # IMPaSTo Algorithm 1: fraction of the paint difference moved per step
BOW = 0.35   # share of the wet paint a brush displaces that it pushes along rather than takes up
CARRY = 0.22 # most wet paint a bristle lane can push ahead of itself (thickness units)


# ----------------------------------------------------------------------------- colour
def srgb_to_lin(c):
    c = np.asarray(c, dtype=np.float64)
    return np.where(c <= 0.04045, c / 12.92, ((np.clip(c, 0, None) + 0.055) / 1.055) ** 2.4)


def lin_to_srgb(c):
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


def _to_KS(R):
    """Reflectance -> (K, S). Light pigments scatter more (white-laden), darks barely."""
    R = np.clip(R, 0.003, 0.997)
    S = 0.05 + R
    K = S * (1.0 - R) ** 2 / (2.0 * R)
    return K, S


def _from_KS(K, S):
    q = K / S
    return 1.0 + q - np.sqrt(q * q + 2.0 * q)


def mix(colors, weights=None):
    """Pigment-like mix of sRGB colours (Kubelka-Munk-ish). Returns an sRGB triple."""
    cols = srgb_to_lin(np.asarray(colors, dtype=np.float64))
    w = np.ones(len(cols)) if weights is None else np.asarray(weights, dtype=np.float64)
    w = w / w.sum()
    K, S = _to_KS(cols)
    return tuple(lin_to_srgb(_from_KS((K * w[:, None]).sum(0), (S * w[:, None]).sum(0))))


def km_over(K, S, d, Rprev):
    """A paint film of thickness d (absorption K, scattering S per channel) laid over a
    surface of reflectance Rprev. Returns (reflectance of the whole, transmittance of the
    film). Kubelka-Munk, as in IMPaSTo (Baxter et al. 2004) eqs. 7-10:
        a = 1 + K/S,  b = sqrt(a^2 - 1)
        R = sinh(bSd) / (a sinh(bSd) + b cosh(bSd)),   T = b / (a sinh(bSd) + b cosh(bSd))
        Rtot = R + T^2 Rprev / (1 - R Rprev)"""
    a = 1.0 + K / S
    b = np.sqrt(a * a - 1.0)
    x = np.clip(b * S * (KM_D * np.asarray(d))[..., None], 0.0, 40.0)
    th = np.tanh(x)
    den = a * th + b
    R = th / den
    T = b / (np.cosh(x) * den)
    return R + T * T * Rprev / (1.0 - R * Rprev), T


# ----------------------------------------------------------------------------- noise
def _snoise(n, sigma, rng):
    """1-D smooth noise, roughly unit variance."""
    v = rng.normal(size=n)
    if sigma > 0.3 and n > 2:
        v = ndi.gaussian_filter1d(v, min(sigma, n / 4.0), mode="wrap")
        v = (v - v.mean()) / (v.std() + 1e-9)
    return v


def smooth_field(h, w, sigma, rng):
    """2-D smooth noise field, unit variance (useful to painting scripts)."""
    f = max(1, int(sigma // 4))
    hh, ww = h // f + 2, w // f + 2
    v = ndi.gaussian_filter(rng.normal(size=(hh, ww)), sigma / f, mode="reflect")
    v = ndi.zoom(v, f, order=1)[:h, :w]
    return (v - v.mean()) / (v.std() + 1e-9)


def linen(H, W, period, rng):
    """Plain-weave linen height field in 0..1 with irregular threads and slubs."""
    y = np.arange(H, dtype=np.float64)[:, None]
    x = np.arange(W, dtype=np.float64)[None, :]
    # threads wander a little
    xw = x + 0.35 * period * _snoise(H, period * 5, rng)[:, None]
    yw = y + 0.35 * period * _snoise(W, period * 5, rng)[None, :]
    # plain weave: cells alternate warp-over / weft-over; each cell shows a short rounded
    # length of the thread that is on top
    a = np.cos(np.pi * xw / period)
    b = np.cos(np.pi * yw / period)
    aa, ab = np.abs(a), np.abs(b)
    weave = np.where(a * b > 0, ab ** 0.7 * (0.55 + 0.45 * aa), aa ** 0.7 * (0.55 + 0.45 * ab))
    # uneven thread thickness, the odd slub
    col = 1.0 + 0.30 * _snoise(W, period * 0.5, rng)[None, :]
    row = 1.0 + 0.30 * _snoise(H, period * 0.5, rng)[:, None]
    slub = np.clip(_snoise(H, period * 0.7, rng) - 1.8, 0, None)[:, None] * \
        np.clip(smooth_field(H, W, period * 8, rng), 0, None)
    g = weave * col * row + 0.6 * slub
    g += 0.10 * ndi.gaussian_filter(rng.normal(size=(H, W)), 0.7)
    g = ndi.gaussian_filter(g, 0.6)
    lo, hi = np.percentile(g, [1, 99])
    return np.clip((g - lo) / (hi - lo), 0, 1).astype(np.float32)


def _ss(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


# ----------------------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, width, height, ground=(0.80, 0.76, 0.66), seed=1, weave=4.5, min_brush=0.0):
        self.W, self.H = int(width), int(height)
        self.min_brush = float(min_brush)      # px; the smallest brush she owns, bar the rigger
        self.budgets = {}                      # name -> dict(budget, used, refused)
        self._obj = None
        self.rng = np.random.default_rng(seed)
        self.grain = linen(self.H, self.W, weave, self.rng)
        g = srgb_to_lin(ground)
        self.rgb = (g[None, None, :] * (0.80 + 0.35 * self.grain[..., None])).astype(np.float32)
        self.h = np.zeros((self.H, self.W), np.float32)
        self.wet = np.zeros((self.H, self.W), np.float32)
        self.n_strokes = 0
        self.t0 = time.time()
        # how a loaded brush meets thick wet paint (see stroke): 0 and 30 = engine 09's
        # behaviour (pixel by pixel, a hard switch), kept as the default so older paintings
        # render as before; photopaint sets them from the profile (surface.press_*)
        self.press_smooth = 0.0
        self.press_gate = 30.0

    # ------------------------------------------------------------------ one stroke
    def stroke(self, path, width, color, load=1.0, pressure=1.0, *, reach=8.0, pickup=0.5,
               thin=0.0, glaze=0.0, dryness=0.0, tooth=1.0, shape="flat", smooth=None,
               wobble=1.0, ridge=0.5, taper=(0.5, 0.9), ragged=1.0, tip=0.4, streak=0.8,
               color2=None, mix2=0.5, fine=False, lift=0.0, drag=0.0, hold=None, splay=0.5,
               transport=1.0):
        """Drag a loaded bristle brush along `path`.

        path      (N,2) x,y points in px
        width     brush width in px; a sequence is interpolated along the path, so a mark
                  can swell and thin (the widest value sets the brush size)
        color     sRGB triple of the paint on the brush
        color2    optional second colour: the brush is double-loaded, unevenly, clump by
                  clump (broken colour inside one mark); mix2 = its average share
        tip       length (in brush widths) over which the bristle tips foul with the wet
                  paint they cross; small = the mark is contaminated quickly
        streak    lane-to-lane variation of that pickup (dragged streaks of under-colour)
        load      how much paint the brush carries (1 = well loaded, 0.2 = nearly dry)
        pressure  scalar, or a sequence interpolated along the path (0..~1.2)
        reach     distance (in brush widths) over which the load falls to ~1/e
        pickup    0..1 how readily bristles take up wet paint from the canvas
        thin      0..1 medium added: thinner, more transparent film
        glaze     >0: transparent subtractive film of this strength instead of body paint
        dryness   raises the contact threshold (more broken, drier mark)
        tooth     how strongly the linen grain breaks a starved stroke
        shape     'flat' | 'filbert' | 'round'
        smooth    path smoothing in px (default 0.3*width)
        ridge     strength of the paint ridge pushed to the stroke's edges
        taper     (attack, release) lengths in brush widths
        fine      True = the rigger: exempt from the canvas's minimum brush size
        lift      >0: no body at all; the mark only lifts what is under it toward `color`
                  (a thin scumble of light), with this strength. An (H,W) array gives the
                  strength at every point of the canvas, so light can fall off smoothly
                  under the marks instead of stepping from one mark to the next
        drag      bristle lag in brush widths: the tips trail the handle (they are dragged,
                  not steered), so corners are cut and the footprint swings round late; where
                  the handle turns back on the trailing bristles they are pushed, not pulled,
                  and catch in the tooth (anisotropic friction)
        hold      None = the hand turns the brush to follow the stroke. An angle (radians) =
                  the ferrule of a flat is held at that angle on the canvas, so the mark is
                  broad across it and thin along it (it swells and thins as the path turns)
        splay     tip spreading: under pressure the bristles part into a few clumps that
                  wander and open gaps between them (0 = a solid, even footprint)
        transport 0..1 how much wet paint the brush moves: it is pushed along under the
                  brush, squeezed out sideways where the pressure falls (ridges at the edges)
                  and left as a lip where the brush lifts; a brush carrying less paint than
                  it presses into takes paint up instead of laying it down
        """
        rng = self.rng
        W, H = self.W, self.H
        if self._obj is not None:
            b = self.budgets[self._obj]
            if b["used"] >= b["budget"]:
                b["refused"] += 1
                return
            b["used"] += 1
        wa = np.atleast_1d(np.asarray(width, dtype=np.float64))
        if self.min_brush > 0 and not fine:
            # the brush cannot be smaller than the smallest one on the table; a swelling
            # mark may thin toward its ends, but only to the corner of that brush
            if wa.max() < self.min_brush:
                wa = wa * (self.min_brush / wa.max())
            wa = np.maximum(wa, 0.4 * self.min_brush)
        width = float(wa.max())
        pts = np.asarray(path, dtype=np.float64).reshape(-1, 2)
        if len(pts) < 2:
            pts = np.vstack([pts, pts + [0.6, 0.0]])
        seg = np.hypot(np.diff(pts[:, 0]), np.diff(pts[:, 1]))
        s = np.concatenate([[0.0], np.cumsum(seg)])
        total = s[-1]
        if total < 0.75:
            pts = np.vstack([pts[0], pts[0] + [0.8, 0.0]])
            s = np.array([0.0, 0.8])
            total = 0.8
        L = max(int(total / DS) + 1, 3)
        si = np.linspace(0, total, L)
        cx = np.interp(si, s, pts[:, 0])
        cy = np.interp(si, s, pts[:, 1])
        sg = (0.3 * width if smooth is None else smooth) / DS
        if sg > 0.5 and L > 6:
            sg = min(sg, L / 6.0)
            cx = ndi.gaussian_filter1d(cx, sg, mode="nearest")
            cy = ndi.gaussian_filter1d(cy, sg, mode="nearest")
        # the handle's direction of travel
        hx_, hy_ = np.gradient(cx), np.gradient(cy)
        nrm = np.hypot(hx_, hy_) + 1e-9
        hx_ /= nrm
        hy_ /= nrm
        push = 0.0
        if drag > 0 and L > 6:
            # bristle lag (Baxter & Lin brush model: the tips are held back by friction and
            # follow the handle late). The footprint is where the tips are.
            a_ = 1.0 - np.exp(-DS / max(drag * width, 1e-3))
            hcx, hcy = cx, cy
            cx = lfilter([a_], [1.0, a_ - 1.0], hcx - hcx[0]) + hcx[0]
            cy = lfilter([a_], [1.0, a_ - 1.0], hcy - hcy[0]) + hcy[0]
            bx_, by_ = hcx - cx, hcy - cy                  # tip -> handle: the bristle direction
            bn = np.hypot(bx_, by_)
            far = bn > 0.75
            tx = np.where(far, bx_ / (bn + 1e-9), hx_)
            ty = np.where(far, by_ / (bn + 1e-9), hy_)
            # pushed against the lie of the bristles (anisotropic friction, their eq. 13-14)
            push = np.clip(-(tx * hx_ + ty * hy_), 0.0, 1.0) ** 2
        else:
            tx, ty = hx_, hy_
        nx, ny = -ty, tx
        shear = None
        if hold is not None:
            # a flat held at a fixed angle: broad across the ferrule, thin along it
            fx_, fy_ = np.cos(hold), np.sin(hold)
            cr = fx_ * nx + fy_ * ny
            shear = (fx_ * tx + fy_ * ty) * np.tanh(cr / 0.2)
            wide = np.sqrt(cr * cr + 0.05)

        Wb = max(int(np.ceil(width / DS)), 1)
        u = (np.arange(Wb) + 0.5) / Wb - 0.5
        au = np.abs(2 * u)

        # --- pressure along the stroke, and per-lane lag (drag) at start and end
        pa = np.atleast_1d(np.asarray(pressure, dtype=np.float64))
        pr = np.full(L, pa[0]) if len(pa) == 1 else np.interp(
            np.linspace(0, 1, L), np.linspace(0, 1, len(pa)), pa)
        attack = max(min(taper[0] * width / DS, 0.35 * L), 1.0)
        release = max(min(taper[1] * width / DS, 0.45 * L), 1.0)
        I = np.arange(L, dtype=np.float64)[:, None]
        lagscale = min(0.35 * width / DS, 0.25 * L) * ragged
        lag = rng.random(Wb) * lagscale
        lead = rng.random(Wb) * lagscale * 1.5
        if shape == "flat":
            prof = 1.0 - 0.45 * au ** 6
        elif shape == "filbert":
            prof = 1.0 - 0.6 * au ** 3
            lag = lag + au ** 2 * 0.35 * width / DS
            lead = lead + au ** 2 * 0.35 * width / DS
        else:  # round
            prof = np.sqrt(np.clip(1.0 - au ** 2, 0, 1)) ** 0.6
            lag = lag * 0.3 + (1 - np.sqrt(np.clip(1 - au ** 2, 0, 1))) * 0.5 * width / DS
            lead = lead * 0.3 + (1 - np.sqrt(np.clip(1 - au ** 2, 0, 1))) * 0.5 * width / DS
        stiff = np.clip(1.0 + 0.15 * rng.normal(size=Wb), 0.6, 1.4)
        env = _ss((I - lag[None, :] + 1.0) / attack) * _ss((L - I - lead[None, :]) / release)
        P = pr[:, None] * prof[None, :] * stiff[None, :] * env

        # --- lane positions: splay with pressure, hand wobble
        envc = _ss((I[:, 0] + 1.0) / attack) * _ss((L - I[:, 0]) / release)
        spread = 0.6 + 0.4 * np.sqrt(np.clip(pr * envc, 0, 1.3))
        wob = _snoise(L, 1.5 * max(width, 4) / DS, rng) * 0.035 * width * wobble if L > 8 else 0.0
        if len(wa) > 1:
            spread = spread * np.interp(np.linspace(0, 1, L), np.linspace(0, 1, len(wa)), wa) / width
        if shear is not None:
            spread = spread * wide
        off = u[None, :] * width * spread[:, None] + (wob[:, None] if L > 8 else 0.0)
        gap = 0.0
        if splay > 0 and Wb > 10 and L > 8:
            # tip spreading (Baxter & Lin, bristle strips): a few spines move on their own
            # and the bristles between them are interpolated; pressed, the clumps part
            nsp = int(np.clip(Wb // 7, 3, 9))
            spn = np.stack([_snoise(L, 2.5 * width / DS, rng) for _ in range(nsp)], 1)
            lp = np.linspace(0, nsp - 1, Wb)
            k0 = np.minimum(lp.astype(int), nsp - 2)
            fk = lp - k0
            dev = spn[:, k0] * (1 - fk) + spn[:, k0 + 1] * fk
            off = off + dev * (0.055 * splay * width * np.sqrt(np.clip(pr * envc, 0, 1.3)))[:, None]
            stretch = np.gradient(off, axis=1) / (width * spread[:, None] / Wb + 1e-9)
            gap = np.clip(stretch - 1.3, 0.0, 1.5)
        X = cx[:, None] + nx[:, None] * off
        Y = cy[:, None] + ny[:, None] * off
        if shear is not None:
            so = off / wide[:, None] * shear[:, None]
            X = X + tx[:, None] * so
            Y = Y + ty[:, None] * so
        xi = np.rint(X).astype(np.int64)
        yi = np.rint(Y).astype(np.int64)
        inb = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
        if not inb.any():
            return
        P = P * inb
        idx = np.clip(yi, 0, H - 1) * W + np.clip(xi, 0, W - 1)

        rgbf = self.rgb.reshape(-1, 3)
        hf = self.h.reshape(-1)
        wf_ = self.wet.reshape(-1)
        Rc = rgbf[idx].astype(np.float64)
        hc = hf[idx].astype(np.float64)
        wc = wf_[idx].astype(np.float64)
        gc = self.grain.reshape(-1)[idx].astype(np.float64)
        wetfrac = wc * np.clip(hc / 0.25, 0, 1)
        G = (gc - 0.5) * np.exp(-hc / 0.7) * 1.6 * tooth      # tooth left after paint fills it
        if np.ndim(push):
            G = G * (1.0 + 2.0 * push[:, None])                # pushed bristles catch in the weave

        # --- contact noise: streaky along the stroke
        nc = L // 8 + 2
        coarse = rng.normal(size=(nc, Wb))
        if Wb > 2:
            coarse = ndi.gaussian_filter1d(coarse, 0.8, axis=1, mode="nearest") * 1.6
        fi = I[:, 0] / 8.0
        i0 = fi.astype(np.int64)
        fr = (fi - i0)[:, None]
        N = (coarse[i0] * (1 - fr) + coarse[i0 + 1] * fr) * 0.35
        Cbase = G + N + 0.9 * P - 0.95 - dryness - 0.8 * gap

        # --- bristle lanes: clumped load, a few gaps
        n1 = rng.normal(size=Wb)
        n3 = _snoise(Wb, 2.0, rng) if Wb > 4 else n1
        n8 = _snoise(Wb, 6.0, rng) if Wb > 12 else n3
        # (a brush whose bristles do not part, splay=0, carries its paint evenly: no gaps)
        unev = 0.3 + 0.7 * min(splay / 0.5, 1.0)
        lane = np.clip(1.0 + 0.35 * unev * (0.5 * n8 + 0.35 * n3 + 0.15 * n1), 0.15, 1.8)
        if Wb > 6 and splay >= 0.1:
            lane = np.where(n3 < -1.7, lane * 0.2, lane)
        ld = load * lane * (1.0 - 0.5 * unev * au ** 4)
        K0, S0 = _to_KS(srgb_to_lin(color))
        K0 = np.tile(K0, (Wb, 1))
        S0 = np.tile(S0, (Wb, 1))
        if color2 is not None:
            # double-loaded brush: clumps of bristles carry more of one colour or the other
            K2, S2 = _to_KS(srgb_to_lin(color2))
            f2 = np.clip(mix2 + 0.55 * n8 + 0.25 * n3, 0.0, 1.0)[:, None]
            K0 = K0 * (1 - f2) + K2 * f2
            S0 = S0 * (1 - f2) + S2 * f2
        KcK, KcS = _to_KS(Rc)
        # two compartments per bristle lane: the TIP touches the canvas, fouls quickly with
        # whatever wet paint it crosses and is what gets deposited; the RESERVOIR (the belly
        # of the brush) keeps feeding the tip and is itself dirtied only slowly.
        tK, tS = K0.copy(), S0.copy()
        rK, rS = K0.copy(), S0.copy()
        Tm = np.zeros((L, Wb))
        KK = np.empty((L, Wb, 3))
        SS = np.empty((L, Wb, 3))
        weff = max(width, 3.0)
        consume = DS / (reach * max(width, 6.0))
        nl = rng.normal(size=Wb)
        nl3 = _snoise(Wb, 1.5, rng) if Wb > 4 else nl
        lanepick = pickup * np.clip(1.0 + streak * (0.65 * nl3 + 0.35 * nl), 0.05, 3.0)
        mk = lanepick[None, :] * (DS / (max(tip, 0.05) * weff)) * P * wetfrac
        rk = DS / (0.6 * weff)
        Pm = P ** 0.6
        Ps = 1.5 * np.sqrt(P)
        # paint volume transport (IMPaSTo 4.1-4.2). The wet paint under the brush moves at
        # about half the brush's speed, so some of it rides along (`carry`); it is squeezed
        # across the lanes down the pressure gradient (v = -c grad p, CFL-clamped, moved by
        # conservative upwind fluxes), and it is let go where the pressure falls. Transfer
        # between brush and canvas is one-way per lane and per step (their Algorithm 1).
        body = not (np.ndim(lift) == 2 or lift > 0 or glaze > 0)
        hw = hc * wetfrac if body else np.zeros_like(hc)      # wet paint the brush can move
        if body and self.press_smooth > 0 and L > 4 and Wb > 2:
            # the brush presses on an area, not on one pixel: what it meets is the wet paint
            # averaged over a bristle clump. (Read pixel by pixel, the furrows of thick paint
            # switched the laying-down on and off and left a dark mark over wet light paint
            # as a scatter of specks: round 11.)
            hw = ndi.gaussian_filter(hw, self.press_smooth / DS, mode="nearest")
        adv = 0.5 * pickup * transport
        if Wb > 2:
            vv = np.clip(-(0.6 + 1.2 * ridge) * np.gradient(P, axis=1) * Wb * 0.5, -0.9, 0.9)
        else:
            vv = np.zeros_like(P)
        vpos, vneg = np.clip(vv, 0, None), np.clip(-vv, 0, None)
        rel = 0.04 + 0.2 * (1.0 - np.clip(P, 0, 1)) ** 2
        carry = np.zeros(Wb)
        TK = np.zeros((L, Wb))
        DP = np.zeros((L, Wb))
        for i in range(L):
            c = (ld * Ps[i] + Cbase[i]) * 2.5
            np.clip(c, 0.0, 1.0, out=c)
            t = c * ld * Pm[i]
            if adv > 0:
                aw = hw[i]
                ac = 0.5 * aw * Pm[i]                 # the wet paint the brush presses into
                dif = ld - ac
                t = t * np.clip(dif * self.press_gate, 0.0, 1.0)  # no laying down where the canvas has more
                up = XFER * np.clip(-dif, 0.0, None) * c
                ld = ld + up
                # (the brush can only push so much: a bow wave of about `CARRY` at most)
                take = (np.minimum(adv * Pm[i] * c, 0.6) * aw - up) * (1.0 - carry / CARRY)
                np.clip(take, 0.0, None, out=take)
                carry += BOW * take               # (the rest goes up into the belly of the brush)
                fr = carry * vpos[i]
                fl = carry * vneg[i]
                carry -= fr + fl
                carry[1:] += fr[:-1]
                carry[:-1] += fl[1:]
                carry[-1] += fr[-1]
                carry[0] += fl[0]
                dep = carry * rel[i]
                carry -= dep
                TK[i] = take + up
                DP[i] = dep
            Tm[i] = t
            KK[i] = tK
            SS[i] = tS
            m = np.minimum(mk[i] * c, 0.7)[:, None]
            r = np.minimum(np.clip(ld, 0, None) * rk, 0.7)[:, None]
            tK += (KcK[i] - tK) * m
            tS += (KcS[i] - tS) * m
            f = 0.12 * m
            rK += (tK - rK) * f
            rS += (tS - rS) * f
            tK += (rK - tK) * r
            tS += (rS - tS) * r
            ld = ld - t * consume
        DP[L - 1] += carry                            # the lip where the brush leaves the canvas
        Tm *= (P > 0)
        moved = (TK > 1e-5) | (DP > 1e-5)

        sel = Tm > 1e-4
        if body:
            sel = sel | moved
        if not sel.any():
            return
        if np.ndim(lift) == 2 or lift > 0:
            # rubbed on, not brushed: the film is even across the brush, no bristle streaks
            if Wb > 4:
                Tm = ndi.gaussian_filter1d(Tm, Wb / 5.0, axis=1, mode="nearest")
                Tm = ndi.gaussian_filter1d(Tm, min(Wb / 5.0, L / 6.0), axis=0, mode="nearest")
                sel = Tm > 1e-4
            Tr = srgb_to_lin(color)
            lf = lift.reshape(-1)[idx] if np.ndim(lift) == 2 else lift
            a = np.clip(Tm * lf, 0.0, 1.0)[..., None]
            Rn = Rc + (1.0 - Rc) * Tr[None, None, :] * a
            hn = hc + 0.01 * Tm
            wn = wc
        elif glaze > 0:
            Tr = np.clip(srgb_to_lin(color), 0.02, 1.0)
            Rn = Rc * Tr[None, None, :] ** (Tm * glaze)[..., None]
            hn = hc + 0.02 * Tm
            wn = np.maximum(wc, 0.5 * np.clip(Tm, 0, 1))
        else:
            # Kubelka-Munk film over what is already there (IMPaSTo eqs. 7-10): the layer's
            # own reflectance R and transmittance T depend on its thickness, so a thin film
            # of a dark is a glaze, a thin film of a light is a scumble, and only thick
            # paint hides. Medium (`thin`) dilutes the pigment as well as the film.
            thick = Tm * (1.0 - 0.6 * thin)
            Rn, Tf = km_over(KK, SS, thick / (1.0 + 8.0 * thin), Rc)
            cov = 1.0 - Tf.mean(-1)
            streak = 1.0 + 0.35 * n1
            edge = np.exp(-((np.abs(u) - 0.46) / 0.05) ** 2) if Wb > 5 else np.zeros(Wb)
            hn = np.clip(hc - TK, 0.0, None) + DP + thick * streak[None, :] * 0.5 / (1.0 + 0.7 * hc) \
                + ridge * edge[None, :] * 0.35 * thick
            wn = np.maximum(wc, cov)
        ii = idx[sel]
        rgbf[ii] = Rn[sel]
        hf[ii] = hn[sel]
        wf_[ii] = wn[sel]
        self.n_strokes += 1

    # ------------------------------------------------------------------ region helpers
    def _field(self, f, x, y):
        if callable(f):
            return np.asarray(f(x, y), dtype=np.float64)
        if isinstance(f, np.ndarray) and f.ndim == 2:
            xi = np.clip(np.rint(x).astype(int), 0, self.W - 1)
            yi = np.clip(np.rint(y).astype(int), 0, self.H - 1)
            return f[yi, xi].astype(np.float64)
        return np.full(len(x), float(f))

    def _color(self, c, x, y):
        if callable(c):
            return np.asarray(c(x, y), dtype=np.float64).reshape(len(x), 3)
        c = np.asarray(c, dtype=np.float64)
        if c.ndim == 3:
            xi = np.clip(np.rint(x).astype(int), 0, self.W - 1)
            yi = np.clip(np.rint(y).astype(int), 0, self.H - 1)
            return c[yi, xi]
        return np.tile(c, (len(x), 1))

    def plan(self, mask, width, angle=0.0, *, length=(3.0, 6.0), density=1.0,
             angle_jitter=0.12, curl=0.25, overshoot=0.4, min_length=1.0):
        """Plan stroke paths that cover `mask` following an angle field.
        Returns (paths, seed_x, seed_y). The mask only says where strokes may go;
        the marks themselves are made by .stroke()."""
        rng = self.rng
        H, W = self.H, self.W
        if mask is None:
            y0, y1, x0, x1 = 0, H, 0, W
        else:
            ys = np.nonzero(mask.any(1))[0]
            xs = np.nonzero(mask.any(0))[0]
            if len(ys) == 0:
                return [], np.zeros(0), np.zeros(0)
            y0, y1, x0, x1 = ys[0], ys[-1] + 1, xs[0], xs[-1] + 1
        lmean = 0.5 * (length[0] + length[1]) * width
        cell = np.sqrt(0.6 * width * 0.75 * lmean / density)
        # a mass that reaches the edge of the canvas is painted off the edge: strokes may
        # start and end beyond it, so the border is covered like everywhere else
        x0, y0 = (x0 - cell if x0 <= 0 else x0), (y0 - cell if y0 <= 0 else y0)
        x1, y1 = (x1 + cell if x1 >= W else x1), (y1 + cell if y1 >= H else y1)
        gx = np.arange(x0 + 0.5 * cell * rng.random(), x1 + cell, cell)
        gy = np.arange(y0 + 0.5 * cell * rng.random(), y1 + cell, cell)
        SX, SY = np.meshgrid(gx, gy)
        sx = (SX + (rng.random(SX.shape) - 0.5) * cell).ravel()
        sy = (SY + (rng.random(SY.shape) - 0.5) * cell).ravel()

        def inside(px, py):
            if mask is None:
                return (px > -width) & (px < W + width) & (py > -width) & (py < H + width)
            xi = np.rint(px).astype(int)
            yi = np.rint(py).astype(int)
            ok = (px > -1.5 * width) & (px < W + 1.5 * width) & (py > -1.5 * width) & (py < H + 1.5 * width)
            return ok & mask[np.clip(yi, 0, H - 1), np.clip(xi, 0, W - 1)]

        keep = inside(sx, sy)
        sx, sy = sx[keep], sy[keep]
        n = len(sx)
        if n == 0:
            return [], sx, sy
        step = float(np.clip(width * 0.4, 1.5, 14.0))
        lens = rng.uniform(length[0], length[1], n) * width
        nh = np.maximum(np.ceil(lens / 2 / step).astype(int), 1)
        kmax = int(nh.max())
        jit = rng.normal(0, angle_jitter, n)
        th0 = self._field(angle, sx, sy) + jit
        kappa = rng.normal(0, curl, n) / np.maximum(lens, 1.0)
        budget = rng.random(n) * overshoot * width
        varying = callable(angle) or isinstance(angle, np.ndarray)

        def run(sign):
            px, py = sx.copy(), sy.copy()
            dx, dy = np.cos(th0) * sign, np.sin(th0) * sign
            out = np.zeros(n)
            alive = np.ones(n, bool)
            cnt = np.zeros(n, int)
            PX = np.empty((kmax, n))
            PY = np.empty((kmax, n))
            for k in range(kmax):
                px = px + dx * step
                py = py + dy * step
                out = np.where(inside(px, py), out, out + step)
                alive &= (out <= budget) & (k < nh)
                PX[k], PY[k] = px, py
                cnt += alive
                if varying:
                    th = self._field(angle, px, py) + jit
                    ndx, ndy = np.cos(th), np.sin(th)
                    flip = np.where(ndx * dx + ndy * dy < 0, -1.0, 1.0)
                    dx, dy = ndx * flip, ndy * flip
                ca, sa = np.cos(kappa * step * sign), np.sin(kappa * step * sign)
                dx, dy = dx * ca - dy * sa, dx * sa + dy * ca
            return PX, PY, cnt

        FX, FY, cf = run(1.0)
        BX, BY, cb = run(-1.0)
        paths = []
        keep = []
        for j in range(n):
            xs_ = np.concatenate([BX[:cb[j], j][::-1], [sx[j]], FX[:cf[j], j]])
            ys_ = np.concatenate([BY[:cb[j], j][::-1], [sy[j]], FY[:cf[j], j]])
            # a mark shorter than the brush is wide is a stamp, not a stroke: skip it
            if (len(xs_) - 1) * step < min_length * width:
                continue
            keep.append(j)
            paths.append(np.stack([xs_, ys_], 1))
        return paths, sx[keep], sy[keep]

    def fill(self, mask, color, width, angle=0.0, *, length=(3.0, 6.0), density=1.0,
             color_jitter=0.03, angle_jitter=0.12, curl=0.25, overshoot=0.4,
             load=(0.75, 1.0), pressure=(0.75, 1.0), width_jitter=0.15, order="random",
             min_length=1.0, temp_jitter=0.0, value_steps=0.0, broken=0.0, **kw):
        """Cover a region with brush strokes.

        mask   bool (H,W) array saying where strokes may go (None = whole canvas)
        color  sRGB triple, (H,W,3) sRGB array, or callable(x, y) -> (n,3); read once per
               stroke at the stroke's middle (one brush-load = one colour)
        angle  radians: scalar, (H,W) array, or callable(x, y)
        order  'random' | 'dark_first' | 'light_first'
        temp_jitter  per-stroke warm/cool shift (temperature changes inside a mass)
        value_steps  >1: snap each stroke's value to a ladder of mixed "piles" with this
                     ratio between neighbours, instead of following the source smoothly
        broken       >0: every stroke is double-loaded with a second, shifted colour
        Remaining keyword arguments go to .stroke(). Returns the number of strokes."""
        rng = self.rng
        if self.min_brush > 0 and not kw.get("fine", False):
            width = max(width, self.min_brush / (1.0 - width_jitter))
        paths, sx, sy = self.plan(mask, width, angle, length=length, density=density,
                                  angle_jitter=angle_jitter, curl=curl, overshoot=overshoot,
                                  min_length=min_length)
        n = len(paths)
        if n == 0:
            return 0
        cols = np.clip(self._color(color, sx, sy), 0, 1)
        if color_jitter > 0:
            cols = cols * (1 + color_jitter * rng.normal(size=(n, 1))) \
                + 0.3 * color_jitter * rng.normal(size=(n, 3))
            cols = np.clip(cols, 0, 1)
        if value_steps and value_steps > 1.0:
            lum = np.maximum(cols @ np.array([0.3, 0.6, 0.1]), 1e-3)
            k = np.round(np.log(lum) / np.log(value_steps) + rng.uniform(-0.3, 0.3, n))
            cols = np.clip(cols * (value_steps ** k / lum)[:, None], 0, 1)
        if temp_jitter > 0:
            g = rng.normal(size=n) * temp_jitter
            cols = np.clip(cols * np.stack([1 + g, 1 + 0.1 * g, 1 - 1.4 * g], 1), 0, 1)
        cols2 = None
        if broken > 0:
            g = rng.normal(size=n) * broken
            v = 1 + 0.8 * broken * rng.normal(size=n)
            cols2 = np.clip(cols * np.stack([1 - g, 1 - 0.1 * g, 1 + 1.4 * g], 1) * v[:, None], 0, 1)
        if order == "random":
            seq = rng.permutation(n)
        else:
            lum = cols @ np.array([0.3, 0.6, 0.1])
            seq = np.argsort(lum if order == "dark_first" else -lum)
        lo = np.atleast_1d(load)
        pp = np.atleast_1d(pressure)
        for j in seq:
            if cols2 is not None:
                kw["color2"] = cols2[j]
                kw["mix2"] = rng.uniform(0.25, 0.6)
            self.stroke(paths[j], width * (1 + width_jitter * (rng.random() * 2 - 1)), cols[j],
                        load=rng.uniform(lo[0], lo[-1]), pressure=rng.uniform(pp[0], pp[-1]), **kw)
        return n

    def refine(self, mask, source, widths, angle=None, *, threshold=0.06, f_sigma=0.5, f_grid=1.0,
               length=(1.5, 8.0), fc=0.6, width_jitter=0.12, max_strokes=None, **kw):
        """Work from big brushes to small, and with each brush touch only what is still
        wrong (after Hertzmann 1998, sections 2.1-2.2).

        For each brush width, largest first: blur `source` to that brush's level of detail,
        compare it with the paint as it stands, and wherever a brush-sized cell is off by
        more than `threshold` start one stroke at the worst point in the cell. The stroke
        takes the source colour there, runs along the direction field in steps of one
        brush width, has its turns damped by `fc`, and stops at `length[1]` widths or when
        the paint already there is closer to the source than the stroke's colour is. All
        strokes of a layer are planned first and laid in random order.

        source  (H,W,3) sRGB array: the painter's own study of the scene (a lighting study
                worked out in the script). Never a photograph.
        angle   direction field (scalar, (H,W) array or callable). None = along the
                study's contours (the normal of its luminance gradient), as in the paper.
        Remaining keyword arguments go to .stroke(). Returns the number of strokes."""
        rng = self.rng
        H, W = self.H, self.W
        src = np.clip(np.asarray(source, dtype=np.float32), 0, 1)
        total = 0
        for R in sorted(np.atleast_1d(widths), reverse=True):
            w = float(max(R, self.min_brush / (1.0 - width_jitter))) if not kw.get("fine", False) else float(R)
            ref = ndi.gaussian_filter(src, (f_sigma * w, f_sigma * w, 0))
            cur = lin_to_srgb(self.rgb).astype(np.float32)
            D = np.sqrt(((cur - ref) ** 2).sum(-1))
            if mask is not None:
                D = D * mask
            g = max(int(round(f_grid * w)), 2)
            ny, nx = H // g, W // g
            Dc = D[:ny * g, :nx * g].reshape(ny, g, nx, g).transpose(0, 2, 1, 3).reshape(ny, nx, g * g)
            cells = np.argwhere(Dc.mean(-1) > threshold)
            if len(cells) == 0:
                continue
            am = Dc.argmax(-1)[cells[:, 0], cells[:, 1]]
            sy = cells[:, 0] * g + am // g
            sx = cells[:, 1] * g + am % g
            if angle is None:
                lum = ndi.gaussian_filter(ref @ np.array([0.30, 0.59, 0.11], np.float32), 1.0)
                gy_, gx_ = np.gradient(lum)
                field = np.arctan2(gy_, gx_) + np.pi / 2
            else:
                field = angle
            order = rng.permutation(len(sx))
            if max_strokes is not None:
                order = order[:max_strokes]
            nmin = max(int(np.ceil(length[0])), 1)
            nmax = max(int(np.ceil(length[1])), nmin + 1)
            plans = []
            for j in order:
                x, y = float(sx[j]), float(sy[j])
                col = ref[int(y), int(x)].astype(np.float64)
                pts = [(x, y)]
                th = float(self._field(field, np.array([x]), np.array([y]))[0])
                sgn = 1.0 if rng.random() < 0.5 else -1.0
                dx, dy = np.cos(th) * sgn, np.sin(th) * sgn
                # start a little behind the seed so that the seed is inside the mark
                pts.insert(0, (x - dx * 0.6 * w, y - dy * 0.6 * w))
                for i in range(1, nmax + 1):
                    x, y = x + dx * w, y + dy * w
                    xi, yi = int(round(x)), int(round(y))
                    if xi < 0 or xi >= W or yi < 0 or yi >= H:
                        pts.append((x, y))
                        break
                    if mask is not None and not mask[yi, xi]:
                        break
                    r_ = ref[yi, xi]
                    if i >= nmin and np.abs(r_ - cur[yi, xi]).sum() < np.abs(r_ - col).sum():
                        break
                    pts.append((x, y))
                    th = float(self._field(field, np.array([x]), np.array([y]))[0])
                    ex, ey = np.cos(th), np.sin(th)
                    if ex * dx + ey * dy < 0:
                        ex, ey = -ex, -ey
                    dx, dy = fc * ex + (1 - fc) * dx, fc * ey + (1 - fc) * dy
                    n_ = np.hypot(dx, dy) + 1e-9
                    dx, dy = dx / n_, dy / n_
                if len(pts) >= 2:
                    plans.append((np.array(pts), col))
            for P_, col in plans:
                self.stroke(P_, w * (1 + width_jitter * (rng.random() * 2 - 1)), col, **kw)
            total += len(plans)
        return total

    def tone_ground(self, color, width=None, passes=2):
        """Scrub a thin imprimatura over the whole canvas."""
        width = width or self.W / 14.0
        for k in range(passes):
            self.fill(None, color, width, angle=self.rng.uniform(0, np.pi), length=(4, 9),
                      angle_jitter=0.5, curl=0.8, thin=0.3, load=(0.9, 1.15), dryness=-0.35,
                      pressure=(0.8, 1.0), pickup=0.6, color_jitter=0.06, reach=10, ridge=0.2)

    def block_in(self, mask, color, width, angle=0.0, **kw):
        """Thin, broad lay-in of a mass."""
        o = dict(length=(3, 6), thin=0.3, load=(0.7, 1.0), pickup=0.6, color_jitter=0.05,
                 angle_jitter=0.3, curl=0.5, ridge=0.3)
        o.update(kw)
        return self.fill(mask, color, width, angle, **o)

    def scumble(self, mask, color, width, angle=0.0, **kw):
        """Starved brush, light pressure: broken paint that catches the weave."""
        o = dict(length=(2, 4), load=(0.22, 0.38), pressure=(0.3, 0.5), pickup=0.1,
                 tooth=1.4, angle_jitter=0.5, curl=0.6, density=0.8, ridge=0.1, reach=5)
        o.update(kw)
        return self.fill(mask, color, width, angle, **o)

    def veil(self, mask, color, width, angle=0.0, **kw):
        """Thin, semi-opaque paint rubbed over what is there (a glow, a haze, a halo):
        full contact, a lot of medium, almost no pickup."""
        o = dict(length=(2, 4), load=(0.5, 0.8), pressure=(0.6, 0.9), pickup=0.15, thin=0.85,
                 dryness=-0.4, tooth=0.5, angle_jitter=0.6, curl=0.8, ridge=0.0, reach=8,
                 color_jitter=0.02)
        o.update(kw)
        return self.fill(mask, color, width, angle, **o)

    def soften(self, mask, color, width, angle=0.0, **kw):
        """Blending pass: a nearly empty brush with full pickup drags and marries the wet
        paint already there (it carries a running mix of what it crosses)."""
        o = dict(length=(3, 7), load=(0.25, 0.4), pressure=(0.8, 1.0), pickup=1.0, tooth=0.4,
                 dryness=-0.5, density=0.6, ridge=0.1, reach=20, color_jitter=0.0,
                 angle_jitter=0.2, curl=0.3)
        o.update(kw)
        return self.fill(mask, color, width, angle, **o)

    def glaze(self, mask, color, width, angle=0.0, strength=1.0, **kw):
        """Transparent film; darkens/tints subtractively without covering."""
        o = dict(length=(3, 6), load=(0.7, 1.0), pressure=(0.6, 0.9), angle_jitter=0.4,
                 curl=0.5, color_jitter=0.0, reach=12)
        o.update(kw)
        return self.fill(mask, color, width, angle, glaze=strength, **o)

    def glow(self, mask, color, width, angle=0.0, strength=0.5, **kw):
        """Light in the air (a halo, a bloom): a thin scumble that lifts whatever is under
        it toward `color` and never covers it. `strength` may be an (H,W) array, so the
        light falls off smoothly whatever the marks do."""
        o = dict(length=(2, 5), load=(0.8, 1.0), pressure=(0.8, 1.0), pickup=0.0, dryness=-0.6,
                 tooth=0.25, angle_jitter=0.5, curl=0.7, ridge=0.0, reach=30, color_jitter=0.0)
        o.update(kw)
        return self.fill(mask, color, width, angle, lift=strength, **o)

    def found(self, path, width, color, pieces=3, gap=0.05, jitter=0.0, **kw):
        """State a long edge or a long thin thing in a few separate loaded strokes of
        unequal length, with a break between them (lost and found), instead of one stroke
        from end to end. `gap` is the break as a fraction of the whole length (negative =
        the pieces overlap); `jitter` (px) sets each piece down slightly off the last, so
        the edge is found again and not ruled. Returns the number of strokes."""
        rng = self.rng
        pts = np.asarray(path, dtype=np.float64).reshape(-1, 2)
        s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(pts[:, 0]), np.diff(pts[:, 1])))])
        total = s[-1]
        wa = np.atleast_1d(np.asarray(width, dtype=np.float64))
        ws = np.linspace(0, total, len(wa))
        b = np.concatenate([[0.0], np.cumsum(rng.dirichlet(np.full(pieces, 5.0)))])
        n = 0
        for k in range(pieces):
            a0 = b[k] * total + (0.5 * gap * total if k > 0 else 0.0)
            a1 = b[k + 1] * total - (0.5 * gap * total if k < pieces - 1 else 0.0)
            if a1 - a0 < 1.0:
                continue
            si = np.linspace(a0, a1, max(int((a1 - a0) / 3.0) + 2, 4))
            P = np.stack([np.interp(si, s, pts[:, 0]), np.interp(si, s, pts[:, 1])], 1)
            if jitter > 0:
                P = P + rng.normal(0, jitter, 2)
            w = wa[0] if len(wa) == 1 else np.interp(si, ws, wa)
            self.stroke(P, w, color, **kw)
            n += 1
        return n

    @contextmanager
    def marks(self, name, budget):
        """A mark budget for one object: inside the block at most `budget` strokes are
        made; any more are refused and counted. A small thing gets fewer marks, not finer
        ones. Usage is kept in .budgets[name]."""
        b = self.budgets.setdefault(name, dict(budget=0, used=0, refused=0))
        b["budget"] = int(budget)
        prev, self._obj = self._obj, name
        try:
            yield b
        finally:
            self._obj = prev

    def dab(self, x, y, width, color, angle=None, length=1.2, **kw):
        """One short loaded touch."""
        a = self.rng.uniform(0, np.pi) if angle is None else angle
        d = 0.5 * length * width
        o = dict(load=1.1, pressure=1.0, pickup=0.1, shape="round", taper=(0.3, 0.3), smooth=0)
        o.update(kw)
        self.stroke([(x - d * np.cos(a), y - d * np.sin(a)), (x + d * np.cos(a), y + d * np.sin(a))],
                    width, color, **o)

    def dry(self, amount=0.5):
        self.wet *= (1.0 - amount)

    def relax(self, amount=0.5, sigma=1.2, mask=None, gate=True):
        """Wet paint settles: the sharpest furrows and peaks round off, flatter paint keeps
        its shape (curvature-driven smoothing of the surface, standing in for surface
        tension, after Baxter et al.'s viscous paint model, section 4.6)."""
        hb = ndi.gaussian_filter(self.h, sigma)
        if gate:
            k = np.abs(ndi.laplace(hb))
            cs = np.clip((k - 0.02) / 0.10, 0.0, 1.0) * amount * np.clip(self.wet, 0, 1)
        else:
            cs = amount * np.clip(self.wet, 0, 1)
        if mask is not None:
            cs = cs * mask
        self.h += (cs * (hb - self.h)).astype(np.float32)

    # ------------------------------------------------------------------ output
    def render(self, light=(-0.55, -0.65, 0.52), relief=1.0, gloss=0.035, grain_relief=1.0):
        """Light the thickness map from the upper left and return a uint8 sRGB image."""
        hs = ndi.gaussian_filter(self.h, 0.7)
        Z = relief * 3.2 * hs + grain_relief * 0.9 * self.grain * np.exp(-hs / 0.8)
        gy, gx = np.gradient(Z.astype(np.float64))
        inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
        nx, ny, nz = -gx * inv, -gy * inv, inv
        l = np.asarray(light, dtype=np.float64)
        l /= np.linalg.norm(l)
        diff = (nx * l[0] + ny * l[1] + nz * l[2]) / l[2]
        shade = np.clip(0.45 + 0.55 * diff, 0.35, 1.9)
        hv = l + np.array([0, 0, 1.0])
        hv /= np.linalg.norm(hv)
        spec = np.clip(nx * hv[0] + ny * hv[1] + nz * hv[2], 0, 1) ** 40
        spec = np.clip(spec - hv[2] ** 40, 0, 1) * np.clip(hs / 0.3, 0, 1)
        out = self.rgb.astype(np.float64) * shade[..., None] + (gloss * spec)[..., None]
        return (lin_to_srgb(out) * 255 + 0.5).astype(np.uint8)

    def save(self, path, **kw):
        Image.fromarray(self.render(**kw)).save(path)

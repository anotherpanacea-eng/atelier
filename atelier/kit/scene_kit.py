"""
scene_kit.py -- the room and scene kit: a scene is built from imagination as arrays (no source
picture), then drawn in pastel. numpy / scipy / Pillow only.

  Scene     the arrays a generator fills for a sheet of any size: the colour wanted at every place
            (CIE Lab), which thing each place belongs to, the direction of the thing, the direction
            she hatches over it, the stroke size, and the single marks put in last.
            A broad mark (a trunk, a pole) is pressed solid like a light.
            Also: `firm` (a thing with a firm edge: no stroke crosses that edge either way),
            `press` (where she leans on the stick or eases off) and glows mixed into the layout.
  render()  the pastel hand, with pastel.py's Sheet, tooth and box of sticks. The hatch wanders, and pressure, stroke length and the amount of broken
            colour rise and fall over passages (profile block "hand"), so that a sky is not evenly
            ruled; deep sticks (atelier/kit/profiles/pastel_scene.json) and a card colour chosen per plate.
  run()     the command line: layout, final.png, a 1:1 details sheet, a json of counts and measures.
"""
import os
import sys
import json
import time
import numpy as np
from scipy import ndimage as ndi
from PIL import Image, ImageDraw

from atelier.hands.pastel import load_profile, rgb2lab, lab2rgb, Sheet, stick_box3, slow_field

HERE = os.path.dirname(os.path.abspath(__file__))


# ----------------------------------------------------------------------------- small tools
def lch(L, C, h):
    h = np.deg2rad(h)
    return np.array([L, C * np.cos(h), C * np.sin(h)], np.float64)


def sstep(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def bump(x, a, b, soft):
    return sstep(x, a, a + soft) * (1 - sstep(x, b - soft, b))


def mix(a, b, t):
    t = np.asarray(t, np.float64)[..., None]
    return a * (1 - t) + b * t


def ramp(t, stops):
    """Colour along a list of (t, L, C, h) stops, mixed in Lab."""
    ts = np.array([s[0] for s in stops])
    cols = np.stack([lch(*s[1:]) for s in stops])
    return np.stack([np.interp(t, ts, cols[:, i]) for i in range(3)], -1)


def aniso(rng, shape, sy, sx):
    n = ndi.gaussian_filter(rng.standard_normal(shape), (sy, sx), mode="wrap")
    return (n - n.mean()) / n.std()


def noise1(rng, n, s):
    v = ndi.gaussian_filter1d(rng.standard_normal(n), s, mode="wrap")
    return v / np.abs(v).max()


class Scene:
    """The arrays of the scene and the tools that draw things into them."""

    def __init__(self, W, H):
        self.W, self.H = W, H
        self.want = np.zeros((H, W, 3))
        self.ids = np.zeros((H, W), np.int32)
        self.form = np.zeros((H, W), np.float32)
        self.hatch = np.zeros((H, W), np.float32)
        self.size = np.zeros((H, W), np.uint8)
        self.firm = np.zeros((H, W), bool)       # places whose thing has a firm edge
        self.press = np.ones((H, W), np.float32)  # pressure, as a multiple
        self.yy, self.xx = np.mgrid[0:H, 0:W].astype(np.float64)
        self.nid = 10
        self.dabs = []   # (order, x, y, angle, half length, width, L, a, b, opacity, id under it)

    # -- filled things
    def _set(self, sl, m, col, ang, size, hatch, firm, new):
        if new:
            self.nid += 1
        self.want[sl][m] = col if np.ndim(col) == 1 else col[m]
        self.ids[sl][m] = self.nid
        self.form[sl][m] = np.deg2rad(ang)
        self.hatch[sl][m] = np.deg2rad(ang if hatch is None else hatch)
        self.size[sl][m] = size
        self.firm[sl][m] = firm
        return self.nid

    def poly(self, pts, col, ang=90.0, size=3, hatch=None, firm=False, new=True):
        """Fill a polygon: its colour, a new id, its directions (degrees) and stroke size."""
        W, H = self.W, self.H
        pts = np.asarray(pts, np.float64)
        x0, y0 = np.floor(pts.min(0)).astype(int) - 1
        x1, y1 = np.ceil(pts.max(0)).astype(int) + 2
        x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, W), min(y1, H)
        if x1 <= x0 or y1 <= y0:
            return None
        im = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(im).polygon([(float(px - x0), float(py - y0)) for px, py in pts], fill=255)
        m = np.asarray(im) > 0
        return self._set((slice(y0, y1), slice(x0, x1)), m, col, ang, size, hatch, firm, new)

    def ellipse(self, cx, cy, rx, ry, col, rot=0.0, n=40, **kw):
        a = np.linspace(0, 2 * np.pi, n, endpoint=False)
        c, s = np.cos(np.deg2rad(rot)), np.sin(np.deg2rad(rot))
        ex, ey = rx * np.cos(a), ry * np.sin(a)
        return self.poly(np.stack([cx + ex * c - ey * s, cy + ex * s + ey * c], -1), col, **kw)

    def mask(self, m, col, ang=90.0, size=3, hatch=None, firm=False, new=True):
        return self._set((slice(None), slice(None)), m, col, ang, size, hatch, firm, new)

    def at(self, x, y):
        return int(self.ids[int(np.clip(y, 0, self.H - 1)), int(np.clip(x, 0, self.W - 1))])

    def L_at(self, x, y):
        return float(self.want[int(np.clip(y, 0, self.H - 1)), int(np.clip(x, 0, self.W - 1)), 0])

    # -- single marks
    def dab(self, x, y, ang, length, width, col, order=5, opacity=0.97):
        self.dabs.append((order, x, y, np.deg2rad(ang), 0.5 * length, width, col[0], col[1], col[2], opacity, self.at(x, y)))

    def line(self, x0, y0, x1, y1, width, col, order=3, opacity=0.97, seg=34.0):
        """A thin thing drawn as a run of short marks end to end."""
        d = float(np.hypot(x1 - x0, y1 - y0))
        n = max(1, int(np.ceil(d / seg)))
        a = np.degrees(np.arctan2(y1 - y0, x1 - x0))
        for i in range(n):
            t = (i + 0.5) / n
            self.dab(x0 + t * (x1 - x0), y0 + t * (y1 - y0), a, d / n + max(2.0, 0.9 * width), width, col, order, opacity)   # broad marks overlap, so a trunk is not a string of beads

    def path(self, pts, width, col, order=3, opacity=0.97, seg=30.0):
        pts = np.asarray(pts, np.float64)
        for i in range(len(pts) - 1):
            self.line(pts[i, 0], pts[i, 1], pts[i + 1, 0], pts[i + 1, 1], width, col, order, opacity, seg)

    def settle(self):
        """Leave out the marks that something nearer now hides."""
        self.dabs = [d for d in self.dabs if self.at(d[1], d[2]) == d[10]]

    # -- light mixed into the layout
    def glow(self, x, y, r, k, add=(13.0, 9.0, 20.0), ry=None, where=None, toward=None):
        """A soft light round (x, y): adds `add` (Lab) times a bell of radius r, or mixes toward a colour."""
        W, H = self.W, self.H
        ry = r if ry is None else ry
        xa, xb = int(max(x - 3 * r, 0)), int(min(x + 3 * r + 1, W))
        ya, yb = int(max(y - 3 * ry, 0)), int(min(y + 3 * ry + 1, H))
        if xb <= xa or yb <= ya:
            return
        g = k * np.exp(-((self.xx[ya:yb, xa:xb] - x) ** 2 / (2 * r * r) + (self.yy[ya:yb, xa:xb] - y) ** 2 / (2 * ry * ry)))
        if where is not None:
            g = g * where[ya:yb, xa:xb]
        if toward is not None:
            self.want[ya:yb, xa:xb] = mix(self.want[ya:yb, xa:xb], toward, np.clip(g, 0, 1))
        else:
            self.want[ya:yb, xa:xb] += g[..., None] * np.asarray(add, np.float64)

    def bare_tree(self, rng, x, y, height, col, lean=0.0, spread=26.0, width=None, depth=6, order=3,
                  leaf=None, leaf_cols=(), min_w=2.4, tips=None):
        """A bare tree in marks: a trunk that forks and forks again. `leaf` = odds of a leaf mark
        at a twig end (colours from leaf_cols). Ends of the last twigs are appended to `tips`."""
        width = height * 0.05 if width is None else width

        def grow(px, py, ang, ln, wd, d):
            n = max(2, int(ln / 26))
            bend = rng.normal(0, 5.0)
            pts = [(px, py)]
            a = ang
            for _ in range(n):
                a += bend / n + rng.normal(0, 2.0)
                px, py = px + ln / n * np.sin(np.deg2rad(a)), py - ln / n * np.cos(np.deg2rad(a))
                pts.append((px, py))
            self.path(pts, max(wd, min_w), col, order=order, opacity=0.97 if wd > 4 else 0.9, seg=30)
            if d == 0 or ln < 14:
                if tips is not None:
                    tips.append((px, py))
                if leaf and rng.random() < leaf:
                    for _ in range(int(rng.integers(1, 4))):
                        c = leaf_cols[int(rng.integers(0, len(leaf_cols)))]
                        self.dab(px + rng.normal(0, 9), py + rng.normal(0, 9), rng.uniform(0, 180), rng.uniform(7, 12), 5.0, c, order=order + 1, opacity=0.92)
                return
            k = 2 if rng.random() < 0.7 else 3
            for j in range(k):
                da = (j - (k - 1) / 2) * spread * rng.uniform(0.8, 1.4) + rng.normal(0, 7)
                grow(px, py, a * 0.82 + da, ln * rng.uniform(0.6, 0.8), wd * 0.66, d - 1)
            if d >= 3 and rng.random() < 0.5:   # the leader carries on
                grow(px, py, a * 0.6 + rng.normal(0, 8), ln * 0.7, wd * 0.72, d - 1)

        grow(x, y, lean, height * 0.34, width, depth)


def face(xa, xb, ya_top, ya_bot, vp):
    """A wall seen at an angle: verticals stay upright, level lines run to the vanishing point vp.
    Returns f(u, v) -> (x, y) with u along the wall (0 at xa, 1 at xb) and v down it (0 top, 1 bottom at xa)."""
    def f(u, v):
        x = xa + u * (xb - xa)
        ya = ya_top + v * (ya_bot - ya_top)
        t = (x - xa) / (vp[0] - xa)
        return (x, ya + t * (vp[1] - ya))
    return f


def layout_image(S):
    """The layout as a flat picture: the colours wanted, with the dabs as plain marks."""
    im = Image.fromarray((lab2rgb(S.want) * 255 + 0.5).astype(np.uint8))
    d = ImageDraw.Draw(im)
    for (_, x, y, a, hl, w, L, A, B, _op, _id) in sorted(S.dabs, key=lambda t: t[0]):
        c = tuple(int(v) for v in (lab2rgb(np.array([L, A, B])) * 255 + 0.5))
        d.line([(x - hl * np.cos(a), y - hl * np.sin(a)), (x + hl * np.cos(a), y + hl * np.sin(a))], fill=c, width=max(1, int(round(w))))
    return im


# ----------------------------------------------------------------------------- her hand
def reach_ids(ids, r, x, y, ang, half, step=2.0):
    """How far each stroke can run either way before leaving the thing (id r) it started on."""
    H, W = ids.shape
    k = np.arange(1, int(half.max() / step) + 2) * step
    out = []
    for sgn in (-1, 1):
        X = np.round(x[:, None] + sgn * k[None, :] * np.cos(ang)[:, None]).astype(np.int64)
        Y = np.round(y[:, None] + sgn * k[None, :] * np.sin(ang)[:, None]).astype(np.int64)
        inside = (X >= 0) & (X < W) & (Y >= 0) & (Y < H)
        same = np.ones(X.shape, bool)
        same[inside] = ids[Y[inside], X[inside]] == np.broadcast_to(r[:, None], X.shape)[inside]
        first = np.where(same.all(1), len(k), np.argmin(same, 1))
        out.append(np.minimum(first * step, half))
    return out


class KitSheet(Sheet):
    """pastel.py's sheet with one fix (no hairline beyond a stroke's ends) and one more
    thing: a stroke can be held to the thing it started on where an edge is firm."""

    def stroke(self, cx, cy, ang, ha, hb, w, col, press, curv, phase, opacity, lift=0.25, streak=0.18, blunt=4,
               ids=None, firm=None, r=0):
        c, s = np.cos(ang), np.sin(ang)
        rad = max(ha, hb) + w + 2
        x0, x1 = max(int(cx - rad), 0), min(int(cx + rad) + 1, self.W)
        y0, y1 = max(int(cy - rad), 0), min(int(cy + rad) + 1, self.H)
        if x1 <= x0 or y1 <= y0:
            return
        dx = np.arange(x0, x1)[None, :] - cx
        dy = np.arange(y0, y1)[:, None] - cy
        uu = dx * c + dy * s
        vv = -dx * s + dy * c - curv * uu * uu
        t = (uu + ha) / max(ha + hb, 1e-6)
        hw = 0.5 * w * np.sqrt(np.clip(1 - np.abs(2 * t - 1) ** blunt, 0, 1))
        edge = np.where(hw > 0, np.clip(hw - np.abs(vv) + 0.5, 0, 1), 0.0)
        if firm is not None:
            fm = firm[y0:y1, x0:x1]
            if fm.any():   # no stroke crosses a firm edge, from either side
                edge = edge * ((ids[y0:y1, x0:x1] == r) | ~(fm | bool(firm[int(np.clip(cy, 0, self.H - 1)), int(np.clip(cx, 0, self.W - 1))])))
        if not edge.any():
            return
        st = self.streak[((vv + phase) * 1.7).astype(np.int64) % 4096]
        p = press * (1 - lift * np.clip(t, 0, 1)) * (1 + streak * st)
        cov = np.clip((self.g[y0:y1, x0:x1] - (1 - p)) / self.soft + 0.5, 0, 1)
        a = (edge * cov * opacity)[..., None]
        self.rgb[y0:y1, x0:x1] += a * (col - self.rgb[y0:y1, x0:x1])
        self.bare[y0:y1, x0:x1] *= 1 - a[..., 0]
        self.n += 1


def render(S, profile, out_path=None, seed=1, paper=None):
    t0 = time.time()
    P = json.loads(json.dumps(load_profile(profile)))
    if paper is not None:
        P["paper"]["color"] = [float(v) for v in paper]
    C, Hd = P["colour"], P["hand"]
    W, H = S.W, S.H
    rng = np.random.default_rng(seed)
    u = (W * H) ** 0.5 / 1500.0
    box_lab, _ = stick_box3(C)
    box_rgb = lab2rgb(box_lab)
    mw = np.array(C["match_weight"])
    used = np.zeros(len(box_lab), np.int64)

    def nearest(tgt):
        out = np.empty(len(tgt), np.int64)
        for i in range(0, len(tgt), 20000):
            out[i:i + 20000] = (((tgt[i:i + 20000, None, :] - box_lab[None, :, :]) ** 2 * mw).sum(-1)).argmin(1)
        return out

    sheet = KitSheet(H, W, P, u, rng)
    hue_pass = slow_field(rng, H, W, C["passage"] * u)
    # the hand: four slow fields in -1..1 (wander of the hatch, pressure, length, how much broken colour)
    hand = [2 * slow_field(rng, H, W, Hd["passage"] * u * k) - 1 for k in (1.0, 0.8, 1.3, 0.6)]
    firm = S.firm if S.firm.any() else None
    counts = {}
    for layer in P["layers"]:
        hatching = layer["angle"] != "form"
        angf = S.hatch if hatching else S.form
        X, Y, A, HA, HB, WD, ST, PR, CV, PH, RR = ([] for _ in range(11))
        for ci, cl in enumerate(P["classes"]):
            ln, wd = cl["length"] * u * layer["len"], cl["width"] * u * layer["wid"]
            cell = (ln * wd / layer["cell"]) ** 0.5
            gy, gx = np.mgrid[0:int(H / cell) + 1, 0:int(W / cell) + 1]
            x = (gx + 0.5 + layer["jitter"] * rng.uniform(-1, 1, gx.shape)).ravel() * cell
            y = (gy + 0.5 + layer["jitter"] * rng.uniform(-1, 1, gy.shape)).ravel() * cell
            xi, yi = np.round(x).astype(np.int64), np.round(y).astype(np.int64)
            ok = (xi >= 0) & (xi < W) & (yi >= 0) & (yi < H)
            ok[ok] = S.size[yi[ok], xi[ok]] == ci
            if hatching and layer["name"] == "broken":   # she eases off in places: less broken colour there
                ok[ok] = rng.random(int(ok.sum())) < np.clip(1 - Hd["bunch"] * (0.5 + 0.5 * hand[3][yi[ok], xi[ok]]) * (ci < 3), 0, 1)
            x, y, xi, yi = x[ok], y[ok], xi[ok], yi[ok]
            m = len(x)
            if m == 0:
                continue
            big = 1.0 if ci < 3 else 0.35   # small things are drawn steadily
            a_ = angf[yi, xi].astype(np.float64) + np.deg2rad(layer["angle_jitter"]) * rng.standard_normal(m)
            if hatching:
                a_ += np.deg2rad(Hd["wander"]) * big * hand[0][yi, xi]
            half = 0.5 * ln * rng.uniform(layer["length_lo"], layer["length_hi"], m)
            if hatching:
                half *= 1 + Hd["length"] * big * hand[2][yi, xi]
            rid = S.ids[yi, xi]
            ha, hb = reach_ids(S.ids, rid, x, y, a_, half)
            tgt = S.want[yi, xi] + np.array([layer.get("value_shift", 0.0), 0.0, 0.0])
            z = (hue_pass[yi, xi] + layer["mingle"] * (rng.random(m) - 0.5)) % 1.0
            turn = np.deg2rad(layer["turn"]) * (np.searchsorted(np.cumsum(layer["turns"]) / np.sum(layer["turns"]), z).clip(0, 2) - 1)
            stepv = layer["value_step"] * (rng.choice(3, size=m, p=np.array(layer["steps"]) / np.sum(layer["steps"])) - 1)
            hh_ = np.arctan2(tgt[:, 2], tgt[:, 1]) + turn
            cc_ = np.hypot(tgt[:, 1], tgt[:, 2]) * layer["chroma"]
            tgt = np.stack([tgt[:, 0] + stepv, cc_ * np.cos(hh_), cc_ * np.sin(hh_)], -1)
            X.append(x); Y.append(y); A.append(a_); HA.append(ha + layer["overrun"] * u); HB.append(hb + layer["overrun"] * u)
            WD.append(wd * rng.uniform(0.8, 1.15, m)); ST.append(nearest(tgt)); RR.append(rid)
            pr = rng.uniform(layer["press_lo"], layer["press_hi"], m) * S.press[yi, xi]
            if hatching:
                pr = pr * (1 + Hd["press"] * big * hand[1][yi, xi])
            PR.append(pr)
            CV.append(rng.standard_normal(m) * layer["curve"] / max(ln, 1.0)); PH.append(rng.uniform(0, 4096, m))
        X, Y, A, HA, HB, WD, ST, PR, CV, PH, RR = (np.concatenate(v) for v in (X, Y, A, HA, HB, WD, ST, PR, CV, PH, RR))
        order = np.argsort(box_lab[ST, 0] + 6 * rng.standard_normal(len(ST)), kind="stable")   # darks first
        for i in order.tolist():
            sheet.stroke(X[i], Y[i], A[i], HA[i], HB[i], WD[i], box_rgb[ST[i]], PR[i], CV[i], PH[i], layer["opacity"],
                         lift=layer["lift"], streak=layer["streak"], blunt=layer["blunt"], ids=S.ids, firm=firm, r=RR[i])
        np.add.at(used, ST, 1)
        counts[layer["name"]] = int(len(X))
    Dt = P["dabs"]
    dabs = sorted(S.dabs, key=lambda t: t[0])
    if dabs:
        d = np.array(dabs, np.float64)[:, :10]
        st = nearest(d[:, 6:9])
        for i in range(len(d)):
            sheet.stroke(d[i, 1], d[i, 2], d[i, 3] + np.deg2rad(Dt["angle_jitter"]) * rng.standard_normal(), d[i, 4], d[i, 4],
                         d[i, 5], box_rgb[st[i]], Dt["light_press"] if (d[i, 0] >= 7 or d[i, 5] >= 12) else Dt["press"], 0.0, rng.uniform(0, 4096), d[i, 9],
                         lift=0.1, blunt=Dt["blunt"])
        np.add.at(used, st, 1)
    counts["dabs"] = len(dabs)
    img = np.clip(sheet.rgb * (1 + P["paper"]["relief"] * (sheet.g - 0.5))[..., None], 0, 1)
    if out_path:
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        Image.fromarray((img * 255 + 0.5).astype(np.uint8)).save(out_path)
    return {"artist": P["name"], "size": [W, H], "seed": seed, "marks": counts,
            "sticks_in_box": len(box_lab), "sticks_used": int((used > 0).sum()),
            "bare_paper_pct": round(float(sheet.bare.mean()) * 100, 1), "seconds": round(time.time() - t0, 1)}, img


def measures(rgb):
    lab = rgb2lab(rgb)
    L, Cc = lab[..., 0], np.hypot(lab[..., 1], lab[..., 2])
    return {"L_mean": round(float(L.mean()), 1), "L_p5": round(float(np.percentile(L, 5)), 1), "L_p95": round(float(np.percentile(L, 95)), 1),
            "dark_pct": round(float((L < 35).mean()) * 100, 1), "mid_pct": round(float(((L >= 35) & (L < 65)).mean()) * 100, 1),
            "light_pct": round(float((L >= 65).mean()) * 100, 1), "chroma_mean": round(float(Cc.mean()), 1),
            "strong_pct": round(float((Cc > 40).mean()) * 100, 1)}


def details_sheet(img8, crops, path, cw=900, ch=600, gap=14):
    """Crops at 1:1 (centre x, centre y as fractions of the sheet), side by side."""
    H, W = img8.shape[:2]
    out = np.full((ch, len(crops) * cw + (len(crops) - 1) * gap, 3), 245, np.uint8)
    for i, (fx, fy) in enumerate(crops):
        x0 = int(np.clip(fx * W - cw / 2, 0, W - cw))
        y0 = int(np.clip(fy * H - ch / 2, 0, H - ch))
        out[:, i * (cw + gap):i * (cw + gap) + cw] = img8[y0:y0 + ch, x0:x0 + cw]
    Image.fromarray(out).save(path)


def run(build, name, seed, crops, paper=None, profile="pastel_scene", argv=None):
    """py -3.12 my_scene.py [out_dir] [--seed N] [--layout-only] [--tag vN_what]  (tag: also keep a jpg in versions/)"""
    a = list(sys.argv[1:] if argv is None else argv)
    tag = None
    for flag in ("--seed", "--tag"):
        if flag in a:
            i = a.index(flag)
            if flag == "--seed":
                seed = int(a[i + 1])
            else:
                tag = a[i + 1]
            del a[i:i + 2]
    lay_only = "--layout-only" in a
    a = [v for v in a if not v.startswith("--")]
    out = a[0] if a else os.path.join("out", name)
    os.makedirs(out, exist_ok=True)
    t0 = time.time()
    S = build(seed)
    S.settle()
    lay = layout_image(S)
    lay.save(os.path.join(out, "layout.png"))
    tb = time.time() - t0
    print(f"layout {tb:.1f}s  dabs {len(S.dabs)}  things {S.nid}", flush=True)
    if lay_only:
        return
    st, img = render(S, profile, os.path.join(out, "final.png"), seed=1, paper=paper)
    img8 = (img * 255 + 0.5).astype(np.uint8)
    details_sheet(img8, crops, os.path.join(out, "details.png"))
    if tag:
        os.makedirs(os.path.join(out, "versions"), exist_ok=True)
        Image.fromarray(img8).save(os.path.join(out, "versions", tag + ".jpg"), quality=90)
    st["scene_seed"] = seed
    st["build_seconds"] = round(tb, 1)
    st["layout"] = measures(np.asarray(lay, np.float64) / 255)
    st["sheet"] = measures(img)
    with open(os.path.join(out, name + ".json"), "w") as f:
        json.dump(st, f, indent=1)
    print(json.dumps(st))

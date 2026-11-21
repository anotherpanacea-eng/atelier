"""A shirt left over a chair back: hung over the top rail by its yoke, front toward the room, every
button done, a buttoned collar standing round the neck, two cuffs and (optionally) one sleeve turned
inside out.

The body is one grid. Each column runs from the front hem up the front (resting against the leaning
back, then turning onto the seat), over the top rail and down the back to the back hem. The two side
edges close into side seams, so the body is a flattened tube round the chair back. Folds grow with
distance from the rail and radiate from the tips of the back posts, which tent the cloth.
"""
import numpy as np

from atelier.checks.objects.cloth import PartNames, button, cloth, grid_normals, orient, ridges, smoothstep
from atelier.checks.objects.geometry import Parts, color, unit
from atelier.checks.objects.kit import Item

SHIRT = color(86, 4, 250)
SHIRT_IN = color(74, 6, 235)
BUTTON = color(90, 3, 90)


class _Frame:
    """The chair back's own frame: origin at the middle of the top of the top rail, x along the
    rail, y up, z toward the chair's back."""

    def __init__(self, chair_item):
        info = chair_item.info
        r0, r1 = (np.asarray(p, dtype=float) for p in info["rail"])
        self.o = .5 * (r0 + r1)
        self.x = unit(r1 - r0)
        self.y = np.array([0.0, 1.0, 0.0])
        self.z = unit(np.asarray(info["back_dir"], dtype=float))
        self.half_w = .5 * float(np.linalg.norm(r1 - r0))
        seat = self.local(np.asarray(info["seat"], dtype=float))
        self.seat_y = float(seat[:, 1].mean())
        self.seat_back = float(seat[:, 2].max())
        self.seat_front = float(seat[:, 2].min())
        self.seat_half = .5 * float(seat[:, 0].max() - seat[:, 0].min())
        # the posts' centre line: from the post at the seat (half a leg in from the seat's back edge)
        # to the rail's centre (half the rail's height below its top, at z = 0)
        self.post_seat = self.seat_back - .0175
        self.rail_c = -.035
        self.k = (0.0 - self.post_seat) / (self.rail_c - self.seat_y)

    def local(self, p):
        d = np.asarray(p, dtype=float) - self.o
        return np.stack([d @ self.x, d @ self.y, d @ self.z], -1)

    def world(self, p):
        p = np.asarray(p, dtype=float)
        return self.o + p[..., :1] * self.x + p[..., 1:2] * self.y + p[..., 2:3] * self.z

    def back_z(self, y):
        """z of the posts' centre line at height y (it leans back as it rises)."""
        return self.post_seat + self.k * (np.asarray(y, dtype=float) - self.seat_y)


def _profile(F, u, top_h, clear, front_len, back_len, bend=.026, step=.004):
    """One column of the body in the frame's (y, z) plane, sampled every `step` metres of cloth:
    returns (t, yz, out) with t the signed arclength from the top (negative down the front), the
    points, and the outward normals (away from the chair)."""
    th = .0016                       # the cloth's lift off the seat: more than its thickness
    yc = top_h - clear
    zc = float(F.back_z(yc))
    # front, from the top of the arc down: the quarter arc, the leaning back, the bend, the seat
    pts = []
    for a in np.linspace(np.pi / 2, np.pi, 12):
        pts.append((yc + clear * np.sin(a), zc + clear * np.cos(a)))
    y_low = F.seat_y + th + bend
    ys = np.arange(yc, y_low, -step)[1:]
    for y in ys:
        pts.append((y, float(F.back_z(y)) - clear))
    zb = float(F.back_z(y_low)) - clear - bend
    # (a clean bend: centre at (y_low, zb); from angle 0 (pointing +z, the leaning back) to -90 deg)
    for a in np.linspace(0, -np.pi / 2, 10)[1:]:
        pts.append((y_low + bend * np.sin(a), zb + bend * np.cos(a)))
    for z in np.arange(zb - step, zb - 1.0, -step):
        pts.append((F.seat_y + th, z))
    front = np.array(pts)
    back = [(yc + clear * np.sin(a), zc + clear * np.cos(a)) for a in np.linspace(np.pi / 2, 0, 12)]
    for y in np.arange(yc - step, yc - 1.2, -step):
        back.append((y, zc + clear + .004 * (yc - y)))
    back = np.array(back)

    def arclen(p):
        return np.concatenate([[0.0], np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))])

    tf, tb = arclen(front), arclen(back)
    keep_f, keep_b = tf <= front_len, tb <= back_len
    path = np.concatenate([front[keep_f][::-1], back[keep_b][1:]])
    t = np.concatenate([-tf[keep_f][::-1], tb[keep_b][1:]])
    return t, path


def _resample(t, path, targets):
    return np.stack([np.interp(targets, t, path[:, 0]), np.interp(targets, t, path[:, 1])], -1)


def shirt_on_chair(chair_item, *, col=SHIRT, lining=SHIRT_IN, button_col=BUTTON, inside_out_sleeve="left",
                   buttons=6, length=.74, width=.52, step=.006, seed=0, name="shirt"):
    """A shirt over the top rail of `chair_item` (an `atelier.checks.objects.chair.chair`), its front toward
    the chair's seat. Meshes `name_body`, `name_lining`, `name_collar`, `name_cuff`, `name_button`
    (see `atelier.checks.objects.cloth.PartNames`). inside_out_sleeve: "left", "right" (as seen from the
    front of the chair) or None. step: the size of a cloth quad in metres (smaller is finer and
    slower). info: buttons (world centres), collar (the collar's base ring), cuffs (cuff centres), sleeves (each
    sleeve's centre line, shoulder to cuff)."""
    if inside_out_sleeve not in ("left", "right", None):
        raise ValueError("inside_out_sleeve must be 'left', 'right' or None")
    if not (.3 <= width <= .8 and .3 <= length <= 1.0 and step > 0 and buttons >= 0):
        raise ValueError("shirt needs a width in [.3, .8] m, a length in [.3, 1] m and a positive step")
    rng = np.random.default_rng(seed)
    P = PartNames(name)
    F = _Frame(chair_item)
    if width < 2 * F.half_w + .09:
        raise ValueError("the shirt must be at least .09 m wider than the chair's back to close round it")
    body, inner, collar_p, cuff_p, btn_p = Parts(), Parts(), Parts(), Parts(), Parts()
    half = width / 2
    clear = .027                     # leaves room for the chords of the coarsest step and the lining

    # ---- the body's columns
    nu = max(16, int(round(width / step)))
    us = np.linspace(-half, half, nu + 1)
    post = F.half_w - .0175

    def top_height(u):
        # the post tips stand .015 above the rail: the yoke clears their whole cross-section
        # (the arc over each tip is as round as the arc over the rail, so it must rise a full `clear`)
        tent = .028 * smoothstep(.0175 + .014, .0175 + .002, np.abs(np.abs(u) - post))
        between = .008 + .0 * u
        # past the rail's ends nothing holds the cloth up: the shoulders slide off and drop
        x = np.maximum(np.abs(u) - F.half_w - .006, 0.0)     # (the coarsest quads still clear the rail)
        fall = -(2.2 * x * smoothstep(0.0, .02, x) + 16.0 * x * x)
        fall = -.1 * np.tanh(-fall / .1)                 # a wide shirt's shoulders drop no further
        return np.maximum(between, tent) + fall

    hem_ph = rng.uniform(0, 2 * np.pi)
    s = us / half

    def lengths(u):
        sx = u / half
        tail = 1 - .10 * sx ** 2 - .05 * sx ** 8          # shirt tails: longer in the middle
        wob = 1 + .012 * np.sin(5.3 * sx + hem_ph) + .008 * np.sin(11.1 * sx - hem_ph)
        return length * tail * wob

    # rows run from the front hem (row 0) over the top (row nf) to the back hem; each column spreads
    # its own length over the same rows, so the hems are the grid's first and last rows
    nf = max(8, int(round(float(lengths(0.0)) / step)))
    nb = max(6, int(round(length / (step * 1.6))))
    rows_i = np.arange(nf + nb + 1, dtype=float)

    def t_of(i, u):
        i = np.asarray(i, dtype=float)
        lf, lb = lengths(u), .98 * lengths(u)
        return np.where(i <= nf, -lf * (1 - i / nf), lb * (i - nf) / nb)

    def row_of(t, u):
        t = np.asarray(t, dtype=float)
        lf, lb = lengths(u), .98 * lengths(u)
        return np.where(t <= 0, nf * (1 + t / lf), nf + nb * t / lb)

    G = np.zeros((len(rows_i), len(us), 3))
    OUT = np.zeros_like(G)
    TT = np.zeros((len(rows_i), len(us)))
    for j, u in enumerate(us):
        L = float(lengths(u))
        t, path = _profile(F, u, float(top_height(u)), clear, L + .01, L, step=step * .5)
        tt = np.clip(t_of(rows_i, u), t[0], t[-1])
        TT[:, j] = tt
        yz = _resample(t, path, tt)
        # tangent and outward normal (rotate the tangent: (ty, tz) -> (tz, -ty))
        d = np.gradient(yz, axis=0)
        d = d / np.maximum(np.linalg.norm(d, axis=1, keepdims=True), 1e-12)
        out = np.stack([d[:, 1], -d[:, 0]], -1)
        G[:, j] = np.stack([np.full(len(tt), u), yz[:, 0], yz[:, 1]], -1)
        OUT[:, j] = np.stack([np.zeros(len(tt)), out[:, 0], out[:, 1]], -1)

    # ---- folds
    T = TT
    U = us[None, :]
    k = 9
    cs = np.concatenate([[-post, post], rng.uniform(-half * .9, half * .9, k - 2)])
    spread = np.concatenate([[-.28, .28], rng.uniform(-.25, .25, k - 2)])
    wid = np.concatenate([[.05, .05], rng.uniform(.025, .06, k - 2)])
    amp = np.concatenate([[.016, .016], rng.uniform(.005, .014, k - 2)])
    front = T < 0
    depth = np.abs(T)
    grow = smoothstep(0.0, .16, depth)
    disp = np.zeros_like(G[..., 0])
    for c, sp, w, a in zip(cs, spread, wid, amp):
        centre = c + sp * depth
        disp += ridges(U - centre, [0.0], [w * (1 + 1.2 * depth)], [a], sharp=1.8)[...]
    placket = np.exp(-(U / .03) ** 2)
    disp_front = disp * grow * (1 - .6 * placket)
    back_wave = (.012 * np.sin(U * 31 + 1.3) + .008 * np.sin(U * 57 + 4.0)) * grow
    D = np.where(front, disp_front, back_wave)
    # a raised placket down the front centre, stiff and flat
    pl = smoothstep(.022, .016, np.abs(U)) * front * smoothstep(.02, .05, depth)
    D = D + .0016 * pl
    # where the front runs onto the seat it has nothing to fill it: it crumples into soft rolls
    seatm = ((G[..., 1] < F.seat_y + .01) & front) * smoothstep(0.0, .03, F.seat_y + .01 - G[..., 1] + .03)
    seatm = seatm * smoothstep(.0, .05, T + lengths(U))          # the hem itself lies flat
    D = D + seatm * (.008 * np.maximum(0.0, np.sin(T * 48 + U * 11 + hem_ph)) ** 2
                     + .004 * np.sin(U * 37 - T * 19) ** 2)
    G = G + D[..., None] * OUT
    # past the posts the shirt is empty: front and back fall together into a flat double layer
    # hanging beside each post, instead of standing round a body
    au = np.abs(us)[None, :]
    yc_col = (top_height(us) - clear)[None, :]
    front_z = F.back_z(np.maximum(G[..., 1], F.seat_y + .1)) - clear     # below the seat, hang plumb
    back_z = F.back_z(yc_col) + clear + .004 * (yc_col - G[..., 1])
    mid = .5 * (front_z + back_z)
    wc = smoothstep(F.half_w + .002, F.half_w + .035, au)
    wc = wc * np.where(front, smoothstep(F.seat_y + .05, F.seat_y + .14, G[..., 1]), 1.0)
    target = mid + .0035 * np.tanh(T / .008) + .5 * D * np.sign(T + 1e-9)
    G[..., 2] = G[..., 2] * (1 - wc) + target * wc
    # with nothing inside, the flap swings in a little toward the post as it falls
    # and buckles softly from side to side, as a curtain does
    G[..., 0] -= np.sign(us)[None, :] * .45 * np.maximum(au - F.half_w, 0.0) * wc * smoothstep(0.0, .3, np.abs(T))
    buckle = .009 * np.sin(G[..., 1] * 23.0 + 2.1 * np.sign(us)[None, :] + hem_ph) * smoothstep(.05, .25, np.abs(T))
    G[..., 2] += buckle * wc * np.sign(T + 1e-9) * .6
    G[..., 0] += buckle * wc * np.sign(us)[None, :] * .5
    # the seat run droops where it passes beyond the seat's sides
    on_seat = (G[..., 1] < F.seat_y + .02) & front
    over = np.maximum(0.0, np.abs(G[..., 0]) - (F.seat_half - .01))
    G[..., 1] -= np.where(on_seat, .05 * smoothstep(0.0, .05, over), 0.0)
    # side seams: the outer columns close onto their mirror (front onto back)
    sw = .045
    wblend = .5 * smoothstep(half - sw, half, np.abs(us))
    mirror = np.zeros_like(G)
    for i in range(len(rows_i)):
        m = int(round(float(np.clip(nf - (i - nf) * nf / nb if i > nf else nf + (nf - i) * nb / nf, 0, len(rows_i) - 1))))
        mirror[i] = G[m]
    G = G * (1 - wblend[None, :, None]) + mirror * wblend[None, :, None]

    # stitch lines: slightly darker quads along the placket edges and the hem
    dark = tuple(.9 * v for v in col)

    def body_cols(i, j):
        if flip:
            j = len(us) - 2 - j
        u = .5 * (us[j] + us[j + 1])
        if TT[i, j] < -.04 and abs(abs(u) - .019) < step * .55:
            return dark
        return col

    world = F.world(G)
    flip = float((grid_normals(world) * (F.world(OUT) - F.o)).sum()) < 0
    cloth(body, inner, world[:, ::-1] if flip else world, col, lining, thickness=.0009, cols=body_cols)

    # ---- buttons down the placket (all done), and one at the collar band
    from scipy.interpolate import RegularGridInterpolator
    Nw = grid_normals(world) * (-1.0 if flip else 1.0)
    at_w = RegularGridInterpolator((rows_i, us), world)
    at_n = RegularGridInterpolator((rows_i, us), Nw)

    def on_body(tv, u):
        tv, u = np.broadcast_arrays(np.asarray(tv, dtype=float), np.asarray(u, dtype=float))
        q = np.stack([row_of(tv, u), u], -1)
        w, n = at_w(q), unit(at_n(q))
        return (w[0], n[0]) if q.ndim == 1 else (w, n)

    btn = []
    neck_front = .078
    for b in range(buttons):
        tv = -(neck_front + .075 + b * .1)
        if tv < -lengths(0.0) + .05:
            break
        c, n = on_body(tv, 0.0)
        button(btn_p, c + n * .0016, n, button_col, ref=F.x)
        btn.append(c)

    # ---- the collar: a band standing round the neck, and a leaf turned down over it with two points
    nphi = 96
    phis = np.linspace(0, 2 * np.pi, nphi + 1)[:-1]          # phi = 0 at the front of the neck
    cphi = np.cos(phis)
    tv = np.where(cphi >= 0, -neck_front * np.abs(cphi) ** 1.3, -.022 * cphi)
    base, bn = on_body(tv, .07 * np.sin(phis))
    up = F.y
    band_h = .032
    centre = base.mean(0)
    radial = unit((base - centre) - ((base - centre) @ up)[:, None] * up)
    rows = [base + bn * .0022 + up * h + radial * .003 * (h / band_h) for h in np.linspace(0, band_h, 7)]
    band = np.array(rows)
    cloth(collar_p, inner, orient(band, radial[None], closed=True), col, lining, thickness=.0009, closed=True)
    # the leaf starts from a rounded fold just above the band and falls outward; it is open at the
    # front, where its two points sit either side of the band's top button
    gap = .2
    lphi = np.linspace(gap, 2 * np.pi - gap, nphi + 1)
    a = np.arctan2(np.sin(lphi), np.cos(lphi))           # -pi..pi, 0 at the front
    lc = np.cos(lphi)
    top_l = np.stack([np.interp(lphi, np.append(phis, 2 * np.pi), np.append(band[-1][:, k], band[-1][0, k]))
                      for k in range(3)], -1)
    rad_l = unit(np.stack([np.interp(lphi, np.append(phis, 2 * np.pi), np.append(radial[:, k], radial[0, k]))
                           for k in range(3)], -1))
    point = smoothstep(.9, gap, np.abs(a))               # 1 at the front ends, 0 round the back
    depth = .029 + .04 * point                          # no deeper than the band, save at the points
    lean = .5 * point                                    # the points swing in toward the centre
    side_dir = unit(np.cross(up, rad_l)) * np.sign(a)[:, None]
    leaf = []
    for f in np.linspace(0, 1, 10):
        roll = .004 * np.sin(np.pi * min(1.0, f * 2.5))
        leaf.append(top_l + up * (.004 * (1 - f) ** 2) + rad_l * (roll + .016 * f + .004 * f * f)
                    - up * (depth * f ** 1.15)[:, None] - side_dir * (lean * .02 * f)[:, None])
    leaf = np.array(leaf)
    cloth(collar_p, inner, orient(leaf, rad_l[None] + up), col, lining, thickness=.0009)
    # collar button at the front of the band
    button(btn_p, band[3, 0] + radial[0] * .0012, unit(radial[0] + .1 * up), button_col, r=.0045, ref=F.x)

    # ---- sleeves
    cuffs, sleeves = [], []
    for side in (-1, 1):
        inverted = (inside_out_sleeve == "left" and side == -1) or (inside_out_sleeve == "right" and side == 1)
        _sleeve(F, side, half, clear, top_height, body, inner, cuff_p, btn_p, col, lining, button_col,
                inverted, rng, step, cuffs, sleeves)

    meshes = [body.mesh(P.body), inner.mesh(P.lining), collar_p.mesh(P.collar)]
    if len(cuff_p):
        meshes.append(cuff_p.mesh(P.cuff))
    meshes.append(btn_p.mesh(P.button, size=3))
    return Item(meshes, info={"buttons": np.array(btn), "collar": base, "cuffs": np.array(cuffs),
                               "sleeves": sleeves})


def _sleeve(F, side, half, clear, top_height, body, inner, cuff_p, btn_p, col, lining, button_col, inverted, rng,
            step, cuffs, sleeves):
    """One sleeve hanging from the shoulder down the front corner. Seen from the chair's front,
    the chair's +x is on the viewer's right, so side = -1 is the left sleeve."""
    # the shoulder seam sits on the dropped edge of the empty shoulder, beside the post
    sx = side * (half - .012)
    top = float(top_height(sx))
    yc = top - .012
    zc = float(F.back_z(yc)) - .006
    length = .44 if inverted else .60
    ph0 = rng.uniform(0, 2 * np.pi)
    # the centre line: out over the shoulder's edge, then straight down under its own weight (an
    # empty sleeve hangs plumb), swaying a little; it hangs clear of the chair's side
    xo = F.half_w + .064
    pts = [np.array([sx - side * .01, yc, zc]),
           np.array([side * (xo - .006), yc - .05, zc - .004]),
           np.array([side * xo, yc - .11, zc - .007])]
    drop = length - .14
    n_low = 6
    for k in range(1, n_low + 1):
        f = k / n_low
        pts.append(np.array([side * (xo + .005 * np.sin(f * 2.4 + ph0)), yc - .12 - drop * f,
                             zc - .008 + .005 * np.sin(f * 3.1 + ph0)]))
    pts = np.array(pts)
    # a smooth centre line through the points, resampled evenly
    from scipy.interpolate import CubicSpline
    seg = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s = np.concatenate([[0], np.cumsum(seg)])
    spline = CubicSpline(s, pts, bc_type="natural")
    fine = spline(np.linspace(0, s[-1], 400))
    sf = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(fine, axis=0), axis=1))])
    nrow = max(12, int(sf[-1] / (step * 1.1)))
    ss = np.linspace(0, sf[-1], nrow + 1)
    line = np.stack([np.interp(ss, sf, fine[:, a]) for a in range(3)], -1)
    sleeves.append(F.world(line))
    s = sf
    f = ss / s[-1]
    # cross-section: an empty sleeve falls flat, its two layers almost touching; wide, tapering to
    # the cuff, and turned so its flat face looks out to the front corner of the chair
    wide = np.interp(f, [0, .1, .3, 1], [.03, .06, .056, .046]) * (.92 if inverted else 1.0)
    thick = np.interp(f, [0, .1, .3, 1], [.006, .009, .008, .007]) * (1.25 if inverted else 1.0)
    na = max(24, int(2 * np.pi * .06 / step))
    th = np.linspace(0, 2 * np.pi, na + 1)[:-1]
    ph = rng.uniform(0, 2 * np.pi, 4)
    # bunching: rings at irregular places along the sleeve, each tilted a little
    nb = 8 if inverted else 4
    at = np.sort(rng.uniform(.18 if inverted else .55, .9, nb))
    bw = rng.uniform(.03, .06, nb) if inverted else rng.uniform(.02, .035, nb)
    ba = rng.uniform(.05, .11, nb) if inverted else rng.uniform(.03, .06, nb)
    tilt = rng.uniform(-1.0, 1.0, nb) if inverted else rng.uniform(-.5, .5, nb)
    turn = rng.uniform(0, 2 * np.pi, nb)
    G = np.zeros((len(ss), na, 3))
    for i in range(len(ss)):
        t = unit(line[min(i + 1, len(ss) - 1)] - line[max(i - 1, 0)])
        # across the flat sleeve: turned 25 degrees so its edge nearer the chair sits behind the
        # seat's corner and its flat face looks out to the front
        across = np.array([np.cos(.44), 0.0, -side * np.sin(.44)])
        e1 = unit(across - (across @ t) * t)
        e2 = np.cross(t, e1)
        twist = 9.0 if inverted else 4.0
        wob = (1 + (.09 if inverted else .05) * np.sin(2 * th + ph[2] + twist * f[i]) * smoothstep(.1, .3, f[i])
               + .03 * np.sin(5 * th + ph[3] - 2 * f[i]))
        ring = np.ones_like(th)
        for c, w, a, tl, tr in zip(at, bw, ba, tilt, turn):
            x = (f[i] - c - tl * .06 * np.cos(th - tr)) / w
            ring = ring + a * np.exp(-x * x)
        r1 = wide[i] * ring * wob
        r2 = thick[i] * (2 - wob) + .3 * wide[i] * (ring - 1)       # a bunch puffs the flat layers apart
        lens = np.sin(th) * (.35 + .65 * np.abs(np.sin(th)) ** .6)     # flattened, creased at the edges
        G[i] = F.world(line[i] + np.cos(th)[:, None] * r1[:, None] * e1 + lens[:, None] * r2[:, None] * e2)
    G0 = G
    G = orient(G, _radial(G), closed=True)
    if G is not G0:                                   # orient reversed the columns
        th = th[::-1]
    cloth(body, inner, G, col, lining, thickness=.0009, closed=True, inside_out=inverted)
    end = G[-1]
    end_c = end.mean(0)
    axis_end = unit(F.world(line[-1]) - F.world(line[-3]))
    if inverted:
        _turned_details(G, th, ss, side, axis_end, inner, cuff_p, btn_p, col, lining, button_col)
        cuffs.append(end_c)
        return
    # the cuff: a slightly fuller band, its open end showing the inside
    rows = []
    clen = .06
    for k, a in enumerate(np.linspace(0, 1, 10)):
        sc = 1.10 + .02 * np.sin(np.pi * a)
        rows.append(end_c + (end - end_c) * sc + axis_end * clen * a)
    C = orient(np.array(rows), _radial(np.array(rows)), closed=True)
    cloth(cuff_p, inner, C, col, lining, thickness=.0011, closed=True)
    # a fold at the cuff's top edge closing it onto the sleeve
    lip = np.array([end_c + (end - end_c) * .98, C[0]])
    cloth(cuff_p, inner, orient(lip, _radial(lip), closed=True), col, lining, thickness=.0009, closed=True)
    # cuff button on the outer side
    j = int(np.argmin(np.abs(th - (0.0 if side > 0 else np.pi))))
    cn = grid_normals(C, closed=True)
    button(btn_p, C[5, j], cn[5, j], button_col, r=.0045)
    cuffs.append(C.mean((0, 1)))


def _column(th, angle):
    """The column of a tube grid nearest the angle `angle` round it."""
    return int(np.argmin(np.abs((th - angle + np.pi) % (2 * np.pi) - np.pi)))


def _turned_details(G, th, ss, side, axis_end, inner, cuff_p, btn_p, col, lining, button_col):
    """What tells a turned sleeve from a plain one, even in greys: the seam allowance standing
    along its face, raw edge and stitch line showing, and the cuff, which will not turn, folded
    back over the end with its right side out and its button showing."""
    N = grid_normals(G, closed=True)
    n_rows = len(ss)
    clen = .056
    i_cuff = int(np.searchsorted(ss, ss[-1] - clen))
    # ---- the seam allowance: on the face toward the room, near the outer crease, pressed to one
    # side, its raw edge lifting off the sleeve
    th0 = 1.5 * np.pi + side * .45
    j = _column(th, th0)
    jn = _column(th, th0 + side * .25)
    i0 = max(1, int(.03 * n_rows))
    root = G[i0:i_cuff + 1, j]
    nn = N[i0:i_cuff + 1, j]
    toward = unit(G[i0:i_cuff + 1, jn] - root)
    toward = unit(toward - (toward * nn).sum(-1, keepdims=True) * nn)
    s = ss[i0:i_cuff + 1]
    w = (.010 + .0018 * np.sin(s * 37.0 + side) + .001 * np.sin(s * 91.0))[:, None]
    cols_w = [(0.0, .0007), (.35, .0013), (.7, .0021), (1.0, .0031)]
    flap = np.stack([root + toward * (w * a) + nn * h for a, h in cols_w], 1)
    raw = tuple(.74 * v for v in lining)
    under = tuple(.9 * v for v in lining)
    flap_o = orient(flap, nn[:, None, :])
    last = len(cols_w) - 2 if flap_o is flap else 0          # the free edge's quad, after any reversal
    cloth(inner, inner, flap_o, under, raw, thickness=.0005,
          cols=lambda i, k: raw if k == last else under)
    # the stitch line beside it: a thin dark thread on the sleeve
    sew = np.stack([root - toward * .0012 + nn * .0011, root - toward * .0026 + nn * .0011], 1)
    thread = tuple(.62 * v for v in lining)
    cloth(inner, inner, orient(sew, nn[:, None, :]), thread, thread, thickness=.0003)
    # ---- the turned cuff: a band over the last few centimetres, right side out
    off = .0032
    band = G[i_cuff:] + N[i_cuff:] * off
    stitch = tuple(.86 * v for v in col)
    nb_rows = len(band)
    cloth(cuff_p, inner, orient(band, N[i_cuff:], closed=True), col, lining, thickness=.0011, closed=True,
          cols=lambda i, k: stitch if i in (1, nb_rows - 3) else col)
    # the fold at the end, where the cloth turns back on itself
    lip = np.array([G[-1] + N[-1] * off * .5 * (1 - np.cos(p)) + axis_end * off * .9 * np.sin(p)
                    for p in np.linspace(0, np.pi, 7)])
    cloth(cuff_p, inner, orient(lip, _radial(lip), closed=True), col, lining, thickness=.0009, closed=True)
    # its button, on the face toward the room
    jb = _column(th, 1.5 * np.pi + side * .9)
    ib = len(band) // 2
    button(btn_p, band[ib, jb] + N[i_cuff + ib, jb] * .0011, N[i_cuff + ib, jb], button_col, r=.0042)


def _radial(G):
    """Outward directions for a tube grid: from each row's centre to its points."""
    return G - G.mean(axis=1, keepdims=True)

"""A thin silk slip lying on a floor: a flattened tube of cloth from the bodice's top edge to a flared
hem, gathered into soft ridges with narrow crests, with two ribbon straps lying in loops on the floor.
One strap can be broken: it then lies in two pieces with a small gap between two frayed ends.

The top layer carries the folds; the bottom layer lies flat on the floor. The hem is lifted a little
at one place so the reverse face (the `_lining` part) shows. The fold crests carry sheen as highlight
paths, which the renderer lights from the same light and lamps as everything else.
"""
import numpy as np

from atelier.checks.objects.cloth import PartNames, cloth, orient, ridges, smoothstep
from atelier.checks.objects.geometry import Parts, color, place, unit
from atelier.checks.objects.highlight import HighlightPath
from atelier.checks.objects.kit import Item

SILK = color(62, 18, 20)
SILK_IN = color(55, 12, 25)
_LEN = .92                       # cloth from the bodice's edge to the hem, in metres


def _half_width(v):
    return np.interp(v, [0, .12, .4, .7, _LEN], [.20, .19, .185, .22, .29])


class _Layout:
    """Where each point of the slip's material lies: v along the slip (0 at the bodice's edge,
    _LEN at the hem), u across it (0 in the middle). Floor coordinates before placing: the slip
    runs along +x in a slight S, the top layer's height is H(u, v)."""

    def __init__(self, rng):
        self.rng = rng
        self.bend = rng.uniform([.06, .03], [.12, .06]) * rng.choice([-1, 1], 2)
        k = 14
        self.rv = np.sort(rng.uniform(.06, _LEN - .05, k))
        self.slope = rng.uniform(-.9, .9, k)
        self.curve = rng.uniform(-1.5, 1.5, k)
        self.ra = rng.uniform(.008, .03, k)
        self.rw = rng.uniform(.03, .075, k)
        self.gather = rng.uniform(0, 2 * np.pi, 2)
        self.lo = rng.uniform(-1.0, -.2, k)
        self.hi = rng.uniform(.2, 1.0, k)
        self.flute_ph = rng.uniform(0, 2 * np.pi, 3)
        self.lift_u = rng.uniform(-.5, .5)

    def centre(self, v):
        """The slip's centre line on the floor (x, z) and its unit direction."""
        v = np.asarray(v, dtype=float)
        x = .8 * v
        z = self.bend[0] * np.sin(np.pi * v / _LEN) + self.bend[1] * np.sin(2 * np.pi * v / _LEN)
        dz = (self.bend[0] * np.pi / _LEN * np.cos(np.pi * v / _LEN)
              + self.bend[1] * 2 * np.pi / _LEN * np.cos(2 * np.pi * v / _LEN))
        d = np.stack([np.full_like(v, .8), dz], -1)
        return np.stack([x, z], -1), d / np.linalg.norm(d, axis=-1, keepdims=True)

    def ridge_line(self, k, s):
        """The crest of compression ridge k across the slip (s = u / half width in -1..1)."""
        return self.rv[k] + self.slope[k] * .1 * s + self.curve[k] * .02 * s * s

    def height(self, u, v):
        """Height of the top layer above the floor."""
        u, v = np.broadcast_arrays(np.asarray(u, dtype=float), np.asarray(v, dtype=float))
        hw = self.width(v)
        s = u / hw
        h = .003 + .003 * (1 - s * s)
        for k in range(len(self.rv)):
            env = smoothstep(self.lo[k] - .2, self.lo[k], s) * smoothstep(self.hi[k] + .2, self.hi[k], s)
            h = h + env * ridges(v - self.ridge_line(k, s), [0.0], [self.rw[k]], [self.ra[k]], sharp=1.7)
        flute = smoothstep(.55, _LEN, v)
        h = h + flute * (.006 * (1 + np.sin(s * 9.0 + self.flute_ph[0]))
                         + .003 * (1 + np.sin(s * 17.0 + self.flute_ph[1])))
        # the hem lifted at one place, so the reverse face shows
        lift = smoothstep(_LEN - .07, _LEN, v) * np.exp(-((s - self.lift_u) / .28) ** 2)
        return h + .028 * lift

    def width(self, v):
        """Half width with gathers: the edges wander in and out along the slip."""
        v = np.asarray(v, dtype=float)
        return _half_width(v) * (1 + .09 * np.sin(v * 11 + self.gather[0]) + .05 * np.sin(v * 27 + self.gather[1]))

    def top(self, u, v):
        """Height of the top layer as the body draws it: `height`, eased to the floor at the edges."""
        u, v = np.broadcast_arrays(np.asarray(u, dtype=float), np.asarray(v, dtype=float))
        s = np.clip(u / self.width(v), -1, 1)
        return self.height(u, v) * (1 - s * s) ** .175

    def point(self, u, v, h):
        c, d = self.centre(v)
        across = np.stack([-d[..., 1], d[..., 0]], -1)
        xz = c + across * np.asarray(u, dtype=float)[..., None]
        return np.stack([xz[..., 0], np.asarray(h, dtype=float), xz[..., 1]], -1)


def slip(at=(0.0, 0.0, 0.0), yaw=0.0, *, col=SILK, lining=SILK_IN, strap_col=None, strap_break=None, gap=.012,
         fray=6, broken_side=1, step=.005, seed=0, name="slip"):
    """A slip lying on the floor at at = (x, y, z) (the bodice's edge; the hem lies toward +x before
    yaw, in degrees as in `place`). strap_break: None, or the fraction (0, 1) along one strap where it
    parted; gap: metres between the two ends; fray: loose threads at each broken end; broken_side:
    which strap breaks (+1 or -1 across the slip). Meshes `name_body`, `name_lining`, `name_strap`.
    info: straps (centre lines), break (the two broken end points, or None), sheen (fold crests)."""
    if strap_break is not None and not 0 < strap_break < 1:
        raise ValueError("strap_break must be None or a fraction in (0, 1)")
    if gap < 0 or fray < 0 or broken_side not in (-1, 1):
        raise ValueError("gap and fray must not be negative; broken_side is +1 or -1")
    rng = np.random.default_rng(seed)
    P = PartNames(name)
    strap_col = col if strap_col is None else strap_col
    lay = _Layout(rng)
    body, inner, strap = Parts(), Parts(), Parts()

    # ---- the body: columns round the flattened tube, rows from the bodice's edge to the hem
    nth = max(40, int(2 * 2 * .22 / step))
    th = np.linspace(0, 2 * np.pi, nth + 1)[:-1]
    nv = max(40, int(_LEN / step))
    f = np.linspace(0, 1, nv + 1)
    hem_wob = rng.uniform(0, 2 * np.pi, 2)
    G = np.zeros((nv + 1, nth, 3))
    for j, t in enumerate(th):
        top = np.sin(t) > 0
        cu = np.cos(t)
        # the front's neckline dips in a shallow V; the hem is a little uneven
        v0 = .045 * max(0.0, 1 - abs(cu) / .45) if top else 0.0
        v1 = _LEN - .006 * (1 + np.sin(5 * cu + hem_wob[0])) - .004 * (1 + np.sin(11 * cu + hem_wob[1]))
        v = v0 + (v1 - v0) * f
        u = lay.width(v) * cu
        if top:
            h = lay.height(u, v) * np.sin(t) ** .35
        else:
            h = .0005 * np.ones_like(v) + .0004 * (1 + np.cos(t))
        G[:, j] = lay.point(u, v, h)
    G = orient(G, G - G.mean(axis=1, keepdims=True), closed=True)
    dark = tuple(.88 * c for c in col)

    def cols(i, j):                                  # a stitched band above the hem and below the edge
        return dark if i in (2, nv - 4) else col

    cloth(body, inner, G, col, lining, thickness=.0006, closed=True, cols=cols)

    # ---- sheen along the ridge crests
    highlights, crests = [], []
    for k in range(len(lay.rv)):
        s = np.linspace(max(-.95, lay.lo[k]), min(.95, lay.hi[k]), 40)
        v = lay.ridge_line(k, s)
        ok = (v > .05) & (v < _LEN - .02)
        if ok.sum() < 6:
            continue
        s, v = s[ok], v[ok]
        u = s * lay.width(v)
        h = lay.top(u, v)
        pts = lay.point(u, v, h + .0004)
        e = 1e-3
        du = lay.point(u + e, v, lay.top(u + e, v)) - lay.point(u - e, v, lay.top(u - e, v))
        dv = lay.point(u, v + e, lay.top(u, v + e)) - lay.point(u, v - e, lay.top(u, v - e))
        nrm = unit(np.cross(dv, du))
        nrm = np.where(nrm[:, 1:2] < 0, -nrm, nrm)
        crests.append(pts)
        highlights.append((pts, nrm, k))

    # ---- straps: ribbons in loops on the floor from the front edge round to the back edge
    straps, ends = [], None
    for side in (-1, 1):
        ua = side * .075
        v0 = .045 * max(0.0, 1 - abs(ua / float(lay.width(0.0))) / .45)
        front = lay.point(ua, v0, 0.0)
        hf = float(lay.height(ua, .006)) * .9
        base = front[[0, 2]]
        sw = rng.uniform(.8, 1.2)
        ctrl = np.array([[0, 0], [-.035, side * .012], [-.10, side * .05 * sw], [-.16, side * .03],
                         [-.15, -side * .02], [-.09, -side * .015], [-.03, side * .004], [.0, .0]])
        ctrl = ctrl + base
        from scipy.interpolate import CubicSpline
        cl = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(ctrl, axis=0), axis=1))])
        sp = CubicSpline(cl, ctrl, bc_type="natural")
        n = max(60, int(cl[-1] / (step * .5)))
        ss = np.linspace(0, cl[-1], n + 1)
        xz = sp(ss)
        y = .0007 + hf * np.exp(-(ss / .012) ** 2)          # rising onto the front edge at its start
        line = np.stack([xz[:, 0], y, xz[:, 1]], -1)
        straps.append(line)
        segs = [(line, False, False)]
        broken = strap_break is not None and side == broken_side
        if broken:
            L = ss[-1]
            # keep a short piece at each end however near it the strap parts, and keep the whole gap
            margin = 4 * (ss[1] - ss[0])
            cut = float(np.clip(strap_break * L, gap / 2 + margin, L - gap / 2 - margin))
            sa, sb = cut - gap / 2, cut + gap / 2

            def along(sv):
                return np.array([np.interp(sv, ss, line[:, k]) for k in range(3)])

            a = np.concatenate([line[ss < sa], along(sa)[None]])
            b = np.concatenate([along(sb)[None], line[ss > sb]])
            segs = [(a, False, True), (b, True, False)]
            ends = (a[-1], b[0])
        for seg, frayed_start, frayed_end in segs:
            _ribbon(strap, inner, seg, strap_col, lining, frayed_start, frayed_end, rng, fray, gap)

    def world(p):
        return place(p, yaw=yaw, at=at)

    meshes = []
    from atelier.checks.objects.camera import Mesh
    for parts, nm in ((body, P.body), (inner, P.lining), (strap, P.strap)):
        m = parts.mesh(nm, size=3 if parts is strap else 2)
        meshes.append(Mesh(m.name, world(m.vertices), m.triangles, m.color, world(m.tangents) - world(np.zeros(3)),
                           m.size, m.firm))
    turn = world(np.eye(3)) - world(np.zeros(3))
    sheen = tuple(min(1.0, .35 + .75 * c) for c in col)
    item = Item(meshes, info={"straps": [world(s) for s in straps],
                              "break": None if ends is None else tuple(world(e) for e in ends),
                              "sheen": [world(c) for c in crests]})
    for pts, nrm, k in highlights:
        item.highlights.append(HighlightPath(f"{P.body}_sheen{k}", world(pts), nrm @ turn, color=sheen,
                                             width=.0022, shine=18.0, seed=seed * 31 + k))
    return item


def _ribbon(parts, inner, line, col, back, fray_start, fray_end, rng, fray, gap, width=.0055):
    """A flat ribbon along a centre line lying on the floor (right face up); a frayed end narrows
    raggedly and sheds `fray` loose threads splayed past the cut, short enough not to bridge `gap`."""
    up = np.array([0.0, 1.0, 0.0])
    t = np.gradient(line, axis=0)
    t = t / np.maximum(np.linalg.norm(t, axis=1, keepdims=True), 1e-12)
    across = unit(np.cross(up, t))
    s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))])
    w = np.full(len(line), width)
    for frayed, dist in ((fray_start, s), (fray_end, s[-1] - s)):
        if frayed:
            rag = .45 + .35 * rng.random(len(line))
            w = w * np.where(dist < .003, rag, 1.0)
    # a slight twist where the ribbon rises at its start
    tilt = .35 * np.exp(-(s / .015) ** 2)
    a = across * np.cos(tilt)[:, None] + up * np.sin(tilt)[:, None]
    grid = np.stack([line - a * (w / 2)[:, None], line, line + a * (w / 2)[:, None]], 1)
    grid = orient(grid, up[None, None])
    cloth(parts, inner, grid, col, back, thickness=.0004)
    thread = tuple(min(1.0, 1.08 * c) for c in col)
    for frayed, k0, k1 in ((fray_start, 0, 1), (fray_end, len(line) - 1, len(line) - 2)):
        if not frayed:
            continue
        out = unit(line[k0] - line[k1])
        for _ in range(fray):
            off = rng.uniform(-.45, .45) * width
            ang = rng.uniform(-.6, .6)
            d = unit(out * np.cos(ang) + np.cross(up, out) * np.sin(ang))
            length = rng.uniform(.4, 1.0) * min(.009, .0015 + .42 * gap)   # never reaching across the gap
            curl = rng.uniform(-.25, .25)
            pts = []
            for q in np.linspace(0, 1, 7):
                dq = unit(d * np.cos(curl * q) + np.cross(up, d) * np.sin(curl * q))
                pts.append(line[k0] + across[k0] * off - out * .0015 + dq * length * q + up * .0001)
            pts = np.array(pts)
            tt = unit(np.gradient(pts, axis=0))
            ac = unit(np.cross(up, tt))
            tw = np.linspace(.00055, .0002, len(pts))
            g = np.stack([pts - ac * (tw / 2)[:, None], pts + ac * (tw / 2)[:, None]], 1)
            g = orient(g, up[None, None])
            cloth(parts, inner, g, thread, back, thickness=.0002)

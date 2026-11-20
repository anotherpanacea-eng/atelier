"""A bed with its covers and pillows, made or used, with impressions left by a simple body pose.

Bed-local metres: x across (left negative), z from the head end (z=0, at the headboard) to the
foot (z=length), y up from the floor. `bed(...)` builds the frame, a mattress in its fitted sheet,
one cover (a duvet or a blanket) and pillows, and places them with `at` and `yaw` like the other
object builders. The mattress top, the cover and each pillow are functions evaluated on a regular
grid, so dents, mounds, creases and rumples simply add. The cloth meshes carry per-vertex normals;
render with `atelier.checks.objects.softshade.soft_render` for smooth cloth (plain `render_items` works
too, faceted). See docs/bedding.md.
"""
from dataclasses import dataclass

import numpy as np

from atelier.checks.objects.camera import Mesh
from atelier.checks.objects.geometry import Parts, box_corners, cuboid, place, tube
from atelier.checks.objects.kit import Item
from atelier.checks.objects.softshade import vertex_normals

COLORS = {"frame": (.30, .25, .21), "sheet": (.86, .85, .82), "cover": (.66, .68, .71),
          "lining": (.80, .79, .76), "pillow": (.88, .87, .84), "hair": (.16, .13, .11)}


def _sstep(x, a, b):
    t = np.clip((np.asarray(x, dtype=float) - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _smax(a, b, k):
    """Smooth maximum of two fields with blend width k (metres)."""
    h = np.clip(.5 + .5 * (a - b) / k, 0, 1)
    return b + (a - b) * h + k * h * (1 - h)


def _pnorm(fields, p):
    if not fields:
        return 0.0
    acc = sum(np.maximum(f, 0) ** p for f in fields)
    return acc ** (1 / p)


def _seg_dist(x, z, a, b):
    """Distance in the x-z plane from points to the segment a-b, and the parameter along it."""
    ax, az = a
    dx, dz = b[0] - ax, b[1] - az
    L2 = dx * dx + dz * dz
    t = np.clip(((x - ax) * dx + (z - az) * dz) / L2, 0, 1) if L2 > 1e-12 else np.zeros_like(x)
    return np.hypot(x - ax - t * dx, z - az - t * dz), t


# ----------------------------------------------------------------------------- body pose
@dataclass(frozen=True)
class Capsule:
    """A flat capsule lying on the bed: segment a-b in bed x, z; half-width w; top height h above the
    mattress; press = how far it sinks the mattress."""

    a: tuple
    b: tuple
    w: float
    h: float
    press: float
    part: str = ""


@dataclass(frozen=True)
class Body:
    """A simple lying pose: a chain of capsules (head, torso, pelvis, thighs, shins, feet).

    x: the body's line across the bed; head_z: the head centre along it; pose "back" or "side";
    curl in [0, 1] draws the knees up (on the side only); facing = +1 or -1, the way a side
    sleeper faces (x); yaw (degrees) turns the body about the head; height scales it; build
    scales widths and depths. Nothing of it is drawn except, for a sleeper, the head if asked."""

    x: float = 0.0
    head_z: float = .24
    pose: str = "back"
    curl: float = 0.0
    facing: int = 1
    yaw: float = 0.0
    height: float = 1.72
    build: float = 1.0

    def __post_init__(self):
        if self.pose not in ("back", "side"):
            raise ValueError("pose must be 'back' or 'side'")
        if not 0 <= self.curl <= 1 or self.facing not in (1, -1):
            raise ValueError("curl must be in [0, 1] and facing +1 or -1")
        if not (self.height > 0 and self.build > 0):
            raise ValueError("height and build must be positive")

    def _turn(self, pts):
        c, s = np.cos(np.deg2rad(self.yaw)), np.sin(np.deg2rad(self.yaw))
        out = []
        for px, pz in pts:
            dx, dz = px - self.x, pz - self.head_z
            out.append((self.x + c * dx - s * dz, self.head_z + s * dx + c * dz))
        return out

    def capsules(self):
        k, g = self.height / 1.72, self.build
        x, z0 = self.x, self.head_z
        side = self.pose == "side"
        f = float(self.facing)
        caps = []

        def add(a, b, w, h, press, part):
            a, b = self._turn([a, b])
            caps.append(Capsule(a, b, w * g, h * g, press * g, part))

        add((x, z0), (x, z0 + .02 * k), .085, .17 if side else .2, 0.0, "head")
        if side:
            add((x, z0 + .19 * k), (x + f * .01, z0 + .42 * k), .13, .33, .05, "torso")
            add((x + f * .01, z0 + .44 * k), (x + f * .02, z0 + .6 * k), .1, .24, .04, "waist")
            add((x + f * .02, z0 + .64 * k), (x + f * .02, z0 + .82 * k), .14, .3, .055, "pelvis")
        else:
            add((x, z0 + .19 * k), (x, z0 + .44 * k), .19, .2, .04, "torso")
            add((x, z0 + .44 * k), (x, z0 + .6 * k), .15, .16, .035, "waist")
            add((x, z0 + .62 * k), (x, z0 + .82 * k), .17, .17, .05, "pelvis")
        hip = np.array([x + (f * .03 if side else 0), z0 + .84 * k])
        bend = np.deg2rad(75 * self.curl if side else 0)
        knee_bend = np.deg2rad(95 * self.curl if side else 0)
        for s in ((-1, 1) if not side else (0,)):
            h0 = hip + np.array([.075 * s, 0])
            th = np.array([f * np.sin(bend), np.cos(bend)]) * .43 * k
            knee = h0 + th
            sh = np.array([f * np.sin(bend - knee_bend), np.cos(bend - knee_bend)]) * .41 * k
            ankle = knee + sh
            foot = ankle + np.array([f * np.sin(bend - knee_bend), np.cos(bend - knee_bend)]) * .07 * k
            wide = 1.25 if side else 1.0
            add(tuple(h0), tuple(knee), .075 * wide, .26 if side else .15, .028, "thigh")
            add(tuple(knee), tuple(ankle), .055 * wide, .2 if side else .11, .016, "shin")
            add(tuple(ankle), tuple(foot), .045, .1 if side else .19, .008, "foot")
        return caps

    def head(self):
        """(centre x, centre z, radii (across, up, along)) of the head in bed coordinates."""
        c = self.capsules()[0]
        if self.pose == "side":
            return c.a[0], c.a[1], (.1 * self.build, .08 * self.build, .11 * self.build)
        return c.a[0], c.a[1], (.08 * self.build, .1 * self.build, .11 * self.build)


@dataclass(frozen=True)
class Pillow:
    """A pillow centred at bed (x, z). size = (across, along); loft = plump thickness; yaw degrees;
    dent = (dx, dz, depth, radius) in the pillow's own frame, or None; plump scales the loft;
    creases = how many creases a dent starts."""

    x: float
    z: float = .25
    size: tuple = (.66, .44)
    loft: float = .15
    yaw: float = 0.0
    dent: tuple | None = None
    plump: float = 1.0
    creases: int = 7


@dataclass(frozen=True)
class Crease:
    """A soft ridge (height > 0) or valley (height < 0) in cloth from p to q (bed x, z), with soft
    hollows either side; bend bows it sideways (a fraction of its length); fade "out" is strongest
    at p and dies toward q, "both" swells in the middle and tapers at both ends."""

    p: tuple
    q: tuple
    width: float = .02
    height: float = .008
    fade: str = "out"
    bend: float = 0.0


def _crease_field(x, z, creases):
    x = np.asarray(x, dtype=float)
    z = np.asarray(z, dtype=float)
    out = np.zeros_like(x)
    for c in creases:
        px, pz = c.p
        dx, dz = c.q[0] - px, c.q[1] - pz
        L = np.hypot(dx, dz)
        if L < 1e-9:
            continue
        reach = c.width * 3 + abs(c.bend) * L
        lo_x, hi_x = min(px, c.q[0]) - reach, max(px, c.q[0]) + reach
        lo_z, hi_z = min(pz, c.q[1]) - reach, max(pz, c.q[1]) + reach
        near = (x >= lo_x) & (x <= hi_x) & (z >= lo_z) & (z <= hi_z)
        if not near.any():
            continue
        rx, rz = x[near] - px, z[near] - pz
        t = (rx * dx + rz * dz) / (L * L)
        side = (rx * -dz + rz * dx) / L - c.bend * L * 4 * np.clip(t, 0, 1) * (1 - np.clip(t, 0, 1))
        r = side / c.width
        across = (1 - 1.2 * r * r) * np.exp(-r * r)
        tc = np.clip(t, 0, 1)
        if c.fade == "out":
            along = _sstep(t, -.04, .1) * (1 - tc) ** 1.2
        else:
            along = np.sin(np.pi * tc) ** .7
        along = along * _sstep(t, -.06, 0) * (1 - _sstep(t, 1, 1.06))
        out[near] += c.height * across * along
    return out


def _wrinkles(rng, n, box, amp, *, length=(.1, .42), width=(.012, .032), around=(), heading=None,
              spread=.6):
    """n seeded wrinkles (Creases) in box = (x0, x1, z0, z1): long, narrow, gently bent, ridges and
    valleys mixed. around = [(x, z, weight)] pulls them toward places; heading = a preferred
    direction in radians (with `spread`), otherwise any."""
    x0, x1, z0, z1 = box
    out = []
    for _ in range(n):
        if around and rng.random() < .6:
            cx, cz, w = around[rng.integers(len(around))]
            x, z = cx + rng.normal(0, w), cz + rng.normal(0, w)
        else:
            x, z = rng.uniform(x0, x1), rng.uniform(z0, z1)
        th = rng.uniform(0, np.pi) if heading is None else heading + rng.normal(0, spread)
        L = rng.uniform(*length)
        h = amp * rng.uniform(.35, 1.0) * (1 if rng.random() < .55 else -1)
        out.append(Crease((x - .5 * L * np.cos(th), z - .5 * L * np.sin(th)),
                          (x + .5 * L * np.cos(th), z + .5 * L * np.sin(th)),
                          width=rng.uniform(*width), height=h, fade="both", bend=rng.normal(0, .12)))
    return out


def _swell(x, z, rng, n, box, amp, size=(.15, .4)):
    """Broad, soft undulation: a seeded sum of wide bumps and hollows."""
    x0, x1, z0, z1 = box
    out = np.zeros_like(np.asarray(x, dtype=float))
    for _ in range(n):
        cx, cz, rho = rng.uniform(x0, x1), rng.uniform(z0, z1), rng.uniform(*size)
        out += amp * rng.uniform(-1, 1) * np.exp(-((x - cx) ** 2 + (z - cz) ** 2) / (rho * rho))
    return out


# ----------------------------------------------------------------------------- a body that has gone
def _imprint(X, Z, body, rng, bounds):
    """The hollow a body leaves: (depth field, positive down; creases).

    The weight sits in two places, so two bowls: one under the shoulder, one (the deepest) under
    the hip, each with a faint lip of pushed-up cloth. A quieter, flat-bottomed plane joins them
    under the waist, and the legs leave only a shallow trough that fades toward the feet. The
    folds tell pinned from loose: from each bowl's outer rim, where the weight held the cloth
    against the pull of the bed's edge, straight taut lines run out toward the nearer side; along
    the slack plane between the bowls and beside the legs the cloth lay loose and buckles in short,
    bent ridges that run with the body."""
    caps = {c.part: c for c in body.capsules()}
    side = body.pose == "side"
    a_edge, zh, zf = bounds

    def frame(c):
        d = np.subtract(c.b, c.a)
        n = np.hypot(*d)
        d = d / n if n > 1e-9 else np.array([0.0, 1.0])
        return d, np.array([-d[1], d[0]])

    def bowl(cx, cz, along_dir, rx, rz, depth):
        across_dir = np.array([-along_dir[1], along_dir[0]])
        u = (X - cx) * across_dir[0] + (Z - cz) * across_dir[1]
        v = (X - cx) * along_dir[0] + (Z - cz) * along_dir[1]
        q = np.hypot(u / rx, v / rz)
        sink = depth * np.clip(1 - q * q, 0, 1) ** 1.5
        lip = depth * .14 * np.exp(-((q - 1.12) / .2) ** 2)
        return sink, lip

    k = body.height / 1.72
    torso, pelvis = caps["torso"], caps["pelvis"]
    td, _ = frame(torso)
    pdir, _ = frame(pelvis)
    sh = np.add(torso.a, np.multiply(np.subtract(torso.b, torso.a), .3))
    hp = np.add(pelvis.a, np.multiply(np.subtract(pelvis.b, pelvis.a), .45))
    sh_depth = torso.press * (1.35 if side else 1.1)
    hp_depth = pelvis.press * (1.45 if side else 1.25)
    sh_r = (torso.w * (1.0 if side else .95), .15 * k)
    hp_r = (pelvis.w * (1.05 if side else 1.0), .14 * k)
    s_sink, s_lip = bowl(sh[0], sh[1], td, *sh_r, sh_depth)
    h_sink, h_lip = bowl(hp[0], hp[1], pdir, *hp_r, hp_depth)

    # the plane: flat-bottomed, a third as deep, between the two bowl centres
    d, t = _seg_dist(X, Z, tuple(sh), tuple(hp))
    pw = min(torso.w, pelvis.w) * .8
    plane = .32 * min(sh_depth, hp_depth) * _sstep(pw - d, 0, pw * .6) * _sstep(t, 0, .25) * _sstep(1 - t, 0, .25)
    legs = np.zeros_like(X)
    for c in body.capsules():
        if c.part in ("thigh", "shin"):
            d, t = _seg_dist(X, Z, c.a, c.b)
            amt = .26 if c.part == "thigh" else .14
            fall = 1 - .5 * t if c.part == "thigh" else 1 - .7 * t
            legs = np.maximum(legs, amt * hp_depth * fall * np.clip(1 - (d / (c.w * 1.5)) ** 2, 0, 1) ** 2)
    rest = np.maximum(plane, legs)
    depth = np.maximum(np.maximum(s_sink, h_sink), rest)
    lip = (s_lip * (1 - _sstep(h_sink + rest, 0, .006)) + h_lip * (1 - _sstep(s_sink + rest, 0, .006)))
    depth = depth - lip

    creases = []
    # pinned: taut, straight lines from each bowl's outer rim toward the nearer side of the bed
    for (cx, cz), along, (rx, rz), dep, n, toward in ((sh, td, sh_r, sh_depth, 2, -1),
                                                      (hp, pdir, hp_r, hp_depth, 3, 1)):
        out_x = -1.0 if cx < 0 else 1.0                  # the nearer side edge
        across = np.array([-along[1], along[0]])
        if across[0] * out_x < 0:
            across = -across
        for j in range(n):
            # start on the rim, spread over the outer half of the bowl
            phi = (j - (n - 1) / 2) * .55 + rng.normal(0, .1)
            # a point on the bowl's rim, in the body's own frame (across, along) then turned
            rim = across * np.cos(phi) * rx + along * np.sin(phi) * rz
            st = (cx + rim[0] * .9, cz + rim[1] * .9)
            # head out toward the nearer side edge, leaning to the nearer corner (the pinning
            # pulls diagonally); never back across the bowl toward the far side
            dirv = rim / max(np.hypot(*rim), 1e-9)
            ang = np.arctan2(dirv[1] + .25 * toward, out_x * max(dirv[0] * out_x, .5))
            reach = min(rng.uniform(.22, .4), max(.08, (a_edge - abs(st[0])) * 1.1))
            creases.append(Crease(st, (st[0] + np.cos(ang) * reach, st[1] + np.sin(ang) * reach),
                                  width=rng.uniform(.008, .012), height=-dep * rng.uniform(.07, .1),
                                  bend=rng.normal(0, .03)))
        # one short tension line across the inner rim, toward the middle of the bed
        dirv = -across
        st = (cx + dirv[0] * rx * .9, cz + dirv[1] * rx * .9)
        creases.append(Crease(st, (st[0] + dirv[0] * .12, st[1] + dirv[1] * .12 + .03 * toward),
                              width=.009, height=-dep * .06, bend=rng.normal(0, .03)))
    # loose: slack buckles beside the plane and the legs, running with the body
    span = np.subtract(hp, sh)
    L = np.hypot(*span)
    along = span / max(L, 1e-9)
    across = np.array([-along[1], along[0]])
    for sgn in (-1, 1):
        for _ in range(2):
            t0 = rng.uniform(.3, .62)
            c0 = np.add(sh, span * t0) + across * sgn * pw * rng.uniform(.8, 1.15)
            ln = rng.uniform(.1, .18)
            tilt = rng.normal(0, .3) + sgn * .25
            dv = along * np.cos(tilt) + across * np.sin(tilt)
            creases.append(Crease(tuple(c0 - dv * ln / 2), tuple(c0 + dv * ln / 2), width=rng.uniform(.012, .018),
                                  height=hp_depth * rng.uniform(.06, .1), fade="both", bend=rng.normal(0, .1)))
    for c in body.capsules():
        if c.part != "thigh":
            continue
        dl, ac = frame(c)
        for sgn in (-1, 1):
            t0 = rng.uniform(.35, .75)
            c0 = np.add(c.a, np.subtract(c.b, c.a) * t0) + ac * sgn * c.w * 1.3
            ln = rng.uniform(.13, .22)
            creases.append(Crease(tuple(c0 - dl * ln / 2), tuple(c0 + dl * ln / 2), width=rng.uniform(.012, .018),
                                  height=hp_depth * rng.uniform(.05, .08), fade="both", bend=rng.normal(0, .1)))
    return depth, creases


# ----------------------------------------------------------------------------- grids to meshes
def _grid_normals(P, hint):
    du = np.gradient(P, axis=1)
    dv = np.gradient(P, axis=0)
    n = np.cross(du, dv)
    ln = np.linalg.norm(n, axis=-1, keepdims=True)
    n = np.where(ln > 1e-14, n / np.maximum(ln, 1e-14), hint)
    flip = np.einsum("...i,...i->...", n, hint) < 0
    n[flip] = -n[flip]
    return n


def _stroke_dirs(normals, default):
    """Stroke directions for cloth: down the fall where it hangs, along the folds (the level
    direction) where it slopes, and `default` where it lies flat."""
    n = normals / np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
    d = np.broadcast_to(np.asarray(default, dtype=float), n.shape)
    level = np.cross(np.array([0.0, 1.0, 0.0]), n)
    slope = np.linalg.norm(level, axis=1)
    level = level / np.maximum(slope, 1e-9)[:, None]
    level *= np.sign(np.einsum("ij,ij->i", level, d) + 1e-12)[:, None]
    down = np.cross(n, level)
    down *= np.sign(-down[:, 1] + 1e-12)[:, None]
    w = _sstep(slope, .08, .35)[:, None]
    steep = _sstep(slope, .75, .92)[:, None]
    t = d * (1 - w) + w * (level * (1 - steep) + down * steep)
    bad = np.linalg.norm(t, axis=1) < 1e-6
    t[bad] = d[bad]
    return t


def _grid_mesh(name, P, hint, col, tangent, size=2):
    """Two triangles per grid quad, wound toward `hint` (per-vertex outward hints), with per-vertex
    normals from the grid. col = one colour or one per quad (R-1, C-1, 3)."""
    N = _grid_normals(P, hint)
    R, C = P.shape[:2]
    a, b, c, d = P[:-1, :-1], P[:-1, 1:], P[1:, 1:], P[1:, :-1]
    na, nb, nc, nd = N[:-1, :-1], N[:-1, 1:], N[1:, 1:], N[1:, :-1]
    cols = np.broadcast_to(np.asarray(col, dtype=float), (R - 1, C - 1, 3)).reshape(-1, 3)
    tg = _stroke_dirs((na + nb + nc + nd).reshape(-1, 3), tangent)
    tris, norms, tcol, ttan = [], [], [], []
    for (p, q, r), (m, n, o) in (((a, b, c), (na, nb, nc)), ((a, c, d), (na, nc, nd))):
        p, q, r = (v.reshape(-1, 3) for v in (p, q, r))
        m, n, o = (v.reshape(-1, 3) for v in (m, n, o))
        fn = np.cross(q - p, r - p)
        area = np.linalg.norm(fn, axis=1)
        swap = np.einsum("ij,ij->i", fn, m + n + o) < 0
        q2 = np.where(swap[:, None], r, q)
        r2 = np.where(swap[:, None], q, r)
        n2 = np.where(swap[:, None], o, n)
        o2 = np.where(swap[:, None], n, o)
        keep = area > 1e-10
        # a corner normal pointing through its own face (across a sharp roll) takes the face's
        unit = fn * np.where(swap, -1.0, 1.0)[:, None] / np.maximum(area, 1e-30)[:, None]
        m, n2, o2 = (np.where((np.einsum("ij,ij->i", c, unit) < .2)[:, None], unit, c) for c in (m, n2, o2))
        tris.append(np.stack([p, q2, r2], 1)[keep])
        norms.append(np.stack([m, n2, o2], 1)[keep])
        tcol.append(cols[keep])
        ttan.append(tg[keep])
    T = np.concatenate(tris)
    mesh = Mesh(name, T.reshape(-1, 3), np.arange(len(T) * 3).reshape(-1, 3), np.concatenate(tcol),
                np.concatenate(ttan), size)
    mesh.vertex_normals = np.concatenate(norms).reshape(-1, 3)
    return mesh


def _parts_mesh(name, parts, size=2, smooth=True):
    mesh = parts.mesh(name, size=size)
    if smooth:
        mesh.vertex_normals = vertex_normals(mesh.vertices, mesh.triangles, None)
    return mesh


def _placed(mesh, yaw, at):
    v = place(mesh.vertices, yaw, at)
    out = Mesh(mesh.name, v, mesh.triangles, mesh.color, place(mesh.tangents, yaw, (0, 0, 0)), mesh.size,
               mesh.firm)
    vn = getattr(mesh, "vertex_normals", None)
    if vn is not None:
        out.vertex_normals = place(vn, yaw, (0, 0, 0))
    return out


# ----------------------------------------------------------------------------- the bed
class _Wrap:
    """Maps (u, v) beyond the mattress's inner rounded rectangle over its edge and down.

    a: half-width of the inner rectangle; zh, zf: its head and foot; R: edge radius of this
    layer; top: the layer's height on the flat top; ext = (left, right, foot, head): how far the
    layer runs beyond the inner rectangle on each side (arc plus fall)."""

    def __init__(self, a, zh, zf, R, top, ext, droop=0.0):
        self.a, self.zh, self.zf, self.R, self.top, self.ext, self.droop = a, zh, zf, R, top, ext, droop

    def __call__(self, U, V):
        a, zh, zf, R = self.a, self.zh, self.zf, self.R
        qx, qz = np.clip(U, -a, a), np.clip(V, zh, zf)
        ex, ez = U - qx, V - qz
        d = np.hypot(ex, ez)
        corner = (np.abs(ex) > 1e-12) & (np.abs(ez) > 1e-12)
        th = np.arctan2(np.abs(ez), np.abs(ex))            # 0 = side, pi/2 = foot or head
        side_ext = np.where(ex < 0, self.ext[0], self.ext[1])
        end_ext = np.where(ez > 0, self.ext[2], self.ext[3])
        if corner.any():
            box = np.minimum(side_ext / np.maximum(np.cos(th), 1e-6), end_ext / np.maximum(np.sin(th), 1e-6))
            want = side_ext * np.cos(th) ** 2 + end_ext * np.sin(th) ** 2 + self.droop * np.sin(2 * th)
            d = np.where(corner, d * want / np.maximum(box, 1e-9), d)
        dirx = np.where(d > 1e-12, ex / np.maximum(np.hypot(ex, ez), 1e-12), 0.0)
        dirz = np.where(d > 1e-12, ez / np.maximum(np.hypot(ex, ez), 1e-12), 0.0)
        quarter = R * np.pi / 2
        ang = np.minimum(d / R, np.pi / 2)
        fall = np.maximum(d - quarter, 0)
        horiz = R * np.sin(ang)
        y = self.top - R + R * np.cos(ang) - fall
        P = np.stack([qx + dirx * horiz, y, qz + dirz * horiz], -1)
        N = np.stack([dirx * np.sin(ang), np.cos(ang), dirz * np.sin(ang)], -1)
        return P, N, fall, th, (ex, ez)


def _perimeter(U, V, ex, ez, th, a, zf, Rc=.12):
    """A continuous coordinate round the left side, the foot and the right side (metres)."""
    p = np.where(ex < 0, -V, 0.0)
    left_c = (ex < 0) & (ez > 0)
    p = np.where(left_c, -zf - th * Rc, p)
    foot = (ex == 0) & (ez > 0)
    p = np.where(foot, -zf - Rc * np.pi / 2 - (U + a), p)
    right_c = (ex > 0) & (ez > 0)
    p = np.where(right_c, -zf - Rc * np.pi / 2 - 2 * a - (np.pi / 2 - th) * Rc, p)
    right = (ex > 0) & (ez <= 0)
    p = np.where(right, -zf - Rc * np.pi - 2 * a - (zf - V), p)
    return p


def bed(at=(0.0, 0.0, 0.0), yaw=0.0, *, width=1.5, length=2.0, height=.56, mattress=.22, edge=.05,
        headboard=.5, frame=True, cover="duvet", drop=.30, top=.5, tuck=(True, True), tuck_foot=None,
        turn=(0.0, 0.0), diagonal=.5, use=(0.0, 0.0), sleepers=(), hollows=(), on_cover=False, head=True,
        creases=(), pillows=None, colors=None, res=.016, pillow_res=None, seed=4, name="bed"):
    """A bed, its covers and pillows (see the module notes and docs/bedding.md). Returns an Item:
    meshes <name>_frame, <name>_mattress, <name>_cover, <name>_cover_hem, <name>_pillow_<k>,
    <name>_pillow_<k>_seam and, for a sleeper with head=True, <name>_head_<k>."""
    if cover not in ("duvet", "blanket"):
        raise ValueError("cover must be 'duvet' or 'blanket'")
    if not all(np.isfinite(v) and v > 0 for v in (width, length, height, mattress, edge, res)):
        raise ValueError("bed dimensions must be positive")
    if height <= mattress or edge * 2 >= min(width, mattress * 2):
        raise ValueError("the mattress must fit under its top and its edge radius")
    if not edge < top < length - edge:
        raise ValueError("the cover's head edge (top) must lie on the mattress top")
    col = {**COLORS, **(colors or {})}
    W, L, H = width, length, height
    a, zh, zf = W / 2 - edge, edge, L - edge
    ct = .045 if cover == "duvet" else .012
    tuck = tuple(bool(t) for t in tuck)
    turn = tuple(max(0.0, float(t)) for t in turn)
    use = tuple(float(np.clip(u, 0, 1)) for u in use)
    tuck_eff = (tuck[0] and turn[0] == 0, tuck[1] and turn[1] == 0)
    tuck_foot = all(tuck_eff) if tuck_foot is None else bool(tuck_foot)
    sleepers, hollows = list(sleepers), list(hollows)

    def edge_fade(x, z):
        inx = a - np.abs(x)
        inz = np.minimum(z - zh, zf - z)
        return _sstep(np.minimum(inx, inz), 0, .12)

    def half(x, pair):
        t = _sstep(x, -.12, .12)
        return pair[0] * (1 - t) + pair[1] * t

    # --- fields on the mattress top, on a 1 cm raster (bed x, z) ------------------------------
    from scipy import ndimage as ndi
    step = .01
    gx = np.arange(-a, a + step / 2, step)
    gz = np.arange(zh, zf + step / 2, step)
    X, Z = np.meshgrid(gx, gz)
    fade = edge_fade(X, Z)
    u_r = half(X, use)
    box = (-a, a, zh, zf)
    area = W * L
    rng_s, rng_c, rng_f, rng_h = (np.random.default_rng([seed, k]) for k in (1, 2, 3, 4))

    def hollow_depth(bodies, spread=1.25, scale=1.0, soft=.012):
        """How far bodies press the surface down: a smooth union of capsule prints, softened
        by `soft` metres (the cloth bridging the print's edge)."""
        fields = []
        for body in bodies:
            for c in body.capsules():
                if c.press <= 0:
                    continue
                d, _ = _seg_dist(X, Z, c.a, c.b)
                q = d / (c.w * spread)
                fields.append(scale * c.press * np.clip(1 - q ** 2.6, 0, 1) ** 2)
        if not fields:
            return np.zeros_like(X)
        return ndi.gaussian_filter(_pnorm(fields, 3), soft / step) * fade

    def centres(bodies):
        return [((c.a[0] + c.b[0]) / 2, (c.a[1] + c.b[1]) / 2, .1 + c.w)
                for b in bodies for c in b.capsules() if c.part in ("torso", "pelvis", "thigh")]

    rng_i = np.random.default_rng([seed, 6])
    imprint = np.zeros_like(X)                  # bodies that have gone: shoulder and hip bowls
    hollow_creases = []
    for body in hollows:
        d_, c_ = _imprint(X, Z, body, rng_i, (a, zh, zf))
        imprint = imprint + d_
        hollow_creases += c_
    imprint = ndi.gaussian_filter(imprint, .008 / step) * fade
    calm = 1 - .75 * _sstep(imprint, .006, .025)   # the weight smoothed the cloth in the bowls

    used = max(use)
    sheet_r = -hollow_depth(sleepers) - imprint
    sheet_r = sheet_r + fade * (
        u_r * calm * _crease_field(X, Z, _wrinkles(rng_s, int(55 * area * used), box, .006,
                                                   around=centres(hollows + sleepers)))
        + _crease_field(X, Z, hollow_creases)
        + _swell(X, Z, rng_s, int(10 * area), box, .0025)
        + u_r * _swell(X, Z, rng_s, int(14 * area), box, .006, size=(.1, .25)))

    pillows = _default_pillows(W, pillows)
    pillows = _press_pillows(pillows, sleepers, hollows)

    support = np.full_like(X, -1.0)             # the cover rides over a pillow's front edge
    for p in pillows:
        c, s_ = np.cos(np.deg2rad(p.yaw)), np.sin(np.deg2rad(p.yaw))
        lx = (X - p.x) * c + (Z - p.z) * s_
        lz = -(X - p.x) * s_ + (Z - p.z) * c
        e = _pillow_e(lx / (p.size[0] / 2), lz / (p.size[1] / 2))
        support = np.maximum(support, np.where(e > 0, p.loft * (.34 + .66 * e * p.plump), -1.0))

    if on_cover:
        cov = -1.7 * imprint - hollow_depth(sleepers, 1.6, .7, .03)
        cov = cov + 1.6 * _crease_field(X, Z, hollow_creases) * fade
    else:
        cov = -.75 * ndi.gaussian_filter(imprint, .03 / step) - hollow_depth(sleepers, 1.5, .75, .04)
    puff = .009 if cover == "duvet" else .0025
    cov = cov + _swell(X, Z, rng_c, int(16 * area), box, puff, size=(.12, .35))
    cov = cov + _crease_field(X, Z, _wrinkles(rng_c, int(30 * area), box, .0025, length=(.06, .25),
                                              width=(.008, .018)))
    cov = cov + u_r * (calm if on_cover else 1) * _crease_field(
        X, Z, _wrinkles(rng_c, int(45 * area * used), box, .009, around=centres(hollows)))
    cov = cov * fade
    if sleepers:
        # the body as a height field, then the cover laid over it: a parabolic dilation lets the
        # cloth fall off the body and bridge the gaps (between the legs, behind the knees)
        body = np.zeros_like(X)
        for b in sleepers:
            for c in b.capsules():
                if c.part == "head":
                    continue
                d, _ = _seg_dist(X, Z, c.a, c.b)
                q = np.clip(d / c.w, 0, 1)
                body = np.maximum(body, (c.h - c.press) * np.sqrt(1 - q * q) * (d < c.w))
        k = 4.0 if cover == "duvet" else 8.0    # metres of fall per metre squared of reach
        rad = int(.32 / .02)
        yy, xx = np.mgrid[-rad:rad + 1, -rad:rad + 1] * .02
        struct = -k * (xx * xx + yy * yy)
        coarse = body[::2, ::2]
        drape = ndi.grey_dilation(coarse, structure=struct, mode="constant", cval=0.0)
        drape = np.repeat(np.repeat(drape, 2, 0), 2, 1)[:body.shape[0], :body.shape[1]]
        drape = ndi.gaussian_filter(np.maximum(drape, body), 2.0)
        drape = drape * _sstep(np.minimum(a + .1 - np.abs(X), zf + .1 - Z), 0, .2)
        w = _sstep(drape, .002, .025)           # only where the cloth is lifted: keeps hollows elsewhere
        cov = cov * (1 - w) + _smax(cov, drape - .003, .02) * w
        folds = []
        for b in sleepers:                      # the cover falls in folds off a sleeper
            for c in b.capsules():
                if c.part not in ("torso", "waist", "pelvis", "thigh", "shin"):
                    continue
                for _ in range(2 if c.part in ("thigh", "shin") else 3):
                    t = rng_h.uniform(.1, .9)
                    px, pz = c.a[0] + (c.b[0] - c.a[0]) * t, c.a[1] + (c.b[1] - c.a[1]) * t
                    for sgn in (-1, 1):
                        reach = rng_h.uniform(.2, .42)
                        ang = rng_h.normal(0, .3)
                        st = (px + sgn * (c.w * .6), pz)
                        folds.append(Crease(st, (st[0] + sgn * np.cos(ang) * reach, st[1] + np.sin(ang) * reach),
                                            width=rng_h.uniform(.02, .035), height=-rng_h.uniform(.008, .016),
                                            bend=rng_h.normal(0, .15)))
        cov = cov + _crease_field(X, Z, folds) * fade
    cov = cov + _crease_field(X, Z, list(creases)) * fade
    cov = _smax(cov, sheet_r + .002, .01)
    cov = _smax(cov, support - ct * .4, .03)
    flap_r = (_crease_field(X, Z, _wrinkles(rng_f, int(35 * area), box, .012, length=(.15, .55),
                                            width=(.02, .045), heading=0.0, spread=.35))
              + _swell(X, Z, rng_f, int(12 * area), box, .01, size=(.12, .3)))

    sheet_c = ndi.spline_filter(sheet_r, order=3)
    cov_c = ndi.spline_filter(cov, order=3)
    flap_c = ndi.spline_filter(flap_r, order=3)

    def sample(coef, x, z):
        x, z = np.asarray(x, dtype=float), np.asarray(z, dtype=float)
        rows, cols_ = (np.clip(z, zh, zf) - zh) / step, (np.clip(x, -a, a) + a) / step
        out = ndi.map_coordinates(coef, [rows.ravel(), cols_.ravel()], order=3, mode="nearest", prefilter=False)
        return out.reshape(x.shape)

    def sheet_field(x, z):
        return sample(sheet_c, x, z)

    def cover_field(x, z):
        return sample(cov_c, x, z)

    # --- the mattress in its fitted sheet -------------------------------------------------------
    R_m = edge
    fall_m = mattress - edge
    ext_m = R_m * np.pi / 2 + fall_m
    wrap_m = _Wrap(a, zh, zf, R_m, H, (ext_m, ext_m, ext_m, ext_m))
    um = _axis(-a - ext_m, a + ext_m, res, 1.0)
    vm = _axis(zh - ext_m, zf + ext_m, res * 1.15, 1.0)
    U, V = np.meshgrid(um, vm)
    P, N, fall, th, (ex, ez) = wrap_m(U, V)
    disp = sheet_field(np.clip(U, -a, a), np.clip(V, zh, zf)) * (fall <= 0) * (np.hypot(ex, ez) < 1e-9)
    P = P + N * disp[..., None]
    mattress_mesh = _grid_mesh(name + "_mattress", P, N, col["sheet"], (1, 0, 0))

    # --- the cover ------------------------------------------------------------------------------
    R_c = edge + ct
    quarter = R_c * np.pi / 2

    def side_ext(t):
        return quarter + (fall_m - .01 if t else drop)

    ext_c = (side_ext(tuck_eff[0]), side_ext(tuck_eff[1]), side_ext(tuck_foot), 0.0)
    droop = .06 if not tuck_foot else 0.0
    wrap_c = _Wrap(a, zh, zf, R_c, H + ct, ext_c, droop)
    uc = _axis(-a - ext_c[0], a + ext_c[1], res, 1.0)
    vc = _axis(top, zf + ext_c[2], res, 1.0)

    def cover_surface(U, V):
        P, N, fall, th, (ex, ez) = wrap_c(U, V)
        flat = (np.hypot(ex, ez) < 1e-9)
        x, z = np.clip(U, -a, a), np.clip(V, zh, zf)
        disp = cover_field(x, z) * flat
        # the hanging part: folds that open toward the hem, corners a little fuller
        side_tuck = np.where(ex < 0, tuck_eff[0], tuck_eff[1])
        tucked = np.where(ez > 0, np.where(np.abs(ex) > 1e-12, side_tuck & tuck_foot, tuck_foot), side_tuck)
        per = _perimeter(U, V, ex, ez, th, a, zf)
        frac = np.clip(fall / max(drop, 1e-6), 0, 1)
        waves = np.zeros_like(U)
        frng = np.random.default_rng(seed + 5)
        for _ in range(7):
            lam, ph, amp = frng.uniform(.14, .42), frng.uniform(0, 2 * np.pi), frng.uniform(.4, 1.0)
            waves += amp * np.sin(2 * np.pi * per / lam + ph + 1.5 * frac * frng.uniform(-1, 1))
        waves = (waves / 7 + .55).clip(0) ** 1.4
        corner = np.sin(2 * th) * (np.abs(ex) > 1e-12) * (np.abs(ez) > 1e-12)
        hang = np.where(tucked, -ct * .55 * _sstep(fall, 0, .04), (.012 + .05 * waves * (1 + 1.2 * corner)) * frac ** 1.3)
        disp = disp + hang
        P = P + N * disp[..., None]
        return P, N

    U, V = np.meshgrid(uc, vc)
    P, N = cover_surface(U, V)
    is_flap = np.zeros(U.shape, bool)
    if any(turn):
        wob = np.random.default_rng([seed, 9]).uniform(0, 2 * np.pi, 2)

        def fold_at(u):
            """z of the fold line at u: each half turned back by its `turn` at its outer side;
            diagonal = 0 folds straight across that half, 1 folds its corner back along a line
            from the middle of the head edge; never quite straight."""
            uu = np.clip(u, -a, a)
            reach = a + .1
            # straight across: blend the two turns inside the half turned further, so the less
            # turned half keeps its own amount right up to the middle
            w = min(.42, .6 * a)
            t = _sstep(uu, -w, .04) if turn[0] >= turn[1] else _sstep(uu, -.04, w)
            straight = turn[0] + (turn[1] - turn[0]) * t
            corner = turn[0] * np.clip((.1 - uu) / reach, 0, 1) + turn[1] * np.clip((.1 + uu) / reach, 0, 1)
            amount = (1 - diagonal) * straight + diagonal * corner
            wobble = .012 * np.sin(uu * 6.1 + wob[0]) + .006 * np.sin(uu * 13.7 + wob[1])
            return top + amount + wobble * _sstep(amount, 0, .1), amount

        # fold across the curve z = fold_at(u): measure each point's signed distance along the
        # curve's normal (in u, v), so a slanting fold reflects obliquely rather than per column.
        # Where the curve is steep (the turned half meeting the made one) the normal is held
        # within `lean` of the bed's length, so the flap does not swing over the made half.
        lean = .1 + 1.9 * diagonal
        e = 1e-3
        t_f, amount = fold_at(U)
        g = np.clip((fold_at(U + e)[0] - fold_at(U - e)[0]) / (2 * e), -lean, lean)
        norm = np.sqrt(1 + g * g)
        nu, nv = -g / norm, 1 / norm
        sd = (V - t_f) / norm
        qu, qv = U - sd * nu, V - sd * nv
        r = np.minimum(ct * .5 + .012, fold_at(qu)[1] / norm / np.pi)
        lower = sd >= 0
        rolled = (sd < 0) & (sd >= -np.pi * r)
        Pf, Nf = cover_surface(qu, qv)
        Pf2, _ = cover_surface(qu + e * nu, qv + e * nv)
        T = Pf2 - Pf
        T /= np.maximum(np.linalg.norm(T, axis=-1, keepdims=True), 1e-12)
        phi = np.where(r > 1e-9, -sd / np.maximum(r, 1e-9), 0.0)
        roll = Pf + (r * (1 - np.cos(phi)))[..., None] * Nf - (r * np.sin(phi))[..., None] * T
        roll_n = -np.cos(phi)[..., None] * Nf - np.sin(phi)[..., None] * T
        back = -sd - np.pi * r
        pu, pv = qu + back * nu, qv + back * nv
        Pu, Nu = cover_surface(pu, pv)
        # a thrown-back flap lies looser: its own rumple, lifting toward the roll
        lift = sample(flap_c, pu, pv) + .012 * np.exp(-np.maximum(back, 0) / .1)
        Pu = Pu + Nu * (2 * r + np.maximum(lift, -r * .8))[..., None]
        P = np.where(lower[..., None], P, np.where(rolled[..., None], roll, Pu))
        N = np.where(lower[..., None], N, np.where(rolled[..., None], roll_n, Nu))
        is_flap = ~lower
    # outward hints for the turned part point up off the cover, which is its lining side
    qcol = np.broadcast_to(np.asarray(col["cover"], float), (len(vc) - 1, len(uc) - 1, 3)).copy()
    flapq = is_flap[:-1, :-1] & is_flap[1:, 1:]
    qcol[flapq] = col["lining"]
    cover_mesh = _grid_mesh(name + "_cover", P, N, qcol, (1, 0, 0))
    hem = Parts()
    rad = ct * .5 if cover == "duvet" else .006
    for edge_pts, edge_n, ecol in ((P[0], N[0], col["lining"] if any(turn) else col["cover"]),
                                   (P[-1], N[-1], col["cover"]), (P[:, 0], N[:, 0], col["cover"]),
                                   (P[:, -1], N[:, -1], col["cover"])):
        path = edge_pts - edge_n * rad * .9
        keep = np.r_[True, np.linalg.norm(np.diff(path, axis=0), axis=1) > 1e-4]
        if keep.sum() >= 2:
            tube(hem, path[keep], rad, ecol, n=10)
    hem_mesh = _parts_mesh(name + "_cover_hem", hem)

    # --- frame and headboard (faceted solids) ---------------------------------------------------
    meshes = [mattress_mesh, cover_mesh, hem_mesh]
    if frame:
        fr = Parts()
        base_top = H - mattress
        cuboid(fr, box_corners((-W / 2 - .01, .09, -.01), (W + .02, base_top - .09, L + .02)), col["frame"])
        for px in (-W / 2 + .06, W / 2 - .1):
            for pz in (.05, L - .09):
                cuboid(fr, box_corners((px, 0, pz), (.04, .09, .04)), col["frame"])
        if headboard > 0:
            cuboid(fr, box_corners((-W / 2 - .04, .09, -.07), (W + .08, H + headboard - .09, .06)), col["frame"])
        meshes.append(fr.mesh(name + "_frame", size=1))

    # --- pillows and heads ----------------------------------------------------------------------
    pillow_info = []
    for k, p in enumerate(pillows):
        ground = H + float(np.mean(sheet_field(np.array([p.x]), np.array([p.z]))))
        body, seam, centre = _pillow(p, ground, col["pillow"], res=pillow_res or min(res * .75, .01),
                                     rng=np.random.default_rng(seed + 100 + k))
        body.name = f"{name}_pillow_{k}"
        seam.name = f"{name}_pillow_{k}_seam"
        meshes += [body, seam]
        pillow_info.append(centre)
    head_k = 0
    if head:
        for body in sleepers:
            hx, hz, rad3 = body.head()
            top_y = _pillow_top_at(pillows, hx, hz, H, sheet_field)
            Ph = _ellipsoid((hx, top_y + rad3[1] * .78, hz), rad3, n=36)
            meshes.append(_grid_mesh(f"{name}_head_{head_k}", Ph[0], Ph[1], col["hair"], (0, 0, 1)))
            head_k += 1

    meshes = [_placed(m, yaw, at) for m in meshes]
    corners = np.array([(-W / 2 - drop, 0, -.1), (W / 2 + drop, 0, -.1), (W / 2 + drop, 0, L + drop),
                        (-W / 2 - drop, 0, L + drop), (-W / 2, H + max(headboard, .3), -.1),
                        (W / 2, H + max(headboard, .3), -.1)])
    info = {"top": H, "pillows": [place(np.array(c), yaw, at) for c in pillow_info],
            "bodies": [b.capsules() for b in sleepers + hollows], "outline": place(corners, yaw, at),
            "local_to_world": lambda pts: place(pts, yaw, at)}
    return Item(meshes, info=info)


def _axis(lo, hi, step, _):
    n = max(2, int(np.ceil((hi - lo) / step)) + 1)
    return np.linspace(lo, hi, n)


def _default_pillows(W, pillows):
    if pillows is not None:
        return list(pillows)
    if W < 1.1:
        return [Pillow(0.0, size=(min(.66, W - .12), .44))]
    off = W / 4
    return [Pillow(-off, yaw=-1.5), Pillow(off, yaw=2.0)]


def _press_pillows(pillows, sleepers, hollows):
    """Dent each pillow under a body's head: deeper for a sleeper, shallower for a hollow."""
    out = []
    for p in pillows:
        dent = p.dent
        for bodies, depth in ((sleepers, .55), (hollows, .4)):
            for b in bodies:
                hx, hz, _ = b.head()
                c, s = np.cos(np.deg2rad(p.yaw)), np.sin(np.deg2rad(p.yaw))
                lx = (hx - p.x) * c + (hz - p.z) * s
                lz = -(hx - p.x) * s + (hz - p.z) * c
                if abs(lx) < p.size[0] / 2 and abs(lz) < p.size[1] / 2 and dent is None:
                    dent = (lx, lz, depth * p.loft, .13)
        out.append(Pillow(p.x, p.z, p.size, p.loft, p.yaw, dent, p.plump, p.creases))
    return out


def _pillow_e(s, t, p=2.6, q=.5):
    s, t = np.abs(np.asarray(s, float)), np.abs(np.asarray(t, float))
    return np.clip(1 - s ** p, 0, 1) ** q * np.clip(1 - t ** p, 0, 1) ** q


def _pillow_top_at(pillows, x, z, H, sheet_field):
    for p in pillows:
        c, s = np.cos(np.deg2rad(p.yaw)), np.sin(np.deg2rad(p.yaw))
        lx = (x - p.x) * c + (z - p.z) * s
        lz = -(x - p.x) * s + (z - p.z) * c
        if abs(lx) < p.size[0] / 2 and abs(lz) < p.size[1] / 2:
            ground = H + float(np.mean(sheet_field(np.array([p.x]), np.array([p.z]))))
            return float(_pillow_heights(p, np.array([lx]), np.array([lz]), ground, None)[0][0])
    return H + float(np.mean(sheet_field(np.array([x]), np.array([z]))))


def _pillow_heights(p, X, Z, ground, rng, creases=None, st=None):
    """Top and bottom heights of pillow p at its own-frame points X, Z. st = the grid's own (s, t)
    in [-1, 1] when X, Z are a pinched planform, so the loft closes exactly at the seam."""
    a, b = p.size[0] / 2, p.size[1] / 2
    s, t = (X / a, Z / b) if st is None else st
    e = _pillow_e(s, t)
    seam = ground + p.loft * .34
    top = seam + p.loft * .66 * e * p.plump
    bottom = seam - p.loft * .34 * np.clip(e * 2.4, 0, 1) ** .7
    if p.dent is not None:
        dx, dz, depth, rad = p.dent
        q = np.hypot((X - dx) / (rad * .92), (Z - dz) / (rad * 1.12))
        sink = depth * np.exp(-q ** 2.4) * _sstep(e, 0, .35)
        rim = depth * .2 * np.exp(-((q - 1.25) / .35) ** 2) * e
        ends = depth * .22 * np.abs(s) ** 2 * e
        top = top - sink + rim + ends
    if creases is not None:
        top = top + _crease_field(X, Z, creases) * _sstep(e, .05, .4)
    return top, bottom


def _pillow(p, ground, colr, *, res, rng):
    """Pillow p resting at height `ground`: (body mesh, seam mesh, centre) in bed coordinates."""
    a, b = p.size[0] / 2, p.size[1] / 2
    ns = max(24, int(2 * a / res))
    nt = max(18, int(2 * b / res))
    # a cosine spacing packs points toward the seam, where the surface turns fast
    s = np.sin(np.linspace(-np.pi / 2, np.pi / 2, ns))
    t = np.sin(np.linspace(-np.pi / 2, np.pi / 2, nt))
    S, T = np.meshgrid(s, t)
    pinch = .05
    X = S * a * (1 - pinch * (1 - T * T))
    Z = T * b * (1 - pinch * (1 - S * S))
    creases = []
    if p.dent is not None and p.creases:
        dx, dz, depth, rad = p.dent
        corners = [np.arctan2(sz * b - dz, sx * a - dx) for sx in (-1, 1) for sz in (-1, 1)]
        angles = list(corners) + list(rng.uniform(0, 2 * np.pi, max(0, p.creases - 4)))
        for k, ang in enumerate(angles[:max(p.creases, 4)]):
            ang = ang + rng.normal(0, .12)
            r0 = rad * rng.uniform(.75, 1.0)
            reach = rng.uniform(.6, 1.0) * np.hypot(a, b)
            start = (dx + r0 * np.cos(ang), dz + r0 * np.sin(ang))
            creases.append(Crease(start, (dx + (r0 + reach) * np.cos(ang), dz + (r0 + reach) * np.sin(ang)),
                                  width=rng.uniform(.01, .018), height=depth * rng.uniform(.06, .11)
                                  * (1 if k % 3 else -1)))
    top, bottom = _pillow_heights(p, X, Z, ground, rng, creases, st=(S, T))
    # puff: a little unevenness in the stuffing and a scallop along the seam
    puff = _swell(X, Z, rng, 8, (-a, a, -b, b), .005, size=(.08, .2))
    e = _pillow_e(S, T)
    # the case wrinkles: short folds running in from each corner, and a few fine ones anywhere
    ears = []
    for sx in (-1, 1):
        for sz in (-1, 1):
            for _ in range(3):
                ang = np.arctan2(-sz * b, -sx * a) + rng.normal(0, .35)
                st = (sx * a * rng.uniform(.82, .95), sz * b * rng.uniform(.75, .92))
                L = rng.uniform(.06, .16)
                ears.append(Crease(st, (st[0] + L * np.cos(ang), st[1] + L * np.sin(ang)), width=rng.uniform(.006, .011),
                                   height=rng.uniform(.002, .0045) * (1 if rng.random() < .6 else -1), bend=rng.normal(0, .2)))
    fine = _wrinkles(rng, 10, (-a * .8, a * .8, -b * .8, b * .8), .0022, length=(.05, .14), width=(.006, .012))
    top = top + puff * e + _crease_field(X, Z, ears + fine) * _sstep(e, .02, .3)
    seam_wave = .004 * np.sin(np.arctan2(T, S) * 9 + rng.uniform(0, 6))
    edge = 1 - _sstep(e, 0, .25)
    top = top + seam_wave * edge
    bottom = bottom + seam_wave * edge
    c, s_ = np.cos(np.deg2rad(p.yaw)), np.sin(np.deg2rad(p.yaw))

    def to_bed(X, Y, Z):
        return np.stack([p.x + X * c - Z * s_, Y, p.z + X * s_ + Z * c], -1)

    Pt = to_bed(X, top, Z)
    Pb = to_bed(X, bottom, Z)
    up = np.zeros_like(Pt)
    up[..., 1] = 1
    rad_out = to_bed(X, np.zeros_like(X), Z) - to_bed(np.zeros_like(X), np.zeros_like(X), np.zeros_like(X))
    rad_out = rad_out / np.maximum(np.linalg.norm(rad_out, axis=-1, keepdims=True), 1e-9)
    hint_t = up * e[..., None] + rad_out * (1 - e[..., None]) + 1e-6
    hint_b = -up * e[..., None] + rad_out * (1 - e[..., None]) + 1e-6
    top_mesh = _grid_mesh("pillow", Pt, hint_t, colr, (c, 0, s_))
    bot_mesh = _grid_mesh("pillow", Pb, hint_b, colr, (c, 0, s_))
    body = Mesh("pillow", np.concatenate([top_mesh.vertices, bot_mesh.vertices]),
                np.concatenate([top_mesh.triangles, bot_mesh.triangles + len(top_mesh.vertices)]),
                np.concatenate([top_mesh.color, bot_mesh.color]),
                np.concatenate([top_mesh.tangents, bot_mesh.tangents]), 2)
    body.vertex_normals = np.concatenate([top_mesh.vertex_normals, bot_mesh.vertex_normals])
    ring = np.concatenate([Pt[0, :], Pt[1:, -1], Pt[-1, ::-1][1:], Pt[::-1, 0][1:]])
    sp = Parts()
    tube(sp, ring, .0045, tuple(.93 * v for v in colr), n=8)
    seam = _parts_mesh("pillow_seam", sp, size=3)
    return body, seam, (p.x, float(top.max()), p.z)


def _ellipsoid(centre, radii, n=32):
    th = np.linspace(0, np.pi, n // 2 + 1)
    ph = np.linspace(0, 2 * np.pi, n + 1)
    TH, PH = np.meshgrid(th, ph, indexing="ij")
    d = np.stack([np.sin(TH) * np.cos(PH), np.cos(TH), np.sin(TH) * np.sin(PH)], -1)
    P = np.asarray(centre, float) + d * np.asarray(radii, float)
    return P, d

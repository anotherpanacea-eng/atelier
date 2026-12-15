"""Black technical pen on white paper, every twig drawn: the dense woodland pen drawing.

Reading for a painter, not a renderer. Read it with ``pen_ink.md``, then write your own pen and
trees. It shows one way to model the moves that make the manner read: ink that is opaque, so tone
is only how close the lines lie; a sheet that knows what stands nearer, so farther lines stop at a
trunk's edge; trees grown on a slow curve, not a random walk; bark laid as marks along the grain,
thick on the shadow side and leaving the lit rim as paper; and grass combed one way down a bank.

    rng = np.random.default_rng(7)
    sheet = Sheet(1100, 1400)
    limbs = []
    trunk(rng, (220, 930), 1250, 110, arch=0.05, arch_from=0.4, group="near", out=limbs, split=0.3)
    sheet.reserve_bodies(limbs, "near", hides=("far", "mid", "ground"))
    sheet.lay([(wobble(L.pts, 0.6, rng), 0.6) for L in limbs if L.wid.max() < 2.2], "near")
    for L in limbs:
        if L.wid.max() >= 2.2:
            sheet.lay(bark(L, rng, 0.85, 1.0), "near")
    img = sheet.finish()

Coordinates are picture pixels, (x, y) with y down. Widths are picture pixels.
"""
from __future__ import annotations

import math

import numpy as np
from PIL import Image, ImageDraw

PAPER = (247, 245, 239)      # white cartridge, a touch warm
INK = (20, 20, 24)           # pigment ink, opaque
LIGHT = (0.55, -0.83)        # unit vector toward the light: upper right and behind


class Limb:
    """A trunk, limb or root: a polyline with a width at each point and a depth group."""

    def __init__(self, pts, wid, group, level):
        self.pts = np.asarray(pts, float)
        self.wid = np.asarray(wid, float)
        self.group, self.level = group, level

    def frame(self, light=LIGHT):
        """Unit tangent and normal at each point; the normal points to the side facing the light."""
        d = np.gradient(self.pts, axis=0)
        t = d / (np.hypot(d[:, 0], d[:, 1])[:, None] + 1e-9)
        n = np.c_[-t[:, 1], t[:, 0]]
        n[(n @ np.asarray(light, float)) < 0] *= -1
        return t, n


class Sheet:
    """One sheet of paper. ``ink`` is coverage at supersample, 0 or 255: pen ink is opaque, so a
    grey is only lines lying close. ``reserve[g]`` is where something nearer than depth group ``g``
    stands; the draughtsman draws around it, so a farther line stops at the nearer form's edge
    (the white gap that keeps a trunk standing in front of the thicket)."""

    def __init__(self, width, height, supersample=3, groups=("far", "mid", "ground", "near")):
        self.w, self.h, self.s = width, height, supersample
        size = (width * supersample, height * supersample)
        self.ink = Image.new("L", size, 0)
        self.reserve = {g: Image.new("L", size, 0) for g in groups}

    def reserve_bodies(self, limbs, group, hides, margin=1.5, min_width=1.4):
        """Mark the bodies of ``group``'s limbs (wider than ``min_width``) so ``hides`` stop there.
        A trunk's foot is left open so the ground can run up to it."""
        s = self.s
        for L in limbs:
            if L.group != group or L.wid.max() < min_width:
                continue
            for g in hides:
                d = ImageDraw.Draw(self.reserve[g])
                for i in range(len(L.pts) - 1):
                    w = max(1, int(round((L.wid[i] + margin) * s)))
                    a, b = L.pts[i] * s, L.pts[i + 1] * s
                    d.line([tuple(a), tuple(b)], fill=255, width=w)
                    if L.level > 0 or i > len(L.pts) * 0.12:
                        d.ellipse([a[0] - w / 2, a[1] - w / 2, a[0] + w / 2, a[1] + w / 2], fill=255)

    def reserve_polygon(self, pts, hides):
        """Reserve a ground form (a bank's face) against the groups behind it."""
        for g in hides:
            ImageDraw.Draw(self.reserve[g]).polygon([(x * self.s, y * self.s) for x, y in pts], fill=255)

    def lay(self, strokes, group):
        """Draw ``(points, width)`` strokes for one depth group, around everything nearer. Width 0
        is a shape the pen fills solid (a leaf); a negative width is a line left as paper inside
        shapes filled in the same call (a leaf's vein)."""
        layer = Image.new("L", self.ink.size, 0)
        d = ImageDraw.Draw(layer)
        fill = Image.new("L", self.ink.size, 0)   # filled shapes; veins cut only these
        df = ImageDraw.Draw(fill)
        veins = []
        for pts, w in strokes:
            pts = np.asarray(pts, float) * self.s
            if len(pts) < 2:
                continue
            if w == 0:
                df.polygon([tuple(p) for p in pts], fill=255)
            elif w < 0:
                veins.append((pts, -w))
            else:
                width = max(1, int(round(w * self.s)))
                d.line([tuple(p) for p in pts], fill=255, width=width,
                       joint="curve" if width > 3 else None)
        for pts, w in veins:
            df.line([tuple(p) for p in pts], fill=0, width=max(1, int(round(w * self.s))))
        clip = np.asarray(self.reserve[group], np.uint8) > 127
        both = np.maximum(np.asarray(layer, np.uint8), np.asarray(fill, np.uint8))
        lay = np.where(clip, 0, both)
        self.ink = Image.fromarray(np.maximum(np.asarray(self.ink, np.uint8), lay))

    def coverage(self):
        return np.asarray(self.ink.resize((self.w, self.h), Image.LANCZOS), float) / 255

    def finish(self, paper=PAPER, ink=INK):
        cov = self.coverage()[..., None]
        img = np.asarray(paper, float) * (1 - cov) + np.asarray(ink, float) * cov
        return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def wobble(pts, amp, rng, step=5.0):
    """Resample a polyline every ``step`` px and let it drift sideways by up to ``amp`` px, both
    ends kept where they were: a hand's pull, not a ruler's."""
    pts = np.asarray(pts, float)
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(pts, axis=0).T))]
    if run[-1] < 1:
        return pts
    n = int(run[-1] / step)
    if n < 3:
        return pts                      # too short to wander: keep its own bends
    at = np.linspace(0, run[-1], n)
    xy = np.c_[np.interp(at, run, pts[:, 0]), np.interp(at, run, pts[:, 1])]
    dd = np.gradient(xy, axis=0)
    nrm = np.c_[-dd[:, 1], dd[:, 0]] / (np.hypot(dd[:, 0], dd[:, 1])[:, None] + 1e-9)
    drift = np.cumsum(rng.normal(0, 1, n))
    drift -= np.linspace(drift[0], drift[-1], n)
    drift *= amp / (np.abs(drift).max() + 1e-9)
    return xy + nrm * drift[:, None]


def grow(rng, base, ang, length, width, lean, group, out, level=1, scale=1.0, bend=0.04,
         maxlevel=6, fork_from=0.2, kids=(2, 4)):
    """A limb from ``base`` heading ``ang`` (radians; up is -pi/2) that swings toward ``lean``,
    tapering, mostly straight between knots, forking into thinner limbs down to twigs. Appends
    Limb objects to ``out``."""
    step = max(2.5, 7 * scale)
    n = max(3, int(length / step))
    pts, a = [np.asarray(base, float)], ang
    for _ in range(n):
        pull = (lean - a + math.pi) % (2 * math.pi) - math.pi     # the short way round
        a += (rng.normal(0, 0.16) if rng.random() < 0.12 else rng.normal(0, 0.03)) + pull * bend
        pts.append(pts[-1] + step * np.array([math.cos(a), math.sin(a)]))
    pts = np.asarray(pts)
    wid = width * np.linspace(1.0, 0.35 if level < 2 else 0.15, len(pts)) ** 0.9
    out.append(Limb(pts, wid, group, level))
    if level >= maxlevel or width < 0.5:
        return
    for _ in range(int(rng.integers(*kids)) + (1 if level >= 2 else 0)):
        f = rng.uniform(fork_from, 0.95)
        j = min(len(pts) - 2, int(f * (len(pts) - 1)))
        d = pts[j + 1] - pts[j]
        side = rng.choice([-1, 1])
        cw = wid[j] * rng.uniform(0.38, 0.7)
        if cw < 0.45 and level > 2:
            continue
        cl = (length * (1 - f) * rng.uniform(0.55, 1.0) + length * 0.12) * (1.0 if level < 3 else 0.7)
        grow(rng, pts[j], math.atan2(d[1], d[0]) + side * rng.uniform(0.3, 0.85), cl, cw,
             lean + side * rng.uniform(0.05, 0.5), group, out, level + 1, scale, bend * 1.1,
             maxlevel, 0.15, kids)


def trunk(rng, base, height, width, arch, arch_from, group, out, scale=1.0, maxlevel=6,
          kids=(2, 4), fork_from=0.45, flare=1.0, split=None):
    """A trunk on a slow curve: upright from the ground, then swinging by ``arch`` radians
    (negative leans left) from ``arch_from`` of its height, with a long low wander built from two
    slow waves (a random walk reads as a noodle). The foot flares. ``split`` (a fraction of the
    height) divides it there into two limbs of near its own girth, as an old beech does; otherwise
    it forks high into thinner limbs. Appends Limb objects to ``out``."""
    n = max(8, int(height / (7 * scale)))
    s = np.linspace(0, 1, n)
    ph = rng.uniform(0, 6.3, 2)
    wander = 0.11 * np.sin(2.6 * np.pi * s + ph[0]) + 0.06 * np.sin(5.3 * np.pi * s + ph[1])
    wander *= np.clip(s / 0.2, 0, 1) ** 2          # eased in, so the foot stands upright
    ramp = np.clip((s - arch_from) / max(1e-6, 1 - arch_from), 0, 1)
    ang = -np.pi / 2 + arch * ramp ** 1.6 + wander + rng.normal(0, 0.02) * np.clip(s / 0.2, 0, 1)
    pts = np.cumsum(np.c_[np.cos(ang), np.sin(ang)] * (height / n), axis=0)
    pts = np.r_[[np.zeros(2)], pts][:-1] + np.asarray(base, float)
    wid = width * (1 - 0.6 * s ** 1.2) * (1 + flare * 0.45 * np.exp(-s * 14))
    if split is not None:
        j = int(split * (n - 1))
        wid *= 1 - 0.32 * np.clip((s - s[j] + 0.04) / 0.12, 0, 1)
        side = 1 if arch <= 0 else -1
        grow(rng, pts[j], ang[j] + side * rng.uniform(0.35, 0.55), height * (1 - split) * 0.95,
             wid[j] * 0.95, ang[j] + side * 0.25, group, out, 1, scale, 0.025, maxlevel, 0.3, kids)
    out.append(Limb(pts, wid, group, 0))
    for i in range(int(rng.integers(*kids)) + 1):
        f = rng.uniform(fork_from, 0.92)
        j = int(f * (n - 1))
        side = -1 if i % 2 else 1
        grow(rng, pts[j], ang[j] + side * rng.uniform(0.25, 0.7), height * (1.05 - f) * rng.uniform(0.6, 1.0),
             wid[j] * rng.uniform(0.4, 0.7), ang[j] + side * rng.uniform(0.1, 0.4), group, out, 1,
             scale, 0.04, maxlevel, 0.2, kids)


def _facing(n, light):
    """How squarely each normal faces the light, 0..1 (full beyond about 20 degrees off it). Where a limb runs along the light both its
    sides are lit alike, so the dense edge must fade out there instead of jumping sides."""
    lv = np.asarray(light, float)
    return np.minimum(1.0, np.abs(n @ (lv / (np.hypot(*lv) + 1e-9))) / 0.35)


def _place(limb, rng):
    """A place along the limb, drawn by area: a wide foot takes more marks than a thin top."""
    seg = np.hypot(*np.diff(limb.pts, axis=0).T)
    area = np.r_[0, np.cumsum(0.5 * (limb.wid[:-1] + limb.wid[1:]) * seg)]
    a = rng.uniform(0, area[-1])
    j = int(np.clip(np.searchsorted(area, a) - 1, 0, len(area) - 2))
    f = (a - area[j]) / max(1e-9, area[j + 1] - area[j])
    return j, f


def bark(limb, rng, density, nib, light=LIGHT, lit=1.0, twist=0.0):
    """Bark marks for one limb: short wavy pulls along the grain, thick on the side turned from the
    light and thinning to flecks toward it, the lit rim left as paper, and now and then a broken
    ring across the form, bowed to show it is round. Each mark's place is drawn continuously along
    the limb: snapping marks to the limb's vertices lines them up into rows like tank tread.

    ``lit`` (0..1) is how much light reaches the limb at all. In shade the side toward the light
    is a lighter grey, not paper: a trunk in the shade with a white half reads as cut out of card.
    ``twist`` (radians) slants the grain across the form, most at the middle, for a trunk that
    spirals. Returns ``(points, width)`` strokes."""
    t, n = limb.frame(light)
    face = _facing(n, light)
    seg = np.hypot(*np.diff(limb.pts, axis=0).T)
    area = float(np.sum(0.5 * (limb.wid[:-1] + limb.wid[1:]) * seg))
    strokes = []
    for _ in range(int(area * density / max(nib * 5.0, 1.0))):
        j, f = _place(limb, rng)
        c0 = limb.pts[j] * (1 - f) + limb.pts[j + 1] * f
        wj = limb.wid[j] * (1 - f) + limb.wid[j + 1] * f
        u = rng.uniform(-1, 1)                      # -1 shadow side, +1 lit side
        ue = u * face[j]                            # sides alike where the limb runs along the light
        keep = 0.98 - (0.55 + 0.4 * lit) * ((ue + 1) / 2) ** (1.4 - 0.6 * lit)
        if ue > 0.75:
            keep *= 0.1                             # the lit rim stays paper
        if ue < 0.9:
            keep = max(keep, 0.3 * (1 - lit))       # in shade the lit side is grey
        if rng.random() > keep:
            continue
        c = c0 + n[j] * u * wj / 2
        if rng.random() < 0.07 and wj > 10:
            ln = rng.uniform(0.15, 0.4) * wj
            uc = float(np.clip(u, -(1 - ln / wj), 1 - ln / wj))   # both ends inside the limb
            c = c0 + n[j] * uc * wj / 2
            strokes.append((np.array([c - n[j] * ln / 2, c + t[j] * ln * 0.12, c + n[j] * ln / 2]), nib))
            continue
        ln = rng.uniform(3, 11) * (0.5 + 0.5 * min(1, wj / 30))
        a = math.atan2(t[j, 1], t[j, 0]) + twist * math.sqrt(max(0.0, 1 - u * u)) + rng.normal(0, 0.18)
        dv = np.array([math.cos(a), math.sin(a)])
        pts = [c - dv * ln / 2 + dv * ln * i / 3 + n[j] * rng.normal(0, 0.5) for i in range(4)]
        strokes.append((np.array(pts), nib))
    return strokes


def combed_grass(rng, region, count, lean, length, nib, density=None):
    """Grass on a bank, combed: one to three long fine blades from each root point, all leaning
    with the slope (``lean(x, y)``, radians) and bending at the tip. ``density(x, y)`` (0..1)
    thins it where the bank catches light. Short fans of three to six strokes read as a pattern of
    little glyphs; long blades brushed one way read as a pelt. Returns ``(points, width)``."""
    (x0, x1), (y0, y1) = region
    strokes = []
    for _ in range(count):
        x, y = rng.uniform(x0, x1), rng.uniform(y0, y1)
        if density is not None and rng.random() > density(x, y):
            continue
        base_a = lean(x, y)
        for _ in range(int(rng.integers(1, 4))):
            a = base_a + rng.normal(0, 0.16)
            ln = length(x, y) * rng.uniform(0.7, 1.3)
            bend = rng.normal(0, 0.35)
            root = (x + rng.normal(0, 1.2), y)
            pts = [root] + [(root[0] + ln * s * math.cos(a + bend * s * s),
                             root[1] + ln * s * math.sin(a + bend * s * s)) for s in np.linspace(0.25, 1, 4)]
            strokes.append((np.array(pts), nib))
    return strokes


def shadow_crossing(limb, rng, per_px=0.55, nib=0.8, light=LIGHT):
    """The last pass on a near trunk: strokes from the shadow edge in toward the middle at a slant,
    placed at random along the limb. Laid at a fixed step from the edge they form a ladder; at
    random places with random reach they cross the bark into a dark that still has paper in it."""
    t, n = limb.frame(light)
    face = _facing(n, light)
    run = np.r_[0, np.cumsum(np.hypot(*np.diff(limb.pts, axis=0).T))]
    strokes = []
    for _ in range(int(run[-1] * per_px)):
        s = rng.uniform(0, run[-1])
        j = int(np.clip(np.searchsorted(run, s) - 1, 0, len(run) - 2))
        if rng.random() > face[j]:
            continue                                # no shadow side where it runs along the light
        f = (s - run[j]) / max(1e-6, run[j + 1] - run[j])
        c = limb.pts[j] * (1 - f) + limb.pts[j + 1] * f
        wj = limb.wid[j] * (1 - f) + limb.wid[j + 1] * f
        u0 = -1.0 + rng.uniform(0, 0.1)
        u1 = rng.uniform(-0.75, -0.05) if rng.random() < 0.8 else rng.uniform(-0.1, 0.35)
        a0 = c + n[j] * u0 * wj / 2
        a1 = c + n[j] * u1 * wj / 2 + t[j] * rng.normal(0, 0.18) * wj * (u1 - u0)
        strokes.append((np.array([a0, (a0 + a1) / 2 + t[j] * rng.normal(0, 1.5), a1]), nib))
    return strokes


def heaved_roots(rng, base, width, downhill, count=4, group="near"):
    """Roots heaved up out of a bank: thick and short, spreading sideways from the trunk's foot and
    turning down the slope (``downhill``, radians). Draw each as a limb, with bark, and lay crossing
    under its shadow edge where it lifts off the ground. Roots aimed straight down read as stilts;
    roots that spread and then turn downhill read as gripping. Returns Limb objects."""
    out = []
    for i in range(count):
        side = (i / max(1, count - 1)) * 2 - 1
        a = downhill - side * rng.uniform(0.8, 1.15)   # outward: right of the foot turns right
        start = np.asarray(base, float) + [side * width * 0.42, -width * 0.12 * (1 - abs(side))]
        pts = [start]
        for _ in range(max(4, int(rng.uniform(0.6, 1.1) * width / 6))):
            a += (downhill - a) * 0.12 + rng.normal(0, 0.05)
            pts.append(pts[-1] + 6 * np.array([math.cos(a), math.sin(a)]))
        w0 = width * rng.uniform(0.28, 0.4)
        out.append(Limb(pts, w0 * np.linspace(1, 0.25, len(pts)) ** 0.8, group, 5))
    return out


def depth_fraction(k, near=1.0, far=6.0):
    """Perspective along a receding wall: a fraction ``k`` of the way in depth (0 near, 1 far) as a
    fraction of the way across the sheet. Equal steps in depth crowd together into the distance;
    spacing bricks evenly on the sheet flattens the wall into a pattern."""
    z = near + (far - near) * k
    return (1 / near - 1 / z) / (1 / near - 1 / far)


def wall_point(corners, k, v):
    """A point on a wall face given by four corners (``nb``, ``nt``: near bottom and top; ``fb``,
    ``ft``: far), ``k`` in depth and ``v`` up the wall (0 foot, 1 top). Put the near corners well
    off the sheet, so the wall runs on past the viewer instead of ending in a corner on the page.
    The depth spacing comes from the wall's own convergence (near height over far height), so the
    bricks shrink as fast as the wall does."""
    near_h = np.hypot(*(np.asarray(corners["nt"], float) - corners["nb"]))
    far_h = np.hypot(*(np.asarray(corners["ft"], float) - corners["fb"]))
    u = depth_fraction(k, 1.0, max(1.0 + 1e-6, near_h / max(far_h, 1e-6)))
    b = corners["nb"] * (1 - u) + corners["fb"] * u
    t = corners["nt"] * (1 - u) + corners["ft"] * u
    return b * (1 - v) + t * v


def brick_courses(corners, rng, courses=70, bricks=42, dark=None, nib=0.95):
    """Brick in pen on a receding wall: course lines converging into the distance, a little broken
    where mortar has gone; head joints in stretcher bond, staggered course by course; tone by
    hatching single bricks through, more of them where ``dark(k, v)`` (0..1) is high. Tone laid as
    a diagonal crossing over the whole wall hides the brick under a pelt of hair; hatch brick by
    brick and keep any crossing to the wall's foot. Returns ``(points, width)`` strokes."""
    strokes = []
    for c in range(courses):
        v = c / courses
        pts = np.array([wall_point(corners, k, v) for k in np.linspace(0, 1, 120)])
        for idx in np.array_split(np.arange(len(pts)), 14):
            # Each piece runs on to the next piece's first point, so only a dropped piece
            # leaves a gap where mortar has gone.
            if rng.random() < 0.93:
                strokes.append((wobble(pts[idx[0]: idx[-1] + 2], 0.5, rng), nib))
        step = 1 / bricks
        for b_i in range(bricks):
            k = step * b_i + (step / 2) * (c % 2)
            if k >= 1:
                break
            a, b = wall_point(corners, k, v), wall_point(corners, k, v + 1 / courses)
            if rng.random() < 0.8:
                strokes.append((np.array([a, b]), nib * 0.75))
            d = 0.6 if dark is None else dark(k, v)
            if rng.random() < d:
                k2 = min(1.0, k + step)
                for f in np.sort(rng.uniform(0.05, 0.95, int(3 + 6 * d))):
                    kk = k + (k2 - k) * f
                    strokes.append((np.array([wall_point(corners, kk, v),
                                              wall_point(corners, kk, v + 1 / courses)]), nib * 0.7))
    return strokes


def bramble(rng, root, reach, scale=1.0):
    """A bramble stem: it leaps up and out from its root, arcs over and comes down, thorned along
    its length, with leaves in threes at the joints, most filled. ``reach`` is the way it goes
    (-1 left, 1 right). Returns ``(points, width)`` strokes; width 0 means a shape the pen fills."""
    strokes = []
    a = -math.pi / 2 + reach * rng.uniform(0.3, 1.0)
    pts = [np.asarray(root, float)]
    step = 5 * max(0.4, scale)                      # the shape is the same at every scale
    droop = rng.uniform(0.03, 0.05)
    least = int(rng.uniform(28, 72))
    for i in range(4 * least):
        a += reach * droop + rng.normal(0, 0.03)
        a = min(a, math.pi / 2 + 0.3) if reach > 0 else max(a, -3 * math.pi / 2 - 0.3)
        pts.append(pts[-1] + step * np.array([math.cos(a), math.sin(a)]))
        apex = min(p[1] for p in pts)
        if i >= least and pts[-1][1] - apex > rng.uniform(25, 60) * scale:
            break                                   # it has come down: stop here
    pts = np.array(pts)
    strokes.append((wobble(pts, 0.6, rng), 1.4 * max(0.6, scale)))
    d = np.gradient(pts, axis=0)
    for j in range(2, len(pts) - 1, 2):
        t = d[j] / (np.hypot(*d[j]) + 1e-9)
        nrm = np.array([-t[1], t[0]]) * (1 if j % 4 else -1)
        strokes.append((np.array([pts[j], pts[j] + nrm * 2.2 * scale - t * 1.2 * scale]), 0.6))
        if j % 6 == 0:
            for k in (-1, 0, 1):
                ang = math.atan2(t[1], t[0]) + k * 0.9 + (0.95 if j % 12 else -0.95)
                c = pts[j] + 8 * scale * np.array([math.cos(ang), math.sin(ang)])
                leaf = np.array([c + 8 * scale * r * np.array([math.cos(ang + q), math.sin(ang + q)])
                                 for q, r in ((0, 1.0), (1.6, 0.45), (3.14, 0.6), (-1.6, 0.45))])
                strokes.append((leaf, 0) if rng.random() < 0.75 else (np.r_[leaf, leaf[:1]], 0.6))
    return strokes


def ivy_leaf(cx, cy, size, angle):
    """One ivy leaf as a polygon: a point, two shoulders, rounded between. Fill most of a sheet's
    leaves and leave each vein as a paper line; outline the rest, so a curtain of ivy reads as a
    dark mass that still has leaves in it. Hang ivy from a wall's top in the wall's own plane;
    blobs placed mid-wall read as pasted on."""
    return np.array([(cx + size * r * math.cos(angle + i * math.pi / 4),
                      cy + size * r * math.sin(angle + i * math.pi / 4))
                     for i, r in enumerate((1.0, 0.72, 0.88, 0.74, 0.62, 0.74, 0.88, 0.72))])

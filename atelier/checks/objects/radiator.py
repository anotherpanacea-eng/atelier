"""A column radiator standing off a wall: sections with chamfered tops, dark gaps, feet and a pipe."""
import numpy as np

from atelier.checks.objects.geometry import Parts, color, cuboid, tube, unit
from atelier.checks.objects.kit import Item

IRON = color(46, 14, 248)
IRON_TOP = color(56, 20, 222)
GAP = color(14, 12, 270)


def radiator(start, length, along=(1, 0, 0), out=(0, 0, -1), *, n=9, h=.62, depth=.13, lift=.14,
             col=IRON, top_col=IRON_TOP, gap=.30, alt=.12, feet=True, pipe=True, name="radiator"):
    """start = the wall-side corner on the floor where it begins; it runs `length` along `along`
    and stands `depth` out from the wall along `out`, its sections from `lift` to `lift + h`.
    Every other section is a step down in value (alt) so the columns tell apart; the cheeks
    between them are kept dark, so the gaps read as dark strokes. info["feet"] = foot points."""
    start = np.asarray(start, dtype=float)
    al, ou = unit(along), unit(out)
    up = np.array([0.0, 1.0, 0.0])
    if not all(v > 0 for v in (length, h, depth)) or n < 1:
        raise ValueError("radiator needs positive size and at least one section")
    c0 = start + up * lift
    sw = length / n
    parts = Parts()
    back = [c0 + ou * .02, c0 + al * length + ou * .02, c0 + al * length + ou * .02 + up * (h - .05),
            c0 + ou * .02 + up * (h - .05)]
    parts.poly(back, GAP, up, outward=ou)
    ch = .045
    for i in range(n):
        a0, a1 = c0 + al * (i + .5 * gap) * sw, c0 + al * (i + 1 - .5 * gap) * sw
        k = 1.0 - alt * (i % 2)
        c = tuple(k * v for v in col)
        ct = tuple(k * v for v in top_col)
        cheek = tuple(.55 * v for v in c)

        def q(a, o, y):
            return a + ou * o + up * y
        parts.poly([q(a0, depth, 0), q(a1, depth, 0), q(a1, depth, h - ch), q(a0, depth, h - ch)], c, up, outward=ou)
        parts.poly([q(a0, depth, h - ch), q(a1, depth, h - ch), q(a1, depth - ch, h), q(a0, depth - ch, h)],
                   ct, al, outward=ou + up)
        parts.poly([q(a0, depth - ch, h), q(a1, depth - ch, h), q(a1, .02, h), q(a0, .02, h)], ct, ou, outward=up)
        parts.poly([q(a0, depth, 0), q(a1, depth, 0), q(a1, .02, 0), q(a0, .02, 0)], cheek, ou, outward=-up)
        for a, s in ((a0, -1.0), (a1, 1.0)):
            parts.poly([q(a, .02, 0), q(a, depth, 0), q(a, depth, h - ch), q(a, depth - ch, h), q(a, .02, h)],
                       cheek, up, outward=s * al)
    foot_pts = []
    if feet:
        for t in (.05, length - .05):
            f = start + al * t + ou * (depth * .5 + .02)
            lo = f - al * .012 - ou * .035
            corners = np.array([lo, lo + al * .024, lo + al * .024 + up * lift, lo + up * lift,
                                lo + ou * .07, lo + al * .024 + ou * .07, lo + al * .024 + ou * .07 + up * lift,
                                lo + ou * .07 + up * lift])
            cuboid(parts, corners, tuple(.6 * v for v in col), tangent=up)
            foot_pts.append(f)
    if pipe:
        y = .07
        tube(parts, [start + ou * .07 + up * y - al * .25, start + ou * .07 + up * y + al * .02], .014,
             tuple(.45 * v for v in col), n=8, caps=True)
    return Item([parts.mesh(name, size=2)], info={"feet": np.array(foot_pts), "sections": n})

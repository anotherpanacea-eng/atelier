"""A drinking glass with a drink in it, built from the highlight-path primitive.

The walls are a transparent pane (they tint what is seen through them); the thick base and the
drink are opaque solids; the thin rim is a patch painted after the depth pass (a thin lip should
not throw a ring of shadow). The light on it is two highlight paths, both driven by
the scene's light: one round the rim ellipse (strong where the rim faces the half-way vector
between lamp and eye, nothing on the shadow side) and one down the side of the wall where the
light catches it. No dab is used for any of it.
"""
import numpy as np

from atelier.objects.geometry import Parts, color, lathe, unit
from atelier.objects.highlight import HighlightPath
from atelier.objects.kit import Item, LIGHT
from atelier.objects.label import paint_quads

GLASS = (.74, .8, .79)
DRINK = color(46, 46, 52)


def drinking_glass(at=(0.0, 0.0, 0.0), *, r=.036, h=.10, fill=.55, drink=DRINK, glass=GLASS,
                   transmission=(.74, .84, .86), light=LIGHT, eye=None, seed=0, name="glass"):
    """A tumbler standing on a level top at at = (x, y, z), radius r at the mouth, height h.
    fill = how full (0 for empty). light and eye place the side highlight (where the wall turns
    the light toward the eye); without eye it assumes an eye toward -z.
    Meshes: `name_base`, `name_drink`; the walls are a pane; `name_rim` is painted."""
    base = np.asarray(at, dtype=float)
    up = np.array([0.0, 1.0, 0.0])
    foot = .007

    def radius(y):
        return np.interp(y, [0, .006, h], [r * .8, r * .84, r])

    wall = Parts()
    lathe(wall, base, up, [(0, radius(0)), (.006, radius(.006)), (h, r)], glass, n=36)
    item = Item(panes=[wall.mesh(name + "_walls")], transmission=tuple(transmission))

    solid = Parts()
    lathe(solid, base, up, [(0, radius(0) * .99), (foot, radius(foot) * .97)], glass, n=36, top=glass, bottom=glass)
    item.meshes.append(solid.mesh(name + "_base"))
    hf = foot + (h - foot) * fill
    if fill > 0:
        liquid = Parts()
        ys = np.linspace(foot, hf, 4)
        lathe(liquid, base, up, [(y, radius(y) * .95) for y in ys], drink, n=36,
              top=tuple(min(1, 1.12 * v) for v in drink))
        item.meshes.append(liquid.mesh(name + "_drink"))
    # the rim: a thin lip painted after the depth pass, so it throws no ring of shadow
    th = np.linspace(0, 2 * np.pi, 73)
    ring = np.stack([np.cos(th), 0 * th, np.sin(th)], -1)
    outer, inner, lower = (base + up * y + rr * ring for y, rr in ((h, r * 1.004), (h, r * .955), (h - .0025, r * 1.004)))
    quads = [q for j in range(72) for q in ((outer[j], outer[j + 1], inner[j + 1], inner[j]),
                                            (lower[j], lower[j + 1], outer[j + 1], outer[j]))]
    rim_col = tuple(min(1.0, 1.08 * v) for v in glass)
    item.patches.append(lambda scene, light_: paint_quads(scene, name + "_rim", quads, rim_col, light_))

    # the rim highlight: the lip, round the whole ellipse, its normal half out and half up
    th = np.linspace(0, 2 * np.pi, 241)
    radial = np.stack([np.cos(th), 0 * th, np.sin(th)], -1)
    rim_pts = base + up * h + r * 1.004 * radial
    rim_n = unit(radial + .45 * up)
    item.highlights.append(HighlightPath(name + "_rim_light", rim_pts, rim_n, color=(1.0, .98, .9),
                                         width=.0018, shine=14, seed=seed))
    # the side highlight: a line down the wall at the turn that sends the light to the eye
    L = unit(np.asarray(light, dtype=float))
    if eye is None:                    # an eye somewhere in the room, toward -z
        hv = unit(L + np.array([0.0, 0.0, -1.0]))
    else:
        hv = unit(L + unit(np.asarray(eye, dtype=float) - (base + up * h / 2)))
    t = np.arctan2(hv[2], hv[0])
    side = np.array([np.cos(t), 0.0, np.sin(t)])
    ys = np.linspace(.012, h - .006, 60)
    pts = base + up * ys[:, None] + radius(ys)[:, None] * 1.004 * side
    slope = (r - r * .84) / h
    nrm = np.broadcast_to(unit(side + slope * -up), pts.shape)
    gain = np.where(ys < hf, .75, 1.0)
    item.highlights.append(HighlightPath(name + "_side_light", pts, nrm, color=(.98, .96, .9),
                                         width=.0020, shine=3, gain=gain, seed=seed + 1))
    item.info.update({"top": base + up * h, "drink_top": base + up * hf, "r": r, "h": h})
    return item

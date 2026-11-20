"""A drinking glass with a drink in it, built from the highlight-path primitive.

The walls are a transparent pane (they tint what is seen through them); the thick base and the
drink are opaque solids; the thin rim is a patch painted after the depth pass (a thin lip should
not throw a ring of shadow). The light on it is two highlight paths, both driven by
the scene's light: one round the rim ellipse (strong where the rim faces the half-way vector
between lamp and eye, nothing on the shadow side) and one down the side of the wall where the
light catches it. No dab is used for any of it.
"""
import numpy as np

from atelier.checks.objects.geometry import Parts, color, lathe, unit
from atelier.checks.objects.highlight import HighlightPath
from atelier.checks.objects.kit import Item, LIGHT
from atelier.checks.objects.label import paint_quads

GLASS = (.74, .8, .79)
DRINK = color(46, 46, 52)


def drinking_glass(at=(0.0, 0.0, 0.0), *, r=.036, h=.10, fill=.55, drink=DRINK, glass=GLASS,
                   transmission=(.74, .84, .86), light=LIGHT, eye=None, seed=0, name="glass", style="pane",
                   drink_L=30.0, dark_L=20.0):
    """A tumbler standing on a level top at at = (x, y, z), radius r at the mouth, height h.
    fill = how full (0 for empty). light and eye place the side highlight (where the wall turns
    the light toward the eye); without eye it assumes an eye toward -z.
    style="pane" (the default): meshes `name_base`, `name_drink`; the walls are a pane; `name_rim`
    is painted. style="value": the whole glass is painted by value after the depth pass
    (atelier.checks.objects.glassdraw: dark edges, rim and base, a light middle band carrying the
    background, a liquid line at drink_L, a bright streak toward the light or the brightest lamp)."""
    base = np.asarray(at, dtype=float)
    up = np.array([0.0, 1.0, 0.0])
    foot = .007

    def radius(y):
        return np.interp(y, [0, .006, h], [r * .8, r * .84, r])

    if style == "value":
        return _value_glass(base, up, r, h, foot, fill, radius, light, seed, name, drink_L, dark_L)
    if style != "pane":
        raise ValueError("style must be 'pane' or 'value'")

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


def _outline(base, up, prof, n=16):
    th = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = np.stack([np.cos(th), 0 * th, np.sin(th)], -1)
    return np.concatenate([base + up * hh + rr * ring for hh, rr in prof])


def _value_glass(base, up, r, h, foot, fill, radius, light, seed, name, drink_L, dark_L):
    from atelier.checks.objects.glassdraw import light_toward, paint_glass
    ys = np.r_[0, .006, np.linspace(.012, h, 8)]
    prof = [(float(y), float(radius(y))) for y in ys]
    hf = foot + (h - foot) * fill if fill > 0 else None
    centre = base + up * h / 2

    def patch(scene, light_):
        paint_glass(scene, name, base, up, prof, light=light_toward(scene, centre, light_), fill_h=hf,
                    drink_L=drink_L, dark_L=dark_L, base_h=foot * 1.4)

    item = Item(patches=[patch])
    th = np.linspace(0, 2 * np.pi, 241)
    radial = np.stack([np.cos(th), 0 * th, np.sin(th)], -1)
    item.highlights.append(HighlightPath(name + "_rim_light", base + up * h + r * 1.004 * radial,
                                         unit(radial + .45 * up), color=(1.0, 1.0, 1.0), width=.0016,
                                         shine=14, seed=seed))
    item.info.update({"top": base + up * h, "drink_top": None if hf is None else base + up * hf, "r": r, "h": h,
                      "profile": prof, "outline": _outline(base, up, prof), "name": name})
    return item


def glass_bottle(at=(0.0, 0.0, 0.0), *, r=.034, body=.15, shoulder=.045, neck=.07, neck_r=.0115, lip=.008,
                 fill=0.0, light=LIGHT, drink_L=30.0, dark_L=18.0, cap=None, seed=0, name="bottle"):
    """An upright glass bottle drawn by value, standing on a level top at at = (x, y, z):
    a body of radius r and height `body`, a rounded shoulder of height `shoulder`, a neck of
    radius neck_r and length `neck`, and a thicker lip ring of height `lip` at the top.
    fill = how full the body is (0 for empty). cap = an sRGB colour for a stopper mesh
    (`name_cap`), or None. The glass is painted by atelier.checks.objects.glassdraw (dark edges and base,
    a light band carrying the background, a long streak toward the light that runs up the body,
    a sheen where the shoulder turns the light to the eye, a liquid line if filled)."""
    from atelier.checks.objects.glassdraw import light_toward, paint_glass
    base = np.asarray(at, dtype=float)
    up = np.array([0.0, 1.0, 0.0])
    prof = [(0.0, r * .93), (.004, r), (body, r)]
    for k in np.linspace(0, 1, 9)[1:]:
        prof.append((body + shoulder * np.sin(k * np.pi / 2), neck_r + (r - neck_r) * np.cos(k * np.pi / 2)))
    top = body + shoulder + neck
    prof += [(top - lip, neck_r), (top - lip + .001, neck_r * 1.22), (top, neck_r * 1.18)]
    prof = [(float(a), float(b)) for a, b in prof]
    hf = body * fill if fill > 0 else None
    centre = base + up * (body / 2)

    def patch(scene, light_):
        paint_glass(scene, name, base, up, prof, light=light_toward(scene, centre, light_), fill_h=hf,
                    drink_L=drink_L, dark_L=dark_L, base_h=.008, rim_w=lip * .5, streak=.12, shine=40.0)

    item = Item(patches=[patch], info={"top": base + up * top, "profile": prof, "r": r,
                                       "outline": _outline(base, up, prof), "name": name})
    if cap is not None:
        c = Parts()
        lathe(c, base + up * (top - .004), up, [(0, neck_r * .95), (.022, neck_r * 1.05), (.026, neck_r * .9)],
              cap, n=24, top=cap)
        item.meshes.append(c.mesh(name + "_cap", size=3))
    return item

"""Glass drawn by value: a turned glass thing as a painted read of values, not a tinted filter.

A painter would not paint a tumbler as a faint tint. They paint its values: dark edges where
the wall turns away and bends the room into it, a lighter band where the background shows
through the middle, a dark rim and a dark thick base, a crisp liquid line if it is filled, and a
bright streak where the light catches the wall. `paint_glass` does that for any turned profile
(a tumbler, a bottle with shoulders and a neck), after the depth pass, from the background
already in the Scene. It reads as glass even though nothing behind it is refracted, and it never
reads as an opaque can because the middle carries the background's own values.

Pixels are found by ray-casting the turned outer surface with the Scene's camera, so the
silhouette, the rim ellipse and the foreshortening all come from the geometry. The painted
pixels go into the depth buffer so later highlight paths behind the glass are hidden.
"""
import numpy as np

from atelier.hands.pastel import rgb2lab
from atelier.checks.objects.camera import _primary, _unit, _vector3
from atelier.checks.objects.geometry import Parts, lathe, unit


def _sstep(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def _new_id(scene, name):
    scene.nid += 1
    scene.parts[name] = scene.nid
    return scene.nid


def paint_glass(scene, name, base, axis, profile, *, light, fill_h=None, drink_L=30.0, dark_L=20.0,
                lift=.3, edge=(.6, .97), rim_w=.0035, base_h=.0, streak=.13, streak_L=97.0,
                shine=60.0, keep_chroma=.45, n=72, tol=.003):
    """Paint a turned glass surface into a Scene made by render_scene.

    base, axis: the bottom centre and the up direction of the turning; profile: [(h, r), ...]
    from the bottom (h along the axis, r the outer radius). light: unit direction toward the
    light (a lamp's direction from the glass, or the key light). fill_h: liquid height (None for
    empty); drink_L: the liquid's lightness; dark_L: lightness of the edges, rim and base;
    lift: how far the middle band is lifted toward white; edge: |u| where the edge darkening
    starts and is complete (u runs -1..1 across the glass); rim_w: rim band height (m);
    base_h: height of the dark thick base (m); streak: the bright streak's half-width in u;
    shine: tightness of the extra sheen on curved parts (a shoulder). Part names: name (the
    body), name_edge, name_rim, name_base, name_drink, name_streak. Returns the painted mask."""
    camera, depth = scene.projection.camera, scene.projection.depth
    H, W = depth.shape
    base, a = np.asarray(base, dtype=float), unit(axis)
    prof = np.asarray(profile, dtype=float)
    parts = Parts()
    lathe(parts, base, a, prof, (.5, .5, .5), n=n)
    tris = np.array(parts.vertices).reshape(-1, 3, 3)
    rays = camera.rays(W, H)
    gdepth, face = _primary(camera, tris, rays, W, H)
    m = np.isfinite(gdepth) & (gdepth < depth + tol)
    if not m.any():
        return m
    p = camera.eye + rays[m] * gdepth[m, None]
    h = (p - base) @ a
    radial = p - base - h[:, None] * a
    r_here = np.interp(h, prof[:, 0], prof[:, 1])
    mid = base + a * prof[:, 0].mean()
    view = _unit(camera.eye - mid, "view")
    side = unit(np.cross(a, view))
    u = np.clip((radial @ side) / np.maximum(r_here, 1e-9), -1, 1)
    near_side = (radial @ (view - (view @ a) * a)) > 0          # the wall nearer the eye
    L_dir = _unit(_vector3(light, "light"), "light")
    s_light = np.sign((L_dir @ side) or 1.0)

    bg = scene.want[m].copy()
    out_L = bg[:, 0] + lift * (100 - bg[:, 0])
    ab = bg[:, 1:] * keep_chroma
    e = _sstep(np.abs(u), *edge)
    out_L = out_L * (1 - e) + dark_L * e
    region = np.zeros(len(u), np.int8)                          # 0 body, 1 edge, 2 rim, 3 base, 4 drink, 5 streak
    region[e > .5] = 1
    if fill_h is not None and fill_h > 0:
        wet = h < fill_h
        dL = drink_L + (bg[:, 0] - drink_L) * .15
        out_L = np.where(wet, dL * (1 - .6 * e) + dark_L * .6 * e, out_L)
        ab = np.where(wet[:, None], ab * .4, ab)
        region[wet & (e <= .5)] = 4
        lw = max(rim_w * .6, .0012)
        line = near_side & (h >= fill_h - lw) & (h < fill_h + .2 * lw)
        under = near_side & (h >= fill_h - 2.6 * lw) & (h < fill_h - lw)
        out_L = np.where(line, 90.0, np.where(under, np.minimum(out_L, dark_L + 4), out_L))
        region[line] = 5
    top = prof[-1, 0]
    rim = h > top - rim_w
    out_L = np.where(rim, dark_L + 6 * (1 - near_side), out_L)
    region[rim] = 2
    if base_h > 0:
        foot = h < base_h
        out_L = np.where(foot, dark_L - 4 + 10 * _sstep(h, 0, base_h) * (1 - e), out_L)
        region[foot] = 3
    # the streak: a bright band toward the light, tapered at both ends, on the near wall
    us = s_light * .5
    along = _sstep(h, base_h + .08 * top, base_h + .2 * top) * (1 - _sstep(h, .78 * top, .93 * top))
    band = (1 - _sstep(np.abs(u - us), .45 * streak, streak)) * along * near_side * ~rim
    out_L = out_L + band * (streak_L - out_L)
    second = (1 - _sstep(np.abs(u + .72 * us), .15 * streak, .4 * streak)) * along * near_side * ~rim
    out_L = out_L + .45 * second * (88 - out_L)
    # sheen where a curved part (a shoulder) turns the light to the eye
    slope = np.gradient(prof[:, 1], prof[:, 0]) if len(prof) > 1 else np.zeros(1)
    dr = np.interp(h, prof[:, 0], slope)
    nrm = unit(unit(radial) - dr[:, None] * a)
    hv = unit(L_dir + unit(camera.eye - p))
    sheen = np.clip(np.einsum("ij,ij->i", nrm, hv), 0, 1) ** shine * near_side * ~rim
    out_L = out_L + sheen * (streak_L - out_L)
    bright = (band > .5) | (sheen > .5)
    region[bright & (region != 2)] = 5
    ab = ab * (1 - np.maximum(band, sheen))[:, None]

    scene.want[m] = np.column_stack([np.clip(out_L, 0, 100), ab])
    ids = np.empty(len(u), np.int64)
    names = (name, name + "_edge", name + "_rim", name + "_base", name + "_drink", name + "_streak")
    for k, nm in enumerate(names):
        if (region == k).any():
            ids[region == k] = _new_id(scene, nm)
    scene.ids[m] = ids
    ang = camera.project(np.stack([p, p + .01 * a]), W, H)[0]
    scene.form[m] = scene.hatch[m] = np.arctan2(ang[1, :, 1] - ang[0, :, 1], ang[1, :, 0] - ang[0, :, 0])
    scene.size[m] = np.where(region == 5, 3, 2)
    scene.firm[m] = True
    depth[m] = gdepth[m]
    return m



def light_toward(scene, point, light):
    """The unit direction a value-drawn glass at `point` should take its light from: toward the
    lamp that lights it most (scene.lamps, set by render_items; falloff times the lamp colour's
    luminance), else the key light. A lamp that gives no light there is never chosen."""
    lamps = getattr(scene, "lamps", ())
    if lamps:
        from atelier.checks.objects.camera import _linear
        from atelier.checks.objects.lighting import falloff

        def strength(lp):
            lum = float(_linear(np.asarray(lp.color)) @ np.array([.2126, .7152, .0722]))
            return lum * float(falloff(lp, np.asarray(point, dtype=float)[None])[0])

        best = max(lamps, key=strength)
        if strength(best) > 0:
            return best.direction_from(point)
    return _unit(_vector3(light, "light"), "light")

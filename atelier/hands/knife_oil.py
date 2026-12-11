"""Palette-knife oil: flat planes of paint with hard edges, lips and skips, lit by one cold window.

Reading for a painter, not a renderer. Read it with ``knife_oil.md``, then write your own canvas
and tools. It models what makes knife work read: the blade lays a flat plane of paint, not a
bundle of bristle tracks; the plane has a hard straight edge, a raised ridge along each side and a
lip where the blade lifts; a lightly loaded blade skips, leaving paint only on the tooth and the
ridges of what is under it; a blade drawn through wet paint smears it along the pull. Under a
raking light the ridges and lips catch, and that relief is half of what the eye reads as "thick".

    rng = np.random.default_rng(3)
    cv = Canvas(600, 600, rng, tone=(120, 80, 55))                     # warm umber ground
    knife(cv, (40, 420), (560, 440), 90, (40, 30, 30), rng)              # a dark floor plane
    dry(cv)
    light = split((150, 75, 40), COLD, lit=0.8)                         # leather in the cold light
    knife(cv, (80, 300), (300, 330), 40, light, rng, load=0.45)         # a broken, skipping light
    pool = floor_pool([(200, 100), (400, 100), (400, 250), (200, 250)], foot_y=330,
                      shear=-0.3, stretch=1.1)                          # the window, cast on the floor
    image = relief(cv)                                                  # raking light on the paint

Coordinates are picture pixels, (x, y) with y down. Colours are RGB 0..255.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

from atelier.hands.backlit_oil import Canvas, dry  # noqa: F401  (the same oil film: colour, ridge, wetness)

COLD = (196, 214, 238)  # a cold, slightly green-blue white: light reflected off a far bright body


def _smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def _noise1(n, rng, smooth=3.0):
    """A wandering 1-D signal, mean 0, about unit spread: nicks in a blade, streaks in its paint."""
    k = max(1, int(smooth * 3))
    raw = rng.normal(0, 1, n + 2 * k)
    g = np.exp(-0.5 * (np.arange(-k, k + 1) / smooth) ** 2)
    out = np.convolve(raw, g / g.sum(), "same")[k:k + n]
    return out / (out.std() + 1e-9)


def knife(cv, a, b, width, colour, rng, load=1.0, skew=0.0, pick=0.6, streak=6.0, edge=0.5,
          lip=0.7, smear=24.0, avoid=None):
    """Drag a loaded palette knife from ``a`` to ``b``, its blade ``width`` long.

    - The blade lays one flat plane of paint, square to the pull unless ``skew`` (radians) turns it,
      which gives the parallelogram a knife stroke really has.
    - ``load`` is how much paint is on the blade. Full, it covers the whole plane; as it runs out
      along the pull, or when the blade is lightly loaded, the paint lands only where tooth and old
      ridges stand high, and the last of the pull breaks into skips.
    - The paint varies in value across the blade (nicks and uneven loading) and not along it, so a
      knife stroke streaks in the direction of travel.
    - On wet paint the blade drags what it meets into its own colour, in streaks: each part of the
      blade reaches back its own distance (about ``smear`` pixels) and picks up its own share (up
      to ``pick``). An even pickup over the whole blade reads as a translucent film, like tape; on
      a dried film it lays clean.
    - The film it leaves is flat in the middle with a ridge along each side (``edge``) and a lip
      where the blade lifts (``lip``). ``relief`` makes those catch the light.
    - ``avoid``: a boolean mask the blade does not paint over.

    Returns the coverage laid, 0..1, the size of the canvas.
    """
    a, b = np.asarray(a, float), np.asarray(b, float)
    laid = np.zeros((cv.h, cv.w))
    drag = float(np.hypot(*(b - a)))
    if drag < 1e-9:  # no drag, no stroke
        return laid
    L = max(drag, 1.0)
    t = (b - a) / L
    n = np.array([-t[1], t[0]])
    e = np.cos(skew) * n + np.sin(skew) * t  # the blade's edge
    half = width / 2
    nv = max(8, int(np.ceil(width)) + 8)
    nu = int(L) + 8
    lift_noise = _noise1(nv, rng, 4.0)  # the blade leaves unevenly
    side_noise = _noise1(nu, rng, 12.0)  # and its edge wavers a little
    reach_side = half * (1 + 0.04 * max(side_noise.max(), 0.0))  # the box holds the wobble
    corners = np.array([a + e * reach_side, a - e * reach_side, b + e * reach_side,
                        b - e * reach_side])
    x0, y0 = np.floor(corners.min(0) - 3).astype(int)
    x1, y1 = np.ceil(corners.max(0) + 3).astype(int)
    x0, y0, x1, y1 = max(x0, 0), max(y0, 0), min(x1, cv.w), min(y1, cv.h)
    if x1 <= x0 or y1 <= y0:
        return laid
    Y, X = np.mgrid[y0:y1, x0:x1] + 0.5
    M = np.linalg.inv(np.column_stack([t, e]))
    U = M[0, 0] * (X - a[0]) + M[0, 1] * (Y - a[1])  # along the pull
    V = M[1, 0] * (X - a[0]) + M[1, 1] * (Y - a[1])  # along the blade
    vi = np.clip((V + half + 4).astype(int), 0, nv - 1)
    ui = np.clip((U + 4).astype(int), 0, nu - 1)
    lift = L * (1 - 0.03 * np.abs(lift_noise))[vi]
    side = half * (1 + 0.04 * side_noise)[ui]
    inside = (_smoothstep(-0.8, 0.8, U) * (1 - _smoothstep(lift - 1.2, lift + 1.2, U))
              * (1 - _smoothstep(side - 0.7, side + 0.7, np.abs(V))))
    region = (slice(y0, y1), slice(x0, x1))
    cap = np.clip(load * (1.4 - 0.5 * U / L), 0, 1.4)  # paint left on the blade along the pull
    nicks = _noise1(nv, rng, 1.5)[vi]  # a skip runs along the pull, so it is read across the blade
    catch = 0.25 * cv.tooth[region] + 0.55 * cv.height[region] + 0.1 + 0.08 * nicks
    cov = _smoothstep(1 - cap - 0.1, 1 - cap + 0.1, catch)
    if avoid is not None:
        cov = cov * ~avoid[region]
    alpha = inside * cov
    paint = np.asarray(colour, float) + (streak * _noise1(nv, rng, 2.0))[vi][..., None]
    under = cv.rgb[region]
    reach = smear * (0.5 + np.abs(_noise1(nv, rng, 3.0)))[vi]  # some streaks drag farther
    sx = np.clip((X - t[0] * reach).astype(int), 0, cv.w - 1)
    sy = np.clip((Y - t[1] * reach).astype(int), 0, cv.h - 1)
    share = np.clip(0.5 + 0.5 * _noise1(nv, rng, 2.5), 0, 1)[vi]  # and some pick up more
    m = (pick * share * cv.wet[sy, sx])[..., None]
    col = paint * (1 - m) + cv.rgb[sy, sx] * m  # wet paint behind the blade is dragged into it
    cv.rgb[region] = under * (1 - alpha[..., None]) + col * alpha[..., None]
    film = (0.3 + 0.25 * min(load, 1.0)
            + edge * 0.45 * np.exp(-((half - np.abs(V)) / 1.6) ** 2)
            + lip * 0.6 * np.exp(-((lift - U) / 2.5) ** 2) * min(load, 1.0))
    cv.height[region] = np.clip(cv.height[region] * (1 - alpha) + film * alpha, 0, 1)
    cv.wet[region] = np.maximum(cv.wet[region], alpha)
    laid[region] = alpha
    return laid


def relief(cv, light=(-0.6, -0.8), strength=1.3, shine=0.2):
    """The finished canvas under a raking light from ``light`` (a direction in the picture plane).

    Slopes of the paint film that face the light brighten, slopes away darken, and the steepest
    facing ridges glint toward white. A flat film is unchanged, so thin passages stay quiet and only
    the knife's edges and lips speak. Returns a PIL image; the canvas itself is not changed.
    """
    lx, ly = np.asarray(light, float) / np.hypot(*light)
    h = np.pad(cv.height, 1, mode="edge")  # replicate the edge: the film does not wrap round
    hb = (h[1:-1, 1:-1] + h[:-2, 1:-1] + h[2:, 1:-1] + h[1:-1, :-2] + h[1:-1, 2:]) / 5
    gy, gx = np.gradient(hb)
    face = -(gx * lx + gy * ly) * strength  # > 0 where the slope rises toward the light
    out = cv.rgb * (1 + np.clip(face, -0.35, 0.35))[..., None]
    out = out + (255 - out) * (shine * _smoothstep(0.12, 0.3, face))[..., None]
    return Image.fromarray(out.round().clip(0, 255).astype(np.uint8))


def split(local, light=COLD, lit=1.0, shade=(58, 34, 24)):
    """The colour of a surface of ``local`` colour, ``lit`` (0..1) by one cold light.

    In the light a surface moves toward the light's colour but keeps some of its own, so a warm
    sofa lit by a cold window goes pale and cool-edged without turning grey. Out of the light it
    keeps its local colour, darkened and warmed toward ``shade``: the shadows hold the warmth.
    """
    local = np.asarray(local, float)
    lightc = np.asarray(light, float)
    dark = local * 0.42 + np.asarray(shade, float) * 0.35
    bright = local * lightc / 255 * 0.55 + lightc * 0.45
    return dark * (1 - lit) + bright * lit


def floor_pool(points, foot_y, shear=0.0, stretch=1.0):
    """Where light through a window lands on the floor, in picture space.

    ``points`` outline the window (or one pane) on the wall above ``foot_y``, the line where that
    wall meets the floor. Each point is carried out into the room by its height above the foot
    times ``stretch`` (a steep light makes a short pool, a low light a long one) and sideways by
    ``shear`` per pixel of height. So the sill lands nearest the wall and the window head farthest
    out, toward the eye: the pool is the window turned over onto the floor. Cast each pane, and
    the mullions between them fall out as dark bars across the pool.
    """
    p = np.asarray(points, float)
    up = foot_y - p[:, 1]
    return np.c_[p[:, 0] + shear * up, foot_y + stretch * up]

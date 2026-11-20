"""Demo sheet for the NPR route: docs/npr.png.

    py -3.12 -m atelier.kit.harness.compare_npr [out.png]

Top row: the procedural exemplar, then the guides of a posed hand (full shading, light/shadow
split, X-Toon tone, hatching orientation) and its lines. Bottom row: the hand and a still life
drawn by guided synthesis from the procedural exemplar, with lost-and-found lines (Blender
Freestyle when installed, buffer lines otherwise). No faces, no text.
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from atelier.checks import articulated_hand as ah
from atelier.kit.npr import exemplar as E
from atelier.kit.npr import lines as L
from atelier.kit.npr import route as R

LIGHT = np.array((-.5, -.55, .67))
LIGHT /= np.linalg.norm(LIGHT)
OUT = Path(__file__).resolve().parents[2] / "docs" / "npr.png"


def hand_depth(width, height, x, y, scale, *, pose="relaxed", angle=0, yaw=0, forearm=1.6):
    """Depth of the articulated hand (same geometry as build_hand), one sample per pixel."""
    transform = ah._transform("right", angle, yaw)
    fingers, thumb = ah._POSES[pose]
    chains = {name: ah._chain(base, lengths, [heading] * 3, bends) @ transform.T
              for (name, (base, lengths, _)), (heading, bends) in zip(ah._FINGERS.items(), fingers)}
    chains["thumb"] = ah._chain((-.29, -.38, .035), ah._THUMB_LENGTHS, *thumb) @ transform.T
    chains["forearm"] = np.array(((0, -.26, -.04), (0, forearm, -.025))) @ transform.T
    ellipsoids = [(transform @ c, r) for c, r in (((.01, -.49, -.025), (ah.PALM_WIDTH / 2, .58, .177)),
                                                   ((-.23, -.36, .014), (.20, .30, .16)),
                                                   ((0, -.015, -.005), (.202, .18, .147)))]
    yy, xx = np.mgrid[0:height, 0:width].astype(float)
    xx, yy = (xx - x) / scale, (yy - y) / scale
    depth = np.full(xx.shape, -np.inf)
    shade = np.zeros_like(depth)
    for center, radii in ellipsoids:
        metric = transform @ np.diag(1 / np.square(radii)) @ transform.T
        ah._over(depth, shade, ah._ellipsoid(xx, yy, center, metric, LIGHT))
    for name, chain in chains.items():
        radii = ah._FINGERS[name][2] if name in ah._FINGERS else (
            ah._THUMB_RADII if name == "thumb" else (.205, .265))
        for c, r in zip(chain, radii):
            ah._over(depth, shade, ah._ellipsoid(xx, yy, c, np.eye(3) / r ** 2, LIGHT))
        for a, b, r0, r1 in zip(chain[:-1], chain[1:], radii[:-1], radii[1:]):
            ah._over(depth, shade, ah._shaft(xx, yy, a, b, r0, r1, LIGHT))
    return np.where(np.isfinite(depth), depth * scale, np.nan)


def still_life(width, height):
    """A bowl, a pear and a cylinder jar on bare paper, as one depth map (pixels)."""
    yy, xx = np.mgrid[0:height, 0:width].astype(float)
    depth = np.full((height, width), np.nan)

    def over(z):
        nonlocal depth
        nearer = np.isfinite(z) & ~(np.isfinite(depth) & (depth >= z))
        depth = np.where(nearer, z, depth)

    # Jar: a vertical cylinder with a domed lid, at the back.
    cx, r = .66 * width, .16 * width
    top, bottom = .22 * height, .72 * height
    inside = (np.abs(xx - cx) < r) & (yy > top) & (yy < bottom)
    over(np.where(inside, np.sqrt(np.maximum(r * r - (xx - cx) ** 2, 0)) - 40, np.nan))
    lid = r * r - (xx - cx) ** 2 - ((yy - top) / .35) ** 2
    over(np.where(lid > 0, .35 * np.sqrt(np.maximum(lid, 0)) - 40, np.nan))
    # Bowl: a squashed ellipsoid, front left.
    bx, by, ra, rb = .32 * width, .74 * height, .25 * width, .13 * height
    e = 1 - ((xx - bx) / ra) ** 2 - ((yy - by) / rb) ** 2
    over(np.where(e > 0, .7 * ra * np.sqrt(np.maximum(e, 0)), np.nan))
    # Pear: two blended spheres, front right.
    px, py = .78 * width, .80 * height
    for ox, oy, rr in ((0, 0, .10 * width), (-.02 * width, -.11 * width, .065 * width)):
        s = rr * rr - (xx - px - ox) ** 2 - (yy - py - oy) ** 2
        over(np.where(s > 0, np.sqrt(np.maximum(s, 0)) + 10, np.nan))
    return depth


def _tile(a, size):
    a = np.asarray(a, np.float32)
    if a.ndim == 2:
        a = np.stack([a] * 3, -1)
    im = Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))
    return im.resize(size, Image.LANCZOS)


def orientation_image(angle, weight):
    import colorsys
    h = (np.asarray(angle) % np.pi) / np.pi
    rgb = np.array([colorsys.hsv_to_rgb(v, .55, 1) for v in np.linspace(0, 1, 64)])
    col = rgb[np.clip((h * 63).astype(int), 0, 63)]
    w = np.clip(weight, 0, 1)[..., None]
    return col * w + (1 - w) * .95


def main(out=OUT):
    W, H = 480, 640
    ex = E.drawing_guides(E.rotations(E.procedural_exemplar(320, seed=5), angles=(0, 45, 90, 135)))
    hand = hand_depth(W, H, 255, 470, 175, pose="relaxed", angle=-14, yaw=8)
    objects = still_life(W, H)
    results = []
    for depth in (hand, objects):
        res = R.render(depth, LIGHT, ex, lines="blender", seed=2,
                       line_args=dict(step=1, thickness=2.0, smooth=2, min_component=40))
        results.append(res)
    from atelier.kit.npr import tone as T
    hres = results[0]
    ok = np.isfinite(hand)
    angle, coh = T.stroke_directions(np.where(ok, hand, np.nan), mask=ok)
    s = (W // 2, H // 2)
    top = [_tile(ex.style[:, :ex.style.shape[0]], s), _tile(np.where(ok, hres.guides["full"], .95), s),
           _tile(np.where(ok, hres.guides["split"], .95), s), _tile(np.where(ok, hres.tone, .95), s),
           _tile(orientation_image(angle, coh * ok), s), _tile(1 - (hres.line_alpha if hres.line_alpha is not None else 0), s)]
    gap = 12
    width = 3 * W + 4 * gap
    y0 = gap + 2 * (s[1] + gap // 2) + gap
    sheet = Image.new("RGB", (width, y0 + H + gap), (238, 234, 226))
    # Two rows of small tiles (three per row), then the hand, the still life and a 2x crop.
    for i, t in enumerate(top):
        row, col = divmod(i, 3)
        sheet.paste(t, (gap + col * (W + gap) + (W - s[0]) // 2, gap + row * (s[1] + gap // 2)))
    sheet.paste(Image.fromarray(results[0].rgb), (gap, y0))
    sheet.paste(Image.fromarray(results[1].rgb), (gap + W + gap, y0))
    crop = Image.fromarray(results[0].rgb).crop((W // 4, H // 4, W // 4 + W // 2, H // 4 + H // 2))
    sheet.paste(crop.resize((W, H), Image.LANCZOS), (gap + 2 * (W + gap), y0))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out)
    print("wrote", out, sheet.size, "blender" if L.find_blender() else "buffer lines")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else OUT)

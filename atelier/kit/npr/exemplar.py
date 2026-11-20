"""Exemplars for guided synthesis: a drawing with its own guides, a procedural test drawing, and a
lit-sphere exemplar.

A drawing's guides are derived from the drawing itself (texture by numbers): its tone at two
scales and its local stroke orientation. A lit-sphere exemplar (after Sloan et al., "The Lit
Sphere", 2001, and StyLit's sphere exemplars) is a sphere with known normals and lighting, drawn in
a drawing's marks by guided synthesis, so its guides are exact shading passes.
"""
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage as ndi

from atelier.kit.npr import guides as G
from atelier.kit.npr import tone as T
from atelier.kit.npr.synth import synthesize


def luminance(rgb):
    rgb = np.asarray(rgb, np.float32)
    return rgb[..., 0] * .2126 + rgb[..., 1] * .7152 + rgb[..., 2] * .0722


@dataclass
class Exemplar:
    style: np.ndarray                       # (H, W, 3) float32 0..1
    guides: dict                            # name -> (H, W) or (H, W, k) float32
    paper: float                            # tone-guide value of bare paper
    dark: float                             # tone-guide value of the darkest chalk
    light: float                            # tone-guide value of the brightest heightening
    ink: np.ndarray = field(default=None)   # RGB of the darkest chalk
    name: str = "exemplar"


def orientation_field(lum, *, sigma=1.0, rho=6.0, mark=None):
    """(H, W, 2) = coherence * (cos 2a, sin 2a) of the stroke direction a (along the marks),
    from the structure tensor. `mark` (0..1) scales the coherence (no strokes on bare paper)."""
    gx = ndi.gaussian_filter(lum, sigma, order=(0, 1))
    gy = ndi.gaussian_filter(lum, sigma, order=(1, 0))
    jxx = ndi.gaussian_filter(gx * gx, rho)
    jyy = ndi.gaussian_filter(gy * gy, rho)
    jxy = ndi.gaussian_filter(gx * gy, rho)
    # Gradient orientation in doubled angle; strokes run perpendicular (add pi).
    c, s = jxx - jyy, 2 * jxy
    mag = np.hypot(c, s)
    coh = mag / np.maximum(jxx + jyy, 1e-9)
    c, s = -c / np.maximum(mag, 1e-12), -s / np.maximum(mag, 1e-12)
    if mark is not None:
        coh = coh * np.clip(mark, 0, 1)
    return np.stack((coh * c, coh * s), -1).astype(np.float32)


def encode_angle(angle, weight):
    """Stroke angle field (radians) to the same (H, W, 2) encoding as orientation_field."""
    w = np.asarray(weight, np.float32)
    return np.stack((w * np.cos(2 * angle), w * np.sin(2 * angle)), -1).astype(np.float32)


def drawing_guides(style, *, tone_sigma=5.0, broad_sigma=14.0, percentiles=(.1, 75, 99.7), name="drawing"):
    """Exemplar from a drawing: guides `tone`, `broad` (lum blurred at two scales) and `orient`."""
    style = np.asarray(style, np.float32)
    if style.ndim != 3 or style.shape[2] != 3:
        raise ValueError("style must be an (H, W, 3) image")
    if style.max() > 1.0001:
        style = style / 255.0
    lum = luminance(style)
    tone = ndi.gaussian_filter(lum, tone_sigma)
    broad = ndi.gaussian_filter(lum, broad_sigma)
    dark, paper, light = np.percentile(tone, percentiles)
    mark = np.clip((paper - tone) / max(paper - dark, 1e-6) * 4, 0, 1)
    orient = orientation_field(lum, mark=mark)
    darkest = lum <= np.percentile(lum, .2)
    ink = np.median(style[darkest], axis=0)
    return Exemplar(style, {"tone": tone.astype(np.float32), "broad": broad.astype(np.float32),
                            "orient": orient}, float(paper), float(dark), float(light), ink, name)


def procedural_exemplar(size=320, seed=0):
    """A synthetic chalk study on toned paper: swatches of hatching in many directions, each
    running from bare paper to dense cross-hatching, white heightening, and a few long contours.
    Made only from noise and geometry, for tests and public demos."""
    rng = np.random.default_rng(seed)
    H = W = int(size)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    paper = np.array((.80, .74, .64), np.float32)
    ink = np.array((.17, .15, .14), np.float32)
    chalk_white = np.array((.95, .93, .88), np.float32)

    def noise(sigma, shape=(H, W)):
        n = ndi.gaussian_filter(rng.standard_normal(shape), sigma)
        return (n - n.mean()) / (n.std() + 1e-9)

    tooth = .55 * noise(.7) + .45 * noise(1.6)
    fibre = noise(6)
    # Tone plan: a field of rounded masses so every hatch direction meets every tone.
    cells = 3
    step = W / cells
    dark = np.zeros((H, W), np.float32)
    angle = np.zeros((H, W), np.float32)
    weight = np.zeros((H, W), np.float32)
    for i in range(cells):
        for j in range(cells):
            cy, cx = (i + .5) * step, (j + .5) * step
            a = np.deg2rad(rng.uniform(0, 180))
            ramp = np.deg2rad(rng.uniform(0, 360))
            u = ((xx - cx) * np.cos(ramp) + (yy - cy) * np.sin(ramp)) / (.45 * step)
            r = np.hypot(xx - cx, yy - cy) / (.47 * step)
            blob = np.clip(1 - r ** 4, 0, 1)
            dark += blob * np.clip(.5 + .55 * u, 0, 1)
            angle += blob * a
            weight += blob
    angle = angle / np.maximum(weight, 1e-6)
    dark = np.clip(dark, 0, 1)

    def hatch(theta, spacing, width):
        u = xx * np.cos(theta) + yy * np.sin(theta)
        v = -xx * np.sin(theta) + yy * np.cos(theta)
        k = np.floor(u / spacing)
        jitter = (np.sin(k * 12.9898 + seed) * 43758.5453) % 1
        d = u - (k + .5 + .35 * (jitter - .5)) * spacing
        # Strokes break and begin along their length.
        seg = np.sin(v / (18 + 10 * jitter) + 7 * jitter) + .35 * np.sin(v / 5.3 + 3 * k)
        on = 1 / (1 + np.exp(-(seg + .2) * 3))
        return np.exp(-(d / width) ** 2) * on

    first = hatch(angle, 4.2, 1.1)
    second = hatch(angle + np.deg2rad(55), 4.6, 1.0)
    cover = np.clip(dark * 1.6, 0, 1) * first + np.clip(dark * 1.8 - .9, 0, 1) * second
    smudge = ndi.gaussian_filter(dark, 3) * .25
    deposit = np.clip(cover * (1.1 + .35 * tooth) + smudge * (1 + .4 * tooth) - .12, 0, 1)
    # A few long contours, gently curved, pressed harder.
    for _ in range(4):
        x0, y0 = rng.uniform(.1, .9, 2) * W
        a0, bend = rng.uniform(0, np.pi), rng.uniform(-.004, .004)
        t = np.linspace(-.45 * W, .45 * W, 400)
        px = x0 + t * np.cos(a0) - bend * t * t * np.sin(a0)
        py = y0 + t * np.sin(a0) + bend * t * t * np.cos(a0)
        m = np.zeros((H, W), np.float32)
        ok = (px >= 0) & (px < W) & (py >= 0) & (py < H)
        m[py[ok].astype(int), px[ok].astype(int)] = 1
        m = ndi.gaussian_filter(m, .9) * 3.2
        deposit = np.maximum(deposit, np.clip(m * (1 + .5 * tooth), 0, 1))
    # White heightening on the light side of each mass, in short parallel touches.
    light = np.clip(.35 - dark, 0, 1) * (weight > .2)
    white = np.clip(light * 2.2 * hatch(angle + np.deg2rad(20), 3.6, 1.3) * (1 + .5 * tooth) - .15, 0, 1)
    base = paper[None, None] * (1 + .025 * fibre[..., None] + .02 * tooth[..., None])
    rgb = base * (1 - white[..., None]) + chalk_white * white[..., None]
    rgb = rgb * (1 - deposit[..., None]) + ink * deposit[..., None]
    return np.clip(rgb, 0, 1).astype(np.float32)


def target_tone(exemplar, darkness, highlight=None):
    """Map target darkness (0 paper .. 1 darkest) and highlight (0..1 white heightening) onto the
    exemplar's tone-guide values."""
    d = np.clip(np.asarray(darkness, np.float32), 0, 1)
    g = exemplar.paper - d * (exemplar.paper - exemplar.dark)
    if highlight is not None:
        g = g + np.clip(highlight, 0, 1) * (exemplar.light - exemplar.paper)
    return g.astype(np.float32)


def lit_sphere(drawing, *, size=256, light=(.5, -.5, .7), levels=3, seed=0, synth_args=None):
    """Lit-sphere exemplar drawn in a drawing's marks.

    The sphere's shading is abstracted to `levels` values and mapped onto the drawing's tone; its
    cross-contour stroke directions guide orientation; guided synthesis from the drawing then
    draws it. The returned Exemplar carries the sphere's exact guides (`full`, `split`, `shade`,
    `nx`, `ny`, `mask`) plus `tone`, `broad` and `orient` re-derived from the drawn sphere.
    """
    if not isinstance(drawing, Exemplar):
        drawing = drawing_guides(drawing)
    H = W = int(size)
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    r = .42 * W
    d2 = r * r - (xx - W / 2) ** 2 - (yy - H / 2) ** 2
    depth = np.where(d2 > 0, np.sqrt(np.maximum(d2, 0)), np.nan)
    mask = np.isfinite(depth)
    g = G.lpe_guides(depth, light, mask=mask)
    toned = T.xtoon(g["full"] / max(g["full"].max(), 1e-6), levels=levels, mask=mask)
    darkness = np.where(mask, .9 * (1 - toned), 0)
    hl = np.where(mask, np.clip((g["full"] - .85) / .15, 0, 1), 0)
    tgt = target_tone(drawing, darkness, hl)
    angle, coh = T.stroke_directions(np.where(mask, depth, np.nan), mask=mask)
    orient = encode_angle(angle, coh * np.clip(darkness * 2, 0, 1))
    tgt_stack = np.concatenate((4 * tgt[..., None], 2 * ndi.gaussian_filter(tgt, 6)[..., None], .6 * orient), -1)
    src = drawing.guides
    src_stack = np.concatenate((4 * src["tone"][..., None], 2 * src["broad"][..., None], .6 * src["orient"]), -1)
    out = synthesize(drawing.style, src_stack, tgt_stack, seed=seed, **(synth_args or {}))
    style = np.clip(out.image, 0, 1)
    ex = drawing_guides(style, name="lit-sphere")
    n = g["normal"]
    ex.guides.update({"full": g["full"], "split": g["split"], "shade": g["shade"],
                      "nx": n[..., 0].astype(np.float32), "ny": n[..., 1].astype(np.float32),
                      "mask": mask.astype(np.float32)})
    ex.paper, ex.dark, ex.light, ex.ink = drawing.paper, drawing.dark, drawing.light, drawing.ink
    return ex


def _inscribed(w, h, angle):
    """Largest axis-aligned rectangle inside a w x h rectangle rotated by `angle` (radians)."""
    if w <= 0 or h <= 0:
        return 0, 0
    long_, short = max(w, h), min(w, h)
    s, c = abs(np.sin(angle)), abs(np.cos(angle))
    if short <= 2 * s * c * long_ or abs(s - c) < 1e-10:
        x = .5 * short
        wr, hr = (x / s, x / c) if w >= h else (x / c, x / s)
    else:
        cos2 = c * c - s * s
        wr, hr = (w * c - h * s) / cos2, (h * c - w * s) / cos2
    return int(wr), int(hr)


def rotations(style, angles=(-60, -30, 0, 30, 60, 90)):
    """The exemplar drawing rotated by each angle (degrees), cropped to its inscribed rectangle and
    laid side by side, so the synthesis can find strokes running in any direction."""
    style = np.asarray(style, np.float32)
    if style.max() > 1.0001:                 # 0..255 input, as drawing_guides accepts
        style = style / 255.0
    H, W = style.shape[:2]
    tiles = []
    for a in angles:
        if a % 360 == 0:
            tiles.append(style)
            continue
        rot = ndi.rotate(style, a, axes=(1, 0), reshape=True, order=1, mode="nearest")
        wr, hr = _inscribed(W, H, np.deg2rad(a))
        cy, cx = rot.shape[0] // 2, rot.shape[1] // 2
        tiles.append(rot[cy - hr // 2:cy + hr // 2, cx - wr // 2:cx + wr // 2])
    height = min(t.shape[0] for t in tiles)
    tiles = [t[(t.shape[0] - height) // 2:(t.shape[0] - height) // 2 + height] for t in tiles]
    return np.clip(np.concatenate(tiles, 1), 0, 1)

"""The NPR route: guides -> tone masses -> example-based marks -> lines, lost and found.

    res = render(depth, light, exemplar, value=local_value, lines="blender")
    Image.fromarray(res.rgb)
"""
from dataclasses import dataclass, field

import numpy as np
from scipy import ndimage as ndi

from atelier.kit.npr import exemplar as E
from atelier.kit.npr import guides as G
from atelier.kit.npr import lines as L
from atelier.kit.npr import tone as T
from atelier.kit.npr.synth import synthesize

# Guide weights: tone (fine and broad), orientation, and for lit-sphere exemplars the shading set.
# Synthesis defaults for the route: larger patches keep stroke structure; copy output stays crisp.
SYNTH = {"output": "copy", "patch": 7, "uniformity": .01}
WEIGHTS = {"tone": 4.0, "broad": 2.0, "orient": 1.5, "full": 1.5, "split": 1.0, "normal": .5}


@dataclass
class Result:
    rgb: np.ndarray                 # (H, W, 3) uint8
    marks: np.ndarray               # (H, W, 3) float32 synthesized drawing before lines
    guides: dict                    # lpe_guides output
    tone: np.ndarray                # X-Toon tone (0 dark .. 1 light) on the form
    darkness: np.ndarray            # target darkness 0..1
    lines: dict = field(default=None)
    line_alpha: np.ndarray = field(default=None)
    target_guide: np.ndarray = field(default=None)
    nnf: np.ndarray = field(default=None)


def _stack(ex_or_target, keys, weights):
    parts = []
    for k in keys:
        v = np.asarray(ex_or_target[k], np.float32)
        parts.append(weights[k] * (v if v.ndim == 3 else v[..., None]))
    return np.concatenate(parts, -1)


def _stretch(x, regions, ok, lo=1, hi=99.5):
    """Rescale shading to 0..1 within each region (a draftsman spends each thing's full range)."""
    out = np.zeros_like(x)
    labels = np.zeros(x.shape, int) if regions is None else np.asarray(regions)
    for i in np.unique(labels[ok]):
        m = ok & (labels == i)
        a, b = np.percentile(x[m], (lo, hi))
        out[m] = x[m] if b - a < 1e-6 else np.clip((x[m] - a) / (b - a), 0, 1)
    return out


def plan(depth, light, *, value=None, mask=None, regions=None, z_scale=1.0, levels=3, shadow_depth=.75,
         value_floor=.0, occlusion=.6, abstraction=.4, abstraction_reach=40.0, highlight=.8, softness=.12, stretch=.5,
         line_dict=None):
    """Guides, X-Toon tone and target darkness/highlight for a depth map.

    value: (H, W) 0..1 local value of the thing at each pixel (1 = pale, 0 = black), e.g. the
    lightness of its colour; default .8 on the form. mask: the drawn form (default: finite depth).
    regions: optional (H, W) labels; shading is stretched to its full range within each.
    """
    depth = np.asarray(depth, float)
    ok = np.isfinite(depth) if mask is None else np.asarray(mask, bool)
    filled = np.where(np.isfinite(depth), depth, np.nanmin(depth[np.isfinite(depth)]) - 1
                      if np.isfinite(depth).any() else 0.0)
    # Normals from the original depth (one-sided at the form's edge); shadow and occlusion fill
    # the ground themselves.
    g = G.lpe_guides(depth if np.isfinite(depth).any() else filled, light, z_scale=z_scale, mask=ok)
    # X-Toon abstraction: broad planes far from any line read as one mass.
    outline = (line_dict or {}).get("outline")
    edge = (outline > .3) if outline is not None else (ok ^ ndi.binary_erosion(ok))
    dist = ndi.distance_transform_edt(~edge) if edge.any() else np.full(edge.shape, np.inf)
    a = abstraction * np.clip(dist / abstraction_reach, 0, 1)
    full = g["full"] / max(float(g["full"][ok].max()) if ok.any() else 1.0, 1e-6)
    if ok.any() and stretch:
        full = (1 - stretch) * full + stretch * _stretch(g["full"], regions, ok)
    toned = T.xtoon(full, a, levels=levels, softness=softness, mask=ok)
    v = np.full(depth.shape, 1, np.float32) if value is None else np.clip(np.asarray(value, np.float32), 0, 1)
    if ok.any():   # the palest thing on the form is drawn as bare paper
        v = np.clip(v / max(float(np.percentile(v[ok], 99)), 1e-6), 0, 1)
    # Lightness is the thing's own value times its light; occlusion darkens crevices further.
    light_mult = 1 - shadow_depth * (1 - toned)
    darkness = np.clip(1 - (value_floor + (1 - value_floor) * v) * light_mult + occlusion * g["ao"], 0, 1)
    darkness = np.where(ok, darkness, 0).astype(np.float32)
    hl = np.where(ok, np.clip((toned - highlight) / (1 - highlight + 1e-6), 0, 1) * v, 0)
    hl = hl * (1 - g["shadow"])
    return g, toned, darkness, hl.astype(np.float32)


def render(depth, light, exemplar, *, value=None, mask=None, regions=None, z_scale=1.0, levels=3,
           lines="blender", line_args=None, lost=.7, line_strength=1.0, weights=None,
           hatch_from=.25, synth_args=None, seed=0, plan_args=None):
    """Draw a depth map in an exemplar's marks. Returns a `Result`.

    exemplar: an `exemplar.Exemplar` (from `drawing_guides`, `lit_sphere`, or a drawing array).
    lines: "blender", "buffer", None, or a precomputed dict from `lines.blender_lines`.
    hatch_from: darkness above which the curvature orientation guide applies.
    """
    if not isinstance(exemplar, E.Exemplar):
        exemplar = E.drawing_guides(exemplar)
    w = dict(WEIGHTS, **(weights or {}))
    depth = np.asarray(depth, float)
    ok = np.isfinite(depth) if mask is None else np.asarray(mask, bool)

    line_depth = np.where(ok, depth, np.nan)     # lines only for the drawn form
    line_dict = None
    if isinstance(lines, dict):
        margin = ndi.binary_dilation(ok, iterations=3)
        line_dict = {k: np.where(margin, np.asarray(v, np.float32), 0) for k, v in lines.items()}
    elif lines == "blender":
        line_dict = L.blender_lines(line_depth, z_scale=z_scale, **(line_args or {}))
        if line_dict is None:
            lines = "buffer"
    if lines == "buffer":
        line_dict = L.buffer_lines(line_depth, G.normals_from_depth(line_depth, z_scale=z_scale))
    g, toned, darkness, hl = plan(depth, light, value=value, mask=ok, regions=regions, z_scale=z_scale,
                                  levels=levels,
                                  line_dict=line_dict, **(plan_args or {}))

    tgt = {"tone": E.target_tone(exemplar, darkness, hl)}
    tgt["broad"] = ndi.gaussian_filter(tgt["tone"], 9).astype(np.float32)
    angle, coh = T.stroke_directions(np.where(ok, depth, np.nan), z_scale=z_scale, mask=ok)
    tgt["orient"] = E.encode_angle(angle, coh * np.clip((darkness - hatch_from) * 3, 0, 1))
    keys = ["tone", "broad", "orient"]
    if "full" in exemplar.guides:          # a lit-sphere exemplar: add its exact shading guides
        n = g["normal"]
        tgt.update({"full": g["full"], "split": g["split"]})
        tgt["normal"] = np.stack((n[..., 0], n[..., 1]), -1) * ok[..., None]
        keys += ["full", "split", "normal"]
    source = dict(exemplar.guides)
    if "nx" in source:
        source["normal"] = np.stack((source["nx"], source["ny"]), -1)
    src = _stack(source, keys, w)
    dst = _stack(tgt, keys, w)
    args = dict(SYNTH, **(synth_args or {}))
    out = synthesize(exemplar.style, src, dst, seed=seed, **args)
    marks = np.clip(out.image, 0, 1)

    rgb = marks.copy()
    alpha = None
    if line_dict is not None:
        raw = np.maximum(line_dict.get("outline", 0), .6 * np.maximum(line_dict.get("crease", 0),
                                                                      line_dict.get("suggestive", 0)))
        alpha = L.lost_and_found(raw, np.where(ok, g["split"], np.nan), seed=seed, lost=lost)
        # The paper's tooth breaks the line: take the grain from the drawn sheet itself.
        lum = E.luminance(marks)
        grain = lum - ndi.gaussian_filter(lum, 1.5)
        grain /= (grain.std() + 1e-6)
        alpha = np.clip(alpha * line_strength * np.clip(1 - .35 * grain, .2, 1.2), 0, 1)
        ink = np.asarray(exemplar.ink if exemplar.ink is not None else (.15, .14, .13), np.float32)
        rgb = rgb * (1 - alpha[..., None]) + ink * alpha[..., None]
    return Result((np.clip(rgb, 0, 1) * 255 + .5).astype(np.uint8), marks.astype(np.float32), g, toned,
                  darkness, line_dict, alpha, dst, out.nnf)

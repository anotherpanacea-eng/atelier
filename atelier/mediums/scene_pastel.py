"""Use Scene passages with the picture-to-pastel palette and stroke passes."""

from os import fspath
import time

import numpy as np

from atelier.builders.scene_regions import _integer, _scene_array, _selected_parts, _visible_parts
from atelier.mediums import pastel


def paint_from_scene(scene, profile, out_path, *, parts, seed=1, keep=False):
    """Paint a region-only Scene through the picture-to-pastel hand."""
    started = time.time()
    if any(not _integer(d) or d < 32 for d in (scene.W, scene.H)):
        raise ValueError("scene width and height must be integers of at least 32 pixels")
    if getattr(scene, "dabs", ()):
        raise ValueError("scene dabs are unsupported; use a region-only Scene")
    if not _integer(seed) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    seed = int(seed)
    names = _selected_parts(parts)
    shape = (int(scene.H), int(scene.W))
    want = _scene_array(scene, "want", (*shape, 3))
    form = _scene_array(scene, "form", shape)
    ids = _scene_array(scene, "ids", shape, id_map=True)
    _, selection = _visible_parts(scene, names, ids)
    labels = selection - 1
    complement = selection == 0
    _, groups = np.unique(ids[complement], return_inverse=True)
    labels[complement] = groups + len(names)
    # Reduce in the original precision before casting or adding any offset.
    form = pastel._axis(np.remainder(form, np.pi, dtype=np.result_type(form, np.float64)))

    P = pastel.load_profile(profile if isinstance(profile, dict) else fspath(profile))
    required = ("sheet", "paper", "colour", "layers", "dabs")
    if not isinstance(P, dict) or P.get("medium") != "pastel" or not all(key in P for key in required):
        raise ValueError("scene photo-pastel requires a picture-to-pastel profile")
    src = pastel.lab2rgb(want)
    if not np.isfinite(src).all():
        raise ValueError("scene Lab conversion produced nonfinite RGB")
    stats = pastel._paint_source(src, P, fspath(out_path), seed, np.random.default_rng(seed),
                                 started, "scene", keep, authored=(labels, form))
    stats["parts"] = names
    return stats

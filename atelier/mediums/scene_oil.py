"""Paint a procedural Scene in oil with authored form and focal priority."""

from collections.abc import Sequence
from os import fspath
from pathlib import Path
import time

import numpy as np

from atelier.builders.scene_regions import _integer, _scene_array, _selected_parts, _visible_parts
from atelier.mediums.pastel import lab2rgb
from atelier.mediums.photopaint import _paint_source, _resize, load_profile


def _native_pixels(native_size, paint_size):
    """For each paint pixel center, return the corresponding native pixel."""
    width, height = native_size
    W, H = paint_size
    ys = (2*np.arange(H) + 1)*height // (2*H)
    xs = (2*np.arange(W) + 1)*width // (2*W)
    return np.ix_(ys, xs)


def paint_from_scene(scene, profile, out_path, *, parts, focus=(), seed=1,
                     study_path=None, trace_dir=None):
    """Paint a region-only Scene at native dimensions from Lab and form.

    Selected visible parts steer form strokes. Focus names a subset to
    prioritize. Both are resolved against the builder's current visibility.
    """
    started = time.time()
    if any(not _integer(d) or d < 32 for d in (scene.W, scene.H)):
        raise ValueError("scene width and height must be integers of at least 32 pixels")
    if getattr(scene, "dabs", ()):
        raise ValueError("scene dabs are unsupported; use a region-only Scene for oil")
    if not _integer(seed) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    names = _selected_parts(parts)
    if not isinstance(focus, Sequence) or isinstance(focus, (str, bytes)):
        raise ValueError("focus must be a sequence of selected names")
    focus_names = _selected_parts(focus) if len(focus) else []
    if any(name not in names for name in focus_names):
        raise ValueError("focus must refer to selected Scene parts")

    width, height = int(scene.W), int(scene.H)
    shape = (height, width)
    want = _scene_array(scene, "want", (*shape, 3))
    form = _scene_array(scene, "form", shape)
    ids = _scene_array(scene, "ids", shape, id_map=True)
    masks, labels = _visible_parts(scene, names, ids)
    native_focus = np.logical_or.reduce([masks[name] for name in focus_names]) if focus_names else None

    prof = load_profile(profile if isinstance(profile, dict) else fspath(profile))
    if not isinstance(prof, dict) or not isinstance(prof.get("surface"), dict):
        raise ValueError("scene oil requires an oil painting profile")
    ss = float(prof["surface"].get("supersample", 1))
    if not np.isfinite(ss) or ss <= 0:
        raise ValueError("oil profile supersample must be positive and finite")
    ss = max(ss, 1)
    W, H = int(round(width * ss)), int(round(height * ss))
    native = _native_pixels((width, height), (W, H))

    angles = np.remainder(form, np.pi, dtype=np.result_type(form, np.float64)).astype(np.float32)
    flow = labels[native] != 0, angles[native]
    focal = native_focus[native] if native_focus is not None else None
    src = lab2rgb(want).astype(np.float32)
    if not np.isfinite(src).all():
        raise ValueError("scene Lab conversion produced nonfinite RGB")
    if (width, height) != (W, H):
        src = _resize(src, W, H)

    if study_path is not None:
        study_path = Path(study_path)
        if study_path.suffix != ".png":
            raise ValueError("study_path must end in .png")
        study_path.parent.mkdir(parents=True, exist_ok=True)
        study_path = fspath(study_path)
    report = _paint_source(src, prof, fspath(out_path), (width, height), int(seed), "scene",
                           started, study_path=study_path, trace_dir=trace_dir,
                           focus_mask=focal, authored_flow=flow, output_format="PNG")
    report.update(parts=names, focus_parts=focus_names,
                  focus_pixels=int(np.count_nonzero(native_focus)) if focus_names else 0)
    return report

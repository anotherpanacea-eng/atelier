"""Engrave authored Scene regions with the existing burin hand."""

from pathlib import Path

import numpy as np
from PIL import Image

from atelier.kit.scene_regions import _integer, _selected_parts
from atelier.kit.mediums import linework
from atelier.kit.mediums.scene_pen import SceneStudy, _interface_chains


BUNDLED_PROFILE = Path(__file__).resolve().parents[1] / "profiles" / "burin.json"


def draw_from_scene(scene, out_path, *, parts, seed=1):
    """Engrave named visible parts to a PNG at the Scene's native dimensions."""
    names = _selected_parts(parts)
    if not _integer(seed) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    seed = int(seed)
    study = SceneStudy(scene, names, internal_only=True)
    study.outline = _interface_chains(study.F)
    study.Dabs = study.D

    profile = linework.load_profile(str(BUNDLED_PROFILE))
    scale = study.W / linework.REF_W
    profile["contour"]["smooth"] *= scale
    profile["contour"]["inset"] *= scale
    profile["ruled"]["halo"] *= scale
    for layer in profile["hatch"]["layers"]:
        layer["spacing"] *= scale
        layer["min_len"] = layer.get("min_len", 5) * scale

    rgb, marks, _ = linework.render_burin(study, profile, study.W, study.H,
                                          np.random.default_rng(seed), {}, authored=True)
    output = Path(out_path)
    output.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((rgb * 255 + .5).astype(np.uint8)).save(output, format="PNG")
    return {"source": "scene", "parts": names, "size": [study.W, study.H],
            "seed": seed, "marks": marks}

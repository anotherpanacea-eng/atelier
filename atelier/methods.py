"""Small, controllable recipes that use the existing Atelier artist operations."""

from math import isfinite
from numbers import Real
from pathlib import Path

import numpy as np

from atelier.builders import scene_kit
from atelier.mediums import scene_pen
from atelier.mediums.pastel import load_profile


PROFILES = Path(__file__).resolve().parent / "profiles"


def _fraction(value, name):
    if not isinstance(value, Real) or not isfinite(value) or not 0 <= value <= 1:
        raise ValueError(f"{name} must be a finite fraction in [0,1]")
    return float(value)


def lifted_charcoal(sheet, light_mask, amount=.8):
    """Lift a shaped light from laid charcoal by mutating its ToolSheet."""
    amount = _fraction(amount, "amount")
    mask = np.asarray(light_mask, dtype=float)
    if mask.shape != (sheet.H, sheet.W) or not np.all((mask >= 0) & (mask <= 1)):
        raise ValueError("light_mask must match the sheet and contain fractions in [0,1]")
    sheet.lift(mask * amount)


def transparent_glaze(canvas, mask, color, *, width=11, strength=.7):
    """Tint caller-cured underpainting with an oil glaze. Return the stroke count."""
    strength = _fraction(strength, "strength")
    if not strength:
        return 0
    mask, color = np.asarray(mask), np.asarray(color, dtype=float)
    if mask.shape != (canvas.H, canvas.W) or mask.dtype != bool:
        raise ValueError("glaze mask must be boolean and match the Canvas")
    if color.shape != (3,) or not np.all((color >= 0) & (color <= 1)):
        raise ValueError("glaze color must be an RGB triple in [0,1]")
    if not isinstance(width, Real) or not isfinite(width) or width <= 0:
        raise ValueError("width must be finite and positive")
    return canvas.glaze(mask, color, float(width), strength=strength)


def broken_pastel(scene, *, seed=1, strength=1):
    """Scale only the broken pastel layer. At zero its planning and RNG still run."""
    strength = _fraction(strength, "strength")
    profile = load_profile(str(PROFILES / "pastel_scene.json"))
    for layer in profile["layers"]:
        if layer["name"] == "broken":
            layer["opacity"] *= strength
    return scene_kit.render(scene, profile, seed=seed)


def sparse_contour(scene, out_path, *, parts, seed=1, spacing=9):
    """Draw contours and authored hatching. Spacing uses the 800px reference."""
    if not isinstance(spacing, Real) or not isfinite(spacing) or spacing <= 0:
        raise ValueError("spacing must be finite and positive")
    profile = load_profile(str(PROFILES / "pen.json"))
    for layer in profile["hatch"]["layers"]:
        layer.update(follow=1, across=False, spacing=float(spacing))
    return scene_pen.draw_from_scene(scene, profile, out_path, parts=parts, seed=seed)

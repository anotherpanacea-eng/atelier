"""Three-channel Kubelka-Munk helpers for the loaded brush.

Textbook equations (Kubelka & Munk 1931; Duncan 1940 for mixing by concentration; Haase &
Meyer 1992 for the three-channel shortcut). The reflectance <-> (K, S) map is the oil engine's
(`engine._to_KS` / `_from_KS`), so paint laid by the brush and by the older strokes agree.
Colours in this module are linear RGB unless a name says sRGB.
"""
import numpy as np

from atelier.mediums.engine import _from_KS, _to_KS, km_over, lin_to_srgb, srgb_to_lin

__all__ = ["ks", "rgb", "mix", "film", "glaze_ks", "srgb_to_lin", "lin_to_srgb"]


def ks(R):
    """Linear reflectance (..., 3) -> (K, S) of an opaque masstone of that colour."""
    return _to_KS(np.asarray(R, dtype=np.float64))


def rgb(K, S):
    """(K, S) -> reflectance of an opaque (infinitely thick) film: R = 1 + q - sqrt(q^2 + 2q)."""
    return _from_KS(np.asarray(K, dtype=np.float64), np.asarray(S, dtype=np.float64))


def mix(colors, weights=None):
    """Mix sRGB colours by volume: K and S add by concentration (Duncan). Returns sRGB."""
    R = srgb_to_lin(np.asarray(colors, dtype=np.float64).reshape(-1, 3))
    w = np.ones(len(R)) if weights is None else np.asarray(weights, dtype=np.float64)
    w = w / w.sum()
    K, S = ks(R)
    return lin_to_srgb(rgb((K * w[:, None]).sum(0), (S * w[:, None]).sum(0)))


def film(K, S, d, Rg):
    """Reflectance of a film of thickness d over a ground of reflectance Rg, and the film's
    transmittance (Kubelka-Munk finite layer, as in IMPaSTo eqs. 7-10)."""
    return km_over(np.asarray(K, np.float64), np.asarray(S, np.float64), d, np.asarray(Rg, np.float64))


def glaze_ks(color, strength=1.0):
    """(K, S) of a transparent glaze of an sRGB colour: absorption only, little scattering.
    Normalised so a film of thickness 0.1 (1/KM_D in engine units) at strength 1 transmits,
    down and back up, about the colour itself: K * KM_D * d = -ln(R)/2."""
    R = np.clip(srgb_to_lin(np.asarray(color, np.float64)), 1e-3, 1.0)
    S = np.full(3, 0.02)
    K = -0.5 * np.log(R) * float(strength)
    return K, S

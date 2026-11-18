"""Three-channel Kubelka-Munk helpers for the loaded brush.

Textbook equations (Kubelka & Munk 1931; Duncan 1940 for mixing by concentration; Haase &
Meyer 1992 for the three-channel shortcut). The reflectance <-> (K, S) map follows the oil
engine's model (`engine._to_KS`), so paint laid by the brush and by the older strokes agree.
Colours in this module are linear RGB unless a name says sRGB.
"""
import numpy as np

from atelier.mediums.engine import KM_D, km_over, lin_to_srgb, srgb_to_lin

__all__ = ["ks", "rgb", "mix", "film", "glaze_ks", "glaze_transmit", "srgb_to_lin", "lin_to_srgb"]

R_MIN, R_MAX = 1e-5, 1.0 - 1e-5


def check_srgb(c):
    """An sRGB triple in 0..1 as a float array, or ValueError."""
    if c is None:
        raise ValueError("colour must be an sRGB triple in 0..1, not None")
    a = np.asarray(c, np.float64)
    if a.shape != (3,) or not np.isfinite(a).all() or (a < 0).any() or (a > 1).any():
        raise ValueError("colour must be an sRGB triple in 0..1")
    return a


def ks(R):
    """Linear reflectance (..., 3) -> (K, S) of an opaque masstone of that colour. The same
    model as the oil engine (light pigments scatter more, S = 0.05 + R; K/S from the KM
    remission function), over a wider reflectance range."""
    R = np.clip(np.asarray(R, dtype=np.float64), R_MIN, R_MAX)
    S = 0.05 + R
    K = S * (1.0 - R) ** 2 / (2.0 * R)
    return K, S


def rgb(K, S):
    """(K, S) -> reflectance of an opaque (infinitely thick) film, R = 1 + q - sqrt(q^2 + 2q)
    with q = K/S, written as 1 / (1 + q + sqrt(q^2 + 2q)) so it stays accurate for large q."""
    q = np.asarray(K, dtype=np.float64) / np.maximum(np.asarray(S, dtype=np.float64), 1e-300)
    q = np.clip(q, 0.0, 1e150)
    return 1.0 / (1.0 + q + np.sqrt(q * q + 2.0 * q))


def mix(colors, weights=None):
    """Mix sRGB colours by volume: K and S add by concentration (Duncan). Returns sRGB.
    `weights` (one finite, nonnegative weight per colour, positive total) are volumes."""
    C = np.asarray(colors, dtype=np.float64).reshape(-1, 3)
    if not np.isfinite(C).all() or (C < 0).any() or (C > 1).any():
        raise ValueError("colours must be sRGB triples in 0..1")
    if weights is None:
        w = np.ones(len(C))
    else:
        w = np.asarray(weights, dtype=np.float64).reshape(-1)
        if len(w) != len(C) or not np.isfinite(w).all() or (w < 0).any() or w.max() <= 0:
            raise ValueError("one finite, nonnegative weight per colour with a positive total")
        w = w / w.max()
    if np.all(C == C[0]):
        return C[0].copy()
    R = srgb_to_lin(C)
    w = w / w.sum()
    K, S = ks(R)
    return lin_to_srgb(rgb((K * w[:, None]).sum(0), (S * w[:, None]).sum(0)))


def film(K, S, d, Rg):
    """Reflectance of a film of thickness d over a ground of reflectance Rg, and the film's
    transmittance (Kubelka-Munk finite layer, as in IMPaSTo eqs. 7-10)."""
    K = np.clip(np.asarray(K, np.float64), 1e-9, 1e6)
    S = np.clip(np.asarray(S, np.float64), 1e-9, 1e6)
    return km_over(K, S, d, np.clip(np.asarray(Rg, np.float64), 0.0, 0.999))


def glaze_transmit(K, d):
    """Down-and-back transmission of an absorbing, non-scattering film of thickness d
    (engine units): exp(-2 K KM_D d). Multiplying a reflectance by it can only darken."""
    return np.exp(-2.0 * np.asarray(K, np.float64) * KM_D * np.asarray(d, np.float64)[..., None])


def glaze_ks(color, strength=1.0):
    """(K, S) of a transparent glaze of an sRGB colour: absorption only, little scattering.
    Normalised so a film of thickness 0.1 (1/KM_D in engine units) at strength 1 transmits,
    down and back up, about the colour itself: K * KM_D * d = -ln(R)/2."""
    R = np.clip(srgb_to_lin(np.asarray(color, np.float64)), 1e-3, 1.0)
    S = np.full(3, 0.02)
    K = -0.5 * np.log(R) * float(strength)
    return K, S

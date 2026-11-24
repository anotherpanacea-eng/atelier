"""Three-channel Kubelka-Munk pigments for a 19th-century landscape palette.

Each pigment has per-channel absorption K and scattering S (relative units),
derived from an approximate masstone colour and a hiding strength. Mixing is
linear in K and S by concentration; reflectance follows KM for an opaque
film, or the finite-thickness KM layer formula for glazes over a ground.
No Mixbox (non-commercial); this is textbook KM (Kubelka & Munk 1931,
Duncan 1940 mixing; Haase & Meyer 1992 for the 3-channel shortcut).
"""
import numpy as np

def srgb_to_lin(c):
    c = np.asarray(c, np.float32)
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)

def lin_to_srgb(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)

def ks_from_R(R):
    R = np.clip(R, 1e-3, 0.999)
    return (1 - R) ** 2 / (2 * R)

def R_from_ks(ks):
    return 1 + ks - np.sqrt(ks * ks + 2 * ks)

# name: (masstone sRGB, scattering strength S, transparency hint)
# Masstones are approximate period pigments; S sets hiding power.
PALETTE = {
    "lead_white":      ((0.95, 0.94, 0.90), 3.0),
    "yellow_ochre":    ((0.72, 0.53, 0.20), 1.2),
    "raw_sienna":      ((0.55, 0.33, 0.12), 0.45),   # transparent
    "burnt_sienna":    ((0.42, 0.17, 0.08), 0.45),   # transparent
    "raw_umber":       ((0.26, 0.20, 0.13), 0.9),
    "burnt_umber":     ((0.22, 0.12, 0.07), 0.8),
    "vermilion":       ((0.80, 0.18, 0.08), 1.3),
    "madder_lake":     ((0.55, 0.08, 0.14), 0.25),   # transparent
    "chrome_yellow":   ((0.95, 0.75, 0.10), 1.4),
    "ultramarine":     ((0.12, 0.13, 0.45), 0.35),   # transparent-ish
    "prussian_blue":   ((0.06, 0.10, 0.18), 0.30),
    "viridian":        ((0.08, 0.32, 0.25), 0.35),
    "ivory_black":     ((0.06, 0.06, 0.06), 0.9),
}

def pigment_KS(name):
    rgb, S = PALETTE[name]
    R = srgb_to_lin(rgb)
    return ks_from_R(R) * S, np.full(3, S, np.float32)

NAMES = list(PALETTE)
K_ALL = np.stack([pigment_KS(n)[0] for n in NAMES]).astype(np.float32)
S_ALL = np.stack([pigment_KS(n)[1] for n in NAMES]).astype(np.float32)

def mix_R(conc):
    """conc: (..., P) concentrations -> linear reflectance (..., 3)."""
    K = conc @ K_ALL
    S = conc @ S_ALL
    return R_from_ks(K / np.maximum(S, 1e-6))

def layer_over(Rg, K, S, d):
    """KM reflectance of a paint layer (K,S per channel, thickness d) over
    a ground of reflectance Rg. Handles S->0 (pure glaze) via Beer-Lambert."""
    Rg = np.clip(Rg, 1e-4, 1.0)
    S = np.maximum(S, 1e-5)
    a = 1 + K / S
    b = np.sqrt(np.maximum(a * a - 1, 1e-8))
    bsd = np.clip(b * S * d, 1e-6, 40)
    coth = 1 / np.tanh(bsd)
    R = (1 - Rg * (a - b * coth)) / (a - Rg + b * coth)
    return np.clip(R, 0, 1)

def glaze_KS(name, strength=1.0):
    """A transparent glaze: the pigment's absorption with little scattering."""
    i = NAMES.index(name)
    rgb, S0 = PALETTE[name]
    R = srgb_to_lin(rgb)
    # normalised so a unit-thickness film transmits (twice through) the masstone colour
    K = -0.5 * np.log(np.clip(R, 1e-3, 1)) * strength
    return K.astype(np.float32), np.full(3, 0.02, np.float32)

# ---------------------------------------------------------------- gamut LUT
def _mix_table():
    """Sample the palette gamut: pairs and triples with white, as a painter
    would mix on the palette (2 colours + white, small black/umber touch)."""
    rng = np.random.RandomState(1)
    P = len(NAMES)
    wi = NAMES.index("lead_white")
    rows = []
    for _ in range(60000):
        c = np.zeros(P, np.float32)
        k = rng.choice([1, 2, 2, 3])
        idx = rng.choice([i for i in range(P) if i != wi], k, replace=False)
        w = rng.dirichlet(np.ones(k) * 0.7)
        c[idx] = w
        c[wi] = rng.choice([0, 0, rng.uniform(0, 4) ** 1.6])
        rows.append(c / c.sum())
    C = np.stack(rows)
    return C, mix_R(C)

_LUT = None
def gamut_lut(n=33):
    """3D LUT in linear RGB mapping any colour to the nearest palette mix
    (nearest in a perceptual-ish space: sqrt-encoded RGB)."""
    global _LUT
    if _LUT is not None:
        return _LUT
    from scipy.spatial import cKDTree
    C, R = _mix_table()
    feat = lambda x: np.sqrt(np.clip(x, 0, 1)) * np.array([1.0, 1.25, 0.8])
    tree = cKDTree(feat(R))
    g = np.linspace(0, 1, n)
    grid = np.stack(np.meshgrid(g, g, g, indexing="ij"), -1).reshape(-1, 3)
    grid_lin = srgb_to_lin(grid)
    _, ii = tree.query(feat(grid_lin), k=4)
    lut = R[ii].mean(1).reshape(n, n, n, 3).astype(np.float32)
    _LUT = lut
    return lut

def to_palette(lin_rgb, amount=1.0):
    """Snap colours toward the palette gamut via trilinear LUT lookup
    (LUT indexed by sRGB-encoded input)."""
    from scipy.ndimage import map_coordinates
    lut = gamut_lut()
    n = lut.shape[0]
    s = lin_to_srgb(lin_rgb) * (n - 1)
    H, W = s.shape[:2]
    coords = s.reshape(-1, 3).T
    out = np.stack([map_coordinates(lut[..., c], coords, order=1, mode="nearest") for c in range(3)], -1)
    out = out.reshape(H, W, 3)
    return lin_rgb * (1 - amount) + out * amount

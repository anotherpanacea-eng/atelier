"""A loaded bristle brush that keeps its paint between strokes.

Each bristle has an offset across the ferrule, a stiffness, ragged start and end lengths and a
small reservoir: a paint volume `V` with per-channel Kubelka-Munk absorption `K` and scattering
`S`. `OilCanvas.drag` exchanges paint between these reservoirs and the canvas at every step,
in both directions, so the brush empties, dirties and carries what it picked up into the next
stroke. `load()` dips it in fresh paint, mixing by volume with what is left.
"""
import numpy as np

from atelier.brush import km
from atelier.mediums.engine import _snoise

SHAPES = ("flat", "filbert", "round")


class Brush:
    """A bristle brush `width` px wide. See the module docstring."""

    def __init__(self, width, *, shape="filbert", bristles=None, stiffness=1.0, capacity=1.0, seed=0):
        if not np.isfinite(width) or width <= 0:
            raise ValueError("brush width must be positive")
        if shape not in SHAPES:
            raise ValueError(f"shape must be one of {SHAPES}")
        if not np.isfinite(capacity) or capacity <= 0 or not np.isfinite(stiffness) or stiffness <= 0:
            raise ValueError("capacity and stiffness must be positive and finite")
        self.width = float(width)
        self.shape = shape
        B = int(bristles) if bristles else max(8, int(np.ceil(1.3 * self.width)))
        if B < 2:
            raise ValueError("a brush needs at least two bristles")
        self.B = B
        rng = np.random.default_rng(seed)
        self.rng = rng
        u = (np.arange(B) + 0.5) / B * 2.0 - 1.0
        u = np.sort(np.clip(u + rng.uniform(-0.4, 0.4, B) * (2.0 / B), -1.0, 1.0))
        self.u = u
        self.stiff = np.clip(stiffness * (1.0 + 0.18 * rng.normal(size=B)), 0.4, 1.8)
        au = np.abs(u)
        # how much shorter each bristle is than the longest, in brush widths: ragged ends, and
        # the outline of the brush head (a filbert's corners are rounded, a round is pointed)
        rag = rng.random(B) * 0.25
        if shape == "flat":
            outline = 0.02 * au ** 6
            belly = 1.0 - 0.15 * au ** 4
        elif shape == "filbert":
            outline = 0.32 * au ** 2
            belly = 1.0 - 0.35 * au ** 2
        else:
            outline = 0.5 * (1.0 - np.sqrt(np.clip(1.0 - au ** 2, 0.0, 1.0)))
            belly = np.sqrt(np.clip(1.0 - au ** 2, 0.05, 1.0))
        self.rag_start = rag + outline
        self.rag_end = rng.random(B) * 0.3 + outline
        # clumps of bristles hold a little more or less paint
        clump = _snoise(B, max(B / 6.0, 1.0), rng) if B > 4 else rng.normal(size=B)
        self.hold = np.clip(belly * (1.0 + 0.18 * clump), 0.2, 1.5)
        # bristles and clumps lay unequal amounts: furrows along the stroke
        cl = _snoise(B, 2.5, rng) if B > 4 else rng.normal(size=B)
        self.groove = np.clip(1.0 + 0.4 * cl + 0.1 * rng.normal(size=B), 0.3, 1.9)
        self.vfull = float(capacity) * 1.15 * self.width   # thickness units x px per bristle
        self.V = np.zeros(B)
        self.K, self.S = km.ks(np.full((B, 3), 0.8))

    @property
    def volume(self):
        """Paint left on the brush (thickness units x px)."""
        return float(self.V.sum())

    def color(self):
        """The mean colour of the paint on the brush as an sRGB triple (None when empty)."""
        if self.V.sum() <= 0:
            return None
        w = self.V / self.V.sum()
        return tuple(km.lin_to_srgb(km.rgb((self.K * w[:, None]).sum(0), (self.S * w[:, None]).sum(0))))

    def wipe(self):
        """Wipe the brush on a rag: no paint left."""
        self.V[:] = 0.0

    def load(self, color, amount=1.0, *, clean=0.7, color2=None, mix2=0.5):
        """Dip the brush. `amount` is the fresh load as a share of a full brush; `clean` (0..1)
        is how much of the old paint was wiped off first. A second colour loads clumps of
        bristles unevenly with it (broken colour in one mark). The fresh paint mixes with what
        stays on the brush by volume (K and S add)."""
        if not np.isfinite(amount) or amount < 0 or not 0 <= clean <= 1 or not 0 <= mix2 <= 1:
            raise ValueError("amount must be finite and >= 0; clean and mix2 in 0..1")
        for c in (color, color2):
            if c is not None:
                c = np.asarray(c, np.float64)
                if c.shape != (3,) or not np.isfinite(c).all() or (c < 0).any() or (c > 1).any():
                    raise ValueError("colours must be sRGB triples in 0..1")
        Vold = self.V * (1.0 - clean)
        fresh = amount * self.vfull * self.hold
        K1, S1 = km.ks(km.srgb_to_lin(np.asarray(color, np.float64)))
        K1 = np.tile(K1, (self.B, 1))
        S1 = np.tile(S1, (self.B, 1))
        if color2 is not None:
            K2, S2 = km.ks(km.srgb_to_lin(np.asarray(color2, np.float64)))
            n = _snoise(self.B, max(self.B / 5.0, 1.0), self.rng) if self.B > 4 else self.rng.normal(size=self.B)
            f2 = np.clip(mix2 + 0.6 * n, 0.0, 1.0)[:, None]
            K1 = K1 * (1 - f2) + K2 * f2
            S1 = S1 * (1 - f2) + S2 * f2
        tot = Vold + fresh
        w0 = np.where(tot > 0, Vold / np.maximum(tot, 1e-12), 0.0)[:, None]
        self.K = self.K * w0 + K1 * (1 - w0)
        self.S = self.S * w0 + S1 * (1 - w0)
        self.V = np.minimum(tot, 1.5 * self.vfull * self.hold)
        return self

"""Etched plates: line density as tone, and a plate revised in passes (states) then pulled (impressions).

Reading only; read ``intaglio.md`` first. Nothing here draws a line. It is the arithmetic a painter
settles before biting a passage, and a small ledger that keeps every state of one plate
reproducible, so two states of the same picture differ only where the plate was worked again.

Ink layers are arrays in 0..1 (0 bare copper, 1 a full line). Combining layers multiplies what
light gets through, as crossing lines do on paper: ``1 - (1 - a) * (1 - b)``.
"""
from __future__ import annotations

import numpy as np


# ---------------------------------------------------------------- tone from lines
def coverage(width, spacing):
    """Share of paper one layer of parallel lines covers: line width over spacing, capped at 1."""
    width, spacing = np.asarray(width, float), np.asarray(spacing, float)
    if np.any(spacing <= 0):
        raise ValueError("spacing must be positive")
    return np.minimum(1.0, width / spacing)


def combine(*layers):
    """Tone of crossing layers (coverages or ink arrays): light through each multiplies."""
    if not layers:
        raise ValueError("need at least one layer")
    light = np.ones_like(np.asarray(layers[0], float))
    for layer in layers:
        light = light * (1 - np.asarray(layer, float))
    return 1 - light


def spacing_for(tone, layers, width):
    """Spacing that gives each of ``layers`` crossing layers an equal share of ``tone``.

    One layer cannot pass about 0.5 before the lines merge into a smear, so deep tones want more
    layers at a more open spacing, which is how an etcher keeps a dark passage transparent."""
    if not 0 < tone < 1:
        raise ValueError("tone must be between 0 and 1")
    if layers < 1:
        raise ValueError("need at least one layer")
    per_layer = 1 - (1 - tone) ** (1 / layers)
    return width / per_layer


def rebite_spacing(current, target, width, layers=1):
    """Spacing of the ``layers`` new crossing layers that take a passage from ``current`` tone to
    ``target`` without touching its existing lines (a rebite only adds)."""
    if not 0 <= current < target < 1:
        raise ValueError("a rebite only darkens: need 0 <= current < target < 1")
    remaining = 1 - (1 - target) / (1 - current)  # tone the new layers must add over the old light
    return spacing_for(remaining, layers, width)


# ---------------------------------------------------------------- one plate, many states
class Plate:
    """One copper plate, worked in passes. ``state(n)`` replays the first ``n`` passes.

    Passes only add ink (``etch``, ``rebite``) or clear an exact area for new work (``burnish``).
    Each pass is a function of its own random generator, seeded in the ledger, so a later pass never
    shifts an earlier pass's marks: two states differ only where the later passes touched."""

    def __init__(self, shape):
        self.shape = tuple(shape)
        self.passes = []

    def etch(self, name, seed, draw, kind="etch"):
        """``draw(rng) -> ink layer`` of the plate's shape, combined over what is already bitten."""
        self.passes.append({"name": name, "seed": seed, "kind": kind, "draw": draw})
        return self

    def rebite(self, name, seed, draw):
        """Darken a passage that is already there: the same as etch, recorded as a rebite."""
        return self.etch(name, seed, draw, kind="rebite")

    def burnish(self, name, mask):
        """Scrape and burnish ``mask`` back to bare copper, so new architecture can be etched there."""
        mask = np.asarray(mask, bool)
        if mask.shape != self.shape:
            raise ValueError("burnish mask must match the plate")
        self.passes.append({"name": name, "seed": None, "kind": "burnish", "mask": mask})
        return self

    def state(self, n=None):
        """Ink after the first ``n`` passes (all of them when ``n`` is None)."""
        ink = np.zeros(self.shape)
        for p in self.passes[: len(self.passes) if n is None else n]:
            if p["kind"] == "burnish":
                ink = np.where(p["mask"], 0.0, ink)
                continue
            layer = np.asarray(p["draw"](np.random.default_rng(p["seed"])), float)
            if layer.shape != self.shape:
                raise ValueError(f"pass {p['name']} drew the wrong shape")
            ink = combine(ink, np.clip(layer, 0, 1))
        return ink

    def ledger(self):
        return [{k: v for k, v in p.items() if k in ("name", "seed", "kind")} for p in self.passes]


# ---------------------------------------------------------------- one pull
def pull(ink, paper=(236, 229, 213), ink_colour=(38, 32, 28), film=0.035):
    """One impression: lines print at their density and the wipe leaves a thin ``film`` of plate
    tone everywhere. A heavier film is a darker, softer impression of the same state."""
    ink = np.asarray(ink, float)
    cover = combine(ink, np.full_like(ink, film))
    paper, ink_colour = np.asarray(paper, float), np.asarray(ink_colour, float)
    rgb = paper * (1 - cover[..., None]) + ink_colour * cover[..., None]
    return rgb.round().clip(0, 255).astype(np.uint8)

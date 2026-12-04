"""Junk-rig sail outlines in picture space: a check for proportion, never traced.

Proportions were measured from Yoshida Hiroshi's *Sailing Boats* (1926; *Morning* and *Night*
variants, Tokyo Museum Collection and others), a Seto Inland Sea trading boat with three
battened lug sails. Read the shape, then draw your own.

    from atelier.checks.sail import sail, junk
    s = sail(tack=(480, 575), foot=180)          # one sail
    boat = junk(bow=(190, 660), length=465)      # hull and three sails placed like the print
    s["outline"], s["battens"], s["mast"]        # (x, y) picture points, y grows downward

The shape of each sail:

- **The luff is short and upright**, the forward edge, laced to a mast that stands just aft of it
  and runs on above the sail.
- **The head rises aft to a high peak.** The yard climbs from the throat at the top of the luff to
  a peak about two fifths of the foot above it and about halfway along it.
- **The leech flares out.** From the peak the after edge runs down and outward to the clew, so the
  foot is the widest part of the sail; the sail is a tall, leaning quadrilateral, not a rectangle.
- **Battens fan.** The top battens lie nearly parallel to the yard and they flatten to horizontal
  at the foot; their ends stick out a little past the leech, and the cloth sags slightly between
  them.
- **Three sails of very different size**: a small one forward, a main and a tall one aft whose
  peak is the highest point of the boat.
"""
from __future__ import annotations

import numpy as np


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def sail(tack, foot, luff=1.35, rise=0.40, peak_out=0.50, battens=6, flare=0.04,
         protrude=0.05, mast_gap=0.09, mast_above=0.06, samples=10):
    """One battened lug sail. ``tack`` is the foot of the luff (forward bottom corner), ``foot``
    the foot length in pixels; ``luff``, ``rise`` and ``peak_out`` are shares of the foot."""
    tx, ty = tack
    throat = (tx, ty - luff * foot)
    peak = (tx + peak_out * foot, throat[1] - rise * foot)
    clew = (tx + foot, ty)
    bow = flare * foot

    def leech(t):  # from peak (t=0) to clew (t=1), bowed outward
        p = _lerp(peak, clew, t)
        return (p[0] + bow * np.sin(np.pi * t), p[1])

    ts = np.linspace(0, 1, samples)
    outline = [tack, throat, peak] + [leech(t) for t in ts[1:]] + [tack]

    lines = []
    for i in range(1, battens + 1):
        t = i / (battens + 1)                      # share of the way down from head to foot
        a = _lerp(throat, tack, t)
        # where the batten meets the leech: same share down the leech, so the battens fan
        b = leech(t)
        ext = (b[0] + (b[0] - a[0]) * protrude, b[1] + (b[1] - a[1]) * protrude)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.01 * foot)
        lines.append([a, mid, ext])
    yard = [throat, peak]
    mast_x = tx + mast_gap * foot
    mast = [(mast_x, ty + 0.04 * foot), (mast_x, peak[1] - mast_above * foot)]
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    return {"outline": outline, "battens": lines, "yard": yard, "mast": mast,
            "throat": throat, "peak": peak, "clew": clew,
            "bounds": (min(xs), min(ys), max(xs), max(ys))}


# Sail placements along the hull, as shares of its length: (tack along hull, foot, luff, rise,
# peak_out), from bow to stern. Measured from the print; the deck sits about a sixth of the hull
# length above the waterline.
JUNK = (
    (0.11, 0.13, 1.25, 0.30, 0.55),
    (0.25, 0.34, 1.31, 0.42, 0.62),
    (0.62, 0.39, 1.40, 0.41, 0.44),
)


def junk(bow, length, deck=0.15):
    """A trading junk with three sails, bow to the left. ``bow`` is where the stem meets the
    waterline. The hull shows about a sixth of its length above the water: a high upturned prow,
    a sheer that sags amidships, a square stern. Returns the hull outline and the three sails,
    smallest forward; each sail's foot sits on the deck."""
    bx, by = bow
    L = float(length)
    hull = [
        (bx - 0.03 * L, by - 0.21 * L),          # the upturned prow
        (bx + 0.04 * L, by - 0.04 * L),
        (bx + 0.12 * L, by),                     # forefoot
        (bx + 0.88 * L, by),
        (bx + 0.98 * L, by - 0.07 * L),
        (bx + 1.00 * L, by - 0.18 * L),          # a square-ish stern
        (bx + 0.60 * L, by - deck * L),          # sheer, lowest amidships
        (bx + 0.20 * L, by - (deck + 0.01) * L),
    ]
    sails = []
    for along, foot, luff, rise, out in JUNK:
        tack = (bx + along * L, by - deck * L)
        sails.append(sail(tack, foot * L, luff=luff, rise=rise, peak_out=out))
    return {"hull": hull, "sails": sails, "waterline": by}

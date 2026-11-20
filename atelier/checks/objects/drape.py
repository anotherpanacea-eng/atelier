"""Soft cloth laid over a straight edge (a chair rail, a table edge): a part lying on top and a part
hanging over, its hang folded in and out so that the light picks out the folds."""
import numpy as np

from atelier.checks.objects.geometry import Parts, sheet, tube, unit
from atelier.checks.objects.kit import Item


def drape(e0, e1, onto, down, col, *, lining=None, on_len=.04, hang=.30, folds=2.0, amp=.02, n=14,
          rows=5, lip=.016, hem_jitter=.35, seed=3, name="drape"):
    """Cloth over the edge e0..e1. onto = the way the lying part runs (a unit vector in the top
    surface), down = the way the rest falls; lip = how far out from the edge line the fall
    begins (half the rail's depth plus a little). info["hem"] = the hem points."""
    rng = np.random.default_rng(seed)
    e0, e1 = np.asarray(e0, dtype=float), np.asarray(e1, dtype=float)
    onto, down = unit(onto), unit(down)
    along = unit(e1 - e0)
    outv = unit(np.cross(e1 - e0, down))
    if outv @ (-onto) < 0:
        outv = -outv
    back = tuple(.62 * v for v in col) if lining is None else lining
    ph = rng.uniform(0, 2 * np.pi)
    lens = hang * (1 + hem_jitter * (rng.random(n + 1) - .5)) * (.75 + .25 * np.sin(np.linspace(0, np.pi, n + 1) * 1.3 + ph))
    s = np.linspace(0, 1, n + 1)
    edge = e0[None] + (e1 - e0)[None] * s[:, None]
    wave = amp * np.sin(2 * np.pi * folds * s + ph)
    up = -down
    # the lying part: from the edge back across the top, narrower in the middle
    lying = np.array([edge + outv * lip + up * .002,
                      edge + up * .003,
                      edge + onto[None] * (on_len * (1 - .3 * np.sin(np.pi * s)))[:, None] + up * .002])
    parts = Parts()
    sheet(parts, lying, col, back, toward=up, tangent=onto)
    # the fall: rows from the lip down to the hem, the folds opening out as it falls
    v = np.linspace(0, 1, rows + 1)
    fall = np.array([edge + outv * lip + outv * (wave * vv ** .8)[:, None]
                     + down[None] * (lens * vv)[:, None] for vv in v])
    sheet(parts, fall, col, back, toward=outv, tangent=down)
    return Item([parts.mesh(name, size=2)], info={"hem": fall[-1], "edge": edge})


def strap(start, col, *, r=.006, steps=5, drop=.11, drift=(-.02, 0.0, -.01), name="strap"):
    """A thin strap or tie falling from a point in a slight curve: a tube with a closed end."""
    start = np.asarray(start, dtype=float)
    pts = [start]
    for k in range(1, steps + 1):
        pts.append(start + np.array([drift[0] * k, -drop * k, drift[2] * k * k]))
    parts = Parts()
    tube(parts, pts, r, col, n=6, caps=True)
    return Item([parts.mesh(name, size=3)], info={"points": np.array(pts)})

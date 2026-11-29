"""Sail outlines in picture space: a check for proportion and seam direction, never traced.

    from atelier.checks.sail import sail
    s = sail(foot=(500, 740), height=470, width=230, style="panelled", belly=0.06, lean=0.08)
    s["outline"]  # closed list of (x, y) picture points
    s["seams"]    # list of polylines: vertical cloth seams or horizontal battens

Two rigs:

- ``panelled``: the square sail of Japanese coastal boats. A tall rectangle of vertical cloth
  strips laced edge to edge; the wind bellies the strips, so the sail's leeward edge bows outward.
- ``battened``: a lug sail as on a junk. Wider at the head than at the foot, with horizontal
  battens; the cloth sags a little between them.

``foot`` is the middle of the sail's foot, ``lean`` tips the head toward +x by that share of the
height, ``belly`` bows the leeward edge and the seams by that share of the width. y grows downward.
"""
from __future__ import annotations

import numpy as np


def _lerp(a, b, t):
    return (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)


def sail(foot, height, width, style="panelled", belly=0.06, lean=0.06, panels=None, samples=12):
    fx, fy = foot
    if style == "panelled":
        head_w, foot_w = width, width
        panels = 6 if panels is None else panels
    elif style == "battened":
        head_w, foot_w = width * 1.15, width * 0.85
        panels = 6 if panels is None else panels
    else:
        raise ValueError("style must be 'panelled' or 'battened'")
    dx = lean * height
    tl = (fx - head_w / 2 + dx, fy - height)
    tr = (fx + head_w / 2 + dx, fy - height)
    bl = (fx - foot_w / 2, fy)
    br = (fx + foot_w / 2, fy)
    bow = belly * width

    def leech(t):  # leeward edge, bowed outward most at mid-height
        p = _lerp(tr, br, t)
        return (p[0] + bow * np.sin(np.pi * t), p[1])

    ts = np.linspace(0, 1, samples)
    right = [leech(t) for t in ts]
    outline = [tl] + right + [bl, tl]

    seams = []
    if style == "panelled":
        for i in range(1, panels):
            u = i / panels
            line = []
            for t in ts:
                left = _lerp(tl, bl, t)
                rt = leech(t)
                x = left[0] + (rt[0] - left[0]) * u + bow * 0.5 * np.sin(np.pi * t) * np.sin(np.pi * u)
                line.append((x, left[1] + (rt[1] - left[1]) * u))
            seams.append(line)
    else:
        for i in range(1, panels):
            t = i / panels
            a, b = _lerp(tl, bl, t), leech(t)
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.012 * height)  # cloth sags between battens
            seams.append([a, mid, b])
    return {"outline": outline, "seams": seams, "style": style,
            "bounds": (min(p[0] for p in outline), min(p[1] for p in outline),
                       max(p[0] for p in outline), max(p[1] for p in outline))}

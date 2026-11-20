"""Put object builders into one Scene through the perspective camera.

Each builder returns an `Item`: named opaque meshes, optional transparent pane meshes (the
walls of a drinking glass), thin painted patches and highlight paths. `render_items` hands every
mesh to `render_scene` (one camera, one depth buffer, one light, cast shadows), then paints the
patches and the highlight paths with the same light and depth buffer. The result is an ordinary region-only
Scene: no dabs.
"""
from dataclasses import dataclass, field

import numpy as np

from atelier.checks.objects.camera import Pane, render_scene
from atelier.checks.objects import highlight
from atelier.checks.objects.room import _combine

LIGHT = (-.45, .8, -.35)


@dataclass
class Item:
    """What one builder made: opaque meshes, pane meshes with their transmission, patches
    (callables patch(scene, light) painted after the depth pass, before the highlights),
    highlight paths, and any points worth knowing (feet, a rail, a table top) under `info`."""

    meshes: list = field(default_factory=list)
    panes: list = field(default_factory=list)
    transmission: tuple = (.8, .88, .9)
    highlights: list = field(default_factory=list)
    info: dict = field(default_factory=dict)
    patches: list = field(default_factory=list)

    def __add__(self, other):
        if self.panes and other.panes and not np.allclose(self.transmission, other.transmission):
            raise ValueError("panes in one Scene must share one transmission")
        return Item(self.meshes + other.meshes, self.panes + other.panes,
                    self.transmission if self.panes else other.transmission,
                    self.highlights + other.highlights, {**self.info, **other.info},
                    self.patches + other.patches)


def collect(items):
    total = Item()
    for item in items:
        total = total + item
    return total


def render_items(camera, items, width, height, *, light=LIGHT, extra=(), lamps=(), ambient=.32, key=.68,
                 glow=None, even=0.0, hue_lock=None):
    """Render items (and extra plain meshes such as a floor and wall) into one Scene.

    lamps, ambient, key, glow and even go to render_scene (see atelier.checks.objects.lighting); the
    highlight paths catch the lamps too. hue_lock = {part name prefix: options} runs
    atelier.checks.objects.palette.lock_hue on those parts last (options: hue, chroma, keep, min_L;
    an empty dict takes the part's own hue and chroma). With none of these given the result is
    the original render, unchanged."""
    lamps = tuple(lamps)
    total = collect(items)
    meshes = list(extra) + total.meshes
    pane = None
    if total.panes:
        pane = Pane(_combine("pane", total.panes), total.transmission)
    legacy = not lamps and not glow and ambient == .32 and key == .68 and not even
    if legacy:
        scene = render_scene(camera, meshes, width, height, light=light, pane=pane)
    else:
        scene = render_scene(camera, meshes, width, height, light=light, pane=pane, lamps=tuple(lamps),
                             ambient=ambient, key=key, glow=glow, even=even)
    triangles = np.concatenate([m.vertices[m.triangles] for m in meshes]) if meshes else None
    scene.lamps = lamps
    if not legacy:
        scene.lighting = {"ambient": ambient, "key": key, "lamps": lamps}
    for patch in total.patches:
        patch(scene, light)
    if legacy:
        scene.highlights = highlight.paint(scene, total.highlights, light, triangles)
    else:
        casters = {}
        for k, lamp in enumerate(lamps):
            own = [m for m in meshes if m.name not in lamp.ignore]
            casters[k] = np.concatenate([m.vertices[m.triangles] for m in own]) if own else None
        scene.highlights = highlight.paint(scene, total.highlights, light, triangles if key else None,
                                           lamps=tuple(lamps), key=key / .68, casters=casters)
    if hue_lock:
        from atelier.checks.objects.palette import lock_hue
        for prefix, options in hue_lock.items():
            lock_hue(scene, prefix, **(options or {}))
    return scene


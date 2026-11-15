"""Put object builders into one Scene through the perspective camera.

Each builder returns an `Item`: named opaque meshes, optional transparent pane meshes (the
walls of a drinking glass), thin painted patches and highlight paths. `render_items` hands every
mesh to `render_scene` (one camera, one depth buffer, one light, cast shadows), then paints the
patches and the highlight paths with the same light and depth buffer. The result is an ordinary region-only
Scene: no dabs.
"""
from dataclasses import dataclass, field

import numpy as np

from atelier.objects.camera import Pane, render_scene
from atelier.objects import highlight
from atelier.objects.room import _combine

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


def render_items(camera, items, width, height, *, light=LIGHT, extra=()):
    """Render items (and extra plain meshes such as a floor and wall) into one Scene."""
    total = collect(items)
    meshes = list(extra) + total.meshes
    pane = None
    if total.panes:
        pane = Pane(_combine("pane", total.panes), total.transmission)
    scene = render_scene(camera, meshes, width, height, light=light, pane=pane)
    triangles = np.concatenate([m.vertices[m.triangles] for m in meshes]) if meshes else None
    for patch in total.patches:
        patch(scene, light)
    scene.highlights = highlight.paint(scene, total.highlights, light, triangles)
    return scene


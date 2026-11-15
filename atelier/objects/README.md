# Perspective object kit

The object kit composes named meshes in metres with one camera, one
depth buffer, and a shared directional light. The wall, floor, table,
bowl and lamp are reusable factories in `atelier.objects.room`.

```python
from atelier.objects.camera import Camera, render_scene
from atelier.objects.room import wall, floor, table, bowl, lamp

camera = Camera((1.92, 1.55, -3.72), (0, .88, .51), vfov=36)
objects = [floor(), wall(width=14), table(height=.78),
           bowl(y=.78), lamp(y=.78)]
scene = render_scene(camera, objects, 440, 360)
```

`scene.parts` maps names to native IDs, and `scene.projection.depth`
records camera-axis metres. The depth and pane arrays are snapshots of
the object render. Derive a live part mask from `scene.ids`.
`wire(points, radius=...)` makes capped cylindrical segments that clip
against opaque geometry. A bent join may show a small seam.
`Pane` provides one layer of color transmission over the opaque result.

Run `python -m atelier.harness.compare_room --out out/object_room` to see
two views plus the wire and pane crops. `build_room()` in
`atelier.builders.object_room` builds the comparison's furniture layout.
Its output can be painted using the existing `pastel_scene` profile.

## Object builders

Each builder returns an `Item` (`atelier.objects.kit`): named meshes, optional pane
meshes, thin painted patches and highlight paths. `render_items(camera, items, W, H,
extra=[floor, wall])` renders them through `render_scene` with one light and depth
buffer, then paints patches and highlights with the same light. No builder emits a dab.

| module | builder | what it makes |
|---|---|---|
| `coat_stand` | `coat_stand(at)` | pole, feet, hooks, a coat hung by its collar: open shell with lining, sleeves, collar, button solids |
| `chair` | `chair(at, yaw)` | legs, seat, leaning posts, top and middle rails, slats; `info["rail"]` |
| `drape` | `drape(e0, e1, onto, down, col)`, `strap(start, col)` | cloth over an edge, two-sided, folds that catch the light; a hanging tie |
| `table` | `small_table(at, size, yaw)` | top, apron and four legs; the top is level at the height |
| `radiator` | `radiator(start, length, along, out)` | chamfered sections, dark gaps, feet, pipe |
| `shoe` | `shoe(at, yaw, tipped=...)` | a court shoe lofted from 15 stations, lined, upright or on its side, with a rim light |
| `glass` | `drinking_glass(at)` | pane walls, thick base, drink, painted rim, rim and side highlight paths |
| `bottle` | `pill_bottle(at, yaw)` | a bottle on its side: flat base, shoulder, neck, fluted cap, wrapped label, pill solids |

Two shared primitives replace single marks. `highlight.HighlightPath` is a curve on a
surface with its normals; its strength comes from the light and eye and is zero on the
shadow side, and it is drawn as one to four tapered streaks with a crisp end and a lost
end, as Scene regions. `label.wrapped_label` is a label as its own mesh on the cylinder,
square-ended and lit like the bottle. Dabs are for texture only, never for a form or a
highlight.

`atelier.builders.object_kit_room` holds the neutral test rooms (each object alone, and
an interior with all of them). `python -m atelier.harness.compare_object_kit --out DIR`
regenerates `docs/object_kit_comparison.png` (flat layout, scene pastel, scene oil).
